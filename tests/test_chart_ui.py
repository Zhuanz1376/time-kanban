import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ChartUiTests(unittest.TestCase):
    def setUp(self):
        self.html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        self.css = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        self.js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

    def test_charts_link_legend_tooltip_and_keyboard(self):
        self.assertIn("data-legend", self.js)
        self.assertIn("data-cat", self.js)
        self.assertIn("data-tip", self.js)
        self.assertIn("isolatedCategory", self.js)
        self.assertIn("aria-pressed", self.js)
        self.assertIn("只看", self.js)
        self.assertIn("再点一次显示全部", self.js)
        self.assertIn('id="chart-tip"', self.html)
        self.assertIn('id="legend-status"', self.html)

    def test_offline_and_no_skill_branding(self):
        bundle = self.html + self.css + self.js
        lowered = bundle.lower()
        self.assertNotIn("fonts.googleapis", lowered)
        self.assertNotIn("cdn.", lowered)
        self.assertNotIn("archify", lowered)
        self.assertNotIn("beacon", lowered)
        self.assertNotIn("diagram-design", lowered)

    def test_decorative_art_is_not_interactive(self):
        self.assertIn("pointer-events: none", self.css)
        for name in (".lamp", ".beam", ".frieze", ".shore"):
            self.assertIn(name, self.css)
        self.assertIn("aria-hidden=\"true\"", self.html)

    def test_today_ring_matches_the_other_views(self):
        self.assertNotIn('id="goal-ring"', self.html)
        self.assertNotIn("drawGoalRing", self.js)
        self.assertNotIn("goal-progress", self.js)
        self.assertNotIn("goal-track", self.css)
        self.assertIn("今日目标", self.html)
        self.assertIn("goal-meter", self.css)

    def test_pay_button_stays_disabled(self):
        self.assertIn('id="pay-button" disabled', self.html)
        self.assertNotIn("pay-capsule", self.html)
        self.assertNotIn("这些时长里包含演示数据", self.html)
        self.assertNotIn("尚未接入支付宝", self.html)
        self.assertNotIn("未解锁", self.html)
        self.assertIn("查看详情", self.html)
        self.assertIn("锁定的示例预览", self.html)

    def test_night_valley_theme_stays_local(self):
        bundle = (self.html + self.css + self.js).lower()
        self.assertIn("#f5efe2", self.css)
        self.assertIn("#151510", self.css)
        self.assertIn("看见时间。", self.html)
        self.assertIn("记下你把时间花在哪里。", self.html)
        self.assertIn("滚动查看", self.html)
        self.assertIn('id="valley"', self.html)
        self.assertIn("function startValley", self.js)
        self.assertIn("pointer-events: none", self.css)
        self.assertNotIn("fernhollow", bundle)
        self.assertNotIn("gladeye", bundle)
        self.assertNotIn("fonts.googleapis", bundle)
        self.assertNotIn("three.js", bundle)
        self.assertNotIn("cdn.", bundle)

    def test_slices_are_separate_and_bars_use_squircle(self):
        self.assertIn("capsuleArc", self.js)
        self.assertIn("donut-piece", self.js)
        self.assertIn("donut-hit", self.js)
        self.assertIn("stroke-linecap: round", self.css)
        self.assertIn("corner-shape: squircle", self.css)
        self.assertIn("corner-shape: superellipse(1.7)", self.css)
        self.assertIn(".bar-fill", self.css)
        self.assertIn(".trend-seg", self.css)
        center = self.css.split(".donut-center {", 1)[1].split("}", 1)[0]
        self.assertIn("pointer-events: none", center)

    def test_hover_hit_stays_put_and_view_switch_does_not_wait(self):
        self.assertIn("donut-hit", self.css)
        self.assertIn("pointer-events: stroke", self.css)
        self.assertNotIn('classList.add("is-fading")', self.js)
        self.assertIn("viewCache", self.js)
        self.assertIn("function refreshView", self.js)
        self.assertIn("refreshView(view)", self.js)
        self.assertIn("refreshOpenDurations", self.js)
        self.assertIn("startX - dir * width", self.js)
        self.assertNotIn("width * 0.34", self.js)
        self.assertIn("slide-from-right", self.js)
        self.assertIn("function springTo", self.js)
        self.assertIn("function playFlip", self.js)
        self.assertIn("data-flip", self.js)
        self.assertIn("rotate(-14deg)", self.css)
        self.assertIn("HOLD_MS = 420", self.js)
        self.assertIn('id="page-home"', self.html)
        self.assertIn("wallet-card", self.html)
        self.assertIn('data-act="open"', self.html)
        self.assertIn('data-act="settings"', self.html)
        self.assertNotIn('data-act="pay"', self.html)

    def test_tilt_stays_on_chart_cards_and_skips_reduced_motion(self):
        self.assertIn('".rank, .trend-seg, .donut-piece"', self.js)
        self.assertNotIn("donut-wrap", self.js.split("CHART_CARDS")[1][:80])
        self.assertNotIn("donut-track", self.html)
        self.assertIn("if (!card || reducedMotion) return;", self.js)
        self.assertIn("rotateX", self.js)
        self.assertIn("rotateY", self.js)
        self.assertNotIn("transition: all", self.css)
        self.assertIn(".lamp, .beam, .frieze, .shore", self.js)
        self.assertIn("transform: none !important", self.css)

    def test_chart_marks_are_not_given_drop_shadows(self):
        self.assertNotIn(".bar-fill {\n  box-shadow", self.css)
        self.assertNotIn(".donut-seg {\n  box-shadow", self.css)
        self.assertIn(".chart-tip", self.css)
        self.assertIn("box-shadow: var(--shadow-float)", self.css)


if __name__ == "__main__":
    unittest.main()
