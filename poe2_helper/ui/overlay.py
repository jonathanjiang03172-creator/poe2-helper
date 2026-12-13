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
_CARD_WIDTH = 360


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
        on_position_changed: Callable[[int, int], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._on_position_changed = on_position_changed
        self._click_through = click_through
        self._visible = visible
        self._opacity = max(0.35, min(1.0, float(opacity)))
        self._drag_origin: tuple[int, int] | None = None

        self.overrideredirect(True)
        self.configure(bg=_BORDER)
        self.attributes("-topmost", True)
        self.attributes("-alpha", self._opacity)

        self.title_var = tk.StringVar(value="等待進入地圖...")
        self.badge_var = tk.StringVar(value="[穿透中 F9]" if click_through else "[可拖曳 F9]")
        self.reward_var = tk.StringVar(value="請確認 Client.txt 路徑是否正確")
        self.boss_var = tk.StringVar(value="")
        self.tip_var = tk.StringVar(value="進圖後會自動顯示該區域永久獎勵與找路提示。")

        self.current_pos: tuple[int, int] = (x, y)
        self._build_ui()
        self.update_idletasks()
        self._apply_initial_geometry(x, y)

        if not visible:
            self.withdraw()
        else:
            self.after(50, self._apply_click_through_flag)

    def _build_ui(self) -> None:
        inner = tk.Frame(self, bg=_BG, padx=12, pady=10)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        header = tk.Frame(inner, bg=_BG)
        header.pack(fill="x")

        self._title_lbl = tk.Label(
            header,
            textvariable=self.title_var,
            bg=_BG,
            fg=_FG_TITLE,
            font=("Microsoft JhengHei UI", 10, "bold"),
            anchor="w",
        )
        self._title_lbl.pack(side="left", fill="x", expand=True)

        self._badge_lbl = tk.Label(
            header,
            textvariable=self.badge_var,
            bg=_BG,
            fg=_FG_MUTED,
            font=("Microsoft JhengHei UI", 8),
            anchor="e",
        )
        self._badge_lbl.pack(side="right", padx=(8, 0))

        self._reward_lbl = tk.Label(
            inner,
            textvariable=self.reward_var,
            bg=_BG,
            fg=_FG_REWARD_TODO,
            font=("Microsoft JhengHei UI", 9, "bold"),
            anchor="w",
            justify="left",
            wraplength=_CARD_WIDTH - 28,
        )
        self._reward_lbl.pack(fill="x", pady=(6, 2))

        self._boss_lbl = tk.Label(
            inner,
            textvariable=self.boss_var,
            bg=_BG,
            fg=_FG_BOSS,
            font=("Microsoft JhengHei UI", 9),
            anchor="w",
            justify="left",
            wraplength=_CARD_WIDTH - 28,
        )

        self._tip_lbl = tk.Label(
            inner,
            textvariable=self.tip_var,
            bg=_BG,
            fg=_FG_BODY,
            font=("Microsoft JhengHei UI", 9),
            anchor="w",
            justify="left",
            wraplength=_CARD_WIDTH - 28,
        )
        self._tip_lbl.pack(fill="x", pady=(2, 0))

        for w in (self, inner, header, self._title_lbl, self._badge_lbl, self._reward_lbl, self._boss_lbl, self._tip_lbl):
            w.bind("<ButtonPress-1>", self._on_drag_start)
            w.bind("<B1-Motion>", self._on_drag_move)
            w.bind("<ButtonRelease-1>", self._on_drag_end)

    def _apply_initial_geometry(self, x: int, y: int) -> None:
        w = max(_CARD_WIDTH, self.winfo_reqwidth())
        h = max(110, self.winfo_reqheight())
        primary_w = self.winfo_screenwidth()
        primary_h = self.winfo_screenheight()
        vx, vy, vw, vh = get_virtual_screen_bounds(primary_w, primary_h)
        cx, cy = clamp_overlay_position(
            x, y, width=w, height=h, screen_w=vw, screen_h=vh, origin_x=vx, origin_y=vy, primary_w=primary_w
        )
        self.current_pos = (cx, cy)
        self.geometry(f"{_CARD_WIDTH}x{h}+{cx}+{cy}")

    def reset_position(self) -> tuple[int, int]:
        self.update_idletasks()
        h = max(110, self.winfo_reqheight())
        cx, cy = clamp_overlay_position(
            -1, 40, width=_CARD_WIDTH, height=h, screen_w=self.winfo_screenwidth(), screen_h=self.winfo_screenheight()
        )
        self.current_pos = (cx, cy)
        self.geometry(f"+{cx}+{cy}")
        if self._on_position_changed:
            self._on_position_changed(cx, cy)
        return cx, cy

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

    def _apply_click_through_flag(self) -> None:
        if not self.winfo_exists():
            return
        set_window_click_through(self.winfo_id(), self._click_through)

    def set_click_through(self, enabled: bool) -> None:
        self._click_through = bool(enabled)
        self.badge_var.set("[穿透中 F9]" if self._click_through else "[可拖曳 F9]")
        self._badge_lbl.configure(fg=_FG_MUTED if self._click_through else _FG_REWARD_TODO)
        self._apply_click_through_flag()

    def set_opacity(self, opacity: float) -> None:
        self._opacity = max(0.35, min(1.0, float(opacity)))
        if self.winfo_exists():
            self.attributes("-alpha", self._opacity)

    def set_visible(self, visible: bool) -> None:
        self._visible = bool(visible)
        if not self.winfo_exists():
            return
        if self._visible:
            self.deiconify()
            self.attributes("-topmost", True)
            self.attributes("-alpha", self._opacity)
            self.after(20, self._apply_click_through_flag)
        else:
            self.withdraw()

    def show_zone(self, event: ZoneEvent, info: ZoneInfo | None, completed: set[str]) -> None:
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
        self.geometry(f"{_CARD_WIDTH}x{req_h}")

    def _set_boss(self, boss: str) -> None:
        if boss:
            self.boss_var.set(f"Boss：{boss}")
            if not self._boss_lbl.winfo_manager():
                self._boss_lbl.pack(fill="x", before=self._tip_lbl, pady=(1, 1))
        else:
            self.boss_var.set("")
            if self._boss_lbl.winfo_manager():
                self._boss_lbl.pack_forget()
