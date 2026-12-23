import gc
import tempfile
import unittest
from pathlib import Path

from poe2_helper.app import Poe2HelperApp
from poe2_helper.config import load_config
from poe2_helper.log_watcher import ZoneEvent


class TestCampaignUI(unittest.TestCase):
    def test_app_has_both_tabs_and_updates_overlay_for_known_and_unknown_zones(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            log_file = root / "Client.txt"
            log_file.write_text(
                '2026/12/13 13:00:00 1 [DEBUG Client 1] Generating level 10 area "G1_11" with seed 1\n',
                encoding="utf-8",
            )
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=log_file,
            )
            try:
                app.update_idletasks()
                tab_titles = [app.notebook.tab(t, "text") for t in app.notebook.tabs()]
                self.assertEqual(tab_titles, ["過濾器管理", "跑章小抄", "詞綴快篩", "終局刷圖"])

                # Trigger one poll cycle explicitly
                app.campaign_tab.poll_once()
                self.assertIn("狩獵場", app.campaign_tab.overlay.title_var.get())
                self.assertIn("天賦", app.campaign_tab.overlay.reward_var.get())
                self.assertIn("未完成", app.campaign_tab.overlay.reward_var.get())

                # Mark reward completed -> overlay reflects completed and persists
                app.campaign_tab.toggle_reward("a1_hunting_passives", True)
                self.assertIn("已完成", app.campaign_tab.overlay.reward_var.get())
                self.assertTrue((root / "campaign_progress.json").exists())

                # Unknown / Endgame map zone -> clean fallback without error
                app.campaign_tab.apply_zone_event(ZoneEvent(area_id="MapSavanna_NoBoss", area_level=80))
                self.assertIn("MapSavanna_NoBoss", app.campaign_tab.overlay.title_var.get())
                self.assertIn("lv80", app.campaign_tab.overlay.title_var.get())

                # Transit zone with no permanent reward
                app.campaign_tab.apply_zone_event(ZoneEvent(area_id="G1_6", area_level=6))
                self.assertIn("無永久獎勵", app.campaign_tab.overlay.reward_var.get())

                # Reset progress clears completed set
                app.campaign_tab.reset_progress()
                self.assertEqual(app.campaign_tab.completed_rewards, set())
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_saving_config_preserves_both_filter_and_campaign_settings(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            log_file = root / "Client.txt"
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=log_file,
            )
            try:
                app.campaign_tab.opacity_var.set(0.7)
                app.campaign_tab.font_size_var.set(15)
                app.campaign_tab._on_font_size_changed()
                app.filter_tab.save_current_config()
                loaded = load_config(root / "config.json")
                self.assertEqual(loaded.client_log_path, str(log_file))
                self.assertAlmostEqual(loaded.overlay_opacity, 0.7, places=2)
                self.assertEqual(loaded.overlay_font_size, 15)
                self.assertEqual(loaded.class_id, "shadow")
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_overlay_font_size_defaults_larger_and_updates_labels_and_width(self):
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
                self.assertEqual(ov.font_size, 12)
                self.assertEqual(app.campaign_tab.font_size_var.get(), 12)
                default_width = ov._card_width
                self.assertGreater(default_width, 360)

                ov.set_font_size(16)
                self.assertEqual(ov.font_size, 16)
                self.assertGreater(ov._card_width, default_width)
                self.assertIn("17", str(ov._title_lbl.cget("font")))
                self.assertIn("16", str(ov._tip_lbl.cget("font")))

                # Out-of-range values clamp cleanly
                app.campaign_tab.font_size_var.set(99)
                app.campaign_tab._on_font_size_changed()
                self.assertEqual(ov.font_size, 20)
                self.assertEqual(app.campaign_tab.font_size_var.get(), 20)
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_out_of_bounds_overlay_coords_are_clamped_and_healed_on_startup(self):
        from poe2_helper.config import AppConfig, save_config

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            save_config(root / "config.json", AppConfig(overlay_x=99999, overlay_y=99999))
            app = Poe2HelperApp(
                data_dir=root,
                auto_check=False,
                enable_hotkeys=False,
                client_log_override=root / "Client.txt",
            )
            try:
                app.update_idletasks()
                self.assertLess(app.campaign_tab._overlay_pos[0], 99999)
                self.assertLess(app.campaign_tab._overlay_pos[1], 99999)
                app.save_all_config()
                reloaded = load_config(root / "config.json")
                self.assertLess(reloaded.overlay_x, 99999)
                self.assertLess(reloaded.overlay_y, 99999)
            finally:
                app.destroy()
                del app
                gc.collect()


if __name__ == "__main__":
    unittest.main()
