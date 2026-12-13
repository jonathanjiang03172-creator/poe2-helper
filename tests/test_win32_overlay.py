import ctypes
import gc
import sys
import tkinter as tk
import unittest
from unittest.mock import patch

from poe2_helper.win32_overlay import (
    GA_ROOT,
    GWL_EXSTYLE,
    WS_EX_TRANSPARENT,
    HotkeyManager,
    clamp_overlay_position,
    get_cursor_pos,
    is_poe2_window_title,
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

        # Far negative gets clamped to origin_x / origin_y
        x3, y3 = clamp_overlay_position(-500, -100, width=340, height=160, screen_w=1920, screen_h=1080)
        self.assertEqual(x3, 0)
        self.assertEqual(y3, 0)

        # Multi-monitor negative virtual screen origin preserved when in bounds
        x4, y4 = clamp_overlay_position(
            -800, 100, width=340, height=160, screen_w=3840, screen_h=1080, origin_x=-1920, origin_y=0
        )
        self.assertEqual(x4, -800)
        self.assertEqual(y4, 100)

    def test_set_window_click_through_invalid_hwnd_returns_false(self):
        self.assertFalse(set_window_click_through(0, True))
        self.assertFalse(set_window_click_through(-1, False))

    @unittest.skipUnless(sys.platform == "win32", "Windows-only Win32 test")
    def test_set_window_click_through_toggles_ws_ex_transparent_on_toplevel(self):
        root = tk.Tk()
        top = tk.Toplevel(root)
        try:
            top.overrideredirect(True)
            top.attributes("-alpha", 0.85)
            top.update_idletasks()
            hwnd = top.winfo_id()
            user32 = ctypes.windll.user32
            root_hwnd = user32.GetAncestor(hwnd, GA_ROOT) or hwnd
            get_wl = user32.GetWindowLongPtrW if ctypes.sizeof(ctypes.c_void_p) == 8 else user32.GetWindowLongW

            self.assertTrue(set_window_click_through(hwnd, True))
            self.assertTrue(bool(get_wl(root_hwnd, GWL_EXSTYLE) & WS_EX_TRANSPARENT))

            self.assertTrue(set_window_click_through(hwnd, False))
            self.assertFalse(bool(get_wl(root_hwnd, GWL_EXSTYLE) & WS_EX_TRANSPARENT))
        finally:
            top.destroy()
            root.destroy()
            del top, root
            gc.collect()

    def test_hotkey_manager_starts_and_stops_cleanly_and_handles_conflict(self):
        triggered: list[str] = []
        mgr = HotkeyManager(
            on_toggle_visible=lambda: triggered.append("vis"),
            on_toggle_click_through=lambda: triggered.append("lock"),
            enabled=False,
        )
        mgr.start()
        mgr.stop()
        self.assertEqual(triggered, [])

        if sys.platform == "win32":
            with patch.object(ctypes.windll.user32, "RegisterHotKey", return_value=0) as mock_reg:
                mgr2 = HotkeyManager(
                    on_toggle_visible=lambda: None,
                    on_toggle_click_through=lambda: None,
                    enabled=True,
                )
                mgr2.start()
                self.assertEqual(mgr2.registered_hotkeys, set())
                mgr2.stop()
                vk_codes = [c.args[3] for c in mock_reg.call_args_list]
                self.assertEqual(vk_codes, [0x76, 0x77])

    def test_is_poe2_window_title_and_get_cursor_pos(self):
        self.assertTrue(is_poe2_window_title("Path of Exile 2"))
        self.assertTrue(is_poe2_window_title("流亡黯道 2"))
        self.assertTrue(is_poe2_window_title("流亡黯道2"))
        self.assertFalse(is_poe2_window_title("Google Chrome"))
        self.assertFalse(is_poe2_window_title("PoE2 輔助工具 — 過濾器管理"))
        if sys.platform == "win32":
            pos = get_cursor_pos()
            self.assertIsNotNone(pos)
            self.assertEqual(len(pos), 2)


if __name__ == "__main__":
    unittest.main()
