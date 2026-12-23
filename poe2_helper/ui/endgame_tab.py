from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from poe2_helper.config import AppConfig
from poe2_helper.endgame_tracker import (
    QUICK_REPLIES,
    MapSessionTracker,
    TradeWhisperStore,
    classify_endgame_area,
    format_duration,
    format_map_display_name,
    play_trade_alert_sound,
)
from poe2_helper.item_parser import ParsedItem, is_poe2_item_text, parse_item_text
from poe2_helper.log_watcher import LogPollResult, WhisperEvent, ZoneEvent
from poe2_helper.ui.trade_popup import TradePopup
from poe2_helper.waystone_checker import (
    WaystoneEvaluation,
    WaystoneModRule,
    WaystoneSettings,
    default_enabled_map,
    default_waystone_rules_path,
    evaluate_waystone,
    load_waystone_rules,
    load_waystone_settings,
    save_waystone_settings,
)


class EndgameTab(ttk.Frame):
    """Tab 4: Endgame map run tracker, Waystone danger checker, and trade whisper assistant."""

    def __init__(
        self,
        parent: tk.Widget,
        cfg: AppConfig,
        waystone_settings_path: Path,
        stats_path: Path,
        waystone_rules_path: Path | None = None,
        on_save_config: Callable[[], None] | None = None,
        on_show_waystone_popup: Callable[[WaystoneEvaluation], None] | None = None,
        on_overlay_refresh: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent, padding=12)
        self._waystone_settings_path = waystone_settings_path
        self._on_save_config = on_save_config
        self._on_show_waystone_popup = on_show_waystone_popup
        self._on_overlay_refresh = on_overlay_refresh

        self.waystone_rules: dict[str, WaystoneModRule] = load_waystone_rules(
            waystone_rules_path or default_waystone_rules_path()
        )
        self.waystone_settings: WaystoneSettings = load_waystone_settings(
            waystone_settings_path, self.waystone_rules
        )
        self.tracker = MapSessionTracker(stats_path=stats_path)
        self.whisper_store = TradeWhisperStore(max_items=50)
        self.trade_popup = TradePopup(self.winfo_toplevel())

        self.endgame_overlay_var = tk.BooleanVar(value=cfg.endgame_overlay_enabled)
        self.waystone_enabled_var = tk.BooleanVar(value=cfg.waystone_check_enabled)
        self.trade_alert_var = tk.BooleanVar(value=cfg.trade_alert_enabled)
        self.trade_sound_var = tk.BooleanVar(value=cfg.trade_alert_sound)
        self.trade_popup_seconds_var = tk.IntVar(value=max(3, min(30, int(cfg.trade_popup_seconds))))

        self.stats_headline_var = tk.StringVar(value="等待進入終局地圖或藏身處...")
        self.stats_detail_var = tk.StringVar(value="今日已刷：0 張 ｜ 平均：--:-- ｜ 藏身處佔比：0.0% ｜ 死亡：0")
        self.waystone_summary_var = tk.StringVar(
            value="在遊戲中對換界石按 Ctrl+C 即可檢查禁詞與掉圖／數量加成。"
        )
        self.reply_status_var = tk.StringVar(value="點選上方密語後，可一鍵複製 @買家 快捷回覆。")

        self._waystone_rule_vars: dict[str, tk.BooleanVar] = {}
        self._selected_whisper_idx: int | None = None

        self._build_ui()
        self.refresh_stats_ui()

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # --- Section 1: Endgame Map Run Tracker ---
        map_frame = ttk.LabelFrame(self, text="終局刷圖計時與效率統計（自動讀取 Client.txt）", padding=8)
        map_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        map_frame.columnconfigure(0, weight=1)

        top_bar = ttk.Frame(map_frame)
        top_bar.grid(row=0, column=0, sticky="ew")
        top_bar.columnconfigure(0, weight=1)

        ttk.Label(
            top_bar,
            textvariable=self.stats_headline_var,
            font=("Microsoft JhengHei UI", 9, "bold"),
            foreground="#1D4ED8",
        ).grid(row=0, column=0, sticky="w")

        ttk.Checkbutton(
            top_bar,
            text="進圖／藏身處時浮窗切換為刷圖計時模式",
            variable=self.endgame_overlay_var,
            command=self._on_endgame_overlay_toggled,
        ).grid(row=0, column=1, sticky="e", padx=(8, 10))

        ttk.Button(top_bar, text="重置今日統計", command=self._confirm_reset_today).grid(
            row=0, column=2, sticky="e"
        )

        ttk.Label(map_frame, textvariable=self.stats_detail_var).grid(
            row=1, column=0, sticky="w", pady=(4, 6)
        )

        self.runs_tree = ttk.Treeview(
            map_frame,
            columns=("time", "map", "level", "duration", "deaths"),
            show="headings",
            height=3,
        )
        self.runs_tree.heading("time", text="完成時間")
        self.runs_tree.heading("map", text="地圖區域")
        self.runs_tree.heading("level", text="區域等級")
        self.runs_tree.heading("duration", text="耗時")
        self.runs_tree.heading("deaths", text="死亡")
        self.runs_tree.column("time", width=85, anchor="center")
        self.runs_tree.column("map", width=260, anchor="w")
        self.runs_tree.column("level", width=80, anchor="center")
        self.runs_tree.column("duration", width=85, anchor="center")
        self.runs_tree.column("deaths", width=65, anchor="center")
        self.runs_tree.grid(row=2, column=0, sticky="ew")

        # --- Section 2: Trade Whisper Monitor & Quick Replies ---
        trade_frame = ttk.LabelFrame(self, text="交易密語提醒與快捷回覆（僅複製到剪貼簿，完全合規）", padding=8)
        trade_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 8))
        trade_frame.columnconfigure(0, weight=1)
        trade_frame.rowconfigure(1, weight=1)

        t_opts = ttk.Frame(trade_frame)
        t_opts.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        t_opts.columnconfigure(4, weight=1)

        ttk.Checkbutton(
            t_opts,
            text="收到交易密語彈出提醒",
            variable=self.trade_alert_var,
            command=self._trigger_save,
        ).grid(row=0, column=0, sticky="w", padx=(0, 12))

        ttk.Checkbutton(
            t_opts,
            text="播放提示音",
            variable=self.trade_sound_var,
            command=self._trigger_save,
        ).grid(row=0, column=1, sticky="w", padx=(0, 12))

        ttk.Label(t_opts, text="彈窗秒數：").grid(row=0, column=2, sticky="w")
        sec_spin = ttk.Spinbox(
            t_opts,
            from_=3,
            to=30,
            textvariable=self.trade_popup_seconds_var,
            width=4,
            command=self._trigger_save,
        )
        sec_spin.grid(row=0, column=3, sticky="w", padx=(0, 12))
        sec_spin.bind("<FocusOut>", lambda _e: self._trigger_save())
        sec_spin.bind("<Return>", lambda _e: self._trigger_save())

        ttk.Button(t_opts, text="清除紀錄", command=self.clear_whispers).grid(row=0, column=4, sticky="e")

        self.whispers_tree = ttk.Treeview(
            trade_frame,
            columns=("time", "sender", "item", "price", "stash"),
            show="headings",
            height=4,
        )
        self.whispers_tree.heading("time", text="時間")
        self.whispers_tree.heading("sender", text="買家")
        self.whispers_tree.heading("item", text="物品 / 內容")
        self.whispers_tree.heading("price", text="開價")
        self.whispers_tree.heading("stash", text="倉庫位置")
        self.whispers_tree.column("time", width=75, anchor="center")
        self.whispers_tree.column("sender", width=115, anchor="w")
        self.whispers_tree.column("item", width=230, anchor="w")
        self.whispers_tree.column("price", width=95, anchor="center")
        self.whispers_tree.column("stash", width=130, anchor="w")
        self.whispers_tree.grid(row=1, column=0, sticky="nsew")
        self.whispers_tree.bind("<<TreeviewSelect>>", self._on_whisper_selected)

        reply_bar = ttk.Frame(trade_frame)
        reply_bar.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        for _key, btn_label, msg_body in QUICK_REPLIES:
            ttk.Button(
                reply_bar,
                text=btn_label,
                command=lambda body=msg_body: self.copy_quick_reply(body),
            ).pack(side="left", padx=(0, 5))
        ttk.Button(reply_bar, text="複製買家 ID", command=self.copy_selected_buyer).pack(side="left")

        ttk.Label(trade_frame, textvariable=self.reply_status_var, foreground="#475569").grid(
            row=3, column=0, sticky="w", pady=(4, 0)
        )

        # --- Section 3: Waystone Danger Mod Checker ---
        ws_frame = ttk.LabelFrame(self, text="換界石（Waystone）危險詞綴快篩（整合 Ctrl+C 評分小卡）", padding=8)
        ws_frame.grid(row=2, column=0, sticky="ew")
        ws_frame.columnconfigure(0, weight=1)

        ws_top = ttk.Frame(ws_frame)
        ws_top.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ws_top.columnconfigure(1, weight=1)

        ttk.Checkbutton(
            ws_top,
            text="啟用換界石 Ctrl+C 危險詞綴警報",
            variable=self.waystone_enabled_var,
            command=self._trigger_save,
        ).grid(row=0, column=0, sticky="w")

        ws_btns = ttk.Frame(ws_top)
        ws_btns.grid(row=0, column=1, sticky="e")
        ttk.Button(ws_btns, text="套用預設", command=self.reset_waystone_defaults).pack(side="left", padx=(0, 5))
        ttk.Button(ws_btns, text="全選", command=lambda: self.set_all_waystone_rules(True)).pack(side="left", padx=(0, 5))
        ttk.Button(ws_btns, text="全不選", command=lambda: self.set_all_waystone_rules(False)).pack(side="left", padx=(0, 5))
        ttk.Button(ws_btns, text="從剪貼簿測試換界石", command=self.test_waystone_from_clipboard).pack(side="left")

        rules_grid = ttk.Frame(ws_frame)
        rules_grid.grid(row=1, column=0, sticky="ew")
        rules_grid.columnconfigure(0, weight=1)
        rules_grid.columnconfigure(1, weight=1)

        for idx, (rid, rule) in enumerate(self.waystone_rules.items()):
            row = idx // 2
            col = idx % 2
            tag = "[禁]" if rule.severity == "danger" else "[慎]"
            var = tk.BooleanVar(value=bool(self.waystone_settings.enabled_rules.get(rid, rule.default_enabled)))
            self._waystone_rule_vars[rid] = var
            cb = ttk.Checkbutton(
                rules_grid,
                text=f"{tag} {rule.label}",
                variable=var,
                command=lambda rule_id=rid, v=var: self.set_waystone_rule_enabled(rule_id, bool(v.get())),
            )
            cb.grid(row=row, column=col, sticky="w", padx=(2, 12), pady=1)

        ttk.Label(ws_frame, textvariable=self.waystone_summary_var, foreground="#475569").grid(
            row=2, column=0, sticky="w", pady=(6, 0)
        )

    # --- Waystone Checker API ---

    def set_waystone_rule_enabled(self, rule_id: str, enabled: bool) -> None:
        if rule_id not in self.waystone_rules:
            return
        self.waystone_settings.enabled_rules[rule_id] = bool(enabled)
        if rule_id in self._waystone_rule_vars:
            self._waystone_rule_vars[rule_id].set(bool(enabled))
        save_waystone_settings(self._waystone_settings_path, self.waystone_settings)

    def set_all_waystone_rules(self, enabled: bool) -> None:
        for rid in self.waystone_rules:
            self.waystone_settings.enabled_rules[rid] = bool(enabled)
            if rid in self._waystone_rule_vars:
                self._waystone_rule_vars[rid].set(bool(enabled))
        save_waystone_settings(self._waystone_settings_path, self.waystone_settings)

    def reset_waystone_defaults(self) -> None:
        defaults = default_enabled_map(self.waystone_rules)
        self.waystone_settings.enabled_rules = dict(defaults)
        for rid, val in defaults.items():
            if rid in self._waystone_rule_vars:
                self._waystone_rule_vars[rid].set(val)
        save_waystone_settings(self._waystone_settings_path, self.waystone_settings)

    def evaluate_waystone_item(self, item: ParsedItem) -> WaystoneEvaluation | None:
        if not self.waystone_enabled_var.get():
            return None
        if item.slot_group != "waystone":
            return None
        res = evaluate_waystone(item, self.waystone_rules, self.waystone_settings.enabled_rules)
        tier_str = f"T{item.waystone_tier}" if item.waystone_tier else item.item_class
        hits = [h.label for h in (res.danger_hits + res.caution_hits)]
        hit_text = "、".join(hits[:4]) if hits else "無命中禁詞"
        self.waystone_summary_var.set(f"[{res.verdict_label}] {item.name}（{tier_str}）｜ {hit_text}")
        return res

    def test_waystone_from_clipboard(self) -> None:
        try:
            text = str(self.clipboard_get())
        except tk.TclError:
            text = ""
        if not is_poe2_item_text(text):
            self.waystone_summary_var.set("目前剪貼簿內容不是 PoE2 換界石文字（請先在遊戲對換界石按 Ctrl+C）。")
            return
        item = parse_item_text(text)
        if item is None or item.slot_group != "waystone":
            self.waystone_summary_var.set("目前剪貼簿的物品不是換界石（請對換界石按 Ctrl+C）。")
            return
        res = evaluate_waystone(item, self.waystone_rules, self.waystone_settings.enabled_rules)
        tier_str = f"T{item.waystone_tier}" if item.waystone_tier else item.item_class
        hits = [h.label for h in (res.danger_hits + res.caution_hits)]
        self.waystone_summary_var.set(
            f"[{res.verdict_label}] {item.name}（{tier_str}）｜ {'、'.join(hits[:4]) if hits else '無命中禁詞'}"
        )
        if self._on_show_waystone_popup is not None:
            self._on_show_waystone_popup(res)

    # --- Log Event Ingestion (Map Tracker & Trade Whispers) ---

    def handle_log_events(self, result: LogPollResult) -> None:
        changed_stats = False
        if result.zone_events:
            if result.is_initial_scan:
                self.tracker.on_zone_event(result.zone_events[-1], is_initial_scan=True)
            else:
                for zev in result.zone_events:
                    self.tracker.on_zone_event(zev, is_initial_scan=False)
            changed_stats = True

        if not result.is_initial_scan:
            for dev in result.deaths:
                self.tracker.on_death(dev)
                changed_stats = True
            for wev in result.whispers:
                if wev.is_trade:
                    self.record_whisper(wev, notify=True)

        if changed_stats:
            self.refresh_stats_ui()

    def handle_direct_zone_event(self, event: ZoneEvent) -> None:
        self.tracker.on_zone_event(event, is_initial_scan=False)
        self.refresh_stats_ui()

    def record_whisper(self, event: WhisperEvent, notify: bool = True) -> None:
        self.whisper_store.add(event)
        self._refresh_whispers_tree()
        if notify and self.trade_alert_var.get():
            if self.trade_sound_var.get():
                play_trade_alert_sound()
            self.trade_popup.show_whisper(event, duration_seconds=self._trade_popup_seconds())

    def _refresh_whispers_tree(self) -> None:
        for iid in self.whispers_tree.get_children():
            self.whispers_tree.delete(iid)
        for idx, ev in enumerate(self.whisper_store.whispers):
            ts = ev.timestamp.split()[-1] if ev.timestamp else ""
            item_col = ev.item_name or ev.message
            self.whispers_tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(ts, ev.sender, item_col, ev.price, ev.stash_info),
            )
        if self.whisper_store.whispers:
            self.whispers_tree.selection_set("0")
            self._selected_whisper_idx = 0
        else:
            self._selected_whisper_idx = None

    def _on_whisper_selected(self, _event=None) -> None:
        sel = self.whispers_tree.selection()
        if not sel:
            self._selected_whisper_idx = None
            return
        try:
            self._selected_whisper_idx = int(sel[0])
        except ValueError:
            self._selected_whisper_idx = None

    def _active_whisper(self) -> WhisperEvent | None:
        if not self.whisper_store.whispers:
            return None
        idx = self._selected_whisper_idx if self._selected_whisper_idx is not None else 0
        if 0 <= idx < len(self.whisper_store.whispers):
            return self.whisper_store.whispers[idx]
        return self.whisper_store.whispers[0]

    def copy_quick_reply(self, message_body: str) -> str:
        ev = self._active_whisper()
        if ev is None:
            self.reply_status_var.set("目前沒有交易密語紀錄可回覆。")
            return ""
        reply = self.whisper_store.build_reply_text(ev.sender, message_body)
        self.clipboard_clear()
        self.clipboard_append(reply)
        self.reply_status_var.set(f"已複製回覆：{reply}（切回遊戲按 Enter → Ctrl+V 即可發送）")
        return reply

    def copy_selected_buyer(self) -> str:
        ev = self._active_whisper()
        if ev is None:
            self.reply_status_var.set("目前沒有可複製的買家 ID。")
            return ""
        self.clipboard_clear()
        self.clipboard_append(ev.sender)
        self.reply_status_var.set(f"已複製買家 ID：{ev.sender}")
        return ev.sender

    def clear_whispers(self) -> None:
        self.whisper_store.clear()
        self._refresh_whispers_tree()
        self.reply_status_var.set("已清除密語紀錄。")

    # --- Stats & Overlay Integration ---

    def refresh_stats_ui(self) -> None:
        snap = self.tracker.snapshot()
        elapsed_str = format_duration(snap.current_elapsed_sec)
        if snap.area_kind == "map":
            disp = format_map_display_name(snap.current_area_id)
            self.stats_headline_var.set(
                f"刷圖中：{disp}（lv{snap.current_area_level}）｜ 本場耗時：{elapsed_str} ｜ 本場死亡：{snap.current_map_deaths}"
            )
        elif snap.area_kind == "hideout":
            self.stats_headline_var.set(f"藏身處整理中 ｜ 本次停留：{elapsed_str}")
        elif snap.current_area_id:
            self.stats_headline_var.set(f"目前區域：{snap.current_area_id}（lv{snap.current_area_level}）")
        else:
            self.stats_headline_var.set("等待進入終局地圖或藏身處...")

        avg_str = format_duration(snap.avg_map_sec) if snap.maps_completed_today > 0 else "--:--"
        self.stats_detail_var.set(
            f"今日已刷：{snap.maps_completed_today} 張 ｜ 平均：{avg_str}/張 ｜ "
            f"藏身處佔比：{snap.hideout_ratio_pct:.1f}% ｜ 今日死亡：{snap.deaths_today}"
        )

        # Update recent runs table only when count/latest changed to avoid flicker
        existing_iids = self.runs_tree.get_children()
        desired_rows = [
            (
                r.finished_at,
                format_map_display_name(r.area_id),
                f"lv{r.area_level}" if r.area_level else "",
                format_duration(r.duration_sec),
                str(r.deaths),
            )
            for r in snap.recent_runs[:15]
        ]
        if len(existing_iids) != len(desired_rows) or (
            desired_rows and tuple(self.runs_tree.item(existing_iids[0], "values")) != desired_rows[0]
        ):
            for iid in existing_iids:
                self.runs_tree.delete(iid)
            for idx, row_vals in enumerate(desired_rows):
                self.runs_tree.insert("", "end", iid=f"run_{idx}", values=row_vals)

    def build_overlay_payload(self, event: ZoneEvent) -> tuple[str, str, str, str, bool] | None:
        if not self.endgame_overlay_var.get():
            return None
        kind = classify_endgame_area(event.area_id)
        if kind not in ("map", "hideout"):
            return None
        snap = self.tracker.snapshot()
        elapsed_str = format_duration(snap.current_elapsed_sec)
        avg_str = format_duration(snap.avg_map_sec) if snap.maps_completed_today > 0 else "--:--"

        if kind == "map":
            title = f"[刷圖] {event.area_id} (lv{event.area_level})"
            headline = f"本場耗時：{elapsed_str} ｜ 今日已刷：{snap.maps_completed_today} 張"
            stats_line = (
                f"平均：{avg_str}/張 ｜ 藏身處：{snap.hideout_ratio_pct:.0f}% ｜ 死亡：{snap.deaths_today}"
            )
            tip_line = "換界石按 Ctrl+C 可快篩禁詞；F7 隱藏 / F8 鎖定穿透。"
            return title, headline, stats_line, tip_line, True

        title = f"[藏身處] {event.area_id}"
        headline = f"今日已刷：{snap.maps_completed_today} 張 ｜ 藏身處停留：{elapsed_str}"
        stats_line = f"平均：{avg_str}/張 ｜ 藏身處佔比：{snap.hideout_ratio_pct:.0f}% ｜ 死亡：{snap.deaths_today}"
        last_whisper = self.whisper_store.whispers[0] if self.whisper_store.whispers else None
        if last_whisper is not None:
            tip_line = f"最新密語：{last_whisper.sender}（{last_whisper.price or last_whisper.item_name or '檢視分頁'}）"
        else:
            tip_line = "準備下一張圖中（對換界石按 Ctrl+C 可檢查禁詞）。"
        return title, headline, stats_line, tip_line, False

    def _on_endgame_overlay_toggled(self) -> None:
        self._trigger_save()
        if self._on_overlay_refresh is not None:
            self._on_overlay_refresh()

    def _confirm_reset_today(self) -> None:
        if messagebox.askyesno("重置今日統計", "確定要清除今日的刷圖張數、耗時與死亡統計嗎？"):
            self.reset_today_stats()

    def reset_today_stats(self) -> None:
        self.tracker.reset_today()
        self.refresh_stats_ui()
        if self._on_overlay_refresh is not None:
            self._on_overlay_refresh()

    def _trade_popup_seconds(self) -> int:
        try:
            return max(3, min(30, int(self.trade_popup_seconds_var.get())))
        except (tk.TclError, ValueError):
            return 12

    def apply_to_config(self, cfg: AppConfig) -> AppConfig:
        cfg.endgame_overlay_enabled = bool(self.endgame_overlay_var.get())
        cfg.waystone_check_enabled = bool(self.waystone_enabled_var.get())
        cfg.trade_alert_enabled = bool(self.trade_alert_var.get())
        cfg.trade_alert_sound = bool(self.trade_sound_var.get())
        cfg.trade_popup_seconds = self._trade_popup_seconds()
        return cfg

    def _trigger_save(self) -> None:
        if self._on_save_config is not None:
            self._on_save_config()

    def destroy(self) -> None:
        if self.trade_popup.winfo_exists():
            try:
                self.trade_popup.destroy()
            except tk.TclError:
                pass
        super().destroy()
