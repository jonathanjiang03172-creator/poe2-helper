import gc
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from poe2_helper.app import Poe2HelperApp
from poe2_helper.config import load_config
from poe2_helper.waystone_checker import load_waystone_settings

DANGER_WAYSTONE = """物品種類: 換界石
稀有度: 稀有
致命荒原
換界石（階級 15）
--------
換界石階級: 15
換界石掉落機率: +320% (augmented)
物品數量: +40% (augmented)
復活次數: 1
--------
玩家減少 10% 最大元素抗性
區域含有燃燒地面"""


class TestEndgameUI(unittest.TestCase):
    def test_overlay_auto_hides_when_poe2_unfocused_and_shows_when_unlocked(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=root / "Client.txt",
            )
            try:
                ov = app.campaign_tab.overlay
                # Default overlay_poe_only is True; unfocused -> auto-hidden
                app.campaign_tab.sync_overlay_foreground(foreground=False)
                self.assertFalse(ov.is_effectively_visible)

                # Focused on PoE2 -> visible
                app.campaign_tab.sync_overlay_foreground(foreground=True)
                self.assertTrue(ov.is_effectively_visible)

                # Unfocused again -> hidden, EXCEPT when click-through is unlocked (F8 drag mode)
                app.campaign_tab.sync_overlay_foreground(foreground=False)
                self.assertFalse(ov.is_effectively_visible)
                app.campaign_tab.toggle_click_through()
                self.assertTrue(ov.is_effectively_visible)

                # Lock click-through back -> hidden again; unchecking overlay_poe_only shows it always
                app.campaign_tab.toggle_click_through()
                self.assertFalse(ov.is_effectively_visible)
                app.campaign_tab.overlay_poe_only_var.set(False)
                app.campaign_tab._on_poe_only_changed()
                self.assertTrue(ov.is_effectively_visible)
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_endgame_log_events_update_overlay_stats_and_trade_whisper_quick_reply(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            log_file = root / "Client.txt"
            log_file.write_text(
                '2026/12/23 11:00:00 1 [DEBUG Client 1] Generating level 70 area "HideoutFelled" with seed 1\n'
                '2026/12/23 11:00:01 2 [INFO Client 1] @From OldHistory: Hi, I would like to buy your Old listed for 1 chaos\n',
                encoding="utf-8",
            )
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=log_file,
            )
            try:
                # Initial scan must NOT trigger popup for old historical trade whispers
                self.assertEqual(len(app.endgame_tab.whisper_store.whispers), 0)
                self.assertIn("藏身處", app.campaign_tab.overlay.title_var.get())

                # Append live map entry, death, and trade whisper
                with log_file.open("a", encoding="utf-8") as f:
                    f.write(
                        '2026/12/23 11:05:00 3 [DEBUG Client 1] Generating level 80 area "MapSavanna_NoBoss" with seed 77\n'
                        "2026/12/23 11:06:00 4 [INFO Client 1] : ExileOne has been slain.\n"
                        '2026/12/23 11:06:30 5 [INFO Client 1] @來自 買家阿明: 你好，我想購買你的 暗影獠牙 標價 2 神聖石 在 標準 (倉庫頁 "賣場"; 位置: 左 3, 上 4)\n'
                    )

                with patch("poe2_helper.ui.endgame_tab.play_trade_alert_sound", return_value=True) as mock_sound:
                    app.campaign_tab.poll_once()
                    mock_sound.assert_called_once()

                # Overlay switched to Endgame HUD mode with map name & death count
                self.assertIn("MapSavanna_NoBoss", app.campaign_tab.overlay.title_var.get())
                self.assertIn("刷圖", app.campaign_tab.overlay.title_var.get())
                self.assertIn("死亡：1", app.campaign_tab.overlay.boss_var.get())

                # Trade whisper recorded + popup populated + quick reply copies to clipboard
                self.assertEqual(len(app.endgame_tab.whisper_store.whispers), 1)
                self.assertIn("買家阿明", app.endgame_tab.trade_popup.title_var.get())
                self.assertIn("2 神聖石", app.endgame_tab.trade_popup.detail_var.get())
                reply = app.endgame_tab.copy_quick_reply("稍等一下，打完這張圖立刻交易！")
                self.assertEqual(reply, "@買家阿明 稍等一下，打完這張圖立刻交易！")
                self.assertEqual(app.clipboard_get(), "@買家阿明 稍等一下，打完這張圖立刻交易！")
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_waystone_ctrl_c_routes_through_affix_tab_to_popup_and_persists_settings(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=root / "Client.txt",
            )
            try:
                res = app.affix_tab.evaluate_text(DANGER_WAYSTONE, show_popup=True)
                self.assertIsNotNone(res)
                self.assertEqual(res.verdict, "danger")
                self.assertIn("危險", app.affix_tab.popup.verdict_var.get())
                self.assertIn("T15", app.affix_tab.popup.stats_var.get())
                self.assertIn("最大抗性", app.affix_tab.popup.matches_var.get())

                # Toggle rule off -> persists in waystone_settings.json and updates verdict to caution
                app.endgame_tab.set_waystone_rule_enabled("minus_max_res", False)
                saved = load_waystone_settings(root / "waystone_settings.json", app.endgame_tab.waystone_rules)
                self.assertFalse(saved.enabled_rules["minus_max_res"])
                res2 = app.affix_tab.evaluate_text(DANGER_WAYSTONE, show_popup=True)
                self.assertEqual(res2.verdict, "caution")

                # Disable waystone check -> falls back to skip
                app.endgame_tab.waystone_enabled_var.set(False)
                res3 = app.affix_tab.evaluate_text(DANGER_WAYSTONE, show_popup=False)
                self.assertEqual(res3.verdict, "skip")

                # Persist all 4 tabs config
                app.endgame_tab.trade_popup_seconds_var.set(18)
                app.endgame_tab.trade_sound_var.set(False)
                app.campaign_tab.overlay_poe_only_var.set(False)
                app.save_all_config()
                cfg = load_config(root / "config.json")
                self.assertFalse(cfg.overlay_poe_only)
                self.assertFalse(cfg.waystone_check_enabled)
                self.assertFalse(cfg.trade_alert_sound)
                self.assertEqual(cfg.trade_popup_seconds, 18)
            finally:
                app.destroy()
                del app
                gc.collect()


if __name__ == "__main__":
    unittest.main()
