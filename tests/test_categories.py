import unittest

from timekanban.categories import default_category, resolve_category


class CategoryTests(unittest.TestCase):
    def test_known_apps(self):
        self.assertEqual(default_category("Cursor"), "work")
        self.assertEqual(default_category("Visual Studio Code"), "work")
        self.assertEqual(default_category("Code"), "work")
        self.assertEqual(default_category("Terminal"), "work")
        self.assertEqual(default_category("飞书"), "work")
        self.assertEqual(default_category("Books"), "study")
        self.assertEqual(default_category("Anki"), "study")
        self.assertEqual(default_category("Music"), "entertainment")
        self.assertEqual(default_category("Spotify"), "entertainment")
        self.assertEqual(default_category("网易云音乐"), "entertainment")

    def test_ambiguous_apps_stay_other(self):
        self.assertEqual(default_category("Safari"), "other")
        self.assertEqual(default_category("WeChat"), "other")
        self.assertEqual(default_category("微信"), "other")
        self.assertEqual(default_category("一个没见过的应用"), "other")

    def test_short_names_do_not_overmatch(self):
        self.assertEqual(default_category("Encoder"), "other")
        self.assertEqual(default_category("Blackmail"), "other")

    def test_override_wins_and_invalid_override_falls_back(self):
        self.assertEqual(resolve_category("Cursor", "study"), "study")
        self.assertEqual(resolve_category("Cursor", "nope"), "work")
        self.assertEqual(resolve_category("Cursor", None), "work")


if __name__ == "__main__":
    unittest.main()
