import json
import os
import unittest
from datetime import datetime, timedelta, timezone

from timekanban.api import handle
from timekanban.db import connect

from support import temp_db_path

TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 4, 15, 0, tzinfo=TZ)


def insert(conn, name, start, end, bundle_id="", host=""):
    seconds = int((end - start).total_seconds())
    conn.execute(
        """
        INSERT INTO sessions (
          app_name, bundle_id, kind, started_at, ended_at, last_seen_at,
          duration_seconds, origin, host
        ) VALUES (?, ?, 'app', ?, ?, ?, ?, 'collector', ?)
        """,
        (name, bundle_id, start.isoformat(), end.isoformat(), end.isoformat(), seconds, host),
    )
    conn.commit()


class GoalTests(unittest.TestCase):
    def setUp(self):
        self.folder, self.path = temp_db_path()
        self.conn = connect(self.path)

    def tearDown(self):
        self.conn.close()
        self.folder.cleanup()

    def call(self, method, path, body=None, query=None):
        return handle(method, path, query or {}, body, self.conn, now=NOW)

    def test_defaults_progress_and_over_cap(self):
        insert(self.conn, "Cursor", datetime(2026, 12, 4, 10, tzinfo=TZ), datetime(2026, 12, 4, 11, tzinfo=TZ))
        insert(self.conn, "Music", datetime(2026, 12, 4, 12, tzinfo=TZ), datetime(2026, 12, 4, 14, tzinfo=TZ))
        status, report = self.call("GET", "/api/dashboard", query={"view": "today"})
        self.assertEqual(status, 200)
        goals = {item["key"]: item for item in report["goals"]}
        self.assertEqual(goals["work"]["seconds"], 4 * 3600)
        self.assertEqual(goals["work"]["kind"], "target")
        self.assertEqual(goals["work"]["actual_seconds"], 3600)
        self.assertAlmostEqual(goals["work"]["ratio"], 0.25)
        self.assertEqual(goals["study"]["seconds"], 2 * 3600)
        self.assertEqual(goals["entertainment"]["kind"], "cap")
        self.assertEqual(goals["entertainment"]["seconds"], 3600)
        self.assertEqual(goals["entertainment"]["actual_seconds"], 7200)
        self.assertTrue(goals["entertainment"]["over"])
        self.assertFalse(report["review"]["generated"])
        self.assertIsNone(report["review"]["text"])
        self.assertFalse(report["review"]["ai_unlocked"])
        self.assertFalse(report["review"]["model_configured"])
        self.assertNotIn("你今天的目标是", json.dumps(report, ensure_ascii=False))
        self.assertGreaterEqual(report["review"]["facts"]["switches"], 1)

    def test_saved_goals_survive_a_new_connection(self):
        status, saved = self.call(
            "POST",
            "/api/goals",
            body={"day": "2026-12-05", "items": [{"key": "study", "seconds": 3 * 3600}]},
        )
        self.assertEqual(status, 200)
        self.conn.close()
        self.conn = connect(self.path)
        status, later = self.call("GET", "/api/goals", query={"day": "2026-12-05"})
        study = next(item for item in later["items"] if item["key"] == "study")
        work = next(item for item in later["items"] if item["key"] == "work")
        self.assertEqual(study["seconds"], 3 * 3600)
        self.assertEqual(study["source"], "saved")
        self.assertEqual(work["seconds"], 4 * 3600)
        self.assertEqual(work["source"], "default")
        _, today = self.call("GET", "/api/dashboard", query={"view": "today"})
        today_study = next(item for item in today["goals"] if item["key"] == "study")
        self.assertEqual(today_study["seconds"], 2 * 3600)

    def test_exact_cap_is_not_over_and_bad_values_are_rejected(self):
        insert(self.conn, "Music", datetime(2026, 12, 4, 12, tzinfo=TZ), datetime(2026, 12, 4, 13, tzinfo=TZ))
        _, report = self.call("GET", "/api/dashboard", query={"view": "today"})
        play = next(item for item in report["goals"] if item["key"] == "entertainment")
        self.assertEqual(play["actual_seconds"], 3600)
        self.assertFalse(play["over"])
        status, _ = self.call(
            "POST",
            "/api/goals",
            body={"day": "2026-12-04", "items": [{"key": "work", "seconds": True}]},
        )
        self.assertEqual(status, 400)

    def test_anonymous_coach_and_review_hide_sites_and_do_not_invent_an_answer(self):
        insert(
            self.conn,
            "Safari",
            datetime(2026, 12, 4, 11, tzinfo=TZ),
            datetime(2026, 12, 4, 12, tzinfo=TZ),
            bundle_id="com.apple.Safari",
            host="bilibili.com",
        )
        _, report = self.call("GET", "/api/dashboard", query={"view": "today"})
        dumped = json.dumps(report, ensure_ascii=False)
        self.assertNotIn("bilibili.com", dumped)
        self.assertEqual(report["review"]["facts"]["sites"], [])
        self.assertIsNone(report["review"]["text"])

        status, coach = self.call("POST", "/api/coach", body={"message": "我今天效率为什么这么低？"})
        self.assertEqual(status, 200)
        self.assertFalse(coach["answered"])
        self.assertFalse(coach["generated"])
        self.assertIsNone(coach["text"])
        self.assertNotIn("bilibili.com", json.dumps(coach, ensure_ascii=False))

        self.conn.execute("INSERT INTO settings (key, value) VALUES ('anonymous_mode', '0')")
        self.conn.commit()
        _, revealed = self.call("GET", "/api/dashboard", query={"view": "today"})
        hosts = [item["host"] for item in revealed["review"]["facts"]["sites"]]
        self.assertIn("bilibili.com", hosts)
        self.assertIsNone(revealed["review"]["text"])
        self.assertFalse(revealed["review"]["generated"])

        os.environ["TIMEKANBAN_COACH_MODEL_URL"] = "http://127.0.0.1:9/unused"
        os.environ["TIMEKANBAN_COACH_API_KEY"] = "secret-coach-key-xyz"
        self.addCleanup(os.environ.pop, "TIMEKANBAN_COACH_MODEL_URL", None)
        self.addCleanup(os.environ.pop, "TIMEKANBAN_COACH_API_KEY", None)
        _, configured = self.call("POST", "/api/coach", body={"message": "帮我调整明天的计划"})
        self.assertTrue(configured["model_configured"])
        self.assertFalse(configured["answered"])
        self.assertFalse(configured["generated"])
        self.assertIsNone(configured["text"])
        self.assertFalse(configured["payment_connected"])
        self.assertNotIn("secret-coach-key-xyz", json.dumps(configured, ensure_ascii=False))
        self.assertNotIn("你今天的目标是", json.dumps(configured, ensure_ascii=False))
