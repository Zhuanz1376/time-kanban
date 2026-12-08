import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class HygieneTests(unittest.TestCase):
    def test_gitignore_covers_database_and_secrets(self):
        text = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".env", text)
        self.assertTrue("*.sqlite" in text or "timekanban.sqlite" in text)
        if ".env.*" in text:
            self.assertIn("!.env.example", text)

    def test_env_example_has_placeholders_only(self):
        text = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("ZHIPU_API_KEY=", text)
        self.assertIn("ALIPAY_PRIVATE_KEY=", text)
        for line in text.splitlines():
            if not line or line.startswith("#") or "=" not in line:
                continue
            _, value = line.split("=", 1)
            self.assertEqual(value.strip().strip('"').strip("'"), "")

    def test_readme_explains_local_run_and_mac_collector(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        for phrase in (
            "辅助功能",
            "python3 -m timekanban.collector",
            "python3 -m timekanban.server",
            "127.0.0.1",
            "匿名",
            "sqlite",
            "演示",
        ):
            self.assertIn(phrase, text)

    def test_frontend_contract(self):
        html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        for phrase in ("见时", "数据来自本机", "今日", "本周", "本月", "工作", "学习", "娱乐", "其他"):
            self.assertIn(phrase, html + js)
        self.assertIn("见时 (Jian Shi)", html)
        self.assertNotIn("时间看板", html + js)
        self.assertNotIn("支付成功", html + js + css)
        self.assertNotIn("chart.js", (html + js).lower())
        self.assertNotIn("gsap", (html + js).lower())
        self.assertNotIn("cdn.", html.lower())
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn("150ms", css)
        self.assertIn("prefers-reduced-motion", js)
        self.assertIn("1500", js)
        self.assertIn("typewrite", js)
        self.assertNotIn("BEGIN PRIVATE", html + js + css)
        self.assertNotIn("sk-", html + js + css)


if __name__ == "__main__":
    unittest.main()
