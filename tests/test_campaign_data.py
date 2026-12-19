import json
import tempfile
import unittest
from pathlib import Path

from poe2_helper.campaign_data import (
    ZoneInfo,
    default_zones_path,
    list_act_rewards,
    load_campaign_zones,
    load_progress,
    save_progress,
)


class TestCampaignData(unittest.TestCase):
    def test_loads_bundled_campaign_zones_with_key_act1_to_act4_ids(self):
        zones = load_campaign_zones(default_zones_path())
        self.assertIn("G1_town", zones)
        self.assertIn("G1_2", zones)
        self.assertIn("G1_11", zones)
        self.assertIn("G1_12", zones)
        self.assertIn("G1_15", zones)
        self.assertIn("G2_4_1", zones)
        self.assertIn("G2_8", zones)
        self.assertIn("G2_9_2", zones)
        self.assertIn("G3_3", zones)
        self.assertIn("G3_7", zones)
        self.assertIn("G3_16", zones)
        self.assertIn("G4_town", zones)

        # Verify exact Act 3 & Act 4 Client.txt area_id alignment
        self.assertEqual(zones["G3_2_2"].name_en, "The Matlan Waterways")
        self.assertEqual(zones["G3_6_2"].name_en, "Jiquani's Sanctum")
        self.assertEqual(zones["G4_1_1"].name_en, "Isle of Kin")
        self.assertTrue(bool(zones["G4_1_1"].reward_id))
        self.assertEqual(zones["G4_1_2"].name_en, "Volcanic Warrens")
        self.assertEqual(zones["G4_2_1"].name_en, "Kedge Bay")
        self.assertEqual(zones["G4_2_2"].name_en, "Journey's End")
        self.assertEqual(zones["G4_3_1"].name_en, "Whakapanu Island")
        self.assertEqual(zones["G4_3_2"].name_en, "Singing Caverns")
        self.assertEqual(zones["G4_4_1"].name_en, "Eye of Hinekora")
        self.assertEqual(zones["G4_5_1"].name_en, "Abandoned Prison")
        self.assertEqual(zones["G4_8a"].name_en, "Arastas")
        self.assertEqual(zones["G4_11_1b"].name_en, "Ngakanu")
        self.assertEqual(zones["G4_13"].name_en, "Plunder's Point")

        hunting = zones["G1_11"]
        self.assertIsInstance(hunting, ZoneInfo)
        self.assertEqual(hunting.act, 1)
        self.assertIn("天賦", hunting.reward_text)
        self.assertTrue(bool(hunting.reward_id))
        self.assertTrue(bool(hunting.layout_tip))

    def test_list_act_rewards_returns_unique_rewards_sorted_by_level(self):
        zones = load_campaign_zones(default_zones_path())
        a1 = list_act_rewards(zones, 1)
        self.assertGreaterEqual(len(a1), 5)
        levels = [z.level for z in a1]
        self.assertEqual(levels, sorted(levels))
        reward_ids = [z.reward_id for z in a1]
        self.assertEqual(len(reward_ids), len(set(reward_ids)))

    def test_act4_permanent_rewards_match_poe2_1_0(self):
        zones = load_campaign_zones(default_zones_path())

        # Blind Beast on Isle of Kin grants Sulphite Potion (+10% Lightning Resistance), not passives
        kin = zones["G4_1_1"]
        self.assertEqual(kin.reward_id, "a4_kin_lightning")
        self.assertIn("閃電抗性", kin.reward_text)
        self.assertNotIn("天賦", kin.reward_text)
        self.assertNotIn("天賦", kin.layout_tip)

        # Act 4's two +2 Weapon Set Passive Skill Point sources are Journey's End & Trial of the Ancestors
        self.assertIn("+2 武器天賦點", zones["G4_2_2"].reward_text)
        self.assertIn("+2 武器天賦點", zones["G4_4_3"].reward_text)

        # All 7 permanent rewards in Act 4 should be listed with unique reward_ids
        a4 = list_act_rewards(zones, 4)
        a4_ids = {z.reward_id for z in a4}
        self.assertEqual(
            a4_ids,
            {
                "a4_kin_lightning",
                "a4_journeys_end_bonus",
                "a4_whakapanu_bonus",
                "a4_prison_goddess",
                "a4_hinekora_mana",
                "a4_halls_tattoos",
                "a4_tota_passives",
            },
        )

    def test_act5_and_act6_zones_and_permanent_rewards_match_poe2_1_0(self):
        zones = load_campaign_zones(default_zones_path())

        # Key Act 5 Client.txt area_ids
        self.assertEqual(zones["G5_1"].name_en, "Oriath Harbour")
        self.assertEqual(zones["G5_town"].name_en, "The Hideaway")
        self.assertTrue(zones["G5_town"].is_town)
        self.assertEqual(zones["G5_2"].name_en, "Slums of Theopolis")
        self.assertEqual(zones["G5_3_1"].name_en, "The Cisterns")
        self.assertEqual(zones["G5_4"].name_en, "Den of Pleasure")
        self.assertEqual(zones["G5_5"].name_en, "Plaza of Patrons")
        self.assertEqual(zones["G5_6"].name_en, "The Grand Arena")
        self.assertEqual(zones["G5_7"].name_en, "Eternal Pantheon")
        self.assertEqual(zones["G5_8_1"].name_en, "The Hallowed Tombs")
        self.assertEqual(zones["G5_8_2"].name_en, "Blighted Crypt")
        self.assertEqual(zones["G5_9"].name_en, "Gardens of Cecilia")
        self.assertEqual(zones["G5_10"].name_en, "Fallen Estates")
        self.assertEqual(zones["G5_11"].name_en, "Estate of the High Templar")
        self.assertEqual(zones["G5_12"].name_en, "The Undercroft")
        self.assertEqual(zones["G5_13"].name_en, "Cradle of the Nine")
        self.assertEqual(zones["G5_14"].name_en, "The Procession Hall")
        self.assertEqual(zones["G5_15"].name_en, "Noble Terraces")
        self.assertEqual(zones["G5_16"].name_en, "Square of the Saviour")

        a5 = list_act_rewards(zones, 5)
        self.assertEqual(
            {z.reward_id for z in a5},
            {
                "a5_cisterns_life",
                "a5_arena_passives",
                "a5_crypt_spirit",
                "a5_pleasure_passives",
            },
        )
        self.assertIn("+5% 最大生命", zones["G5_3_1"].reward_text)
        self.assertIn("+2 武器天賦點", zones["G5_6"].reward_text)
        self.assertIn("+40 最大精魂", zones["G5_8_2"].reward_text)
        self.assertIn("+2 武器天賦點", zones["G5_4"].reward_text)

        # Key Act 6 Client.txt area_ids
        self.assertEqual(zones["G6_town"].name_en, "All That Remains")
        self.assertTrue(zones["G6_town"].is_town)
        self.assertEqual(zones["G6_1"].name_en, "Corrupted Expanse")
        self.assertEqual(zones["G6_2"].name_en, "Asala's Dream")
        self.assertEqual(zones["G6_3"].name_en, "Doryani's Dream")
        self.assertEqual(zones["G6_4"].name_en, "Tavakai's Dream")
        self.assertEqual(zones["G6_5"].name_en, "Oriana's Dream")
        self.assertEqual(zones["G6_6_1"].name_en, "Domain of the Beast")
        self.assertEqual(zones["G6_6_2"].name_en, "Nexus of Nightmare")
        self.assertEqual(zones["G_Endgame_Town"].name_en, "The Ziggurat Refuge")

        a6 = list_act_rewards(zones, 6)
        self.assertEqual(
            {z.reward_id for z in a6},
            {"a6_oriana_passives", "a6_beast_passives"},
        )

    def test_missing_or_corrupt_zones_file_returns_empty_dict(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(load_campaign_zones(Path(td) / "missing.json"), {})
            bad = Path(td) / "bad.json"
            bad.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_campaign_zones(bad), {})
            bad.write_bytes(b"\xff\xfe\x00\x80")
            self.assertEqual(load_campaign_zones(bad), {})

    def test_progress_round_trip_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "campaign_progress.json"
            self.assertEqual(load_progress(p), set())

            save_progress(p, {"a1_clearfell_cold", "a1_freythorn_spirit"})
            self.assertEqual(load_progress(p), {"a1_clearfell_cold", "a1_freythorn_spirit"})

            p.write_text("not json!", encoding="utf-8")
            self.assertEqual(load_progress(p), set())

            p.write_bytes(b"\xff\xfe\x80")
            self.assertEqual(load_progress(p), set())

            p.write_text(json.dumps({"completed": "not-a-list"}), encoding="utf-8")
            self.assertEqual(load_progress(p), set())


if __name__ == "__main__":
    unittest.main()
