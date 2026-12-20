import gc
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from poe2_helper.app import Poe2HelperApp
from poe2_helper.config import ACTIVE_FILTER_FILENAME
from poe2_helper.neversink import STRICTNESS_LEVELS

SAMPLE_FILTER = (
    "#========================================\n"
    "# NeverSink's Indepth Loot Filter - for Path of Exile 2\n"
    "# VERSION:  1.0.0a\n"
    "# TYPE:     0-SOFT\n"
    "Show\n\tClass == \"Stackable Currency\"\n\tSetFontSize 40\n"
)


def _pump_until(app: Poe2HelperApp, predicate, timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.update()
        if predicate():
            return
        time.sleep(0.01)
    app.update()


class TestAppSmoke(unittest.TestCase):
    def test_app_initializes_and_renders_filter_tab(self):
        with tempfile.TemporaryDirectory() as td:
            app = Poe2HelperApp(data_dir=Path(td), auto_check=False)
            try:
                app.update_idletasks()
                tab_titles = [app.notebook.tab(t, "text") for t in app.notebook.tabs()]
                self.assertIn("過濾器管理", tab_titles)
                cfg = app.filter_tab.get_current_config()
                self.assertEqual(cfg.class_id, "shadow")
                self.assertEqual(cfg.weapon_focus, "explore")
                self.assertEqual(cfg.strictness, "0-SOFT")
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_apply_from_local_cache_writes_active_filter_and_persists_config(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache_dir = root / "cache"
            out_dir = root / "poe2_out"
            cache_dir.mkdir()
            soft_fname = STRICTNESS_LEVELS[0][2]
            (cache_dir / soft_fname).write_text(SAMPLE_FILTER, encoding="utf-8")

            app = Poe2HelperApp(data_dir=root, auto_check=False)
            try:
                app.filter_tab.output_dir_var.set(str(out_dir))
                written = app.filter_tab.apply_sync()
                self.assertEqual(written, out_dir / ACTIVE_FILTER_FILENAME)
                self.assertTrue(written.exists())
                text = written.read_text(encoding="utf-8")
                self.assertIn('Class == "Daggers" "Traps"', text)
                self.assertIn("NeverSink", text)
                self.assertTrue((root / "config.json").exists())
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_apply_async_failure_unlocks_ui_and_shows_error(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = Poe2HelperApp(data_dir=root, auto_check=False)
            cb_errors: list[tuple] = []
            app.report_callback_exception = lambda et, ev, tb: cb_errors.append((et.__name__, str(ev)))
            try:
                app.filter_tab.output_dir_var.set(str(root / "out"))
                with patch("poe2_helper.ui.filter_tab.download_strictness", side_effect=URLError("offline")):
                    app.filter_tab.apply_async()
                    _pump_until(app, lambda: not app.filter_tab._busy)

                self.assertEqual(cb_errors, [])
                self.assertFalse(app.filter_tab._busy)
                self.assertEqual(str(app.filter_tab.apply_btn.cget("state")), "normal")
                self.assertEqual(str(app.filter_tab.update_btn.cget("state")), "normal")
                self.assertIn("產生失敗", app.filter_tab.status_var.get())
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_update_and_download_async_failure_unlocks_ui_and_shows_error(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = Poe2HelperApp(data_dir=root, auto_check=False)
            cb_errors: list[tuple] = []
            app.report_callback_exception = lambda et, ev, tb: cb_errors.append((et.__name__, str(ev)))
            try:
                with patch("poe2_helper.ui.filter_tab.fetch_latest_version", return_value=""), patch(
                    "poe2_helper.ui.filter_tab.download_strictness", side_effect=URLError("offline")
                ):
                    app.filter_tab.update_and_download_async()
                    _pump_until(app, lambda: not app.filter_tab._busy)

                self.assertEqual(cb_errors, [])
                self.assertFalse(app.filter_tab._busy)
                self.assertEqual(str(app.filter_tab.update_btn.cget("state")), "normal")
                self.assertIn("更新失敗", app.filter_tab.status_var.get())
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_apply_async_falls_back_to_local_cache_when_offline(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache_dir = root / "cache"
            out_dir = root / "poe2_out"
            cache_dir.mkdir()
            (cache_dir / STRICTNESS_LEVELS[0][2]).write_text(SAMPLE_FILTER, encoding="utf-8")

            app = Poe2HelperApp(data_dir=root, auto_check=False)
            cb_errors: list[tuple] = []
            app.report_callback_exception = lambda et, ev, tb: cb_errors.append((et.__name__, str(ev)))
            try:
                app.filter_tab.output_dir_var.set(str(out_dir))
                app.filter_tab._latest_version = "9.9.9"
                with patch("poe2_helper.ui.filter_tab.download_strictness", side_effect=URLError("offline")):
                    app.filter_tab.apply_async()
                    _pump_until(app, lambda: not app.filter_tab._busy)

                self.assertEqual(cb_errors, [])
                self.assertFalse(app.filter_tab._busy)
                self.assertTrue((out_dir / ACTIVE_FILTER_FILENAME).exists())
                self.assertIn("本機快取", app.filter_tab.status_var.get())
            finally:
                app.destroy()
                del app
                gc.collect()

    def test_apply_async_snapshots_config_without_reading_tk_vars_in_worker(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache_dir = root / "cache"
            out_dir = root / "poe2_out"
            cache_dir.mkdir()
            (cache_dir / STRICTNESS_LEVELS[0][2]).write_text(SAMPLE_FILTER, encoding="utf-8")

            app = Poe2HelperApp(data_dir=root, auto_check=False)
            try:
                app.filter_tab.output_dir_var.set(str(out_dir))
                # Snapshot happens on main thread; simulate worker not calling get_current_config
                orig_get = app.filter_tab.get_current_config
                calls = {"count": 0}

                def counted_get():
                    calls["count"] += 1
                    return orig_get()

                app.filter_tab.get_current_config = counted_get
                app.filter_tab.apply_async()
                # Change class in UI while worker runs; snapshotted shadow should still be written
                app.filter_tab.class_label_var.set("遊俠 (Ranger)")
                _pump_until(app, lambda: not app.filter_tab._busy)

                self.assertEqual(calls["count"], 1)
                text = (out_dir / ACTIVE_FILTER_FILENAME).read_text(encoding="utf-8")
                self.assertIn('Class == "Daggers" "Traps"', text)
            finally:
                app.destroy()
                del app
                gc.collect()


    def test_duelist_independent_weapon_checkboxes_persist_and_apply(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cache_dir = root / "cache"
            out_dir = root / "poe2_out"
            cache_dir.mkdir()
            (cache_dir / STRICTNESS_LEVELS[0][2]).write_text(SAMPLE_FILTER, encoding="utf-8")

            app = Poe2HelperApp(data_dir=root, auto_check=False, enable_hotkeys=False)
            try:
                app.filter_tab.class_label_var.set("決鬥者 (Duelist)")
                app.filter_tab._on_class_changed()
                self.assertEqual(
                    app.filter_tab._selected_weapon_ids(),
                    ["one_hand_swords", "two_hand_swords", "shields"],
                )

                # Uncheck two-hand swords independently, keep one-hand swords + shields
                app.filter_tab.weapon_option_vars["two_hand_swords"].set(False)
                app.filter_tab._on_weapon_options_changed()
                self.assertEqual(
                    app.filter_tab._selected_weapon_ids(),
                    ["one_hand_swords", "shields"],
                )
                self.assertIn("單手劍 + 盾牌", app.filter_tab._weapon_summary_var.get())

                app.filter_tab.output_dir_var.set(str(out_dir))
                written = app.filter_tab.apply_sync()
                text = written.read_text(encoding="utf-8")
                self.assertIn(
                    'Class == "One Hand Swords" "Targes" "Bucklers" "Tower Shields" "Crest Shields"',
                    text,
                )
                self.assertNotIn("Two Hand Swords", text)

                # Verify quick clear / select all / default actions
                app.filter_tab._clear_all_weapons()
                self.assertEqual(app.filter_tab._selected_weapon_ids(), [])
                self.assertIn("純 NeverSink", app.filter_tab._weapon_summary_var.get())

                app.filter_tab._select_all_weapons()
                self.assertIn("spears", app.filter_tab._selected_weapon_ids())

                app.filter_tab._select_default_weapons()
                self.assertEqual(
                    app.filter_tab._selected_weapon_ids(),
                    ["one_hand_swords", "two_hand_swords", "shields"],
                )

                # Save custom sword-only selection and verify reload restores exact checkboxes
                app.filter_tab.weapon_option_vars["one_hand_swords"].set(False)
                app.filter_tab.weapon_option_vars["shields"].set(False)
                app.filter_tab._on_weapon_options_changed()
                app.save_all_config()
            finally:
                app.destroy()
                del app
                gc.collect()

            app2 = Poe2HelperApp(data_dir=root, auto_check=False, enable_hotkeys=False)
            try:
                cfg2 = app2.filter_tab.get_current_config()
                self.assertEqual(cfg2.class_id, "duelist")
                self.assertEqual(cfg2.weapon_highlights, ["two_hand_swords"])
                self.assertFalse(app2.filter_tab.weapon_option_vars["one_hand_swords"].get())
                self.assertTrue(app2.filter_tab.weapon_option_vars["two_hand_swords"].get())
                self.assertFalse(app2.filter_tab.weapon_option_vars["shields"].get())
            finally:
                app2.destroy()
                del app2
                gc.collect()


if __name__ == "__main__":
    unittest.main()
