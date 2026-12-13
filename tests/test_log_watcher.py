import tempfile
import unittest
from pathlib import Path

from poe2_helper.log_watcher import (
    ClientLogWatcher,
    ZoneEvent,
    parse_steam_library_paths,
    parse_zone_line,
)


class TestLogWatcher(unittest.TestCase):
    def test_parse_zone_line_matches_poe2_generating_area(self):
        line = '2026/12/13 13:16:16 6511765 2caa05ff [DEBUG Client 12240] Generating level 4 area "G1_4" with seed 1517985756'
        ev = parse_zone_line(line)
        self.assertEqual(ev, ZoneEvent(area_id="G1_4", area_level=4, timestamp="2026/12/13 13:16:16"))

        self.assertIsNone(parse_zone_line("2026/12/13 13:06:11 [INFO Client 12240] : 暫離模式啟動。"))

    def test_parse_steam_library_paths_handles_escaped_backslashes(self):
        vdf = (
            '"libraryfolders"\n{\n'
            '\t"0"\n\t{\n\t\t"path"\t\t"E:\\\\Game\\\\SteamLibrary"\n\t}\n'
            '\t"1"\n\t{\n\t\t"path"\t\t"F:\\\\SteamLibrary"\n\t}\n}\n'
        )
        paths = parse_steam_library_paths(vdf)
        self.assertEqual(paths, [Path(r"E:\Game\SteamLibrary"), Path(r"F:\SteamLibrary")])

    def test_watcher_initial_scan_incremental_poll_and_truncation(self):
        with tempfile.TemporaryDirectory() as td:
            log_file = Path(td) / "Client.txt"
            log_file.write_text(
                '2026/12/13 12:42:07 1 [DEBUG Client 1] Generating level 15 area "G1_town" with seed 1\n'
                '2026/12/13 12:48:25 2 [DEBUG Client 1] Generating level 4 area "G1_4" with seed 99\n',
                encoding="utf-8",
            )
            watcher = ClientLogWatcher(log_file)
            initial = watcher.poll()
            self.assertEqual(initial, ZoneEvent(area_id="G1_4", area_level=4, timestamp="2026/12/13 12:48:25"))

            # No new lines -> None
            self.assertIsNone(watcher.poll())

            # Append new zone line (with an unrelated Chinese chat line + partial bytes resilience)
            with log_file.open("a", encoding="utf-8") as f:
                f.write("2026/12/13 13:00:00 [INFO Client 1] : 測試訊息\n")
                f.write('2026/12/13 13:01:00 3 [DEBUG Client 1] Generating level 10 area "G1_11" with seed 7\n')

            next_ev = watcher.poll()
            self.assertEqual(next_ev, ZoneEvent(area_id="G1_11", area_level=10, timestamp="2026/12/13 13:01:00"))

            # Simulate log rotation / truncation (file shrinks)
            log_file.write_text(
                '2026/12/13 14:00:00 4 [DEBUG Client 1] Generating level 11 area "G1_12" with seed 8\n',
                encoding="utf-8",
            )
            rotated_ev = watcher.poll()
            self.assertEqual(rotated_ev, ZoneEvent(area_id="G1_12", area_level=11, timestamp="2026/12/13 14:00:00"))

    def test_watcher_missing_file_returns_none_until_created(self):
        with tempfile.TemporaryDirectory() as td:
            log_file = Path(td) / "Client.txt"
            watcher = ClientLogWatcher(log_file)
            self.assertIsNone(watcher.poll())

            log_file.write_text(
                '2026/12/13 14:05:00 5 [DEBUG Client 1] Generating level 2 area "G1_2" with seed 1\n',
                encoding="utf-8",
            )
            ev = watcher.poll()
            self.assertEqual(ev.area_id, "G1_2")


if __name__ == "__main__":
    unittest.main()
