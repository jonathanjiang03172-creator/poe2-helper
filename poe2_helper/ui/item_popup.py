import tkinter as tk

from poe2_helper.affix_scorer import EvaluationResult
from poe2_helper.waystone_checker import WaystoneEvaluation
from poe2_helper.win32_overlay import (
    clamp_overlay_position,
    get_cursor_pos,
    get_virtual_screen_bounds,
    set_window_click_through,
)

_BG = "#111622"
_BORDER = "#3B4A66"
_FG_TITLE = "#F8FAFC"
_FG_STATS = "#7DD3FC"
_FG_MODS = "#E2E8F0"
_FG_MUTED = "#94A3B8"
_CARD_WIDTH = 380

_VERDICT_STYLES: dict[str, tuple[str, str]] = {
    "keep": ("#14532D", "#4ADE80"),
    "consider": ("#713F12", "#FBBF24"),
    "salvage": ("#334155", "#CBD5E1"),
    "unique": ("#7C2D12", "#FB923C"),
    "unid": ("#1E293B", "#94A3B8"),
    "skip": ("#1E293B", "#94A3B8"),
    "danger": ("#7F1D1D", "#FCA5A5"),
    "caution": ("#713F12", "#FBBF24"),
    "safe": ("#14532D", "#4ADE80"),
}


def compute_popup_position(
    cursor_pos: tuple[int, int] | None,
    mode: str,
    width: int,
    height: int,
    vx: int,
    vy: int,
    vw: int,
    vh: int,
    primary_w: int,
    offset: int = 22,
) -> tuple[int, int]:
    if mode == "cursor" and cursor_pos is not None:
        px, py = cursor_pos
        raw_x = px + offset if (px + offset + width <= vx + vw) else (px - width - offset)
        raw_y = py + offset if (py + offset + height <= vy + vh) else (py - height - offset)
    else:
        raw_x, raw_y = -1, 220

    return clamp_overlay_position(
        raw_x, raw_y, width=width, height=height, screen_w=vw, screen_h=vh, origin_x=vx, origin_y=vy, primary_w=primary_w
    )


