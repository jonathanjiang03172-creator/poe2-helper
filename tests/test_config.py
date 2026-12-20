import json
import tempfile
import unittest
from pathlib import Path

from poe2_helper.config import (
    ACTIVE_FILTER_FILENAME,
    AppConfig,
    load_config,
    save_config,
)


class TestConfig(unittest.TestCase):
    def test_defaults_when_missing(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = load_config(Path(td) / "config.json")
            self.assertEqual(cfg.class_id, "shadow")
            self.assertEqual(cfg.weapon_focus, "explore")
            self.assertEqual(cfg.strictness, "0-SOFT")
            self.assertTrue(cfg.highlight_defense)
            self.assertTrue(cfg.highlight_boots)
            self.assertEqual(ACTIVE_FILTER_FILENAME, "PoE2_Auto_Active.filter")

    def test_round_trip_save_and_load(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            original = AppConfig(
                class_id="ranger",
                weapon_focus="bows",
                strictness="2-SEMI-STRICT",
                highlight_defense=False,
                highlight_boots=True,
                output_dir=td,
                cached_version="1.0.0a",
            )
            save_config(p, original)
            loaded = load_config(p)
            self.assertEqual(loaded, original)

    def test_corrupted_json_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            p.write_text("{not valid json", encoding="utf-8")
            cfg = load_config(p)
            self.assertEqual(cfg.class_id, "shadow")
            self.assertEqual(cfg.strictness, "0-SOFT")

    def test_partial_json_merges_with_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            p.write_text(
                json.dumps({"strictness": "1-REGULAR", "unknown": 123}),
                encoding="utf-8",
            )
            cfg = load_config(p)
            self.assertEqual(cfg.strictness, "1-REGULAR")
            self.assertEqual(cfg.class_id, "shadow")

    def test_wrong_field_types_fall_back_per_field(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            p.write_text(
                json.dumps({"class_id": 999, "highlight_defense": "yes", "strictness": "1-REGULAR"}),
                encoding="utf-8",
            )
            cfg = load_config(p)
            self.assertEqual(cfg.class_id, "shadow")
            self.assertTrue(cfg.highlight_defense)
            self.assertEqual(cfg.strictness, "1-REGULAR")


    def test_phase1_config_loads_with_overlay_defaults_and_int_opacity(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            p.write_text(
                json.dumps({"class_id": "shadow", "strictness": "0-SOFT", "overlay_opacity": 1}),
                encoding="utf-8",
            )
            cfg = load_config(p)
            self.assertEqual(cfg.class_id, "shadow")
            self.assertEqual(cfg.overlay_opacity, 1.0)
            self.assertEqual(cfg.overlay_font_size, 12)
            self.assertTrue(cfg.overlay_visible)
            self.assertTrue(cfg.overlay_click_through)
            self.assertTrue(cfg.affix_watch_enabled)
            self.assertTrue(cfg.affix_poe_only)
            self.assertEqual(cfg.affix_popup_mode, "cursor")
            self.assertEqual(cfg.affix_popup_seconds, 6)


    def test_weapon_highlights_round_trip_and_type_validation(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            original = AppConfig(
                class_id="duelist",
                weapon_focus="custom",
                weapon_highlights=["one_hand_swords", "shields"],
                output_dir=td,
            )
            save_config(p, original)
            loaded = load_config(p)
            self.assertEqual(loaded.weapon_highlights, ["one_hand_swords", "shields"])

            # Empty list must stay empty (not reset to None)
            empty_cfg = AppConfig(class_id="duelist", weapon_focus="none", weapon_highlights=[], output_dir=td)
            save_config(p, empty_cfg)
            loaded_empty = load_config(p)
            self.assertEqual(loaded_empty.weapon_highlights, [])

            # Invalid element types fall back to None
            p.write_text(json.dumps({"class_id": "duelist", "weapon_highlights": ["one_hand_swords", 123]}), encoding="utf-8")
            loaded_bad = load_config(p)
            self.assertIsNone(loaded_bad.weapon_highlights)

            p.write_text(json.dumps({"class_id": "duelist", "weapon_highlights": "one_hand_swords"}), encoding="utf-8")
            loaded_bad_str = load_config(p)
            self.assertIsNone(loaded_bad_str.weapon_highlights)


if __name__ == "__main__":
    unittest.main()
