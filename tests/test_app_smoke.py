import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
