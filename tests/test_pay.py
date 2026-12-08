import unittest
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from alipay.aop.api.util.SignatureUtils import get_sign_content, sign_with_rsa2

from timekanban.ai_review import build_review, model_messages
from timekanban.db import connect
from timekanban.pay import confirm_by_query, handle_notify, new_out_trade_no

from support import temp_db_path

TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 4, 15, 0, tzinfo=TZ)


class PayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.private_key = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        ).decode()
        cls.public_key = key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode()

    def setUp(self):
        self.folder, self.path = temp_db_path()
        self.conn = connect(self.path)
        self._env = {
            "ALIPAY_APP_ID": "2019000000000000",
            "ALIPAY_PRIVATE_KEY": self.private_key,
            "ALIPAY_PUBLIC_KEY": self.public_key,
            "ALIPAY_SELLER_ID": "2088000000000000",
            "TIMEKANBAN_PUBLIC_BASE_URL": "https://pay.example.com",
            "TIMEKANBAN_ALIPAY_ENV": "sandbox",
        }
        for key, value in self._env.items():
            os_set(key, value)
            self.addCleanup(os_pop, key)

    def tearDown(self):
        self.conn.close()
        self.folder.cleanup()

    def test_trade_numbers_are_unique(self):
        numbers = {new_out_trade_no("2026-12-04") for _ in range(30)}
        self.assertEqual(len(numbers), 30)

    def test_unsigned_or_bad_notify_does_not_unlock(self):
        trade = self._order()
        params = self._paid_params(trade)
        params["sign"] = "not-a-signature"
        self.assertEqual(handle_notify(self.conn, params, now=NOW), "fail")
        self.assertEqual(self._status(trade), "created")
        self.conn.execute("INSERT INTO settings (key, value) VALUES ('ai_unlocked', '1')")
        self.conn.commit()
        self.assertEqual(self._status(trade), "created")

    def test_signed_notify_and_query_unlock_only_when_amount_matches(self):
        trade = self._order()
        params = self._paid_params(trade)
        params["sign_type"] = "RSA2"
        params["sign"] = sign_with_rsa2(self.private_key, get_sign_content(self._unsigned(params)), "utf-8")
        self.assertEqual(handle_notify(self.conn, params, now=NOW), "success")
        self.assertEqual(self._status(trade), "paid")

        other = self._order()
        wrong = {"code": "10000", "out_trade_no": other, "total_amount": "1.00", "trade_status": "TRADE_SUCCESS", "trade_no": "T2"}
        confirm_by_query(self.conn, other, now=NOW, query_fn=lambda _trade: wrong)
        self.assertEqual(self._status(other), "created")
        matched = {"code": "10000", "out_trade_no": other, "total_amount": "0.99", "trade_status": "TRADE_SUCCESS", "trade_no": "T3"}
        status = confirm_by_query(self.conn, other, now=NOW, query_fn=lambda _trade: matched)
        self.assertTrue(status["paid"])
        self.assertTrue(status["ai_unlocked"])

    def test_missing_model_key_does_not_invent_a_review_and_anonymous_strips_sites(self):
        self.conn.execute(
            """
            INSERT INTO orders (out_trade_no, day, total_amount, subject, status, created_at, paid_at)
            VALUES ('paid-1', '2026-12-04', '0.99', '解锁今日 AI 深度分析', 'paid', ?, ?)
            """,
            (NOW.isoformat(), NOW.isoformat()),
        )
        self.conn.commit()
        facts = {
            "anonymous_mode": True,
            "goals": [{"key": "study", "seconds": 7200, "actual_seconds": 3600}],
            "switches": 2,
            "bursts": [],
            "sites": [],
        }
        leaked = {"sites": [{"host": "bilibili.com", "seconds": 10}]}
        self.assertNotIn("bilibili.com", str(model_messages(facts)))
        self.assertIn("bilibili.com", str(model_messages(leaked)))
        called = []
        review = build_review(self.conn, "2026-12-04", facts, now=NOW, complete=lambda *_args: called.append(True))
        self.assertIsNone(review["text"])
        self.assertFalse(review["generated"])
        self.assertTrue(review["ai_unlocked"])
        self.assertEqual(called, [])

    def _order(self):
        trade = new_out_trade_no("2026-12-04")
        self.conn.execute(
            """
            INSERT INTO orders (out_trade_no, day, total_amount, subject, status, created_at)
            VALUES (?, '2026-12-04', '0.99', '解锁今日 AI 深度分析', 'created', ?)
            """,
            (trade, NOW.isoformat()),
        )
        self.conn.commit()
        return trade

    def _paid_params(self, trade):
        return {
            "app_id": "2019000000000000",
            "out_trade_no": trade,
            "total_amount": "0.99",
            "trade_status": "TRADE_SUCCESS",
            "trade_no": "202412040000",
            "notify_id": "notify-" + trade,
            "seller_id": "2088000000000000",
        }

    def _unsigned(self, params):
        return {key: value for key, value in params.items() if key not in {"sign", "sign_type"}}

    def _status(self, trade):
        return self.conn.execute("SELECT status FROM orders WHERE out_trade_no = ?", (trade,)).fetchone()["status"]


def os_set(key, value):
    import os
    os.environ[key] = value


def os_pop(key):
    import os
    os.environ.pop(key, None)
