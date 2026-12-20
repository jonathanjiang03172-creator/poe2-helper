import re
import tempfile
import unittest
from pathlib import Path

from poe2_helper.config import ACTIVE_FILTER_FILENAME, AppConfig
from poe2_helper.filter_builder import (
    CLASS_PRESETS,
    build_highlight_block,
    compose_filter,
    write_active_filter,
)


class TestFilterBuilder(unittest.TestCase):
    def test_shadow_explore_highlights_daggers_traps_ev_es_and_boots(self):
        cfg = AppConfig(
            class_id="shadow",
            weapon_focus="explore",
            highlight_defense=True,
            highlight_boots=True,
        )
        block = build_highlight_block(cfg)
        self.assertIn('Class == "Daggers" "Traps"', block)
        self.assertIn("BaseEvasion > 0", block)
        self.assertIn("BaseEnergyShield > 0", block)
        self.assertIn('Class == "Boots"', block)
        self.assertIn("AreaLevel <= 65", block)

    def test_none_focus_with_toggles_off_produces_empty_rules(self):
        cfg = AppConfig(
            class_id="shadow",
            weapon_focus="none",
            highlight_defense=False,
            highlight_boots=False,
        )
        block = build_highlight_block(cfg)
        self.assertNotIn("\nShow\n", "\n" + block)

    def test_every_show_block_never_shadows_uniques_or_high_tier_unid(self):
        for cid, preset in CLASS_PRESETS.items():
            # Test each individual weapon option, class defaults, all options, and none
            cases: list[tuple[str, list[str]]] = [
                ("default", list(preset["default_weapons"])),
                ("all", [oid for oid, _, _ in preset["weapon_options"]]),
                ("none", []),
            ]
            for oid, _, _ in preset["weapon_options"]:
                cases.append((oid, [oid]))

            for case_name, selected_ids in cases:
                cfg = AppConfig(
                    class_id=cid,
                    weapon_highlights=selected_ids,
                    highlight_defense=True,
                    highlight_boots=True,
                )
                block = build_highlight_block(cfg)
                show_blocks = re.split(r"(?m)^Show(?:\s+#.*)?$", block)[1:]
                self.assertGreater(len(show_blocks), 0, f"Expected rules for {cid}/{case_name}")
                if selected_ids:
                    self.assertGreaterEqual(len(show_blocks), 4)
                for sb in show_blocks:
                    self.assertIn("Rarity", sb)
                    self.assertNotIn("Unique", sb)
                    self.assertIn("UnidentifiedItemTier <= 1", sb)
                    self.assertIn("AreaLevel <= 65", sb)
                    self.assertIn("Identified False", sb)
                    self.assertIn("Corrupted False", sb)
                    self.assertIn("AnyEnchantment False", sb)
                    self.assertIn("Quality < 20", sb)
                    self.assertIn("Sockets <= 1", sb)
                    self.assertIn("Class ==", sb)
                    self.assertNotIn("BaseType", sb)

    def test_duelist_independent_weapon_and_shield_combinations(self):
        # One-hand sword + shield only (no two-hand swords)
        cfg_sword_board = AppConfig(
            class_id="duelist",
            weapon_highlights=["one_hand_swords", "shields"],
            highlight_defense=False,
            highlight_boots=False,
        )
        block_sb = build_highlight_block(cfg_sword_board)
        self.assertIn(
            'Class == "One Hand Swords" "Targes" "Bucklers" "Tower Shields" "Crest Shields"',
            block_sb,
        )
        self.assertNotIn("Two Hand Swords", block_sb)
        self.assertIn("單手劍 + 盾牌", block_sb)

        # Two-hand sword only (no one-hand swords or shields)
        cfg_2h = AppConfig(
            class_id="duelist",
            weapon_highlights=["two_hand_swords"],
            highlight_defense=False,
            highlight_boots=False,
        )
        block_2h = build_highlight_block(cfg_2h)
        self.assertIn('Class == "Two Hand Swords"', block_2h)
        self.assertNotIn("One Hand Swords", block_2h)
        self.assertNotIn("Targes", block_2h)

        # Explicitly empty weapon highlights disables weapon rules even if weapon_focus is set
        cfg_empty = AppConfig(
            class_id="duelist",
            weapon_focus="swords",
            weapon_highlights=[],
            highlight_defense=False,
            highlight_boots=False,
        )
        block_empty = build_highlight_block(cfg_empty)
        self.assertIn("Disabled (Pure NeverSink)", block_empty)
        self.assertNotIn("One Hand Swords", block_empty)

    def test_legacy_weapon_focus_migrates_for_every_class(self):
        for cid, preset in CLASS_PRESETS.items():
            for legacy_key, expected_ids in preset["legacy_focuses"].items():
                cfg = AppConfig(class_id=cid, weapon_focus=legacy_key, weapon_highlights=None)
                from poe2_helper.filter_builder import resolve_weapon_selection

                _, _, selected_ids, _, _, _ = resolve_weapon_selection(cfg)
                self.assertEqual(selected_ids, expected_ids, f"Failed legacy migration for {cid}/{legacy_key}")

    def test_unknown_class_or_focus_falls_back_cleanly(self):
        cfg = AppConfig(
            class_id="nonexistent_class",
            weapon_focus="nonexistent_focus",
            highlight_defense=True,
            highlight_boots=True,
        )
        block = build_highlight_block(cfg)
        self.assertIn('Class == "Daggers" "Traps"', block)

        # Non-empty mismatched weapon_highlights for a class falls back to that class's defaults
        cfg_mismatch = AppConfig(
            class_id="duelist",
            weapon_highlights=["not_a_duelist_option"],
            highlight_defense=False,
            highlight_boots=False,
        )
        block_mismatch = build_highlight_block(cfg_mismatch)
        self.assertIn("One Hand Swords", block_mismatch)
        self.assertIn("Two Hand Swords", block_mismatch)
        self.assertIn("Targes", block_mismatch)

    def test_compose_prepends_above_base_and_atomic_write_creates_dir(self):
        cfg = AppConfig(class_id="shadow", weapon_focus="daggers")
        base = '# NeverSink base\nShow\n\tClass == "Stackable Currency"\n'
        out_text = compose_filter(base, cfg, base_version="1.0.0a")
        self.assertLess(out_text.index('Class == "Daggers"'), out_text.index("# NeverSink base"))
        self.assertIn("1.0.0a", out_text)
        with tempfile.TemporaryDirectory() as td:
            nested = Path(td) / "new_sub"
            written = write_active_filter(nested, out_text)
            self.assertEqual(written.name, ACTIVE_FILTER_FILENAME)
            self.assertEqual(written.read_text(encoding="utf-8"), out_text)

    def test_write_active_filter_explains_controlled_folder_access_block(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as td:
            with patch("poe2_helper.filter_builder.tempfile.mkstemp", side_effect=FileNotFoundError(2, "blocked")):
                with self.assertRaises(PermissionError) as ctx:
                    write_active_filter(Path(td), "Show\n")
                self.assertIn("受控資料夾存取", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
