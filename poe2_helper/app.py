from pathlib import Path
import queue
import tkinter as tk
from tkinter import ttk

from poe2_helper.config import load_config, save_config
from poe2_helper.ui.affix_tab import AffixTab
from poe2_helper.ui.campaign_tab import CampaignTab
from poe2_helper.ui.endgame_tab import EndgameTab
from poe2_helper.ui.filter_tab import FilterTab
from poe2_helper.win32_overlay import HotkeyManager


class Poe2HelperApp(tk.Tk):
    """Main tabbed desktop window for PoE2 Helper."""

    def __init__(
        self,
        data_dir: Path,
        auto_check: bool = True,
        enable_hotkeys: bool = True,
        client_log_override: Path | None = None,
    ) -> None:
        super().__init__()
        self.title("PoE2 輔助工具 — 過濾器 / 跑章小抄 / 詞綴快篩 / 終局刷圖")
        self.minsize(780, 640)
        self.resizable(True, True)

        self._data_dir = data_dir
        self._config_path = data_dir / "config.json"
        self._cache_dir = data_dir / "cache"
        self._progress_path = data_dir / "campaign_progress.json"
        self._affix_settings_path = data_dir / "affix_settings.json"
        self._waystone_settings_path = data_dir / "waystone_settings.json"
        self._endgame_stats_path = data_dir / "endgame_stats.json"
        self._cfg = load_config(self._config_path)
        self._hotkey_queue: queue.Queue = queue.Queue()
        self._hotkey_after_id: str | None = None

        style = ttk.Style(self)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        self.option_add("*Font", ("Microsoft JhengHei UI", 9))

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)

        self.filter_tab = FilterTab(
            self.notebook,
            cfg=self._cfg,
            config_path=self._config_path,
            cache_dir=self._cache_dir,
            auto_check=auto_check,
            on_save_config=self.save_all_config,
        )
        self.notebook.add(self.filter_tab, text="過濾器管理")

        self.campaign_tab = CampaignTab(
            self.notebook,
            cfg=self._cfg,
            progress_path=self._progress_path,
            client_log_override=client_log_override,
            on_save_config=self.save_all_config,
            start_polling=False,
        )
        self.notebook.add(self.campaign_tab, text="跑章小抄")

        self.affix_tab = AffixTab(
            self.notebook,
            cfg=self._cfg,
            settings_path=self._affix_settings_path,
            on_save_config=self.save_all_config,
            start_polling=auto_check,
        )
        self.notebook.add(self.affix_tab, text="詞綴快篩")

        self.endgame_tab = EndgameTab(
            self.notebook,
            cfg=self._cfg,
            waystone_settings_path=self._waystone_settings_path,
            stats_path=self._endgame_stats_path,
            on_save_config=self.save_all_config,
            on_show_waystone_popup=self.affix_tab.show_waystone_popup,
            on_overlay_refresh=self.campaign_tab.refresh_overlay,
        )
        self.notebook.add(self.endgame_tab, text="終局刷圖")

        self.affix_tab.set_waystone_evaluator(self.endgame_tab.evaluate_waystone_item)
        self.campaign_tab.set_endgame_hooks(
            on_log_events=self.endgame_tab.handle_log_events,
            on_direct_zone=self.endgame_tab.handle_direct_zone_event,
            overlay_provider=self.endgame_tab.build_overlay_payload,
            on_poll_tick=self.endgame_tab.refresh_stats_ui,
        )
        if auto_check or (client_log_override is not None):
            self.campaign_tab.start_log_polling()

        self._hotkeys = HotkeyManager(
            on_toggle_visible=lambda: self._hotkey_queue.put("toggle_visible"),
            on_toggle_click_through=lambda: self._hotkey_queue.put("toggle_lock"),
            enabled=enable_hotkeys,
        )
        self._hotkeys.start()
        self._hotkey_after_id = self.after(60, self._drain_hotkeys)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _drain_hotkeys(self) -> None:
        self._hotkey_after_id = None
        if not self.winfo_exists():
            return
        while True:
            try:
                action = self._hotkey_queue.get_nowait()
            except queue.Empty:
                break
            if action == "toggle_visible":
                self.campaign_tab.toggle_overlay_visible()
            elif action == "toggle_lock":
                self.campaign_tab.toggle_click_through()
        if self.winfo_exists():
            self._hotkey_after_id = self.after(60, self._drain_hotkeys)

    def save_all_config(self, filter_cfg=None) -> None:
        cfg = filter_cfg if filter_cfg is not None else self.filter_tab.get_current_config()
        cfg = self.campaign_tab.apply_to_config(cfg)
        cfg = self.affix_tab.apply_to_config(cfg)
        cfg = self.endgame_tab.apply_to_config(cfg)
        save_config(self._config_path, cfg)

    def _on_close(self) -> None:
        try:
            self.save_all_config()
        finally:
            self.destroy()

    def destroy(self) -> None:
        if self._hotkey_after_id is not None:
            try:
                self.after_cancel(self._hotkey_after_id)
            except tk.TclError:
                pass
            self._hotkey_after_id = None
        self._hotkeys.stop()
        super().destroy()
