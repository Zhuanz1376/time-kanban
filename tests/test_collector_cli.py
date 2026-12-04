import unittest

from timekanban.collector import APPLESCRIPT, PERMISSION_HELP, cli, parse_frontmost


class CollectorCliTests(unittest.TestCase):
    def test_non_mac_exits_before_sampling(self):
        code, message = cli(["timekanban.collector"], platform="linux")
        self.assertEqual(code, 2)
        self.assertIn("macOS", message)
        self.assertIn("linux", message)
        self.assertNotIn("osascript", message.lower())

    def test_script_reads_frontmost_app_only(self):
        self.assertIn("System Events", APPLESCRIPT)
        self.assertIn("frontmost", APPLESCRIPT)
        lowered = APPLESCRIPT.lower()
        self.assertNotIn("http", lowered)
        self.assertNotIn("url", lowered)
        self.assertNotIn("chrome", lowered)
        self.assertNotIn("safari", lowered)
        self.assertIn("辅助功能", PERMISSION_HELP)
        self.assertIn("System Events", PERMISSION_HELP)
        name, bundle = parse_frontmost("终端\tcom.apple.Terminal")
        self.assertEqual(name, "终端")
        self.assertEqual(bundle, "com.apple.Terminal")


if __name__ == "__main__":
    unittest.main()
