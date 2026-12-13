import unittest

from poe2_helper.item_parser import (
    ParsedItem,
    is_poe2_item_text,
    parse_item_text,
)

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

REAL_ZH_ARMOUR = """物品種類: 胸甲
稀有度: 魔法
敏捷的襯墊背心
--------
閃避值: 62 (augmented)
--------
需求: 10 敏捷
--------
物品等級: 4
--------
{ 前綴 "敏捷的"(階層：11) — 閃避 }
+13(11-18)閃避值"""

MULTI_ELE_WEAPON = """物品種類: 匕首
稀有度: 稀有
暗影獠牙
玻璃利片
--------
物理傷害: 20 到 40 (augmented)
元素傷害: 10 到 20 (augmented), 15 到 25 (augmented)
混沌傷害: 5 到 15 (augmented)
暴擊率: 16.00%
每秒攻擊次數: 2.00
--------
物品等級: 50
--------
{ 前綴 "灼熱的"(階層：3) — 傷害,元素,火焰 }
附加 10(8-12) 至 20(18-22) 火焰傷害
{ 後綴 "迅捷之"(階層：2) — 攻擊,速度 }
攻擊速度增加 18(16-19)%"""

ENGLISH_BOOTS = """Item Class: Boots
Rarity: Rare
Storm Stride
Laced Boots
--------
Evasion Rating: 85 (augmented)
Energy Shield: 32 (augmented)
--------
Item Level: 44
--------
+25% to Movement Speed
+68 to Maximum Life
+34% to Cold Resistance"""

CURRENCY_ITEM = """物品種類: 可堆疊通貨
稀有度: 通貨
崇高石
--------
堆疊數量: 3/20"""

UNID_RARE = """物品種類: 匕首
稀有度: 稀有
玻璃利片
--------
物理傷害: 4 到 7
每秒攻擊次數: 1.85
--------
物品等級: 20
--------
未鑑定"""


class TestItemParser(unittest.TestCase):
    def test_is_poe2_item_text_distinguishes_items_from_normal_text(self):
        self.assertTrue(is_poe2_item_text(REAL_ZH_DAGGER))
        self.assertTrue(is_poe2_item_text(ENGLISH_BOOTS))
        self.assertFalse(is_poe2_item_text("hello world"))
        self.assertFalse(is_poe2_item_text("物品種類: 沒有分隔線"))

    def test_parses_real_zh_dagger_with_dps_and_advanced_tier(self):
        item = parse_item_text(REAL_ZH_DAGGER)
        self.assertIsInstance(item, ParsedItem)
        self.assertEqual(item.item_class, "匕首")
        self.assertEqual(item.slot_group, "weapon")
        self.assertEqual(item.rarity, "魔法")
        self.assertEqual(item.name, "玻璃利片 威脅之")
        self.assertEqual(item.item_level, 4)
        self.assertAlmostEqual(item.aps, 1.85, places=2)
        self.assertAlmostEqual(item.crit_chance, 17.25, places=2)
        self.assertAlmostEqual(item.phys_dps, 10.175, places=2)
        self.assertAlmostEqual(item.total_dps, 10.175, places=2)
        self.assertEqual(len(item.mods), 1)
        self.assertEqual(item.mods[0].cleaned, "增加15%暴擊率")
        self.assertEqual(item.mods[0].tier, 6)
        self.assertEqual(item.mods[0].affix_type, "suffix")

    def test_parses_real_zh_armour_with_evasion_and_prefix_tier(self):
        item = parse_item_text(REAL_ZH_ARMOUR)
        self.assertEqual(item.item_class, "胸甲")
        self.assertEqual(item.slot_group, "armour")
        self.assertEqual(item.evasion, 62)
        self.assertEqual(item.item_level, 4)
        self.assertEqual(len(item.mods), 1)
        self.assertEqual(item.mods[0].cleaned, "+13閃避值")
        self.assertEqual(item.mods[0].tier, 11)
        self.assertEqual(item.mods[0].affix_type, "prefix")

    def test_parses_multi_element_and_chaos_weapon_dps(self):
        item = parse_item_text(MULTI_ELE_WEAPON)
        # phys: avg 30 * 2 = 60, ele: (15 + 20) * 2 = 70, chaos: 10 * 2 = 20 -> total 150
        self.assertAlmostEqual(item.phys_dps, 60.0, places=2)
        self.assertAlmostEqual(item.ele_dps, 70.0, places=2)
        self.assertAlmostEqual(item.chaos_dps, 20.0, places=2)
        self.assertAlmostEqual(item.total_dps, 150.0, places=2)
        self.assertEqual(len(item.mods), 2)
        self.assertEqual(item.mods[0].cleaned, "附加 10 至 20 火焰傷害")
        self.assertEqual(item.mods[0].tier, 3)

    def test_parses_english_boots_and_flags_non_equip_or_unidentified(self):
        boots = parse_item_text(ENGLISH_BOOTS)
        self.assertEqual(boots.slot_group, "boots")
        self.assertEqual(boots.evasion, 85)
        self.assertEqual(boots.energy_shield, 32)
        self.assertEqual(len(boots.mods), 3)

        curr = parse_item_text(CURRENCY_ITEM)
        self.assertEqual(curr.slot_group, "other")

        unid = parse_item_text(UNID_RARE)
        self.assertTrue(unid.unidentified)

    def test_fractured_header_resets_tier_and_sceptre_meta_and_unique_flavor_excluded(self):
        fractured = """物品種類: 匕首
稀有度: 稀有
夜刃
玻璃利片
--------
物理傷害: 10 到 20
每秒攻擊次數: 1.50
--------
物品等級: 30
--------
{ 前綴 "殘酷的"(階層：2) — 傷害,物理 }
物理傷害增加 80(70-89)%
{ 破裂後綴 "迅捷之"(階層：1) — 攻擊,速度 }
攻擊速度增加 20(18-22)%
{ 未知自訂標頭 }
+10 敏捷"""
        it = parse_item_text(fractured)
        self.assertEqual(it.mods[0].tier, 2)
        self.assertEqual(it.mods[1].tier, 1)
        self.assertEqual(it.mods[1].affix_type, "suffix")
        self.assertIsNone(it.mods[2].tier)
        self.assertEqual(it.mods[2].affix_type, "")

        sceptre = """物品種類: 權杖
稀有度: 普通
神聖權杖
--------
精魂: 100
--------
需求: 等級 10
--------
物品等級: 12
--------
賦予技能: 等級 4 骷髏戰士"""
        sc = parse_item_text(sceptre)
        self.assertEqual(sc.mods, [])

        unique_chest = """物品種類: 胸甲
稀有度: 傳奇
幽魂裹屍布
襯墊背心
--------
閃避值: 120
--------
物品等級: 40
--------
+50 最大生命
--------
連精魂都無法逃脫它的束縛。"""
        uq = parse_item_text(unique_chest)
        self.assertEqual(len(uq.mods), 1)
        self.assertEqual(uq.mods[0].cleaned, "+50 最大生命")


if __name__ == "__main__":
    unittest.main()
