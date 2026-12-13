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

    def test_all_poe2_classes_have_profiles_matching_filter_presets(self):
        from poe2_helper.filter_builder import CLASS_PRESETS

        rules, profiles = load_affix_catalog(default_profiles_path())
        profile_classes = {p.class_id for p in profiles.values()}
        expected_classes = set(CLASS_PRESETS.keys())
        self.assertEqual(profile_classes, expected_classes)
        self.assertGreaterEqual(len(profile_classes), 10)

        for prof in profiles.values():
            self.assertTrue(prof.class_label)
            self.assertTrue(prof.build_label)
            for rid in rules:
                self.assertIn(rid, prof.weights, f"Missing weight for {rid} in {prof.profile_id}")

    def test_new_class_affix_rules_and_exclusions(self):
        rules, profiles = load_affix_catalog(default_profiles_path())

        # Warrior armour + block chest; Armour Break must not false-positive
        warrior_prof = profiles["warrior_phys_slam"]
        warrior_shield = """物品種類: 塔盾
稀有度: 稀有
堅壁塔盾
--------
護甲值: 240 (augmented)
格擋機率: 26%
--------
物品等級: 50
--------
增加 55% 護甲
+8% 格擋機率
+75 最大生命
對敵人造成護甲破壞 20%"""
        res_w = evaluate_item(
            parse_item_text(warrior_shield), rules, warrior_prof.weights,
            warrior_prof.keep_threshold, warrior_prof.consider_threshold,
        )
        self.assertEqual(res_w.verdict, "keep")
        w_ids = [m.rule_id for m in res_w.matches]
        self.assertEqual(w_ids.count("armour"), 2)
        self.assertIn("life", w_ids)

        # Witch minion sceptre matches minion_mod & spirit, and must NOT false-positive on shadow's attack_speed/life
        minion_sceptre = """物品種類: 權杖
稀有度: 稀有
喚靈權杖
--------
精魂: 130
--------
物品等級: 48
--------
召喚物造成傷害增加 45%
召喚物攻擊與施放速度增加 15%
召喚物最大生命增加 20%"""
        witch_prof = profiles["witch_minion"]
        res_m = evaluate_item(
            parse_item_text(minion_sceptre), rules, witch_prof.weights,
            witch_prof.keep_threshold, witch_prof.consider_threshold,
        )
        self.assertEqual(res_m.verdict, "keep")
        self.assertEqual([m.rule_id for m in res_m.matches], ["minion_mod", "minion_mod"])

        shadow_prof = profiles["shadow_leveling"]
        res_s = evaluate_item(
            parse_item_text(minion_sceptre), rules, shadow_prof.weights,
            shadow_prof.keep_threshold, shadow_prof.consider_threshold,
        )
        self.assertEqual(res_s.matches, [])
        self.assertEqual(res_s.verdict, "salvage")

        # Sorceress mana + spell wand
        sorc_prof = profiles["sorceress_ele_spell"]
        sorc_wand = """物品種類: 法杖
稀有度: 稀有
雷鳴法杖
--------
物品等級: 52
--------
增加 65% 法術傷害
+110 最大魔力
魔力回復速度增加 35%"""
        res_sorc = evaluate_item(
            parse_item_text(sorc_wand), rules, sorc_prof.weights,
            sorc_prof.keep_threshold, sorc_prof.consider_threshold,
        )
        self.assertEqual(res_sorc.verdict, "keep")
        self.assertEqual([m.rule_id for m in res_sorc.matches], ["ele_dmg", "mana", "mana"])

        # Ranger quiver projectile mods
        ranger_prof = profiles["ranger_bow_ele"]
        quiver = """物品種類: 箭袋
稀有度: 稀有
疾風箭袋
--------
物品等級: 45
--------
投射物速度增加 24%
弓類攻擊額外射出 1 支箭矢
攻擊附加 12 到 24 閃電傷害"""
        res_r = evaluate_item(
            parse_item_text(quiver), rules, ranger_prof.weights,
            ranger_prof.keep_threshold, ranger_prof.consider_threshold,
        )
        self.assertEqual(res_r.verdict, "keep")
        r_ids = [m.rule_id for m in res_r.matches]
        self.assertEqual(r_ids.count("projectile_mod"), 2)
        self.assertIn("ele_dmg", r_ids)

    def test_legacy_profiles_json_without_class_fields_parses_cleanly(self):
        import json

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "legacy.json"
            p.write_text(
                json.dumps(
                    {
                        "rules": [
                            {
                                "rule_id": "life",
                                "label": "最大生命",
                                "slots": ["armour"],
                                "patterns": ["最大生命"],
                                "exclude_patterns": [],
                                "max_matches": 1,
                            }
                        ],
                        "profiles": [
                            {
                                "profile_id": "custom_a",
                                "label": "自訂職業 — 自訂流派",
                                "keep_threshold": 4,
                                "consider_threshold": 2,
                                "weights": {"life": 2},
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            _, profiles = load_affix_catalog(p)
            prof = profiles["custom_a"]
            self.assertEqual(prof.class_id, "other")
            self.assertEqual(prof.class_label, "自訂職業")
            self.assertEqual(prof.build_label, "自訂流派")


if __name__ == "__main__":
    unittest.main()
