import tempfile
import unittest
from pathlib import Path

from poe2_helper.endgame_tracker import (
    MapSessionTracker,
    TradeWhisperStore,
    classify_endgame_area,
    format_duration,
)
from poe2_helper.log_watcher import (
    ClientLogWatcher,
    DeathEvent,
    WhisperEvent,
    ZoneEvent,
    parse_death_line,
    parse_whisper_line,
    parse_zone_line,
)


class TestEndgameTracker(unittest.TestCase):
    def test_parse_whispers_deaths_and_zone_seed(self):
        z = parse_zone_line(
            '2026/12/23 10:00:00 100 [DEBUG Client 1] Generating level 80 area "MapSavanna_NoBoss" with seed 987654'
        )
        self.assertEqual(z.area_id, "MapSavanna_NoBoss")
        self.assertEqual(z.area_level, 80)
        self.assertEqual(z.seed, "987654")

        w_en = parse_whisper_line(
            '2026/12/23 10:01:00 101 [INFO Client 1] @From <Guild> RichBuyer: Hi, I would like to buy your Grim Fang Dagger listed for 2 divine in Standard (stash tab "Sell"; position: left 3, top 4)'
        )
        self.assertIsNotNone(w_en)
        self.assertTrue(w_en.is_trade)
        self.assertEqual(w_en.sender, "RichBuyer")
        self.assertEqual(w_en.item_name, "Grim Fang Dagger")
        self.assertEqual(w_en.price, "2 divine")
        self.assertEqual(w_en.stash_info, "Sell (左3, 上4)")

        w_zh = parse_whisper_line(
            '2026/12/23 10:02:00 102 [INFO Client 1] @來自 <台服公會> 買家小明: 你好，我想購買你的 暗影獠牙 標價 15 崇高石 在 標準 (倉庫頁 "賣場"; 位置: 左 5, 上 2)'
        )
        self.assertIsNotNone(w_zh)
        self.assertTrue(w_zh.is_trade)
        self.assertEqual(w_zh.sender, "買家小明")
        self.assertEqual(w_zh.item_name, "暗影獠牙")
        self.assertEqual(w_zh.price, "15 崇高石")
        self.assertEqual(w_zh.stash_info, "賣場 (左5, 上2)")

        # Outgoing whisper must be ignored
        self.assertIsNone(
            parse_whisper_line('2026/12/23 10:03:00 103 [INFO Client 1] @To Buyer: ok')
        )

        # Casual whisper parsed as non-trade
        w_chat = parse_whisper_line('2026/12/23 10:03:00 104 [INFO Client 1] @From Friend: wanna party?')
        self.assertIsNotNone(w_chat)
        self.assertFalse(w_chat.is_trade)

        # Deaths in EN and zh-TW
        d_en = parse_death_line("2026/12/23 10:04:00 105 [INFO Client 1] : ShadowHero has been slain.")
        self.assertEqual(d_en.character, "ShadowHero")
        d_zh = parse_death_line("2026/12/23 10:05:00 106 [INFO Client 1] : 暗影英雄 已死亡。")
        self.assertEqual(d_zh.character, "暗影英雄")

    def test_client_log_watcher_poll_events_separates_initial_and_live_events(self):
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "Client.txt"
            log.write_text(
                '2026/12/23 10:00:00 1 [DEBUG Client 1] Generating level 75 area "HideoutFelled" with seed 11\n'
                '2026/12/23 10:00:01 2 [INFO Client 1] @From OldBuyer: Hi, I would like to buy your Old Item listed for 1 chaos\n',
                encoding="utf-8",
            )
            watcher = ClientLogWatcher(log)
            first = watcher.poll_events()
            self.assertTrue(first.is_initial_scan)
            self.assertEqual(len(first.zone_events), 1)
            self.assertEqual(len(first.whispers), 1)

            with log.open("a", encoding="utf-8") as f:
                f.write(
                    '2026/12/23 10:05:00 3 [DEBUG Client 1] Generating level 80 area "MapSavanna" with seed 22\n'
                    "2026/12/23 10:06:00 4 [INFO Client 1] : Hero has been slain.\n"
                    '2026/12/23 10:06:30 5 [INFO Client 1] @From LiveBuyer: Hi, I would like to buy your Bow listed for 3 divine\n'
                )
            second = watcher.poll_events()
            self.assertFalse(second.is_initial_scan)
            self.assertEqual(second.zone_events[0].area_id, "MapSavanna")
            self.assertEqual(second.deaths[0].character, "Hero")
            self.assertEqual(second.whispers[0].sender, "LiveBuyer")

    def test_map_session_tracker_portal_resume_hideout_ratio_and_persistence(self):
        now = [1000.0]
        day = ["2026-12-23"]

        with tempfile.TemporaryDirectory() as td:
            stats_path = Path(td) / "endgame_stats.json"
            tracker = MapSessionTracker(
                stats_path=stats_path,
                clock=lambda: now[0],
                today_fn=lambda: day[0],
            )

            # Enter Map 1 (seed 100) for 120s, die once
            tracker.on_zone_event(ZoneEvent("MapSavanna", 80, "2026/12/23 10:00:00", seed="100"))
            now[0] += 120.0
            tracker.on_death(DeathEvent("Hero"))

            # Portal to Hideout for 30s
            tracker.on_zone_event(ZoneEvent("HideoutFelled", 70, "2026/12/23 10:02:00", seed="1"))
            now[0] += 30.0
            # Still not double-counted as completed while paused for same seed
            self.assertEqual(tracker.snapshot().maps_completed_today, 0)

            # Portal BACK to same Map 1 (same seed 100) for another 60s -> total 180s
            tracker.on_zone_event(ZoneEvent("MapSavanna", 80, "2026/12/23 10:02:30", seed="100"))
            now[0] += 60.0

            # Enter Map 2 (different seed 200) -> finalizes Map 1 (180s, 1 death)
            tracker.on_zone_event(ZoneEvent("MapSteppe", 81, "2026/12/23 10:03:30", seed="200"))
            snap = tracker.snapshot()
            self.assertEqual(snap.maps_completed_today, 1)
            self.assertAlmostEqual(snap.avg_map_sec, 180.0, places=1)
            self.assertEqual(snap.deaths_today, 1)
            self.assertEqual(snap.recent_runs[0].deaths, 1)
            # Hideout 30s / (180s map + 30s hideout) = 14.3%
            self.assertAlmostEqual(snap.hideout_ratio_pct, 14.3, places=1)

            # Reload from disk on same day preserves stats
            tracker2 = MapSessionTracker(
                stats_path=stats_path,
                clock=lambda: now[0],
                today_fn=lambda: day[0],
            )
            self.assertEqual(tracker2.snapshot().maps_completed_today, 1)
            self.assertEqual(tracker2.snapshot().deaths_today, 1)

            # Day rollover resets daily stats
            day[0] = "2026-12-24"
            self.assertEqual(tracker2.snapshot().maps_completed_today, 0)
            self.assertEqual(tracker2.snapshot().deaths_today, 0)

    def test_helpers_and_trade_reply_store(self):
        self.assertEqual(classify_endgame_area("MapSavanna_NoBoss"), "map")
        self.assertEqual(classify_endgame_area("HideoutFelled"), "hideout")
        self.assertEqual(classify_endgame_area("G1_11"), "other")
        self.assertEqual(format_duration(75), "01:15")
        self.assertEqual(format_duration(3665), "1:01:05")

        store = TradeWhisperStore(max_items=5)
        store.add(WhisperEvent(sender="BuyerA", message="hi", is_trade=True))
        self.assertEqual(
            store.build_reply_text("BuyerA", "稍等一下"),
            "@BuyerA 稍等一下",
        )


if __name__ == "__main__":
    unittest.main()
