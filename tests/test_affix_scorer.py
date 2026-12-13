import tempfile
import unittest
from pathlib import Path

from poe2_helper.affix_scorer import (
    AffixSettings,
    default_profiles_path,
    evaluate_item,
    load_affix_catalog,
    load_affix_settings,
    save_affix_settings,
)
from poe2_helper.item_parser import parse_item_text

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

TRASH_CHEST = """物品種類: 胸甲
稀有度: 魔法
荊棘的襯墊背心
--------
閃避值: 20
--------
物品等級: 12
--------
對近戰攻擊者反射 4 物理傷害"""

CURRENCY = """物品種類: 可堆疊通貨
稀有度: 通貨
崇高石
--------
堆疊數量: 1/20"""


class TestAffixScorer(unittest.TestCase):
    def test_loads_bundled_shadow_profiles_and_rules(self):
        rules, profiles = load_affix_catalog(default_profiles_path())
        self.assertIn("shadow_leveling", profiles)
        self.assertIn("shadow_dagger", profiles)
        self.assertIn("shadow_trap", profiles)
        self.assertIn("crit", rules)
        self.assertIn("life", rules)
        self.assertIn("move_speed", rules)
        self.assertIn("ele_res", rules)

    def test_scores_real_dagger_strong_boots_trash_chest_and_currency(self):
        rules, profiles = load_affix_catalog(default_profiles_path())
        prof = profiles["shadow_leveling"]

        dagger = parse_item_text(REAL_ZH_DAGGER)
        res_d = evaluate_item(dagger, rules, prof.weights, prof.keep_threshold, prof.consider_threshold)
        self.assertEqual(len(res_d.matches), 1)
        self.assertEqual(res_d.matches[0].tier, 6)
        self.assertIn(res_d.verdict, ("consider", "salvage"))

        boots = parse_item_text(STRONG_BOOTS)
        res_b = evaluate_item(boots, rules, prof.weights, prof.keep_threshold, prof.consider_threshold)
        self.assertEqual(res_b.verdict, "keep")
        self.assertGreaterEqual(res_b.score, prof.keep_threshold)
        # Both fire and cold resistance should count separately (max_matches >= 2)
        ele_hits = [m for m in res_b.matches if m.rule_id == "ele_res"]
        self.assertEqual(len(ele_hits), 2)

        trash = parse_item_text(TRASH_CHEST)
        res_t = evaluate_item(trash, rules, prof.weights, prof.keep_threshold, prof.consider_threshold)
        self.assertEqual(res_t.verdict, "salvage")
        self.assertEqual(res_t.score, 0)

        curr = parse_item_text(CURRENCY)
        res_c = evaluate_item(curr, rules, prof.weights, prof.keep_threshold, prof.consider_threshold)
        self.assertEqual(res_c.verdict, "skip")

    def test_settings_round_trip_and_corrupt_utf8_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "affix_settings.json"
            default_s = load_affix_settings(p)
            self.assertEqual(default_s.profile_id, "shadow_leveling")

            custom = AffixSettings(
                profile_id="shadow_dagger",
                keep_threshold=5,
                consider_threshold=2,
                weight_overrides={"crit": 2, "move_speed": 1},
            )
            save_affix_settings(p, custom)
            loaded = load_affix_settings(p)
            self.assertEqual(loaded, custom)

            p.write_bytes(b"\xff\xfe{bad")
            self.assertEqual(load_affix_settings(p).profile_id, "shadow_leveling")

    def test_corrupt_profiles_json_recovers_with_builtin_defaults_and_tight_regexes(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "affix_profiles.json"
            bad.write_bytes(b"\xff\xfe not json")
            rules, profiles = load_affix_catalog(bad)
            self.assertIn("shadow_leveling", profiles)
            self.assertIn("life", rules)

        rules, profiles = load_affix_catalog(default_profiles_path())
        prof = profiles["shadow_leveling"]

        # Post-positioned phys damage & dual-element resist should match;
        # poison duration/immunity and ES recharge speed must NOT false-positive.
        sample = """物品種類: 胸甲
稀有度: 稀有
測試甲
--------
閃避值: 50
--------
物品等級: 35
--------
+15% 火焰與冰冷抗性
縮短你身上的中毒持續時間 30%
能量護盾充能速度增加 25%"""
        res = evaluate_item(parse_item_text(sample), rules, prof.weights, prof.keep_threshold, prof.consider_threshold)
        matched_ids = [m.rule_id for m in res.matches]
        self.assertEqual(matched_ids, ["ele_res"])

        post_phys = """物品種類: 匕首
稀有度: 魔法
測試匕首
--------
物理傷害: 15 到 30
每秒攻擊次數: 1.60
--------
物品等級: 20
--------
物理傷害增加 85%"""
        res2 = evaluate_item(parse_item_text(post_phys), rules, prof.weights, prof.keep_threshold, prof.consider_threshold)
        self.assertEqual([m.rule_id for m in res2.matches], ["phys_dmg"])


if __name__ == "__main__":
    unittest.main()
