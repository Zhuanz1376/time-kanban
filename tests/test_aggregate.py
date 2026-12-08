import unittest
from datetime import datetime, timedelta, timezone

from timekanban.aggregate import aggregate
from timekanban.db import connect
from timekanban.recorder import Recorder
from timekanban.seed_demo import seed

from support import temp_db_path

TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 4, 15, 0, tzinfo=TZ)


def insert(conn, name, start, end, kind="app", origin="collector", bundle_id="", host=""):
    seconds = int((end - start).total_seconds())
    conn.execute(
        """
        INSERT INTO sessions (
          app_name, bundle_id, kind, started_at, ended_at, last_seen_at,
          duration_seconds, origin, host
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (name, bundle_id, kind, start.isoformat(), end.isoformat(), end.isoformat(), seconds, origin, host),
    )
    conn.commit()


class AggregateTests(unittest.TestCase):
    def setUp(self):
        self.folder, self.path = temp_db_path()
        self.conn = connect(self.path)

    def tearDown(self):
        self.conn.close()
        self.folder.cleanup()

    def test_today_splits_midnight_and_compares_with_yesterday_so_far(self):
        insert(self.conn, "Cursor", datetime(2026, 12, 4, 10, tzinfo=TZ), datetime(2026, 12, 4, 12, tzinfo=TZ))
        insert(self.conn, "Music", datetime(2026, 12, 4, 12, tzinfo=TZ), datetime(2026, 12, 4, 12, 30, tzinfo=TZ))
        insert(self.conn, "Finder", datetime(2026, 12, 3, 23, 50, tzinfo=TZ), datetime(2026, 12, 4, 0, 10, tzinfo=TZ))
        insert(self.conn, "Cursor", datetime(2026, 12, 3, 10, tzinfo=TZ), datetime(2026, 12, 3, 11, tzinfo=TZ))

        report = aggregate(self.conn, "today", NOW)
        by_name = {item["display_name"]: item["seconds"] for item in report["ranking"]}
        self.assertEqual(by_name["Cursor"], 7200)
        self.assertEqual(by_name["Music"], 1800)
        self.assertEqual(by_name["Finder"], 600)
        self.assertEqual(report["total_seconds"], 9600)
        # 昨日只比到同一时刻（15:00）。23:50 那段不在昨日窗口里，今日 0:10 前的一段会计入今天。
        self.assertEqual(report["comparison"]["previous_seconds"], 3600)
        self.assertEqual(report["comparison"]["delta_seconds"], 6000)
        self.assertEqual(report["comparison"]["label"], "今日 vs 昨日")
        labels = [item["label"] for item in report["categories"]]
        self.assertEqual(labels, ["工作", "学习", "娱乐", "其他"])
        self.assertFalse(report["demo_data"])
        self.assertTrue(report["collection"]["websites_collected"])

    def test_override_changes_category_color_bucket(self):
        insert(self.conn, "Cursor", datetime(2026, 12, 4, 10, tzinfo=TZ), datetime(2026, 12, 4, 11, tzinfo=TZ))
        self.conn.execute(
            "INSERT INTO overrides (target_key, kind, category) VALUES ('Cursor', 'app', 'study')"
        )
        self.conn.commit()
        report = aggregate(self.conn, "today", NOW)
        self.assertEqual(report["ranking"][0]["category"], "study")
        study = next(item for item in report["categories"] if item["key"] == "study")
        work = next(item for item in report["categories"] if item["key"] == "work")
        self.assertEqual(study["seconds"], 3600)
        self.assertEqual(work["seconds"], 0)

    def test_anonymous_mode_hides_site_names_and_keeps_app_names(self):
        insert(self.conn, "Cursor", datetime(2026, 12, 4, 10, tzinfo=TZ), datetime(2026, 12, 4, 11, tzinfo=TZ))
        insert(
            self.conn,
            "Safari",
            datetime(2026, 12, 4, 11, tzinfo=TZ),
            datetime(2026, 12, 4, 11, 20, tzinfo=TZ),
            bundle_id="com.apple.Safari",
            host="bilibili.com",
        )
        insert(
            self.conn,
            "Safari",
            datetime(2026, 12, 4, 11, 20, tzinfo=TZ),
            datetime(2026, 12, 4, 11, 30, tzinfo=TZ),
            bundle_id="com.apple.Safari",
            host="youtube.com",
        )
        report = aggregate(self.conn, "today", NOW)
        names = [item["display_name"] for item in report["ranking"]]
        self.assertIn("Cursor", names)
        self.assertIn("Safari", names)
        self.assertNotIn("bilibili.com", names)
        self.assertNotIn("youtube.com", names)
        safari = next(item for item in report["ranking"] if item["display_name"] == "Safari")
        self.assertEqual(safari["seconds"], 1800)
        self.assertEqual(safari["sites"], [])
        dumped = str(report)
        self.assertNotIn("bilibili.com", dumped)
        self.assertNotIn("youtube.com", dumped)

        self.conn.execute(
            "INSERT INTO settings (key, value) VALUES ('anonymous_mode', '0')"
        )
        self.conn.commit()
        revealed = aggregate(self.conn, "today", NOW)
        revealed_names = [item["display_name"] for item in revealed["ranking"]]
        self.assertNotIn("bilibili.com", revealed_names)
        self.assertNotIn("youtube.com", revealed_names)
        safari = next(item for item in revealed["ranking"] if item["display_name"] == "Safari")
        hosts = [site["display_name"] for site in safari["sites"]]
        self.assertEqual(hosts, ["bilibili.com", "youtube.com"])
        self.assertTrue(all(site["category"] == "unknown" for site in safari["sites"]))

    def test_electron_bundles_stay_separate_and_helpers_join_the_parent(self):
        insert(
            self.conn,
            "Electron",
            datetime(2026, 12, 4, 10, tzinfo=TZ),
            datetime(2026, 12, 4, 11, tzinfo=TZ),
            bundle_id="com.workbuddy.workbuddy-ai",
        )
        insert(
            self.conn,
            "Electron",
            datetime(2026, 12, 4, 11, tzinfo=TZ),
            datetime(2026, 12, 4, 11, 10, tzinfo=TZ),
            bundle_id="com.tencent.workbuddy.mac",
        )
        insert(
            self.conn,
            "WorkBuddy Computer Use",
            datetime(2026, 12, 4, 11, 10, tzinfo=TZ),
            datetime(2026, 12, 4, 11, 15, tzinfo=TZ),
            bundle_id="com.tencent.workbuddy.computeruse",
        )
        insert(
            self.conn,
            "ima_viewer",
            datetime(2026, 12, 4, 11, 15, tzinfo=TZ),
            datetime(2026, 12, 4, 11, 20, tzinfo=TZ),
            bundle_id="com.tencent.imamacviewer",
        )
        report = aggregate(self.conn, "today", NOW)
        by_name = {item["display_name"]: item["seconds"] for item in report["ranking"]}
        self.assertEqual(by_name["WorkBuddy AI"], 3600)
        self.assertEqual(by_name["WorkBuddy"], 600 + 300)
        self.assertEqual(by_name["ima"], 300)
        self.assertNotIn("Electron", by_name)
        self.assertNotIn("ima_viewer", by_name)

    def test_week_and_month_windows(self):
        insert(self.conn, "Cursor", datetime(2026, 11, 30, 10, tzinfo=TZ), datetime(2026, 11, 30, 11, tzinfo=TZ))
        insert(self.conn, "Music", datetime(2026, 11, 23, 10, tzinfo=TZ), datetime(2026, 11, 23, 11, tzinfo=TZ))
        insert(self.conn, "Books", datetime(2026, 11, 22, 10, tzinfo=TZ), datetime(2026, 11, 22, 12, tzinfo=TZ))
        week = aggregate(self.conn, "week", NOW)
        self.assertEqual(week["total_seconds"], 3600)
        self.assertEqual(week["comparison"]["previous_seconds"], 3600)
        self.assertEqual(week["comparison"]["label"], "本周 vs 上周")
        self.assertEqual(week["trend"][0]["date"], "2026-11-30")
        self.assertEqual(week["trend"][-1]["date"], "2026-12-04")

        insert(self.conn, "Cursor", datetime(2026, 12, 1, 10, tzinfo=TZ), datetime(2026, 12, 1, 11, tzinfo=TZ))
        insert(self.conn, "Music", datetime(2026, 11, 4, 10, tzinfo=TZ), datetime(2026, 11, 4, 12, tzinfo=TZ))
        insert(self.conn, "Music", datetime(2026, 11, 5, 10, tzinfo=TZ), datetime(2026, 11, 5, 12, tzinfo=TZ))
        month = aggregate(self.conn, "month", NOW)
        self.assertEqual(month["comparison"]["label"], "本月 vs 上月")
        self.assertEqual(month["total_seconds"], 3600)
        self.assertEqual(month["comparison"]["previous_seconds"], 7200)
        self.assertEqual(month["trend"][0]["date"], "2026-12-01")
        self.assertEqual(month["trend"][-1]["date"], "2026-12-04")

    def test_entertainment_direction(self):
        insert(self.conn, "Music", datetime(2026, 12, 4, 10, tzinfo=TZ), datetime(2026, 12, 4, 12, tzinfo=TZ))
        insert(self.conn, "Cursor", datetime(2026, 12, 3, 10, tzinfo=TZ), datetime(2026, 12, 3, 12, tzinfo=TZ))
        report = aggregate(self.conn, "today", NOW)
        self.assertEqual(report["entertainment"]["direction"], "up")

    def test_recorder_gap_does_not_inflate_the_dashboard(self):
        recorder = Recorder(self.conn, interval_seconds=5)
        recorder.observe("Cursor", "", now=datetime(2026, 12, 4, 10, 0, tzinfo=TZ))
        recorder.observe("Cursor", "", now=datetime(2026, 12, 4, 10, 0, 5, tzinfo=TZ))
        recorder.observe("Cursor", "", now=datetime(2026, 12, 4, 12, 0, tzinfo=TZ))
        report = aggregate(self.conn, "today", NOW)
        self.assertEqual(report["total_seconds"], 5)

    def test_seed_demo_is_labeled_and_idempotent(self):
        seed(self.conn, NOW)
        first = aggregate(self.conn, "today", NOW)
        self.assertTrue(first["demo_data"])
        self.assertGreater(first["total_seconds"], 0)
        seed(self.conn, NOW)
        second = aggregate(self.conn, "today", NOW)
        self.assertEqual(first["total_seconds"], second["total_seconds"])
        collector_rows = self.conn.execute(
            "SELECT COUNT(*) AS n FROM sessions WHERE origin = 'collector'"
        ).fetchone()["n"]
        self.assertEqual(collector_rows, 0)


if __name__ == "__main__":
    unittest.main()
