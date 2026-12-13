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

    def test_missing_or_corrupt_zones_file_returns_empty_dict(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(load_campaign_zones(Path(td) / "missing.json"), {})
            bad = Path(td) / "bad.json"
            bad.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_campaign_zones(bad), {})

    def test_progress_round_trip_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "campaign_progress.json"
            self.assertEqual(load_progress(p), set())

            save_progress(p, {"a1_clearfell_cold", "a1_freythorn_spirit"})
            self.assertEqual(load_progress(p), {"a1_clearfell_cold", "a1_freythorn_spirit"})

            p.write_text("not json!", encoding="utf-8")
            self.assertEqual(load_progress(p), set())

            p.write_text(json.dumps({"completed": "not-a-list"}), encoding="utf-8")
            self.assertEqual(load_progress(p), set())


if __name__ == "__main__":
    unittest.main()
