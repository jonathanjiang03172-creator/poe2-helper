from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from poe2_helper.campaign_data import (
    ZoneInfo,
    default_zones_path,
    list_act_rewards,
    load_campaign_zones,
    load_progress,
    save_progress,
)
from poe2_helper.config import AppConfig
from poe2_helper.log_watcher import ClientLogWatcher, LogPollResult, ZoneEvent, detect_client_log
from poe2_helper.ui.overlay import (
    CampaignOverlay,
    MAX_OVERLAY_FONT_SIZE,
    MIN_OVERLAY_FONT_SIZE,
    clamp_overlay_font_size,
)
from poe2_helper.win32_overlay import is_poe2_foreground

_ACT_LABELS = [f"第 {i} 章" for i in range(1, 7)]
_POLL_INTERVAL_MS = 400


class CampaignTab(ttk.Frame):
    """Tab 2: Campaign auto cheat sheet controller, overlay settings, and reward checklist."""

    def __init__(
        self,
        parent: tk.Widget,
        cfg: AppConfig,
        progress_path: Path,
        zones_path: Path | None = None,
        client_log_override: Path | None = None,
        on_save_config: Callable[[], None] | None = None,
        start_polling: bool = True,
    ) -> None:
        super().__init__(parent, padding=14)
        self._progress_path = progress_path
        self._on_save_config = on_save_config
        self._poll_after_id: str | None = None
        self._on_log_events: Callable[[LogPollResult], None] | None = None
        self._on_direct_zone: Callable[[ZoneEvent], None] | None = None
        self._endgame_overlay_provider: Callable[[ZoneEvent], tuple[str, str, str, str, bool] | None] | None = None
        self._on_poll_tick: Callable[[], None] | None = None

        self.zones: dict[str, ZoneInfo] = load_campaign_zones(zones_path or default_zones_path())
        self.completed_rewards: set[str] = load_progress(progress_path)
        self.current_event: ZoneEvent | None = None

        initial_log = self._resolve_initial_log(cfg.client_log_path, client_log_override)
        self.client_log_var = tk.StringVar(value=str(initial_log) if initial_log else "")
        self.overlay_visible_var = tk.BooleanVar(value=cfg.overlay_visible)
        self.click_through_var = tk.BooleanVar(value=cfg.overlay_click_through)
        self.overlay_poe_only_var = tk.BooleanVar(value=cfg.overlay_poe_only)
        self.opacity_var = tk.DoubleVar(value=max(0.4, min(1.0, cfg.overlay_opacity)))
        self.opacity_label_var = tk.StringVar(value=f"{int(round(self.opacity_var.get() * 100))}%")
        self.font_size_var = tk.IntVar(value=clamp_overlay_font_size(cfg.overlay_font_size))
        self.current_zone_var = tk.StringVar(value="尚未偵測到地圖（請確認 Client.txt 路徑）")
        self.act_var = tk.StringVar(value=_ACT_LABELS[0])
        self._overlay_pos: tuple[int, int] = (cfg.overlay_x, cfg.overlay_y)
        self._reward_vars: dict[str, tk.BooleanVar] = {}

        self._watcher = ClientLogWatcher(initial_log)
        self.overlay = CampaignOverlay(
            self.winfo_toplevel(),
            x=cfg.overlay_x,
            y=cfg.overlay_y,
            opacity=self.opacity_var.get(),
            visible=cfg.overlay_visible,
            click_through=cfg.overlay_click_through,
            font_size=self.font_size_var.get(),
            on_position_changed=self._on_overlay_moved,
        )
        if cfg.overlay_x != -1:
            self._overlay_pos = self.overlay.current_pos

        self._build_ui()
        self._rebuild_reward_list()

        if start_polling:
            self.start_log_polling()

    def start_log_polling(self) -> None:
        if self._poll_after_id is not None:
            return
        self.sync_overlay_foreground()
        self.poll_once()
        if self.winfo_exists():
            self._poll_after_id = self.after(_POLL_INTERVAL_MS, self._poll_loop)

    def set_endgame_hooks(
        self,
        on_log_events: Callable[[LogPollResult], None] | None = None,
        on_direct_zone: Callable[[ZoneEvent], None] | None = None,
        overlay_provider: Callable[[ZoneEvent], tuple[str, str, str, str, bool] | None] | None = None,
        on_poll_tick: Callable[[], None] | None = None,
    ) -> None:
        self._on_log_events = on_log_events
        self._on_direct_zone = on_direct_zone
        self._endgame_overlay_provider = overlay_provider
        self._on_poll_tick = on_poll_tick
        if self.current_event is not None:
            self._refresh_overlay_for_current()

    @staticmethod
    def _resolve_initial_log(saved_path: str, override: Path | None) -> Path | None:
        if override is not None:
            return override
        if saved_path and Path(saved_path).exists():
            return Path(saved_path)
        return detect_client_log()

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        # --- Client.txt path ---
        log_frame = ttk.LabelFrame(self, text="PoE2 日誌檔案（Client.txt）", padding=10)
        log_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        log_frame.columnconfigure(0, weight=1)

        ttk.Entry(log_frame, textvariable=self.client_log_var).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ttk.Button(log_frame, text="瀏覽", command=self._browse_log).grid(row=0, column=1, padx=(0, 6))
        ttk.Button(log_frame, text="自動偵測", command=self._auto_detect_log).grid(row=0, column=2)

        ttk.Label(log_frame, textvariable=self.current_zone_var, foreground="#1D4ED8").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(6, 0)
        )

        # --- Overlay controls ---
        ov_frame = ttk.LabelFrame(self, text="遊戲角落半透明浮窗設定（需設為無邊框視窗化）", padding=10)
        ov_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        ov_frame.columnconfigure(3, weight=1)

        ttk.Checkbutton(
            ov_frame,
            text="顯示浮窗 (F7)",
            variable=self.overlay_visible_var,
            command=self._on_visible_changed,
        ).grid(row=0, column=0, sticky="w", padx=(0, 12))

        ttk.Checkbutton(
            ov_frame,
            text="鎖定滑鼠點擊穿透 (F8)",
            variable=self.click_through_var,
            command=self._on_click_through_changed,
        ).grid(row=0, column=1, sticky="w", padx=(0, 12))

        ttk.Checkbutton(
            ov_frame,
            text="僅在 PoE2 前景時顯示（切出自動隱藏）",
            variable=self.overlay_poe_only_var,
            command=self._on_poe_only_changed,
        ).grid(row=0, column=2, columnspan=2, sticky="w", padx=(0, 10))

        ttk.Button(ov_frame, text="重設浮窗位置", command=self._reset_overlay_pos).grid(row=0, column=4, sticky="e")

        ttk.Label(ov_frame, text="透明度：").grid(row=1, column=0, sticky="w", pady=(8, 0))
        scale = ttk.Scale(
            ov_frame,
            from_=0.4,
            to=1.0,
            variable=self.opacity_var,
            command=self._on_opacity_changed,
        )
        scale.grid(row=1, column=1, columnspan=2, sticky="ew", pady=(8, 0), padx=(0, 8))
        ttk.Label(ov_frame, textvariable=self.opacity_label_var, width=5).grid(row=1, column=3, sticky="w", pady=(8, 0))

        ttk.Label(ov_frame, text="字體大小：").grid(row=2, column=0, sticky="w", pady=(8, 0))
        font_box = ttk.Frame(ov_frame)
        font_box.grid(row=2, column=1, columnspan=3, sticky="w", pady=(8, 0))
        font_spin = ttk.Spinbox(
            font_box,
            from_=MIN_OVERLAY_FONT_SIZE,
            to=MAX_OVERLAY_FONT_SIZE,
            textvariable=self.font_size_var,
            width=5,
            command=self._on_font_size_changed,
        )
        font_spin.pack(side="left")
        font_spin.bind("<FocusOut>", lambda _e: self._on_font_size_changed())
        font_spin.bind("<Return>", lambda _e: self._on_font_size_changed())
        ttk.Label(font_box, text="pt（預設 12）").pack(side="left", padx=(6, 0))

        # --- Act permanent rewards checklist ---
        chk_frame = ttk.LabelFrame(self, text="章節永久獎勵進度清單（打勾會自動同步浮窗）", padding=10)
        chk_frame.grid(row=2, column=0, sticky="nsew")
        chk_frame.columnconfigure(1, weight=1)
        chk_frame.rowconfigure(1, weight=1)

        ttk.Label(chk_frame, text="檢視章節：").grid(row=0, column=0, sticky="w", pady=(0, 8))
        act_cb = ttk.Combobox(
            chk_frame,
            textvariable=self.act_var,
            values=_ACT_LABELS,
            state="readonly",
            width=12,
        )
        act_cb.grid(row=0, column=1, sticky="w", pady=(0, 8))
        act_cb.bind("<<ComboboxSelected>>", lambda _e: self._rebuild_reward_list())

        ttk.Button(chk_frame, text="重置本角色進度", command=self._confirm_reset_progress).grid(
            row=0, column=2, sticky="e", pady=(0, 8)
        )

        self._rewards_container = ttk.Frame(chk_frame)
        self._rewards_container.grid(row=1, column=0, columnspan=3, sticky="nsew")

    def _selected_act(self) -> int:
        lbl = self.act_var.get()
        if lbl in _ACT_LABELS:
            return _ACT_LABELS.index(lbl) + 1
        return 1

    def _rebuild_reward_list(self) -> None:
        for child in self._rewards_container.winfo_children():
            child.destroy()
        self._reward_vars.clear()

        rewards = list_act_rewards(self.zones, self._selected_act())
        if not rewards:
            ttk.Label(self._rewards_container, text="此章節尚無永久獎勵條目。").pack(anchor="w")
            return

        for z in rewards:
            var = tk.BooleanVar(value=z.reward_id in self.completed_rewards)
            self._reward_vars[z.reward_id] = var
            cb = ttk.Checkbutton(
                self._rewards_container,
                text=f"{z.name_zh} — {z.reward_text}",
                variable=var,
                command=lambda rid=z.reward_id, v=var: self.toggle_reward(rid, bool(v.get())),
            )
            cb.pack(anchor="w", pady=2)

    def _browse_log(self) -> None:
        chosen = filedialog.askopenfilename(
            title="選擇 PoE2 的 Client.txt",
            filetypes=[("PoE2 Log", "Client.txt"), ("Text Files", "*.txt"), ("All Files", "*.*")],
        )
        if chosen:
            self.client_log_var.set(chosen)
            self._watcher.set_path(Path(chosen))
            self.poll_once()
            self._trigger_save()

    def _auto_detect_log(self) -> None:
        detected = detect_client_log()
        if detected is None:
            self.current_zone_var.set("找不到 Client.txt，請手動按「瀏覽」指定遊戲安裝目錄下的 logs\\Client.txt")
            return
        self.client_log_var.set(str(detected))
        self._watcher.set_path(detected)
        self.poll_once()
        self._trigger_save()

    def _on_visible_changed(self) -> None:
        self.overlay.set_visible(bool(self.overlay_visible_var.get()))
        self._trigger_save()

    def _on_click_through_changed(self) -> None:
        self.overlay.set_click_through(bool(self.click_through_var.get()))
        self._trigger_save()

    def _on_poe_only_changed(self) -> None:
        self.sync_overlay_foreground()
        self._trigger_save()

    def sync_overlay_foreground(self, foreground: bool | None = None) -> None:
        if not self.overlay_poe_only_var.get():
            self.overlay.set_auto_hidden(False)
            return
        is_fg = is_poe2_foreground() if foreground is None else bool(foreground)
        self.overlay.set_auto_hidden(not is_fg)

    def _on_opacity_changed(self, _val=None) -> None:
        alpha = round(float(self.opacity_var.get()), 2)
        self.opacity_label_var.set(f"{int(round(alpha * 100))}%")
        self.overlay.set_opacity(alpha)

    def _on_font_size_changed(self, _val=None) -> None:
        try:
            raw = int(self.font_size_var.get())
        except (tk.TclError, ValueError):
            raw = self.overlay.font_size
        clamped = clamp_overlay_font_size(raw)
        self.font_size_var.set(clamped)
        self.overlay.set_font_size(clamped)
        self._trigger_save()

    def _on_overlay_moved(self, x: int, y: int) -> None:
        self._overlay_pos = (x, y)
        self._trigger_save()

    def _reset_overlay_pos(self) -> None:
        self._overlay_pos = self.overlay.reset_position()
        self._trigger_save()

    def toggle_overlay_visible(self) -> None:
        self.overlay_visible_var.set(not bool(self.overlay_visible_var.get()))
        self._on_visible_changed()

    def toggle_click_through(self) -> None:
        self.click_through_var.set(not bool(self.click_through_var.get()))
        self._on_click_through_changed()

    def toggle_reward(self, reward_id: str, done: bool) -> None:
        if done:
            self.completed_rewards.add(reward_id)
        else:
            self.completed_rewards.discard(reward_id)
        if reward_id in self._reward_vars:
            self._reward_vars[reward_id].set(done)
        save_progress(self._progress_path, self.completed_rewards)
        if self.current_event is not None:
            self._refresh_overlay_for_current()

    def _confirm_reset_progress(self) -> None:
        if messagebox.askyesno("重置進度", "確定要清除所有章節的永久獎勵打勾紀錄嗎？（適合開新角色時使用）"):
            self.reset_progress()

    def reset_progress(self) -> None:
        self.completed_rewards.clear()
        save_progress(self._progress_path, self.completed_rewards)
        self._rebuild_reward_list()
        if self.current_event is not None:
            self._refresh_overlay_for_current()

    def apply_zone_event(self, event: ZoneEvent, notify_endgame: bool = True) -> None:
        self.current_event = event
        if notify_endgame and self._on_direct_zone is not None:
            self._on_direct_zone(event)
        info = self.zones.get(event.area_id)
        if info is not None:
            self.current_zone_var.set(f"目前偵測：[A{info.act}] {info.name_zh}（{event.area_id}, lv{event.area_level}）")
            if 1 <= info.act <= 6:
                act_lbl = _ACT_LABELS[info.act - 1]
                if self.act_var.get() != act_lbl:
                    self.act_var.set(act_lbl)
                    self._rebuild_reward_list()
        else:
            self.current_zone_var.set(f"目前偵測：{event.area_id}（lv{event.area_level}）")
        self._refresh_overlay_for_current()

    def _refresh_overlay_for_current(self) -> None:
        if self.current_event is None:
            return
        if self._endgame_overlay_provider is not None:
            payload = self._endgame_overlay_provider(self.current_event)
            if payload is not None:
                self.overlay.show_endgame_stats(*payload)
                return
        info = self.zones.get(self.current_event.area_id)
        self.overlay.show_zone(self.current_event, info, self.completed_rewards)

    def refresh_overlay(self) -> None:
        self._refresh_overlay_for_current()

    def poll_once(self) -> ZoneEvent | None:
        raw_path = self.client_log_var.get().strip()
        wanted = Path(raw_path) if raw_path else None
        if wanted != self._watcher.log_path:
            self._watcher.set_path(wanted)
        res = self._watcher.poll_events()
        if self._on_log_events is not None and (res.zone_events or res.whispers or res.deaths):
            self._on_log_events(res)
        latest = res.zone_events[-1] if res.zone_events else None
        if latest is not None:
            self.apply_zone_event(latest, notify_endgame=False)
        elif res.deaths or res.whispers:
            self._refresh_overlay_for_current()
        return latest

    def _poll_loop(self) -> None:
        self._poll_after_id = None
        if not self.winfo_exists():
            return
        self.sync_overlay_foreground()
        self.poll_once()
        if self._on_poll_tick is not None:
            self._on_poll_tick()
            if self.current_event is not None and self._endgame_overlay_provider is not None:
                payload = self._endgame_overlay_provider(self.current_event)
                if payload is not None:
                    self.overlay.show_endgame_stats(*payload)
        if self.winfo_exists():
            self._poll_after_id = self.after(_POLL_INTERVAL_MS, self._poll_loop)

    def apply_to_config(self, cfg: AppConfig) -> AppConfig:
        cfg.client_log_path = self.client_log_var.get().strip()
        cfg.overlay_visible = bool(self.overlay_visible_var.get())
        cfg.overlay_click_through = bool(self.click_through_var.get())
        cfg.overlay_poe_only = bool(self.overlay_poe_only_var.get())
        cfg.overlay_opacity = round(float(self.opacity_var.get()), 2)
        try:
            font_size = int(self.font_size_var.get())
        except (tk.TclError, ValueError):
            font_size = self.overlay.font_size
        cfg.overlay_font_size = clamp_overlay_font_size(font_size)
        cfg.overlay_x = int(self._overlay_pos[0])
        cfg.overlay_y = int(self._overlay_pos[1])
        return cfg

    def _trigger_save(self) -> None:
        if self._on_save_config is not None:
            self._on_save_config()

    def destroy(self) -> None:
        if self._poll_after_id is not None:
            try:
                self.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None
        if self.overlay.winfo_exists():
            try:
                self.overlay.destroy()
            except tk.TclError:
                pass
        super().destroy()
