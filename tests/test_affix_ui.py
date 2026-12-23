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
                self.assertEqual(tab_titles, ["過濾器管理", "跑章小抄", "詞綴快篩", "終局刷圖"])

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

                # Threshold sync: lowering keep below consider updates consider UI var too
                app.affix_tab.keep_threshold_var.set(1)
                app.affix_tab.consider_threshold_var.set(3)
                app.affix_tab._on_threshold_changed()
                self.assertEqual(app.affix_tab.consider_threshold_var.get(), 1)
                self.assertEqual(app.affix_tab.settings.consider_threshold, 1)
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_popup_flips_left_and_up_when_cursor_is_in_bottom_right_corner(self):
        from poe2_helper.ui.item_popup import compute_popup_position

        x, y = compute_popup_position(
            cursor_pos=(1880, 1040),
            mode="cursor",
            width=380,
            height=180,
            vx=0,
            vy=0,
            vw=1920,
            vh=1080,
            primary_w=1920,
        )
        # Popup should sit to the left of and above cursor, not underneath (1880, 1040)
        self.assertLessEqual(x + 380, 1880)
        self.assertLessEqual(y + 180, 1040)

    def test_clipboard_poll_handles_tcl_error_and_poe_only_gate(self):
        import tkinter as tk
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=root / "Client.txt",
            )
            try:
                # TclError from empty/non-text clipboard is ignored silently
                with patch.object(app.affix_tab, "clipboard_get", side_effect=tk.TclError("empty")):
                    app.affix_tab._poll_clipboard()

                # When poe_only=True and PoE2 is not foreground, popup does not open
                app.affix_tab.poe_only_var.set(True)
                with patch.object(app.affix_tab, "clipboard_get", return_value=REAL_ZH_DAGGER), patch(
                    "poe2_helper.ui.affix_tab.is_poe2_foreground", return_value=False
                ):
                    app.affix_tab._poll_clipboard()
                self.assertEqual(app.affix_tab.popup.title_var.get(), "")

                # When PoE2 IS foreground, popup renders cleanly and cancels old timers on rapid copy
                app.affix_tab._last_clipboard = ""
                with patch.object(app.affix_tab, "clipboard_get", return_value=REAL_ZH_DAGGER), patch(
                    "poe2_helper.ui.affix_tab.is_poe2_foreground", return_value=True
                ):
                    app.affix_tab._poll_clipboard()
                first_hide = app.affix_tab.popup._hide_after_id
                self.assertIsNotNone(first_hide)
                self.assertIn("玻璃利片", app.affix_tab.popup.title_var.get())

                with patch.object(app.affix_tab, "clipboard_get", return_value=STRONG_BOOTS), patch(
                    "poe2_helper.ui.affix_tab.is_poe2_foreground", return_value=True
                ):
                    app.affix_tab._poll_clipboard()
                self.assertNotEqual(app.affix_tab.popup._hide_after_id, first_hide)
                self.assertIn("疾風長靴", app.affix_tab.popup.title_var.get())
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_class_and_build_switching_persists_and_aligns_on_first_run(self):
        from poe2_helper.config import AppConfig, save_config

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # First run with Warrior configured in Tab 1 -> AffixTab initializes to Warrior
            save_config(root / "config.json", AppConfig(class_id="warrior", weapon_focus="maces"))
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=root / "Client.txt",
            )
            try:
                self.assertGreaterEqual(len(app.affix_tab._class_ids), 10)
                self.assertEqual(app.affix_tab.settings.profile_id, "warrior_phys_slam")
                self.assertIn("戰士", app.affix_tab.class_label_var.get())
                self.assertEqual(app.affix_tab._rule_weight_vars["armour"].get(), "核心 (+2)")

                # Switch class to Witch via UI combobox handler
                app.affix_tab.class_label_var.set("女巫 (Witch)")
                app.affix_tab._on_class_changed()
                self.assertEqual(app.affix_tab.settings.profile_id, "witch_minion")
                self.assertEqual(app.affix_tab._rule_weight_vars["minion_mod"].get(), "核心 (+2)")
                self.assertEqual(app.affix_tab._rule_weight_vars["phys_dmg"].get(), "忽略 (0)")

                # Switch build within Witch to Chaos DoT
                app.affix_tab.profile_label_var.set("混沌持續 / 法術")
                app.affix_tab._on_profile_changed()
                self.assertEqual(app.affix_tab.settings.profile_id, "witch_chaos_dot")
                self.assertEqual(app.affix_tab._rule_weight_vars["chaos_poison"].get(), "核心 (+2)")
                self.assertEqual(app.affix_tab._rule_weight_vars["minion_mod"].get(), "忽略 (0)")

                saved = load_affix_settings(root / "affix_settings.json")
                self.assertEqual(saved.profile_id, "witch_chaos_dot")
            finally:
                app.destroy()
                del app
                gc.collect()

            # Re-opening app restores saved Witch Chaos DoT selection instead of Tab 1's Warrior
            app2 = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=root / "Client.txt",
            )
            try:
                self.assertEqual(app2.affix_tab.settings.profile_id, "witch_chaos_dot")
                self.assertEqual(app2.affix_tab.class_label_var.get(), "女巫 (Witch)")
                self.assertEqual(app2.affix_tab.profile_label_var.get(), "混沌持續 / 法術")
            finally:
                app2.destroy()
                del app2
                gc.collect()


if __name__ == "__main__":
    unittest.main()
