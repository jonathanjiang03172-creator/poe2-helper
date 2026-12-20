import os
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from poe2_helper.config import (
    ACTIVE_FILTER_FILENAME,
    AppConfig,
    save_config,
)
from poe2_helper.filter_builder import (
    CLASS_PRESETS,
    DEFENSE_LABELS,
    compose_filter,
    resolve_weapon_selection,
    summarize_weapon_selection,
    write_active_filter,
)
from poe2_helper.neversink import (
    STRICTNESS_LEVELS,
    download_strictness,
    fetch_latest_version,
    get_cached_filter,
)


class FilterTab(ttk.Frame):
    """Tab 1: NeverSink auto-updater + class/leveling highlight builder."""

    def __init__(
        self,
        parent: tk.Widget,
        cfg: AppConfig,
        config_path: Path,
        cache_dir: Path,
        auto_check: bool = True,
        on_save_config=None,
    ) -> None:
        super().__init__(parent, padding=14)
        self._config_path = config_path
        self._cache_dir = cache_dir
        self._on_save_config = on_save_config
        self._latest_version = ""
        self._busy = False
        self._ui_queue: queue.Queue = queue.Queue()
        self._drain_after_id: str | None = None

        self._class_ids = list(CLASS_PRESETS.keys())
        self._class_labels = [CLASS_PRESETS[cid]["label"] for cid in self._class_ids]
        self._strictness_keys = [k for k, _, _ in STRICTNESS_LEVELS]
        self._strictness_labels = [lbl for _, lbl, _ in STRICTNESS_LEVELS]

        class_id, preset, selected_weapons, focus_key, _, _ = resolve_weapon_selection(cfg)
        strictness = cfg.strictness if cfg.strictness in self._strictness_keys else self._strictness_keys[0]

        self.class_label_var = tk.StringVar(value=preset["label"])
        self.strictness_label_var = tk.StringVar(
            value=self._strictness_labels[self._strictness_keys.index(strictness)]
        )
        self.weapon_focus_var = tk.StringVar(value=focus_key)
        self.weapon_option_vars: dict[str, tk.BooleanVar] = {}
        self._focus_controls: list[ttk.Widget] = []
        self._weapon_summary_var = tk.StringVar(value="")
        self.highlight_defense_var = tk.BooleanVar(value=cfg.highlight_defense)
        self.highlight_boots_var = tk.BooleanVar(value=cfg.highlight_boots)
        self.output_dir_var = tk.StringVar(value=cfg.output_dir)

        _, cached_ver = get_cached_filter(strictness, self._cache_dir)
        self.local_ver_var = tk.StringVar(value=cached_ver or "尚未下載")
        self.remote_ver_var = tk.StringVar(value="尚未檢查")
        self.status_var = tk.StringVar(value="就緒（套用後請在遊戲設定按「重新載入」）")
        self.defense_cb_text = tk.StringVar(value=DEFENSE_LABELS.get(preset["defense"], "防具高亮"))

        self._build_ui()
        self._rebuild_weapon_options(class_id, selected_weapons)
        self._drain_after_id = self.after(30, self._drain_ui_queue)

        if auto_check:
            self.after(200, self.check_updates_async)

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)

        # --- Version bar ---
        ver_frame = ttk.LabelFrame(self, text="NeverSink 官方 PoE2 底層版本", padding=10)
        ver_frame.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ver_frame.columnconfigure(3, weight=1)

        ttk.Label(ver_frame, text="本機快取：").grid(row=0, column=0, sticky="w")
        ttk.Label(ver_frame, textvariable=self.local_ver_var, font=("Microsoft JhengHei UI", 9, "bold")).grid(
            row=0, column=1, sticky="w", padx=(0, 18)
        )
        ttk.Label(ver_frame, text="GitHub 最新：").grid(row=0, column=2, sticky="w")
        ttk.Label(ver_frame, textvariable=self.remote_ver_var, font=("Microsoft JhengHei UI", 9, "bold")).grid(
            row=0, column=3, sticky="w"
        )
        self.update_btn = ttk.Button(ver_frame, text="檢查並更新底層", command=self.update_and_download_async)
        self.update_btn.grid(row=0, column=4, sticky="e")

        # --- Class & Strictness ---
        profile_frame = ttk.LabelFrame(self, text="職業與拓荒／刷圖設定", padding=10)
        profile_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        profile_frame.columnconfigure(1, weight=1)
        profile_frame.columnconfigure(3, weight=1)

        ttk.Label(profile_frame, text="遊玩職業：").grid(row=0, column=0, sticky="w", pady=(0, 8))
        self.class_cb = ttk.Combobox(
            profile_frame,
            textvariable=self.class_label_var,
            values=self._class_labels,
            state="readonly",
            width=20,
        )
        self.class_cb.grid(row=0, column=1, sticky="ew", padx=(0, 16), pady=(0, 8))
        self.class_cb.bind("<<ComboboxSelected>>", self._on_class_changed)

        ttk.Label(profile_frame, text="嚴格度：").grid(row=0, column=2, sticky="w", pady=(0, 8))
        self.strict_cb = ttk.Combobox(
            profile_frame,
            textvariable=self.strictness_label_var,
            values=self._strictness_labels,
            state="readonly",
            width=26,
        )
        self.strict_cb.grid(row=0, column=3, sticky="ew", pady=(0, 8))
        self.strict_cb.bind("<<ComboboxSelected>>", self._on_strictness_changed)

        ttk.Label(profile_frame, text="武器高亮方向：").grid(row=1, column=0, sticky="nw", pady=(4, 0))
        self._focus_container = ttk.Frame(profile_frame)
        self._focus_container.grid(row=1, column=1, columnspan=3, sticky="ew", pady=(2, 6))

        ttk.Separator(profile_frame, orient="horizontal").grid(
            row=2, column=0, columnspan=4, sticky="ew", pady=6
        )

        self.defense_cb = ttk.Checkbutton(
            profile_frame,
            textvariable=self.defense_cb_text,
            variable=self.highlight_defense_var,
        )
        self.defense_cb.grid(row=3, column=0, columnspan=4, sticky="w", pady=2)

        self.boots_cb = ttk.Checkbutton(
            profile_frame,
            text="拓荒跑速鞋提示（AreaLevel <= 65 魔法／稀有鞋子黃框提醒）",
            variable=self.highlight_boots_var,
        )
        self.boots_cb.grid(row=4, column=0, columnspan=4, sticky="w", pady=2)

        # --- Output path ---
        out_frame = ttk.LabelFrame(self, text="輸出檔案位置", padding=10)
        out_frame.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        out_frame.columnconfigure(0, weight=1)

        self.out_entry = ttk.Entry(out_frame, textvariable=self.output_dir_var)
        self.out_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ttk.Button(out_frame, text="變更資料夾", command=self._browse_dir).grid(row=0, column=1, padx=(0, 6))
        ttk.Button(out_frame, text="開啟資料夾", command=self._open_dir).grid(row=0, column=2)

        ttk.Label(
            out_frame,
            text=f"固定輸出檔名：{ACTIVE_FILTER_FILENAME}（遊戲內選一次後，未來只需按重新載入）",
            foreground="#555555",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        # --- Action bar ---
        action_frame = ttk.Frame(self)
        action_frame.grid(row=3, column=0, sticky="ew")
        action_frame.columnconfigure(1, weight=1)

        self.apply_btn = ttk.Button(
            action_frame,
            text="套用並產生過濾器",
            command=self.apply_async,
        )
        self.apply_btn.grid(row=0, column=0, sticky="w", ipadx=10, ipady=4)

        ttk.Label(action_frame, textvariable=self.status_var, wraplength=420).grid(
            row=0, column=1, sticky="w", padx=(14, 0)
        )

    def _drain_ui_queue(self) -> None:
        self._drain_after_id = None
        if not self.winfo_exists():
            return
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            fn()
        if self.winfo_exists():
            self._drain_after_id = self.after(30, self._drain_ui_queue)

    def destroy(self) -> None:
        if self._drain_after_id is not None:
            try:
                self.after_cancel(self._drain_after_id)
            except tk.TclError:
                pass
            self._drain_after_id = None
        super().destroy()

    def _post_ui(self, fn) -> None:
        # Thread-safe: worker threads only push callables; never touch Tk directly.
        self._ui_queue.put(fn)

    def _selected_class_id(self) -> str:
        lbl = self.class_label_var.get()
        if lbl in self._class_labels:
            return self._class_ids[self._class_labels.index(lbl)]
        return "shadow"

    def _selected_strictness(self) -> str:
        lbl = self.strictness_label_var.get()
        if lbl in self._strictness_labels:
            return self._strictness_keys[self._strictness_labels.index(lbl)]
        return "0-SOFT"

    def _selected_weapon_ids(self) -> list[str]:
        return [oid for oid, var in self.weapon_option_vars.items() if var.get()]

    def _update_weapon_summary(self) -> None:
        class_id = self._selected_class_id()
        selected_ids = self._selected_weapon_ids()
        focus_key, summary_label, weapon_classes = summarize_weapon_selection(class_id, selected_ids)
        self.weapon_focus_var.set(focus_key)
        if weapon_classes:
            cls_list = " / ".join(weapon_classes)
            self._weapon_summary_var.set(f"目前高亮：{summary_label}（{cls_list}）")
        else:
            self._weapon_summary_var.set("目前高亮：不額外高亮武器（純 NeverSink）")

    def _on_weapon_options_changed(self) -> None:
        self._update_weapon_summary()

    def _select_default_weapons(self) -> None:
        preset = CLASS_PRESETS[self._selected_class_id()]
        defaults = set(preset["default_weapons"])
        for oid, var in self.weapon_option_vars.items():
            var.set(oid in defaults)
        self._update_weapon_summary()

    def _select_all_weapons(self) -> None:
        for var in self.weapon_option_vars.values():
            var.set(True)
        self._update_weapon_summary()

    def _clear_all_weapons(self) -> None:
        for var in self.weapon_option_vars.values():
            var.set(False)
        self._update_weapon_summary()

    def _rebuild_weapon_options(
        self,
        class_id: str,
        selected_weapons: list[str] | None = None,
    ) -> None:
        for child in self._focus_container.winfo_children():
            child.destroy()

        preset = CLASS_PRESETS[class_id]
        options = preset["weapon_options"]
        if selected_weapons is None:
            active_set = set(preset["default_weapons"])
        else:
            active_set = set(selected_weapons)

        self.weapon_option_vars = {}
        self._focus_controls = []
        self.defense_cb_text.set(DEFENSE_LABELS.get(preset["defense"], "防具高亮"))

        checks_frame = ttk.Frame(self._focus_container)
        checks_frame.grid(row=0, column=0, sticky="ew")
        cols = 3
        for idx, (oid, label, _) in enumerate(options):
            var = tk.BooleanVar(value=oid in active_set)
            self.weapon_option_vars[oid] = var
            cb = ttk.Checkbutton(
                checks_frame,
                text=label,
                variable=var,
                command=self._on_weapon_options_changed,
            )
            cb.grid(row=idx // cols, column=idx % cols, sticky="w", padx=(0, 18), pady=2)
            self._focus_controls.append(cb)

        actions_frame = ttk.Frame(self._focus_container)
        actions_frame.grid(row=1, column=0, sticky="w", pady=(4, 2))
        btn_default = ttk.Button(actions_frame, text="套用職業預設", command=self._select_default_weapons)
        btn_all = ttk.Button(actions_frame, text="全選", command=self._select_all_weapons)
        btn_none = ttk.Button(actions_frame, text="全不選", command=self._clear_all_weapons)
        btn_default.grid(row=0, column=0, padx=(0, 6))
        btn_all.grid(row=0, column=1, padx=(0, 6))
        btn_none.grid(row=0, column=2)
        self._focus_controls.extend([btn_default, btn_all, btn_none])

        ttk.Label(
            self._focus_container,
            textvariable=self._weapon_summary_var,
            foreground="#555555",
            wraplength=520,
        ).grid(row=2, column=0, sticky="w", pady=(2, 0))

        self._update_weapon_summary()

    def _on_class_changed(self, _event=None) -> None:
        self._rebuild_weapon_options(self._selected_class_id())

    def _on_strictness_changed(self, _event=None) -> None:
        _, cached_ver = get_cached_filter(self._selected_strictness(), self._cache_dir)
        self.local_ver_var.set(cached_ver or "尚未下載")

    def _browse_dir(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.output_dir_var.get().strip() or None)
        if chosen:
            self.output_dir_var.set(chosen)

    def _open_dir(self) -> None:
        raw = self.output_dir_var.get().strip()
        if not raw:
            self.status_var.set("請先輸入有效的輸出資料夾路徑")
            return
        target = Path(raw)
        try:
            target.mkdir(parents=True, exist_ok=True)
            os.startfile(str(target))
        except OSError as exc:
            self.status_var.set(f"無法開啟資料夾：{exc}")

    def get_current_config(self) -> AppConfig:
        ver = self.local_ver_var.get()
        if ver == "尚未下載":
            ver = ""
        class_id = self._selected_class_id()
        selected_weapons = self._selected_weapon_ids()
        focus_key, _, _ = summarize_weapon_selection(class_id, selected_weapons)
        return AppConfig(
            class_id=class_id,
            weapon_focus=focus_key,
            weapon_highlights=selected_weapons,
            strictness=self._selected_strictness(),
            highlight_defense=bool(self.highlight_defense_var.get()),
            highlight_boots=bool(self.highlight_boots_var.get()),
            output_dir=self.output_dir_var.get().strip(),
            cached_version=ver,
        )

    def save_current_config(self, cfg: AppConfig | None = None) -> None:
        if self._on_save_config is not None:
            self._on_save_config(cfg)
            return
        save_config(self._config_path, cfg or self.get_current_config())

    def _set_busy(self, busy: bool, status: str | None = None) -> None:
        self._busy = busy
        btn_state = "disabled" if busy else "normal"
        cb_state = "disabled" if busy else "readonly"
        self.update_btn.configure(state=btn_state)
        self.apply_btn.configure(state=btn_state)
        self.class_cb.configure(state=cb_state)
        self.strict_cb.configure(state=cb_state)
        self.defense_cb.configure(state=btn_state)
        self.boots_cb.configure(state=btn_state)
        self.out_entry.configure(state=btn_state)
        for ctrl in self._focus_controls:
            ctrl.configure(state=btn_state)
        if status is not None:
            self.status_var.set(status)

    def check_updates_async(self) -> None:
        def worker():
            ver = fetch_latest_version()

            def finish(latest_ver=ver):
                if latest_ver:
                    self._latest_version = latest_ver
                    self.remote_ver_var.set(latest_ver)
                    if not self._busy:
                        local = self.local_ver_var.get()
                        if local == "尚未下載":
                            self.status_var.set(
                                f"偵測到最新版 {latest_ver}，按「套用並產生過濾器」即會自動下載"
                            )
                        elif local != latest_ver:
                            self.status_var.set(f"有新版本 {latest_ver} 可更新（目前本機為 {local}）")
                else:
                    self.remote_ver_var.set("離線 / 無法連線")

            self._post_ui(finish)

        threading.Thread(target=worker, daemon=True).start()

    def update_and_download_async(self) -> None:
        if self._busy:
            return
        cfg = self.get_current_config()
        strictness = cfg.strictness
        self._set_busy(True, f"正在從 GitHub 下載 NeverSink {strictness}...")

        def worker():
            try:
                latest = fetch_latest_version()
                _, downloaded_ver = download_strictness(strictness, self._cache_dir)
                cfg.cached_version = downloaded_ver
                if self._on_save_config is None:
                    save_config(self._config_path, cfg)

                def ok(lat=latest, dver=downloaded_ver, c=cfg):
                    self._latest_version = lat or dver
                    self.remote_ver_var.set(self._latest_version)
                    self.local_ver_var.set(dver)
                    self.save_current_config(c)
                    self._set_busy(False, f"底層已更新至 v{dver}，可按「套用並產生過濾器」輸出")

                self._post_ui(ok)
            except Exception as exc:
                err_msg = f"更新失敗：{exc}"
                self._post_ui(lambda msg=err_msg: self._set_busy(False, msg))

        threading.Thread(target=worker, daemon=True).start()

    def apply_from_config(self, cfg: AppConfig, force_download: bool = False) -> tuple[Path, str, bool]:
        if not cfg.output_dir:
            raise ValueError("輸出資料夾路徑不可為空")

        used_offline_cache = False
        base_text: str | None = None
        ver = ""

        if not force_download:
            base_text, ver = get_cached_filter(cfg.strictness, self._cache_dir)

        if base_text is None:
            try:
                path, ver = download_strictness(cfg.strictness, self._cache_dir)
                base_text = path.read_text(encoding="utf-8")
            except Exception:
                cached_text, cached_ver = get_cached_filter(cfg.strictness, self._cache_dir)
                if cached_text is None:
                    raise
                base_text, ver = cached_text, cached_ver
                used_offline_cache = True

        final_text = compose_filter(base_text, cfg, base_version=ver)
        written = write_active_filter(Path(cfg.output_dir), final_text)
        cfg.cached_version = ver
        if self._on_save_config is None:
            save_config(self._config_path, cfg)
        return written, ver, used_offline_cache

    def apply_sync(self, force_download: bool = False) -> Path:
        cfg = self.get_current_config()
        written, _, _ = self.apply_from_config(cfg, force_download=force_download)
        self.save_current_config(cfg)
        return written

    def apply_async(self) -> None:
        if self._busy:
            return
        cfg = self.get_current_config()
        cached_text, cached_ver = get_cached_filter(cfg.strictness, self._cache_dir)
        need_download = (cached_text is None) or (
            bool(self._latest_version) and cached_ver != self._latest_version
        )
        msg = (
            f"正在下載 NeverSink {cfg.strictness} 並產生過濾器..."
            if need_download
            else "正在產生過濾器..."
        )
        self._set_busy(True, msg)

        def worker():
            try:
                written, new_ver, used_offline_cache = self.apply_from_config(
                    cfg, force_download=need_download
                )

                def ok(w=written, v=new_ver, offline=used_offline_cache, c=cfg):
                    if v:
                        self.local_ver_var.set(v)
                        if not self._latest_version:
                            self.remote_ver_var.set(v)
                    self.save_current_config(c)
                    if offline:
                        status = f"離線改用本機快取 v{v}，已產生 {w.name} — 請回遊戲設定按「重新載入」"
                    else:
                        status = f"已產生 {w.name}（v{v}）— 請回遊戲設定按「重新載入」"
                    self._set_busy(False, status)

                self._post_ui(ok)
            except Exception as exc:
                err_msg = f"產生失敗：{exc}"
                self._post_ui(lambda m=err_msg: self._set_busy(False, m))

        threading.Thread(target=worker, daemon=True).start()
