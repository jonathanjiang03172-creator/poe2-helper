from pathlib import Path
import tkinter as tk
from tkinter import ttk
from typing import Callable

from poe2_helper.affix_scorer import (
    AffixRule,
    AffixSettings,
    BuildProfile,
    EvaluationResult,
    default_profiles_path,
    effective_weights,
    evaluate_item,
    load_affix_catalog,
    load_affix_settings,
    save_affix_settings,
)
from poe2_helper.config import AppConfig
from poe2_helper.item_parser import ParsedItem, is_poe2_item_text, parse_item_text
from poe2_helper.ui.item_popup import ItemPopup
from poe2_helper.waystone_checker import WaystoneEvaluation
from poe2_helper.win32_overlay import is_poe2_foreground

_WEIGHT_LABELS = ["忽略 (0)", "實用 (+1)", "核心 (+2)"]
_POPUP_MODES = [("cursor", "游標旁"), ("corner", "固定右側")]
_POLL_MS = 250


class AffixTab(ttk.Frame):
    """Tab 3: Clipboard-driven PoE2 item DPS + personal build affix quick-filter."""

    def __init__(
        self,
        parent: tk.Widget,
        cfg: AppConfig,
        settings_path: Path,
        profiles_path: Path | None = None,
        on_save_config: Callable[[], None] | None = None,
        start_polling: bool = True,
    ) -> None:
        super().__init__(parent, padding=14)
        self._settings_path = settings_path
        self._on_save_config = on_save_config
        self._poll_after_id: str | None = None
        self._last_clipboard: str = ""
        self._waystone_evaluator: Callable[[ParsedItem], WaystoneEvaluation | None] | None = None

        self.rules: dict[str, AffixRule]
        self.profiles: dict[str, BuildProfile]
        self.rules, self.profiles = load_affix_catalog(profiles_path or default_profiles_path())

        self._class_ids: list[str] = []
        self._class_labels: list[str] = []
        self._class_profile_ids: dict[str, list[str]] = {}
        for pid, prof in self.profiles.items():
            cid = prof.class_id
            if cid not in self._class_profile_ids:
                self._class_ids.append(cid)
                self._class_labels.append(prof.class_label)
                self._class_profile_ids[cid] = []
            self._class_profile_ids[cid].append(pid)

        settings_existed = settings_path.exists()
        self.settings: AffixSettings = load_affix_settings(settings_path)
        if not settings_existed and cfg.class_id in self._class_profile_ids:
            first_pid = self._class_profile_ids[cfg.class_id][0]
            first_prof = self.profiles[first_pid]
            self.settings.profile_id = first_pid
            self.settings.keep_threshold = first_prof.keep_threshold
            self.settings.consider_threshold = first_prof.consider_threshold
        if self.settings.profile_id not in self.profiles and self.profiles:
            self.settings.profile_id = next(iter(self.profiles))

        self._profile_ids = list(self.profiles.keys())
        self._profile_labels = [self.profiles[pid].label for pid in self._profile_ids]
        self._mode_keys = [k for k, _ in _POPUP_MODES]
        self._mode_labels = [lbl for _, lbl in _POPUP_MODES]

        mode_key = cfg.affix_popup_mode if cfg.affix_popup_mode in self._mode_keys else "cursor"
        self.watch_enabled_var = tk.BooleanVar(value=cfg.affix_watch_enabled)
        self.poe_only_var = tk.BooleanVar(value=cfg.affix_poe_only)
        self.popup_mode_label_var = tk.StringVar(value=self._mode_labels[self._mode_keys.index(mode_key)])
        self.popup_seconds_var = tk.IntVar(value=max(2, min(15, int(cfg.affix_popup_seconds))))

        cur_prof = self._current_profile()
        cur_cid = cur_prof.class_id if cur_prof else (self._class_ids[0] if self._class_ids else "")
        self._current_class_profile_ids: list[str] = list(self._class_profile_ids.get(cur_cid, []))
        self._current_class_profile_labels: list[str] = [
            self._profile_display_label(self.profiles[pid]) for pid in self._current_class_profile_ids
        ]
        self.class_label_var = tk.StringVar(value=cur_prof.class_label if cur_prof else "")
        self.profile_label_var = tk.StringVar(value=self._profile_display_label(cur_prof) if cur_prof else "")
        self.keep_threshold_var = tk.IntVar(value=self.settings.keep_threshold)
        self.consider_threshold_var = tk.IntVar(value=self.settings.consider_threshold)
        self.summary_var = tk.StringVar(value="在遊戲中對裝備按 Ctrl+C（或 Ctrl+Alt+C）即可自動彈出評分小卡。")
        self._rule_weight_vars: dict[str, tk.StringVar] = {}

        self.popup = ItemPopup(self.winfo_toplevel())
        self._build_ui()
        self._sync_rule_controls()

        self._last_clipboard = self._read_clipboard_safe()
        if start_polling:
            self._poll_after_id = self.after(_POLL_MS, self._poll_clipboard)

    @staticmethod
    def _profile_display_label(prof: BuildProfile) -> str:
        return prof.build_label or prof.label

    def _current_profile(self) -> BuildProfile | None:
        if self.settings.profile_id in self.profiles:
            return self.profiles[self.settings.profile_id]
        return next(iter(self.profiles.values()), None)

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        # --- Watch & Popup controls ---
        top_frame = ttk.LabelFrame(self, text="剪貼簿自動快篩設定（Ctrl+C / Ctrl+Alt+C）", padding=10)
        top_frame.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        ttk.Checkbutton(
            top_frame,
            text="啟用 Ctrl+C 自動彈出評分",
            variable=self.watch_enabled_var,
            command=self._trigger_config_save,
        ).grid(row=0, column=0, sticky="w", padx=(0, 14))

        ttk.Checkbutton(
            top_frame,
            text="僅在 PoE2 視窗前景時彈出",
            variable=self.poe_only_var,
            command=self._trigger_config_save,
        ).grid(row=0, column=1, sticky="w", padx=(0, 14))

        ttk.Label(top_frame, text="顯示位置：").grid(row=0, column=2, sticky="w")
        mode_cb = ttk.Combobox(
            top_frame,
            textvariable=self.popup_mode_label_var,
            values=self._mode_labels,
            state="readonly",
            width=9,
        )
        mode_cb.grid(row=0, column=3, sticky="w", padx=(0, 12))
        mode_cb.bind("<<ComboboxSelected>>", lambda _e: self._trigger_config_save())

        ttk.Label(top_frame, text="秒數：").grid(row=0, column=4, sticky="w")
        sec_spin = ttk.Spinbox(
            top_frame,
            from_=2,
            to=15,
            textvariable=self.popup_seconds_var,
            width=4,
            command=self._trigger_config_save,
        )
        sec_spin.grid(row=0, column=5, sticky="w")
        sec_spin.bind("<FocusOut>", lambda _e: self._trigger_config_save())
        sec_spin.bind("<Return>", lambda _e: self._trigger_config_save())

        # --- Class, Profile & thresholds ---
        prof_frame = ttk.LabelFrame(self, text="職業流派與留／拆門檻", padding=10)
        prof_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        prof_frame.columnconfigure(1, weight=1)
        prof_frame.columnconfigure(3, weight=1)

        ttk.Label(prof_frame, text="遊玩職業：").grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.class_cb = ttk.Combobox(
            prof_frame,
            textvariable=self.class_label_var,
            values=self._class_labels,
            state="readonly",
            width=18,
        )
        self.class_cb.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=(0, 6))
        self.class_cb.bind("<<ComboboxSelected>>", self._on_class_changed)

        ttk.Label(prof_frame, text="流派方案：").grid(row=0, column=2, sticky="w", pady=(0, 6))
        self.prof_cb = ttk.Combobox(
            prof_frame,
            textvariable=self.profile_label_var,
            values=self._current_class_profile_labels,
            state="readonly",
            width=24,
        )
        self.prof_cb.grid(row=0, column=3, sticky="ew", pady=(0, 6))
        self.prof_cb.bind("<<ComboboxSelected>>", self._on_profile_changed)

        ttk.Label(prof_frame, text="判定門檻：").grid(row=1, column=0, sticky="w")
        thresh_bar = ttk.Frame(prof_frame)
        thresh_bar.grid(row=1, column=1, columnspan=3, sticky="ew")
        thresh_bar.columnconfigure(4, weight=1)

        ttk.Label(thresh_bar, text="留 ≥").grid(row=0, column=0, sticky="w")
        keep_spin = ttk.Spinbox(
            thresh_bar,
            from_=1,
            to=12,
            textvariable=self.keep_threshold_var,
            width=4,
            command=self._on_threshold_changed,
        )
        keep_spin.grid(row=0, column=1, sticky="w", padx=(4, 14))
        keep_spin.bind("<FocusOut>", lambda _e: self._on_threshold_changed())
        keep_spin.bind("<Return>", lambda _e: self._on_threshold_changed())

        ttk.Label(thresh_bar, text="考慮 ≥").grid(row=0, column=2, sticky="w")
        consider_spin = ttk.Spinbox(
            thresh_bar,
            from_=1,
            to=10,
            textvariable=self.consider_threshold_var,
            width=4,
            command=self._on_threshold_changed,
        )
        consider_spin.grid(row=0, column=3, sticky="w", padx=(4, 12))
        consider_spin.bind("<FocusOut>", lambda _e: self._on_threshold_changed())
        consider_spin.bind("<Return>", lambda _e: self._on_threshold_changed())

        ttk.Button(thresh_bar, text="重設預設", command=self._reset_profile_defaults).grid(row=0, column=4, sticky="e")

        # --- Rule weights 2-column grid ---
        rules_frame = ttk.LabelFrame(self, text="詞綴權重微調（依裝備部位自動套用）", padding=8)
        rules_frame.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        rules_frame.columnconfigure(1, weight=1)
        rules_frame.columnconfigure(3, weight=1)

        for idx, rule in enumerate(self.rules.values()):
            row = idx // 2
            col = (idx % 2) * 2
            ttk.Label(rules_frame, text=rule.label).grid(row=row, column=col, sticky="w", padx=(4, 6), pady=2)
            var = tk.StringVar(value=_WEIGHT_LABELS[0])
            self._rule_weight_vars[rule.rule_id] = var
            cb = ttk.Combobox(
                rules_frame,
                textvariable=var,
                values=_WEIGHT_LABELS,
                state="readonly",
                width=9,
            )
            cb.grid(row=row, column=col + 1, sticky="w", padx=(0, 16), pady=2)
            cb.bind(
                "<<ComboboxSelected>>",
                lambda _e, rid=rule.rule_id, v=var: self._on_rule_weight_selected(rid, v.get()),
            )

        # --- Latest parsed summary ---
        res_frame = ttk.LabelFrame(self, text="最近一次解析結果", padding=8)
        res_frame.grid(row=3, column=0, sticky="ew")
        res_frame.columnconfigure(0, weight=1)

        ttk.Label(res_frame, textvariable=self.summary_var, wraplength=480).grid(
            row=0, column=0, sticky="w", padx=(0, 10)
        )
        ttk.Button(res_frame, text="從剪貼簿立即測試", command=self.test_from_clipboard).grid(
            row=0, column=1, sticky="e"
        )

    def _sync_rule_controls(self) -> None:
        prof = self._current_profile()
        weights = effective_weights(prof, self.settings.weight_overrides) if prof else {}
        for rid, var in self._rule_weight_vars.items():
            w = max(0, min(2, int(weights.get(rid, 0))))
            var.set(_WEIGHT_LABELS[w])

    def _refresh_profile_choices_for_class(self, class_id: str) -> None:
        self._current_class_profile_ids = list(self._class_profile_ids.get(class_id, []))
        self._current_class_profile_labels = [
            self._profile_display_label(self.profiles[pid]) for pid in self._current_class_profile_ids
        ]
        self.prof_cb.configure(values=self._current_class_profile_labels)

    def _apply_profile(self, pid: str, save: bool = True) -> None:
        if pid not in self.profiles:
            return
        prof = self.profiles[pid]
        self._refresh_profile_choices_for_class(prof.class_id)
        self.class_label_var.set(prof.class_label)
        self.profile_label_var.set(self._profile_display_label(prof))
        self.settings.profile_id = pid
        self.settings.keep_threshold = prof.keep_threshold
        self.settings.consider_threshold = prof.consider_threshold
        self.settings.weight_overrides.clear()
        self.keep_threshold_var.set(prof.keep_threshold)
        self.consider_threshold_var.set(prof.consider_threshold)
        self._sync_rule_controls()
        if save:
            save_affix_settings(self._settings_path, self.settings)

    def select_class(self, class_id: str) -> None:
        pids = self._class_profile_ids.get(class_id)
        if not pids:
            return
        self._apply_profile(pids[0], save=True)

    def select_profile(self, profile_id: str) -> None:
        self._apply_profile(profile_id, save=True)

    def _on_class_changed(self, _event=None) -> None:
        lbl = self.class_label_var.get()
        if lbl not in self._class_labels:
            return
        cid = self._class_ids[self._class_labels.index(lbl)]
        self.select_class(cid)

    def _on_profile_changed(self, _event=None) -> None:
        lbl = self.profile_label_var.get()
        if lbl in self._current_class_profile_labels:
            pid = self._current_class_profile_ids[self._current_class_profile_labels.index(lbl)]
            self._apply_profile(pid, save=True)
            return
        if lbl in self._profile_labels:
            pid = self._profile_ids[self._profile_labels.index(lbl)]
            self._apply_profile(pid, save=True)

    def _on_threshold_changed(self) -> None:
        try:
            keep = max(1, int(self.keep_threshold_var.get()))
            consider = max(1, min(keep, int(self.consider_threshold_var.get())))
        except (tk.TclError, ValueError):
            return
        self.keep_threshold_var.set(keep)
        self.consider_threshold_var.set(consider)
        self.settings.keep_threshold = keep
        self.settings.consider_threshold = consider
        save_affix_settings(self._settings_path, self.settings)

    def _on_rule_weight_selected(self, rule_id: str, label: str) -> None:
        if label in _WEIGHT_LABELS:
            self.set_rule_weight(rule_id, _WEIGHT_LABELS.index(label))

    def set_rule_weight(self, rule_id: str, weight: int) -> None:
        w = max(0, min(2, int(weight)))
        self.settings.weight_overrides[rule_id] = w
        if rule_id in self._rule_weight_vars:
            self._rule_weight_vars[rule_id].set(_WEIGHT_LABELS[w])
        save_affix_settings(self._settings_path, self.settings)

    def _reset_profile_defaults(self) -> None:
        prof = self._current_profile()
        if not prof:
            return
        self.settings.keep_threshold = prof.keep_threshold
        self.settings.consider_threshold = prof.consider_threshold
        self.settings.weight_overrides.clear()
        self.keep_threshold_var.set(prof.keep_threshold)
        self.consider_threshold_var.set(prof.consider_threshold)
        self._sync_rule_controls()
        save_affix_settings(self._settings_path, self.settings)

    def _selected_popup_mode(self) -> str:
        lbl = self.popup_mode_label_var.get()
        if lbl in self._mode_labels:
            return self._mode_keys[self._mode_labels.index(lbl)]
        return "cursor"

    def _popup_seconds(self) -> int:
        try:
            return max(2, min(15, int(self.popup_seconds_var.get())))
        except (tk.TclError, ValueError):
            return 6

    def set_waystone_evaluator(
        self, evaluator: Callable[[ParsedItem], WaystoneEvaluation | None] | None
    ) -> None:
        self._waystone_evaluator = evaluator

    def show_waystone_popup(self, res: WaystoneEvaluation) -> None:
        self.popup.show_waystone_result(
            res,
            mode=self._selected_popup_mode(),
            duration_seconds=self._popup_seconds(),
        )

    def evaluate_text(self, text: str, show_popup: bool = True) -> EvaluationResult | WaystoneEvaluation | None:
        item = parse_item_text(text)
        if item is None:
            return None
        if item.slot_group == "waystone" and self._waystone_evaluator is not None:
            ws_res = self._waystone_evaluator(item)
            if ws_res is not None:
                hits = [h.label for h in (ws_res.danger_hits + ws_res.caution_hits)]
                hit_summary = "、".join(hits[:3]) if hits else "無命中禁詞"
                tier_tag = f"T{item.waystone_tier}" if item.waystone_tier else item.item_class
                self.summary_var.set(f"[{ws_res.verdict_label}] {item.name}（{tier_tag}）｜ {hit_summary}")
                if show_popup:
                    self.show_waystone_popup(ws_res)
                return ws_res

        prof = self._current_profile()
        weights = effective_weights(prof, self.settings.weight_overrides) if prof else {}
        res = evaluate_item(
            item,
            self.rules,
            weights,
            keep_threshold=self.settings.keep_threshold,
            consider_threshold=self.settings.consider_threshold,
        )

        dps_part = f" ｜ 總DPS {item.total_dps:.1f} (物 {item.phys_dps:.1f} / 元 {item.ele_dps:.1f})" if item.total_dps > 0 else ""
        hit_summary = "、".join(m.mod_text for m in res.matches[:3]) if res.matches else "無命中"
        self.summary_var.set(
            f"[{res.verdict_label}] {item.name}（{item.item_class}）{dps_part} ｜ {res.score}分：{hit_summary}"
        )

        if show_popup and res.verdict != "skip":
            self.popup.show_result(
                res,
                mode=self._selected_popup_mode(),
                duration_seconds=self._popup_seconds(),
            )
        return res

    def _read_clipboard_safe(self) -> str:
        try:
            return str(self.clipboard_get())
        except tk.TclError:
            return ""

    def test_from_clipboard(self) -> None:
        text = self._read_clipboard_safe()
        if not is_poe2_item_text(text):
            self.summary_var.set("目前剪貼簿內容不是 PoE2 裝備文字（請先在遊戲對裝備按 Ctrl+C）。")
            return
        self._last_clipboard = text
        res = self.evaluate_text(text, show_popup=True)
        if isinstance(res, EvaluationResult) and res.verdict == "skip":
            self.popup.show_result(res, mode=self._selected_popup_mode(), duration_seconds=self._popup_seconds())

    def _poll_clipboard(self) -> None:
        self._poll_after_id = None
        if not self.winfo_exists():
            return
        if self.watch_enabled_var.get():
            text = self._read_clipboard_safe()
            if text and text != self._last_clipboard:
                self._last_clipboard = text
                if is_poe2_item_text(text):
                    if (not self.poe_only_var.get()) or is_poe2_foreground():
                        self.evaluate_text(text, show_popup=True)
        if self.winfo_exists():
            self._poll_after_id = self.after(_POLL_MS, self._poll_clipboard)

    def apply_to_config(self, cfg: AppConfig) -> AppConfig:
        cfg.affix_watch_enabled = bool(self.watch_enabled_var.get())
        cfg.affix_poe_only = bool(self.poe_only_var.get())
        cfg.affix_popup_mode = self._selected_popup_mode()
        cfg.affix_popup_seconds = self._popup_seconds()
        return cfg

    def _trigger_config_save(self) -> None:
        if self._on_save_config is not None:
            self._on_save_config()

    def destroy(self) -> None:
        if self._poll_after_id is not None:
            try:
                self.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None
        if self.popup.winfo_exists():
            try:
                self.popup.destroy()
            except tk.TclError:
                pass
        super().destroy()
