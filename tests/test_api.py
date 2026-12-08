import json
import os
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

from timekanban.api import handle
from timekanban.db import connect
from timekanban.server import make_handler

from support import temp_db_path

TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 4, 15, 0, tzinfo=TZ)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.folder, self.path = temp_db_path()
        self.conn = connect(self.path)
        self.conn.execute(
            """
            INSERT INTO sessions (
              app_name, bundle_id, kind, started_at, ended_at, last_seen_at,
              duration_seconds, origin
            ) VALUES (
              'Cursor', '', 'app', ?, ?, ?, 600, 'collector'
            )
            """,
            (
                datetime(2026, 12, 4, 14, tzinfo=TZ).isoformat(),
                datetime(2026, 12, 4, 14, 10, tzinfo=TZ).isoformat(),
                datetime(2026, 12, 4, 14, 10, tzinfo=TZ).isoformat(),
            ),
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.folder.cleanup()

    def call(self, method, path, body=None, query=None):
        status, payload = handle(method, path, query or {}, body, self.conn, now=NOW)
        return status, payload

    def test_dashboard_and_health(self):
        status, health = self.call("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(health["ok"])
        status, report = self.call("GET", "/api/dashboard", query={"view": "today"})
        self.assertEqual(status, 200)
        self.assertEqual(report["source_label"], "数据来自本机")
        self.assertEqual(report["total_seconds"], 600)
        self.assertEqual(report["date_label"], "12月4日 星期五")
        status, _ = self.call("GET", "/api/dashboard", query={"view": "year"})
        self.assertEqual(status, 400)

    def test_settings_default_anonymous_and_no_upload(self):
        status, settings = self.call("GET", "/api/settings")
        self.assertEqual(status, 200)
        self.assertTrue(settings["anonymous_mode"])
        self.assertFalse(settings["cross_device_consent"])
        self.assertFalse(settings["uploads_enabled"])
        self.assertEqual(settings["storage"], "local")

        status, saved = self.call(
            "POST",
            "/api/settings",
            body={"cross_device_consent": True, "anonymous_mode": False},
        )
        self.assertEqual(status, 200)
        self.assertTrue(saved["cross_device_consent"])
        self.assertFalse(saved["anonymous_mode"])
        self.assertFalse(saved["uploads_enabled"])

    def test_override_roundtrip_and_reject_bad_category(self):
        status, created = self.call(
            "POST",
            "/api/overrides",
            body={"target_key": "Cursor", "kind": "app", "category": "entertainment"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(created["category"], "entertainment")
        _, apps = self.call("GET", "/api/apps")
        cursor = next(item for item in apps["apps"] if item["target_key"] == "Cursor")
        self.assertEqual(cursor["source"], "override")
        self.assertEqual(cursor["category"], "entertainment")
        status, _ = self.call(
            "POST",
            "/api/overrides",
            body={"target_key": "Cursor", "kind": "app", "category": "secret"},
        )
        self.assertEqual(status, 400)
        status, removed = self.call(
            "DELETE",
            "/api/overrides",
            body={"target_key": "Cursor", "kind": "app"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(removed["source"], "default")

    def test_billing_stays_locked_even_if_a_flag_is_written(self):
        self.conn.execute("INSERT INTO settings (key, value) VALUES ('ai_unlocked', '1')")
        self.conn.commit()
        status, billing = self.call("GET", "/api/billing")
        self.assertEqual(status, 200)
        self.assertFalse(billing["ai_unlocked"])
        self.assertFalse(billing["payment_connected"])
        self.assertEqual(billing["price_cny"], "0.99")
        status, payload = self.call("POST", "/api/billing", body={"ai_unlocked": True})
        self.assertEqual(status, 404)
        self.assertNotIn("ai_unlocked", payload)

    def test_responses_do_not_leak_backend_secrets(self):
        os.environ["ZHIPU_API_KEY"] = "secret-zhipu-key-xyz"
        os.environ["ALIPAY_PRIVATE_KEY"] = "secret-alipay-key-xyz"
        self.addCleanup(os.environ.pop, "ZHIPU_API_KEY", None)
        self.addCleanup(os.environ.pop, "ALIPAY_PRIVATE_KEY", None)
        blobs = []
        for method, path, body, query in (
            ("GET", "/api/health", None, None),
            ("GET", "/api/dashboard", None, {"view": "week"}),
            ("GET", "/api/settings", None, None),
            ("GET", "/api/apps", None, None),
            ("GET", "/api/billing", None, None),
        ):
            _, payload = self.call(method, path, body, query)
            blobs.append(json.dumps(payload, ensure_ascii=False))
        joined = "\n".join(blobs)
        self.assertNotIn("secret-zhipu-key-xyz", joined)
        self.assertNotIn("secret-alipay-key-xyz", joined)

    def test_http_server_serves_dashboard_and_page(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.conn, now_fn=lambda: NOW))
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(httpd.shutdown)
        self.addCleanup(httpd.server_close)
        port = httpd.server_address[1]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as response:
            html = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("见时 (Jian Shi)", html)
            self.assertIn("见时", html)
            self.assertNotIn("时间看板", html)
            self.assertIn("数据来自本机", html)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/dashboard?view=today") as response:
            payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(payload["total_seconds"], 600)


if __name__ == "__main__":
    unittest.main()
