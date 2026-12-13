import ctypes
import sys
import threading
from typing import Callable

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
GA_ROOT = 2
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
VK_F7 = 0x76
VK_F8 = 0x77
MOD_NOREPEAT = 0x4000

_HOTKEY_TOGGLE_VISIBLE = 1
_HOTKEY_TOGGLE_LOCK = 2


SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


def get_virtual_screen_bounds(fallback_w: int, fallback_h: int) -> tuple[int, int, int, int]:
    """Return (origin_x, origin_y, width, height) of the Windows virtual desktop."""
    if sys.platform != "win32":
        return 0, 0, fallback_w, fallback_h
    try:
        user32 = ctypes.windll.user32
        vx = int(user32.GetSystemMetrics(SM_XVIRTUALSCREEN))
        vy = int(user32.GetSystemMetrics(SM_YVIRTUALSCREEN))
        vw = int(user32.GetSystemMetrics(SM_CXVIRTUALSCREEN))
        vh = int(user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))
        if vw > 0 and vh > 0:
            return vx, vy, vw, vh
    except Exception:
        pass
    return 0, 0, fallback_w, fallback_h


def clamp_overlay_position(
    x: int,
    y: int,
    width: int,
    height: int,
    screen_w: int,
    screen_h: int,
    margin: int = 20,
    origin_x: int = 0,
    origin_y: int = 0,
    primary_w: int | None = None,
) -> tuple[int, int]:
    max_x = max(origin_x, origin_x + screen_w - width)
    max_y = max(origin_y, origin_y + screen_h - height)
    if x == -1:
        anchor_w = primary_w if primary_w is not None else screen_w
        x = max(0, anchor_w - width - margin)
    x = max(origin_x, min(x, max_x))
    y = max(origin_y, min(y, max_y))
    return x, y


def set_window_click_through(hwnd: int, enabled: bool) -> bool:
    if sys.platform != "win32" or hwnd <= 0:
        return False
    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetAncestor.restype = wintypes.HWND
        root_hwnd = user32.GetAncestor(hwnd, GA_ROOT) or hwnd

        is_64bit = ctypes.sizeof(ctypes.c_void_p) == 8
        get_wl = user32.GetWindowLongPtrW if is_64bit else user32.GetWindowLongW
        set_wl = user32.SetWindowLongPtrW if is_64bit else user32.SetWindowLongW
        get_wl.argtypes = [wintypes.HWND, ctypes.c_int]
        get_wl.restype = ctypes.c_ssize_t
        set_wl.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_wl.restype = ctypes.c_ssize_t

        style = get_wl(root_hwnd, GWL_EXSTYLE)
        if style == 0:
            return False
        if enabled:
            new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            new_style = (style | WS_EX_LAYERED) & ~WS_EX_TRANSPARENT
        set_wl(root_hwnd, GWL_EXSTYLE, new_style)
        return True
    except Exception:
        return False


def get_cursor_pos() -> tuple[int, int] | None:
    if sys.platform != "win32":
        return None
    try:
        from ctypes import wintypes

        pt = wintypes.POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return int(pt.x), int(pt.y)
    except Exception:
        pass
    return None


def get_foreground_window_title() -> str:
    if sys.platform != "win32":
        return ""
    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = wintypes.HWND
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except Exception:
        return ""


def is_poe2_window_title(title: str) -> bool:
    norm = title.strip().lower()
    return norm in ("path of exile 2", "流亡黯道 2", "流亡黯道2")


def is_poe2_foreground() -> bool:
    return is_poe2_window_title(get_foreground_window_title())


class HotkeyManager:
    """Registers Windows global hotkeys (F7/F8) on a dedicated Win32 message thread."""

    def __init__(
        self,
        on_toggle_visible: Callable[[], None],
        on_toggle_click_through: Callable[[], None],
        enabled: bool = True,
    ) -> None:
        self._on_toggle_visible = on_toggle_visible
        self._on_toggle_click_through = on_toggle_click_through
        self._enabled = enabled and sys.platform == "win32"
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self.registered_hotkeys: set[str] = set()

    def start(self) -> None:
        if not self._enabled or self._thread is not None:
            return
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=1.0)

    def stop(self) -> None:
        if self._thread is None:
            return
        tid = self._thread_id
        if tid is not None and sys.platform == "win32":
            try:
                ctypes.windll.user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception:
                pass
        self._thread.join(timeout=1.0)
        self._thread = None
        self._thread_id = None

    def _run(self) -> None:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = int(kernel32.GetCurrentThreadId())

        # Force message queue creation before signaling ready
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)

        reg_f7 = bool(user32.RegisterHotKey(None, _HOTKEY_TOGGLE_VISIBLE, MOD_NOREPEAT, VK_F7))
        reg_f8 = bool(user32.RegisterHotKey(None, _HOTKEY_TOGGLE_LOCK, MOD_NOREPEAT, VK_F8))
        if reg_f7:
            self.registered_hotkeys.add("F7")
        if reg_f8:
            self.registered_hotkeys.add("F8")
        self._ready.set()

        if not (reg_f7 or reg_f8):
            return

        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    if msg.wParam == _HOTKEY_TOGGLE_VISIBLE:
                        self._on_toggle_visible()
                    elif msg.wParam == _HOTKEY_TOGGLE_LOCK:
                        self._on_toggle_click_through()
        finally:
            if reg_f7:
                user32.UnregisterHotKey(None, _HOTKEY_TOGGLE_VISIBLE)
            if reg_f8:
                user32.UnregisterHotKey(None, _HOTKEY_TOGGLE_LOCK)
