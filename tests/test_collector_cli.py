import unittest

from timekanban.collector import APPLESCRIPT, PERMISSION_HELP, cli, parse_frontmost
from timekanban.sites import browser_tab_script, classify_site, host_of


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

    def test_browser_tab_script_reads_the_front_url_only_when_asked(self):
        script = browser_tab_script("com.apple.Safari")
        self.assertIn("current tab", script)
        self.assertIn("URL", script)
        self.assertEqual(host_of("https://www.Example.com/watch"), "example.com")
        self.assertEqual(host_of(""), "")
        self.assertIsNone(classify_site("example.com"))


if __name__ == "__main__":
    unittest.main()