class ItemPopup(tk.Toplevel):
    """Click-through non-focus-stealing popup card showing PoE2 item DPS and affix verdict."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent)
        self._hide_after_id: str | None = None
        self._click_after_id: str | None = None

        self.overrideredirect(True)
        self.configure(bg=_BORDER)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.92)

        self.verdict_var = tk.StringVar(value="")
        self.title_var = tk.StringVar(value="")
        self.stats_var = tk.StringVar(value="")
        self.matches_var = tk.StringVar(value="")

        self._build_ui()
        self.withdraw()

    def _build_ui(self) -> None:
        inner = tk.Frame(self, bg=_BG, padx=12, pady=10)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        header = tk.Frame(inner, bg=_BG)
        header.pack(fill="x")

        self._verdict_lbl = tk.Label(
            header,
            textvariable=self.verdict_var,
            bg="#334155",
            fg="#F8FAFC",
            font=("Microsoft JhengHei UI", 9, "bold"),
            padx=8,
            pady=2,
        )
        self._verdict_lbl.pack(side="left", padx=(0, 8))

        self._title_lbl = tk.Label(
            header,
            textvariable=self.title_var,
            bg=_BG,
            fg=_FG_TITLE,
            font=("Microsoft JhengHei UI", 10, "bold"),
            anchor="w",
            justify="left",
            wraplength=_CARD_WIDTH - 120,
        )
        self._title_lbl.pack(side="left", fill="x", expand=True)

        self._stats_lbl = tk.Label(
            inner,
            textvariable=self.stats_var,
            bg=_BG,
            fg=_FG_STATS,
            font=("Microsoft JhengHei UI", 9),
            anchor="w",
            justify="left",
            wraplength=_CARD_WIDTH - 28,
        )

        self._matches_lbl = tk.Label(
            inner,
            textvariable=self.matches_var,
            bg=_BG,
            fg=_FG_MODS,
            font=("Microsoft JhengHei UI", 9),
            anchor="w",
            justify="left",
            wraplength=_CARD_WIDTH - 28,
        )
        self._matches_lbl.pack(fill="x", pady=(6, 0))

    @staticmethod
    def format_stats_line(res: EvaluationResult) -> str:
        it = res.item
        parts: list[str] = []
        if it.slot_group == "weapon" and (it.total_dps > 0 or it.aps > 0):
            dps_line = f"總DPS: {it.total_dps:.1f} ｜ 物理: {it.phys_dps:.1f} ｜ 元素: {it.ele_dps:.1f}"
            if it.chaos_dps > 0:
                dps_line += f" ｜ 混沌: {it.chaos_dps:.1f}"
            parts.append(dps_line)
            sub: list[str] = []
            if it.aps > 0:
                sub.append(f"攻速: {it.aps:.2f}")
            if it.crit_chance > 0:
                sub.append(f"暴擊: {it.crit_chance:.2f}%")
            if sub:
                parts.append(" ｜ ".join(sub))
        else:
            defs: list[str] = []
            if it.evasion > 0:
                defs.append(f"閃避: {it.evasion}")
            if it.energy_shield > 0:
                defs.append(f"護盾: {it.energy_shield}")
            if it.armour > 0:
                defs.append(f"護甲: {it.armour}")
            if defs:
                parts.append(" ｜ ".join(defs))
        return "\n".join(parts)

    @staticmethod
    def format_matches_text(res: EvaluationResult) -> str:
        if res.verdict == "unid":
            return "裝備尚未鑑定，鑑定後再按 Ctrl+C 即可快篩詞綴。"
        if res.verdict == "skip":
            return "非武器／防具／飾品（不進行流派詞綴評分）。"
        header = f"命中流派詞綴（{len(res.matches)} 條 / {res.score} 分，留≥{res.keep_threshold}）："
        if not res.matches:
            return f"{header}\n  （無命中流派核心或實用詞綴）"
        lines = [header]
        for m in res.matches[:6]:
            tier_tag = f" [T{m.tier}]" if m.tier is not None else ""
            lines.append(f"  ✓ {m.mod_text}{tier_tag} (+{m.weight})")
        if len(res.matches) > 6:
            lines.append(f"  …另有 {len(res.matches) - 6} 條命中")
        return "\n".join(lines)

    @staticmethod
    def format_waystone_stats(res: WaystoneEvaluation) -> str:
        it = res.item
        parts: list[str] = []
        if it.waystone_tier > 0:
            parts.append(f"T{it.waystone_tier}")
        if it.waystone_drop_chance > 0:
            parts.append(f"掉圖 +{it.waystone_drop_chance}%")
        if it.item_quantity > 0:
            parts.append(f"數量 +{it.item_quantity}%")
        if it.item_rarity > 0:
            parts.append(f"稀有 +{it.item_rarity}%")
        if it.pack_size > 0:
            parts.append(f"怪群 +{it.pack_size}%")
        if it.revives is not None:
            parts.append(f"復活 {it.revives}")
        if it.delirium_pct > 0:
            parts.append(f"譫妄 {it.delirium_pct}%")
        if it.corrupted:
            parts.append("已汙染")
        return " ｜ ".join(parts)

    @staticmethod
    def format_waystone_hits(res: WaystoneEvaluation) -> str:
        if res.verdict == "unid":
            return "換界石尚未鑑定，鑑定後再按 Ctrl+C 即可檢查危險詞綴。"
        if not res.danger_hits and not res.caution_hits:
            return f"共 {res.total_mods} 條詞綴 — 未命中已勾選的禁詞或警戒詞，可安心開圖。"
        lines: list[str] = []
        for h in res.danger_hits:
            lines.append(f"⛔ [{h.label}] {h.mod_text}")
        for h in res.caution_hits:
            lines.append(f"⚠ [{h.label}] {h.mod_text}")
        return "\n".join(lines[:8])

    def _present_card(
        self,
        verdict: str,
        verdict_label: str,
        title: str,
        stats_text: str,
        body_text: str,
        body_fg: str,
        mode: str = "cursor",
        duration_seconds: int = 6,
    ) -> None:
        if not self.winfo_exists():
            return

        bg_v, fg_v = _VERDICT_STYLES.get(verdict, ("#334155", "#F8FAFC"))
        self._verdict_lbl.configure(bg=bg_v, fg=fg_v)
        self.verdict_var.set(verdict_label)
        self.title_var.set(title)

        self.stats_var.set(stats_text)
        if stats_text:
            if not self._stats_lbl.winfo_manager():
                self._stats_lbl.pack(fill="x", before=self._matches_lbl, pady=(6, 0))
        elif self._stats_lbl.winfo_manager():
            self._stats_lbl.pack_forget()

        self.matches_var.set(body_text)
        self._matches_lbl.configure(fg=body_fg)

        self.update_idletasks()
        h = max(90, self.winfo_reqheight())
        primary_w = self.winfo_screenwidth()
        primary_h = self.winfo_screenheight()
        vx, vy, vw, vh = get_virtual_screen_bounds(primary_w, primary_h)

        cx, cy = compute_popup_position(
            cursor_pos=get_cursor_pos() if mode == "cursor" else None,
            mode=mode,
            width=_CARD_WIDTH,
            height=h,
            vx=vx,
            vy=vy,
            vw=vw,
            vh=vh,
            primary_w=primary_w,
        )
        self.geometry(f"{_CARD_WIDTH}x{h}+{cx}+{cy}")
        self.deiconify()
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.92)

        self._cancel_timers()
        self._click_after_id = self.after(20, self._apply_click_through)
        ms = max(2, min(30, int(duration_seconds))) * 1000
        self._hide_after_id = self.after(ms, self.hide)

    def show_result(
        self,
        res: EvaluationResult,
        mode: str = "cursor",
        duration_seconds: int = 6,
    ) -> None:
        ilvl_str = f" / ilvl {res.item.item_level}" if res.item.item_level else ""
        cls_str = f"（{res.item.item_class}{ilvl_str}）" if res.item.item_class else ""
        self._present_card(
            verdict=res.verdict,
            verdict_label=res.verdict_label,
            title=f"{res.item.name}{cls_str}",
            stats_text=self.format_stats_line(res),
            body_text=self.format_matches_text(res),
            body_fg=_FG_MODS if res.matches else _FG_MUTED,
            mode=mode,
            duration_seconds=duration_seconds,
        )

    def show_waystone_result(
        self,
        res: WaystoneEvaluation,
        mode: str = "cursor",
        duration_seconds: int = 6,
    ) -> None:
        tier_str = f"T{res.item.waystone_tier}" if res.item.waystone_tier else res.item.item_class
        title = f"{res.item.name}（{tier_str}）"
        if res.verdict == "danger":
            body_fg = "#FCA5A5"
        elif res.verdict == "caution":
            body_fg = "#FDE68A"
        elif res.verdict == "safe":
            body_fg = "#86EFAC"
        else:
            body_fg = _FG_MUTED
        self._present_card(
            verdict=res.verdict,
            verdict_label=res.verdict_label,
            title=title,
            stats_text=self.format_waystone_stats(res),
            body_text=self.format_waystone_hits(res),
            body_fg=body_fg,
            mode=mode,
            duration_seconds=duration_seconds,
        )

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
