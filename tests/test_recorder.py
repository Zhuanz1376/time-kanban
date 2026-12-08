import unittest
from datetime import datetime, timedelta, timezone

from timekanban.db import connect
from timekanban.recorder import Recorder, max_gap_seconds

from support import temp_db_path

TZ = timezone(timedelta(hours=8))


def at(hour, minute=0, second=0, day=4):
    return datetime(2026, 12, day, hour, minute, second, tzinfo=TZ)


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.folder, self.path = temp_db_path()
        self.conn = connect(self.path)
        self.recorder = Recorder(self.conn, interval_seconds=5)

    def tearDown(self):
        self.conn.close()
        self.folder.cleanup()

    def rows(self):
        return list(self.conn.execute("SELECT * FROM sessions ORDER BY id"))

    def test_same_app_extends_one_session(self):
        self.recorder.observe("Cursor", "com.cursor", now=at(10, 0, 0))
        self.recorder.observe("Cursor", "com.cursor", now=at(10, 0, 5))
        self.recorder.observe("Cursor", "com.cursor", now=at(10, 0, 10))
        stored = self.rows()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["app_name"], "Cursor")
        self.assertEqual(stored[0]["duration_seconds"], 10)
        self.assertEqual(stored[0]["origin"], "collector")
        self.assertEqual(stored[0]["kind"], "app")

    def test_switch_starts_a_new_session_without_rewriting_the_old_one(self):
        self.recorder.observe("Cursor", "", now=at(10, 0, 0))
        self.recorder.observe("Cursor", "", now=at(10, 0, 10))
        self.recorder.observe("Music", "", now=at(10, 0, 15))
        stored = self.rows()
        self.assertEqual(len(stored), 2)
        self.assertEqual(stored[0]["app_name"], "Cursor")
        self.assertEqual(stored[0]["duration_seconds"], 10)
        self.assertEqual(stored[1]["app_name"], "Music")
        self.assertEqual(stored[1]["duration_seconds"], 0)

    def test_long_gap_is_not_credited_to_the_previous_app(self):
        self.recorder.observe("Cursor", "", now=at(10, 0, 0))
        self.recorder.observe("Cursor", "", now=at(10, 0, 5))
        self.recorder.observe("Cursor", "", now=at(12, 0, 0))
        stored = self.rows()
        self.assertEqual(len(stored), 2)
        self.assertEqual(stored[0]["duration_seconds"], 5)
        self.assertEqual(stored[1]["duration_seconds"], 0)
        self.assertLessEqual(5, max_gap_seconds(5))

    def test_gap_boundary_still_continues(self):
        self.recorder.observe("Cursor", "", now=at(10, 0, 0))
        self.recorder.observe("Cursor", "", now=at(10, 0, 15))
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0]["duration_seconds"], 15)

    def test_new_process_continues_a_recent_session(self):
        self.recorder.observe("Cursor", "", now=at(10, 0, 0))
        self.recorder.observe("Cursor", "", now=at(10, 0, 5))
        restarted = Recorder(self.conn, interval_seconds=5)
        restarted.observe("Cursor", "", now=at(10, 0, 10))
        stored = self.rows()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["duration_seconds"], 10)

    def test_collector_does_not_extend_demo_rows(self):
        self.conn.execute(
            """
            INSERT INTO sessions (
              app_name, bundle_id, kind, started_at, ended_at, last_seen_at,
              duration_seconds, origin
            ) VALUES (?, '', 'app', ?, ?, ?, 30, 'demo')
            """,
            ("Cursor", at(10, 0, 0).isoformat(), at(10, 0, 30).isoformat(), at(10, 0, 30).isoformat()),
        )
        self.conn.commit()
        self.recorder.observe("Cursor", "", now=at(10, 0, 35))
        stored = self.rows()
        self.assertEqual(len(stored), 2)
        self.assertEqual(stored[0]["origin"], "demo")
        self.assertEqual(stored[0]["duration_seconds"], 30)
        self.assertEqual(stored[1]["origin"], "collector")

    def test_a_different_bundle_or_site_starts_a_new_session(self):
        self.recorder.observe("Electron", "com.workbuddy.workbuddy-ai", now=at(10, 0, 0))
        self.recorder.observe("Electron", "com.workbuddy.workbuddy-ai", now=at(10, 0, 5))
        self.recorder.observe("Electron", "com.tencent.workbuddy.mac", now=at(10, 0, 10))
        self.recorder.observe("Safari", "com.apple.Safari", now=at(10, 0, 15), host="example.com")
        self.recorder.observe("Safari", "com.apple.Safari", now=at(10, 0, 20), host="other.test")
        stored = self.rows()
        self.assertEqual(len(stored), 4)
        self.assertEqual(stored[0]["duration_seconds"], 5)
        self.assertEqual(stored[2]["host"], "example.com")
        self.assertEqual(stored[3]["host"], "other.test")

    def test_blank_app_name_is_rejected(self):
        with self.assertRaises(ValueError):
            self.recorder.observe("  ", "", now=at(10, 0, 0))


if __name__ == "__main__":
    unittest.main()
