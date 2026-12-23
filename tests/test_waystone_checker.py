import tempfile
import unittest
from pathlib import Path

from poe2_helper.item_parser import parse_item_text
from poe2_helper.waystone_checker import (
    WaystoneSettings,
    default_enabled_map,
    default_waystone_rules_path,
    evaluate_waystone,
    load_waystone_rules,
    load_waystone_settings,
    save_waystone_settings,
)

ZH_DANGER_WAYSTONE = """物品種類: 換界石
稀有度: 稀有
致命深淵
換界石（階級 15）
--------
換界石階級: 15
換界石掉落機率: +340% (augmented)
物品數量: +42% (augmented)
物品稀有度: +115% (augmented)
怪物群大小: +28% (augmented)
復活次數: 1
--------
物品等級: 80
--------
區域玩家陷入 42% 譫妄 (enchant)
--------
玩家減少 12% 最大元素抗性
怪物傷害穿透 25% 元素抗性
區域含有燃燒地面
怪物增加 35% 生命
--------
已汙染
--------
可用於地圖裝置，使你能進入一張地圖。"""

EN_SAFE_WAYSTONE = """Item Class: Waystones
Rarity: Rare
Calm Meadow
Waystone (Tier 14)
--------
Waystone Tier: 14
Waystone Drop Chance: +210% (augmented)
Item Rarity: +85% (augmented)
Monster Pack Size: +20% (augmented)
Revives Available: 2
--------
Item Level: 79
--------
Area contains 20% increased number of Rare Monsters
30% increased Gold found in this Area
--------
Can be used in a Map Device, allowing you to enter a Map."""

EN_CAUTION_WAYSTONE = """Item Class: Waystones
Rarity: Rare
Burning Wastes
Waystone (Tier 15)
--------
Waystone Tier: 15
--------
Area has patches of Burning Ground
Players are Cursed with Elemental Weakness"""

UNID_WAYSTONE = """物品種類: 換界石
稀有度: 稀有
換界石（階級 15）
--------
換界石階級: 15
--------
未鑑定"""


class TestWaystoneChecker(unittest.TestCase):
    def setUp(self) -> None:
        self.rules = load_waystone_rules(default_waystone_rules_path())
        self.enabled = default_enabled_map(self.rules)

    def test_parses_zh_waystone_metadata_and_flags_danger_and_caution_mods(self):
        item = parse_item_text(ZH_DANGER_WAYSTONE)
        self.assertIsNotNone(item)
        self.assertEqual(item.slot_group, "waystone")
        self.assertEqual(item.waystone_tier, 15)
        self.assertEqual(item.waystone_drop_chance, 340)
        self.assertEqual(item.item_quantity, 42)
        self.assertEqual(item.item_rarity, 115)
        self.assertEqual(item.pack_size, 28)
        self.assertEqual(item.revives, 1)
        self.assertEqual(item.delirium_pct, 42)
        self.assertTrue(item.corrupted)
        # Map Device helper sentence must be excluded from mods
        self.assertFalse(any("地圖裝置" in m.cleaned for m in item.mods))

        res = evaluate_waystone(item, self.rules, self.enabled)
        self.assertEqual(res.verdict, "danger")
        self.assertEqual(len(res.danger_hits), 2)
        self.assertEqual(len(res.caution_hits), 1)
        hit_ids = {h.rule_id for h in res.danger_hits + res.caution_hits}
        self.assertEqual(hit_ids, {"minus_max_res", "ele_pen", "burning_ground"})

    def test_en_safe_caution_and_unidentified_waystones(self):
        safe_item = parse_item_text(EN_SAFE_WAYSTONE)
        self.assertEqual(safe_item.slot_group, "waystone")
        self.assertEqual(safe_item.waystone_tier, 14)
        self.assertEqual(safe_item.revives, 2)
        safe_res = evaluate_waystone(safe_item, self.rules, self.enabled)
        self.assertEqual(safe_res.verdict, "safe")
        self.assertEqual(safe_res.danger_hits, [])
        self.assertEqual(safe_res.caution_hits, [])

        caution_item = parse_item_text(EN_CAUTION_WAYSTONE)
        caution_res = evaluate_waystone(caution_item, self.rules, self.enabled)
        self.assertEqual(caution_res.verdict, "caution")
        self.assertEqual(len(caution_res.caution_hits), 2)

        # Disabling the caution rules flips verdict to safe
        disabled = dict(self.enabled)
        disabled["burning_ground"] = False
        disabled["player_curse"] = False
        self.assertEqual(evaluate_waystone(caution_item, self.rules, disabled).verdict, "safe")

        unid_item = parse_item_text(UNID_WAYSTONE)
        unid_res = evaluate_waystone(unid_item, self.rules, self.enabled)
        self.assertEqual(unid_res.verdict, "unid")

    def test_settings_round_trip_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "waystone_settings.json"
            s = load_waystone_settings(p, self.rules)
            self.assertTrue(s.enabled_rules["minus_max_res"])
            self.assertFalse(s.enabled_rules["less_defences"])

            s.enabled_rules["minus_max_res"] = False
            s.enabled_rules["less_defences"] = True
            save_waystone_settings(p, s)

            reloaded = load_waystone_settings(p, self.rules)
            self.assertFalse(reloaded.enabled_rules["minus_max_res"])
            self.assertTrue(reloaded.enabled_rules["less_defences"])

            p.write_text("{bad json", encoding="utf-8")
            fallback = load_waystone_settings(p, self.rules)
            self.assertTrue(fallback.enabled_rules["minus_max_res"])
            self.assertFalse(fallback.enabled_rules["less_defences"])


if __name__ == "__main__":
    unittest.main()
