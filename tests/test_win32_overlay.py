import unittest

from poe2_helper.win32_overlay import (
    HotkeyManager,
    clamp_overlay_position,
    set_window_click_through,
)


class TestWin32Overlay(unittest.TestCase):
    def test_clamp_overlay_position_keeps_window_on_screen(self):
        # Negative sentinel (-1) defaults to top-right corner with margin
        x, y = clamp_overlay_position(-1, 40, width=340, height=160, screen_w=1920, screen_h=1080)
        self.assertEqual(x, 1920 - 340 - 20)
        self.assertEqual(y, 40)

        # Off-screen right/bottom gets clamped inside
        x2, y2 = clamp_overlay_position(5000, 3000, width=340, height=160, screen_w=1920, screen_h=1080)
        self.assertEqual(x2, 1920 - 340)
        self.assertEqual(y2, 1080 - 160)

        # Far negative gets clamped to 0 (except sentinel -1)
        x3, y3 = clamp_overlay_position(-500, -100, width=340, height=160, screen_w=1920, screen_h=1080)
        self.assertEqual(x3, 0)
        self.assertEqual(y3, 0)

    def test_set_window_click_through_invalid_hwnd_returns_false(self):
        self.assertFalse(set_window_click_through(0, True))
        self.assertFalse(set_window_click_through(-1, False))

    def test_hotkey_manager_starts_and_stops_cleanly(self):
        triggered: list[str] = []
        mgr = HotkeyManager(
            on_toggle_visible=lambda: triggered.append("vis"),
            on_toggle_click_through=lambda: triggered.append("lock"),
            enabled=False,
        )
        mgr.start()
        mgr.stop()
        self.assertEqual(triggered, [])


if __name__ == "__main__":
    unittest.main()
