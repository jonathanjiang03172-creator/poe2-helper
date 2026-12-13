from pathlib import Path
import tkinter as tk
from tkinter import ttk

from poe2_helper.config import load_config
from poe2_helper.ui.filter_tab import FilterTab


class Poe2HelperApp(tk.Tk):
    """Main tabbed desktop window for PoE2 Helper."""

    def __init__(self, data_dir: Path, auto_check: bool = True) -> None:
        super().__init__()
        self.title("PoE2 輔助工具 — 過濾器自動更新與切換")
        self.minsize(640, 440)
        self.resizable(True, True)

        self._data_dir = data_dir
        self._config_path = data_dir / "config.json"
        self._cache_dir = data_dir / "cache"
        self._cfg = load_config(self._config_path)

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
        )
        self.notebook.add(self.filter_tab, text="過濾器管理")

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self) -> None:
        try:
            self.filter_tab.save_current_config()
        finally:
            self.destroy()
