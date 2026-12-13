import gc
import tempfile
import unittest
from pathlib import Path

from poe2_helper.affix_scorer import load_affix_settings
from poe2_helper.app import Poe2HelperApp
from poe2_helper.config import load_config

REAL_ZH_DAGGER = """物品種類: 匕首
稀有度: 魔法
玻璃利片 威脅之
--------
物理傷害: 4 到 7
暴擊率: 17.25% (augmented)
每秒攻擊次數: 1.85
--------
物品等級: 4
--------
{ 後綴 "威脅之"(階層：6) — 攻擊,暴擊 }
增加15(10-16)%暴擊率"""

STRONG_BOOTS = """物品種類: 鞋子
稀有度: 稀有
疾風長靴
--------
閃避值: 90 (augmented)
能量護盾: 35 (augmented)
--------
物品等級: 42
--------
增加 25% 移動速度
+65 最大生命
+32% 火焰抗性
+28% 冰冷抗性"""


class TestAffixUI(unittest.TestCase):
    def test_app_has_three_tabs_and_evaluates_items_into_popup(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=root / "Client.txt",
            )
            try:
                app.update_idletasks()
                tab_titles = [app.notebook.tab(t, "text") for t in app.notebook.tabs()]
                self.assertEqual(tab_titles, ["過濾器管理", "跑章小抄", "詞綴快篩"])

                res = app.affix_tab.evaluate_text(REAL_ZH_DAGGER, show_popup=True)
                self.assertIsNotNone(res)
                self.assertIn("玻璃利片", app.affix_tab.popup.title_var.get())
                self.assertIn("10.2", app.affix_tab.popup.stats_var.get())
                self.assertIn("T6", app.affix_tab.popup.matches_var.get())

                # Rapid second evaluation replaces popup cleanly without leaking timers
                res2 = app.affix_tab.evaluate_text(STRONG_BOOTS, show_popup=True)
                self.assertEqual(res2.verdict, "keep")
                self.assertIn("留", app.affix_tab.popup.verdict_var.get())
                self.assertIn("疾風長靴", app.affix_tab.summary_var.get())
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_weight_and_config_persistence_across_all_three_tabs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=root / "Client.txt",
            )
            try:
                app.affix_tab.set_rule_weight("crit", 0)
                settings = load_affix_settings(root / "affix_settings.json")
                self.assertEqual(settings.weight_overrides.get("crit"), 0)

                app.affix_tab.popup_seconds_var.set(9)
                app.save_all_config()
                cfg = load_config(root / "config.json")
                self.assertEqual(cfg.affix_popup_seconds, 9)
                self.assertEqual(cfg.class_id, "shadow")
            finally:
                app.destroy()
                del app
                gc.collect()


if __name__ == "__main__":
    unittest.main()
