import tkinter as tk
from typing import Callable

from poe2_helper.campaign_data import ZoneInfo
from poe2_helper.log_watcher import ZoneEvent
from poe2_helper.win32_overlay import (
    clamp_overlay_position,
    get_virtual_screen_bounds,
    set_window_click_through,
)

_BG = "#141820"
_BORDER = "#334155"
_FG_TITLE = "#F8FAFC"
_FG_BODY = "#CBD5E1"
_FG_MUTED = "#94A3B8"
_FG_REWARD_TODO = "#FBBF24"
_FG_REWARD_DONE = "#4ADE80"
_FG_BOSS = "#FCA5A5"
_BASE_CARD_WIDTH = 360
MIN_OVERLAY_FONT_SIZE = 9
MAX_OVERLAY_FONT_SIZE = 20
DEFAULT_OVERLAY_FONT_SIZE = 12


def clamp_overlay_font_size(size: int) -> int:
    return max(MIN_OVERLAY_FONT_SIZE, min(MAX_OVERLAY_FONT_SIZE, int(size)))


def _card_width_for_font(font_size: int) -> int:
    return max(_BASE_CARD_WIDTH, _BASE_CARD_WIDTH + (font_size - MIN_OVERLAY_FONT_SIZE) * 32)


class CampaignOverlay(tk.Toplevel):
    """Borderless semi-transparent always-on-top corner card for PoE2 campaign guidance."""

    def __init__(
        self,
        parent: tk.Misc,
        x: int = -1,
        y: int = 40,
        opacity: float = 0.85,
        visible: bool = True,
        click_through: bool = True,
        font_size: int = DEFAULT_OVERLAY_FONT_SIZE,
        on_position_changed: Callable[[int, int], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_position_changed = on_position_changed
        self._click_through = click_through
        self._visible = visible
        self._auto_hidden = False
        self._click_after_id: str | None = None
        self._opacity = max(0.35, min(1.0, float(opacity)))
        self._font_size = clamp_overlay_font_size(font_size)
        self._card_width = _card_width_for_font(self._font_size)
        self._drag_origin: tuple[int, int] | None = None

        self.overrideredirect(True)
        self.configure(bg=_BORDER)
        self.attributes("-topmost", True)
        self.attributes("-alpha", self._opacity)

        self.title_var = tk.StringVar(value="等待進入地圖...")
        self.badge_var = tk.StringVar(value="[穿透中 F8]" if click_through else "[可拖曳 F8]")
        self.reward_var = tk.StringVar(value="請確認 Client.txt 路徑是否正確")
        self.boss_var = tk.StringVar(value="")
        self.tip_var = tk.StringVar(value="進圖後會自動顯示該區域永久獎勵與找路提示。")

        self.current_pos: tuple[int, int] = (x, y)
        self._build_ui()
        self.update_idletasks()
        self._apply_initial_geometry(x, y)

        self._sync_window_visibility(initial=True)

    @property
    def font_size(self) -> int:
        return self._font_size

    @property
    def is_effectively_visible(self) -> bool:
        return self._visible and (not self._auto_hidden or not self._click_through)

    def _font_specs(self) -> dict[str, tuple]:
        fs = self._font_size
        return {
            "title": ("Microsoft JhengHei UI", fs + 1, "bold"),
            "badge": ("Microsoft JhengHei UI", max(8, fs - 2)),
            "reward": ("Microsoft JhengHei UI", fs, "bold"),
            "body": ("Microsoft JhengHei UI", fs),
        }

    def _build_ui(self) -> None:
        fonts = self._font_specs()
        body_wrap = self._card_width - 28
        title_wrap = max(180, self._card_width - 125)

        inner = tk.Frame(self, bg=_BG, padx=14, pady=12)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        header = tk.Frame(inner, bg=_BG)
        header.pack(fill="x")

        self._title_lbl = tk.Label(
            header,
            textvariable=self.title_var,
            bg=_BG,
            fg=_FG_TITLE,
            font=fonts["title"],
            anchor="w",
            justify="left",
            wraplength=title_wrap,
        )
        self._title_lbl.pack(side="left", fill="x", expand=True)

        self._badge_lbl = tk.Label(
            header,
            textvariable=self.badge_var,
            bg=_BG,
            fg=_FG_MUTED,
            font=fonts["badge"],
            anchor="e",
        )
        self._badge_lbl.pack(side="right", padx=(8, 0))

        self._reward_lbl = tk.Label(
            inner,
            textvariable=self.reward_var,
            bg=_BG,
            fg=_FG_REWARD_TODO,
            font=fonts["reward"],
            anchor="w",
            justify="left",
            wraplength=body_wrap,
        )
        self._reward_lbl.pack(fill="x", pady=(6, 2))

        self._boss_lbl = tk.Label(
            inner,
            textvariable=self.boss_var,
            bg=_BG,
            fg=_FG_BOSS,
            font=fonts["body"],
            anchor="w",
            justify="left",
            wraplength=body_wrap,
        )

        self._tip_lbl = tk.Label(
            inner,
            textvariable=self.tip_var,
            bg=_BG,
            fg=_FG_BODY,
            font=fonts["body"],
            anchor="w",
            justify="left",
            wraplength=body_wrap,
        )
        self._tip_lbl.pack(fill="x", pady=(2, 0))

        for w in (self, inner, header, self._title_lbl, self._badge_lbl, self._reward_lbl, self._boss_lbl, self._tip_lbl):
            w.bind("<ButtonPress-1>", self._on_drag_start)
            w.bind("<B1-Motion>", self._on_drag_move)
            w.bind("<ButtonRelease-1>", self._on_drag_end)

    def _apply_initial_geometry(self, x: int, y: int) -> None:
        w = max(self._card_width, self.winfo_reqwidth())
        h = max(110, self.winfo_reqheight())
        primary_w = self.winfo_screenwidth()
        primary_h = self.winfo_screenheight()
        vx, vy, vw, vh = get_virtual_screen_bounds(primary_w, primary_h)
        cx, cy = clamp_overlay_position(
            x, y, width=w, height=h, screen_w=vw, screen_h=vh, origin_x=vx, origin_y=vy, primary_w=primary_w
        )
        self.current_pos = (cx, cy)
        self.geometry(f"{self._card_width}x{h}+{cx}+{cy}")

    def reset_position(self) -> tuple[int, int]:
        self.update_idletasks()
        h = max(110, self.winfo_reqheight())
        cx, cy = clamp_overlay_position(
            -1, 40, width=self._card_width, height=h, screen_w=self.winfo_screenwidth(), screen_h=self.winfo_screenheight()
        )
        self.current_pos = (cx, cy)
        self.geometry(f"{self._card_width}x{h}+{cx}+{cy}")
        if self._on_position_changed:
            self._on_position_changed(cx, cy)
        return cx, cy

    def set_font_size(self, font_size: int) -> None:
        self._font_size = clamp_overlay_font_size(font_size)
        self._card_width = _card_width_for_font(self._font_size)
        if not self.winfo_exists():
            return
        fonts = self._font_specs()
        body_wrap = self._card_width - 28
        title_wrap = max(180, self._card_width - 125)
        self._title_lbl.configure(font=fonts["title"], wraplength=title_wrap)
        self._badge_lbl.configure(font=fonts["badge"])
        self._reward_lbl.configure(font=fonts["reward"], wraplength=body_wrap)
        self._boss_lbl.configure(font=fonts["body"], wraplength=body_wrap)
        self._tip_lbl.configure(font=fonts["body"], wraplength=body_wrap)

        self.update_idletasks()
        req_h = max(90, self.winfo_reqheight())
        primary_w = self.winfo_screenwidth()
        primary_h = self.winfo_screenheight()
        vx, vy, vw, vh = get_virtual_screen_bounds(primary_w, primary_h)
        old_pos = self.current_pos
        cx, cy = clamp_overlay_position(
            old_pos[0],
            old_pos[1],
            width=self._card_width,
            height=req_h,
            screen_w=vw,
            screen_h=vh,
            origin_x=vx,
            origin_y=vy,
            primary_w=primary_w,
        )
        self.current_pos = (cx, cy)
        self.geometry(f"{self._card_width}x{req_h}+{cx}+{cy}")
        if self.current_pos != old_pos and self._on_position_changed:
            self._on_position_changed(cx, cy)

    def _on_drag_start(self, event) -> None:
        if self._click_through:
            return
        self._drag_origin = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())

    def _on_drag_move(self, event) -> None:
        if self._click_through or self._drag_origin is None:
            return
        dx, dy = self._drag_origin
        nx = event.x_root - dx
        ny = event.y_root - dy
        self.geometry(f"+{nx}+{ny}")

    def _on_drag_end(self, _event) -> None:
        if self._drag_origin is None:
            return
        self._drag_origin = None
        self.current_pos = (self.winfo_x(), self.winfo_y())
        if self._on_position_changed:
            self._on_position_changed(*self.current_pos)

    def _cancel_click_timer(self) -> None:
        if self._click_after_id is not None:
            try:
                self.after_cancel(self._click_after_id)
            except tk.TclError:
                pass
            self._click_after_id = None

    def _schedule_click_through(self, delay_ms: int = 20) -> None:
        self._cancel_click_timer()
        if self.winfo_exists():
            self._click_after_id = self.after(delay_ms, self._apply_click_through_flag)

    def _apply_click_through_flag(self) -> None:
        self._click_after_id = None
        if not self.winfo_exists():
            return
        set_window_click_through(self.winfo_id(), self._click_through)

    def _sync_window_visibility(self, initial: bool = False) -> None:
        if not self.winfo_exists():
            return
        should_show = self.is_effectively_visible
        current_state = self.state()
        if should_show:
            if initial or current_state != "normal":
                self.deiconify()
                self.attributes("-topmost", True)
                self.attributes("-alpha", self._opacity)
                self._schedule_click_through(50 if initial else 20)
        else:
            if initial or current_state != "withdrawn":
                self._cancel_click_timer()
                self.withdraw()

    def set_click_through(self, enabled: bool) -> None:
        self._click_through = bool(enabled)
        self.badge_var.set("[穿透中 F8]" if self._click_through else "[可拖曳 F8]")
        self._badge_lbl.configure(fg=_FG_MUTED if self._click_through else _FG_REWARD_TODO)
        self._sync_window_visibility()
        if self.is_effectively_visible:
            self._apply_click_through_flag()

    def set_opacity(self, opacity: float) -> None:
        self._opacity = max(0.35, min(1.0, float(opacity)))
        if self.winfo_exists():
            self.attributes("-alpha", self._opacity)

    def set_visible(self, visible: bool) -> None:
        self._visible = bool(visible)
        self._sync_window_visibility()

    def set_auto_hidden(self, hidden: bool) -> None:
        new_val = bool(hidden)
        if new_val == self._auto_hidden:
            return
        self._auto_hidden = new_val
        self._sync_window_visibility()

    def show_endgame_stats(
        self,
        title: str,
        headline: str,
        stats_line: str,
        tip_line: str = "",
        in_map: bool = True,
    ) -> None:
        self.title_var.set(title)
        self.reward_var.set(headline)
        self._reward_lbl.configure(fg=_FG_REWARD_DONE if in_map else _FG_REWARD_TODO)
        if stats_line:
            self.boss_var.set(stats_line)
            self._boss_lbl.configure(fg="#7DD3FC")
            if not self._boss_lbl.winfo_manager():
                self._boss_lbl.pack(fill="x", before=self._tip_lbl, pady=(1, 1))
        else:
            self._set_boss("")
        self.tip_var.set(tip_line)

        self.update_idletasks()
        req_h = max(90, self.winfo_reqheight())
        self.geometry(f"{self._card_width}x{req_h}")

    def show_zone(self, event: ZoneEvent, info: ZoneInfo | None, completed: set[str]) -> None:
        self._boss_lbl.configure(fg=_FG_BOSS)
        if info is None:
            self.title_var.set(f"{event.area_id} (lv{event.area_level})")
            if event.area_id.startswith("Map"):
                self.reward_var.set("終局輿圖區域")
                self._reward_lbl.configure(fg=_FG_MUTED)
                self.tip_var.set("此為終局地圖（無劇情永久獎勵）。")
            elif event.area_id.startswith("Hideout"):
                self.reward_var.set("藏身處")
                self._reward_lbl.configure(fg=_FG_MUTED)
                self.tip_var.set("藏身處整理裝備中。")
            else:
                self.reward_var.set("未收錄區域代碼")
                self._reward_lbl.configure(fg=_FG_MUTED)
                self.tip_var.set("可於 data/campaign_zones.json 自行補充此區提示。")
            self._set_boss("")
        else:
            act_prefix = f"[A{info.act}] " if info.act else ""
            lv = event.area_level or info.level
            self.title_var.set(f"{act_prefix}{info.name_zh} (lv{lv})")

            if info.reward_id:
                done = info.reward_id in completed
                status_tag = "已完成" if done else "未完成"
                self.reward_var.set(f"★ 永久獎勵（{status_tag}）：{info.reward_text}")
                self._reward_lbl.configure(fg=_FG_REWARD_DONE if done else _FG_REWARD_TODO)
            elif info.is_town:
                self.reward_var.set("城鎮安全區")
                self._reward_lbl.configure(fg=_FG_MUTED)
            else:
                self.reward_var.set("無永久獎勵 — 順路推進即可")
                self._reward_lbl.configure(fg=_FG_MUTED)

            self._set_boss(info.boss)
            self.tip_var.set(f"找路：{info.layout_tip}" if info.layout_tip else "")

        self.update_idletasks()
        req_h = max(90, self.winfo_reqheight())
        self.geometry(f"{self._card_width}x{req_h}")

    def _set_boss(self, boss: str) -> None:
        if boss:
            self.boss_var.set(f"Boss：{boss}")
            if not self._boss_lbl.winfo_manager():
                self._boss_lbl.pack(fill="x", before=self._tip_lbl, pady=(1, 1))
        else:
            self.boss_var.set("")
            if self._boss_lbl.winfo_manager():
                self._boss_lbl.pack_forget()

    def destroy(self) -> None:
        self._cancel_click_timer()
        super().destroy()
