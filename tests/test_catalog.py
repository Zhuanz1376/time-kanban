import unittest
from datetime import datetime, timedelta, timezone

from timekanban.api import handle
from timekanban.db import connect

from support import temp_db_path

TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 4, 15, 0, tzinfo=TZ)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.folder, self.path = temp_db_path()
        self.conn = connect(self.path)
        start = datetime(2026, 12, 4, 10, tzinfo=TZ)
        end = datetime(2026, 12, 4, 11, tzinfo=TZ)
        self.conn.execute(
            """
            INSERT INTO sessions (
              app_name, bundle_id, kind, started_at, ended_at, last_seen_at,
              duration_seconds, origin, host
            ) VALUES ('Cursor', '', 'app', ?, ?, ?, 3600, 'collector', '')
            """,
            (start.isoformat(), end.isoformat(), end.isoformat()),
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.folder.cleanup()

    def call(self, method, path, body=None, query=None):
        return handle(method, path, query or {}, body, self.conn, now=NOW)

    def test_custom_category_can_be_created_renamed_and_not_remove_goals(self):
        status, created = self.call(
            "POST",
            "/api/categories",
            body={"label": "阅读", "color": "#3355aa"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(created["deletable"])
        self.assertEqual(created["label"], "阅读")
        status, renamed = self.call(
            "POST",
            "/api/categories",
            body={"key": "work", "label": "干活", "color": "#112233"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(renamed["key"], "work")
        self.assertFalse(renamed["deletable"])
        status, denied = self.call("DELETE", "/api/categories", body={"key": "work"})
        self.assertEqual(status, 400)
        _, report = self.call("GET", "/api/dashboard", query={"view": "today"})
        work = next(item for item in report["categories"] if item["key"] == "work")
        self.assertEqual(work["label"], "干活")
        self.assertEqual(work["color"], "#112233")
        goal = next(item for item in report["goals"] if item["key"] == "work")
        self.assertEqual(goal["label"], "干活")
        self.assertEqual(goal["seconds"], 4 * 3600)
        self.assertEqual(goal["kind"], "target")

    def test_assigning_and_deleting_a_category_moves_time_to_other(self):
        _, created = self.call("POST", "/api/categories", body={"label": "阅读", "color": "#3355AA"})
        status, assigned = self.call(
            "POST",
            "/api/overrides",
            body={"target_key": "Cursor", "kind": "app", "category": created["key"]},
        )
        self.assertEqual(status, 200)
        _, report = self.call("GET", "/api/dashboard", query={"view": "today"})
        by_key = {item["key"]: item for item in report["categories"]}
        self.assertEqual(by_key[created["key"]]["seconds"], 3600)
        self.assertEqual(by_key[created["key"]]["color"], "#3355aa")
        self.assertEqual(by_key["work"]["seconds"], 0)
        self.conn.close()
        self.conn = connect(self.path)
        _, again = self.call("GET", "/api/dashboard", query={"view": "today"})
        self.assertEqual(
            next(item["seconds"] for item in again["categories"] if item["key"] == created["key"]),
            3600,
        )
        status, removed = self.call("DELETE", "/api/categories", body={"key": created["key"]})
        self.assertEqual(status, 200)
        self.assertEqual(removed["fallback"], "other")
        _, after = self.call("GET", "/api/dashboard", query={"view": "today"})
        by_key = {item["key"]: item for item in after["categories"]}
        self.assertNotIn(created["key"], by_key)
        self.assertEqual(by_key["other"]["seconds"], 3600)
        _, apps = self.call("GET", "/api/apps")
        cursor = next(item for item in apps["apps"] if item["target_key"] == "Cursor")
        self.assertEqual(cursor["category"], "other")
