import tkinter as tk

from poe2_helper.log_watcher import WhisperEvent
from poe2_helper.win32_overlay import (
    clamp_overlay_position,
    get_virtual_screen_bounds,
    set_window_click_through,
)

_BG = "#141A26"
_BORDER = "#D97706"
_BADGE_BG = "#78350F"
_BADGE_FG = "#FDE68A"
_FG_TITLE = "#F8FAFC"
_FG_PRICE = "#4ADE80"
_FG_BODY = "#CBD5E1"
_FG_HINT = "#94A3B8"
_CARD_WIDTH = 390


class TradePopup(tk.Toplevel):
    """Click-through non-focus-stealing corner notification for incoming PoE2 trade whispers."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._hide_after_id: str | None = None
        self._click_after_id: str | None = None

        self.overrideredirect(True)
        self.configure(bg=_BORDER)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.94)

        self.title_var = tk.StringVar(value="")
        self.detail_var = tk.StringVar(value="")
        self.body_var = tk.StringVar(value="")

        self._build_ui()
        self.withdraw()

    def _build_ui(self) -> None:
        inner = tk.Frame(self, bg=_BG, padx=12, pady=10)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        header = tk.Frame(inner, bg=_BG)
        header.pack(fill="x")

        tk.Label(
            header,
            text="交易密語",
            bg=_BADGE_BG,
            fg=_BADGE_FG,
            font=("Microsoft JhengHei UI", 9, "bold"),
            padx=8,
            pady=2,
        ).pack(side="left", padx=(0, 8))

        tk.Label(
            header,
            textvariable=self.title_var,
            bg=_BG,
            fg=_FG_TITLE,
            font=("Microsoft JhengHei UI", 10, "bold"),
            anchor="w",
            justify="left",
            wraplength=_CARD_WIDTH - 120,
        ).pack(side="left", fill="x", expand=True)

        self._detail_lbl = tk.Label(
            inner,
            textvariable=self.detail_var,
            bg=_BG,
            fg=_FG_PRICE,
            font=("Microsoft JhengHei UI", 9, "bold"),
            anchor="w",
            justify="left",
            wraplength=_CARD_WIDTH - 28,
        )
        self._detail_lbl.pack(fill="x", pady=(6, 0))

        self._body_lbl = tk.Label(
            inner,
            textvariable=self.body_var,
            bg=_BG,
            fg=_FG_BODY,
            font=("Microsoft JhengHei UI", 9),
            anchor="w",
            justify="left",
            wraplength=_CARD_WIDTH - 28,
        )
        self._body_lbl.pack(fill="x", pady=(4, 0))

        tk.Label(
            inner,
            text="提示：切到「終局刷圖」分頁可一鍵複製快捷回覆",
            bg=_BG,
            fg=_FG_HINT,
            font=("Microsoft JhengHei UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(6, 0))

    def show_whisper(self, event: WhisperEvent, duration_seconds: int = 12) -> None:
        if not self.winfo_exists():
            return

        self.title_var.set(f"買家：{event.sender}")
        if event.item_name or event.price:
            parts: list[str] = []
            if event.item_name:
                parts.append(event.item_name)
            if event.price:
                parts.append(f"開價：{event.price}")
            self.detail_var.set(" ｜ ".join(parts))
            body_lines: list[str] = []
            if event.stash_info:
                body_lines.append(f"倉庫位置：{event.stash_info}")
            else:
                body_lines.append(event.message)
            self.body_var.set("\n".join(body_lines))
        else:
            self.detail_var.set("收到新密語")
            self.body_var.set(event.message)

        self.update_idletasks()
        h = max(100, self.winfo_reqheight())
        primary_w = self.winfo_screenwidth()
        primary_h = self.winfo_screenheight()
        vx, vy, vw, vh = get_virtual_screen_bounds(primary_w, primary_h)
        raw_x = max(0, primary_w - _CARD_WIDTH - 24)
        raw_y = max(40, primary_h - h - 72)
        cx, cy = clamp_overlay_position(
            raw_x,
            raw_y,
            width=_CARD_WIDTH,
            height=h,
            screen_w=vw,
            screen_h=vh,
            origin_x=vx,
            origin_y=vy,
            primary_w=primary_w,
        )
        self.geometry(f"{_CARD_WIDTH}x{h}+{cx}+{cy}")
        self.deiconify()
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.94)

        self._cancel_timers()
        self._click_after_id = self.after(20, self._apply_click_through)
        ms = max(3, min(30, int(duration_seconds))) * 1000
        self._hide_after_id = self.after(ms, self.hide)

    def _apply_click_through(self) -> None:
        self._click_after_id = None
        if self.winfo_exists():
            set_window_click_through(self.winfo_id(), True)

    def _cancel_timers(self) -> None:
        for attr in ("_hide_after_id", "_click_after_id"):
            aid = getattr(self, attr)
            if aid is not None:
                try:
                    self.after_cancel(aid)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def hide(self) -> None:
        self._hide_after_id = None
        if self.winfo_exists():
            self.withdraw()

    def destroy(self) -> None:
        self._cancel_timers()
        super().destroy()
