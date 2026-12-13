# PoE2 Campaign Auto Cheat Sheet (Phase 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a "跑章小抄" tab and a borderless semi-transparent always-on-top corner overlay (with Win32 click-through and F8/F9 hotkeys) driven by incremental `Client.txt` zone detection and an extensible Act 1–6 campaign zone/reward database.

**Architecture:** Four new focused modules: `campaign_data.py` (+ `data/campaign_zones.json`) for zone metadata and persistent reward progress; `log_watcher.py` for Steam `Client.txt` auto-detection and incremental log tailing; `win32_overlay.py` for safe Win32 `WS_EX_TRANSPARENT` click-through and `RegisterHotKey` management; `ui/overlay.py` + `ui/campaign_tab.py` wired into `Poe2HelperApp`.

**Tech Stack:** Python 3.12 stdlib only (`tkinter`, `ctypes`, `winreg`, `json`, `pathlib`, `re`, `queue`, `threading`, `unittest`).

**Spec:** `docs/superpowers/specs/2026-12-13-poe2-campaign-overlay-design.md`

## Global Constraints

- Zero third-party dependencies (Python 3.12 stdlib only).
- Never read/write PoE2 memory or inject into game processes; Win32 calls touch only our own overlay HWND and standard `RegisterHotKey`.
- Backward-compatible `config.json` (existing Phase 1 configs load cleanly with new overlay defaults).
- All UI labels, zone names, and layout tips in Traditional Chinese.

## Review Focus

- `Client.txt` missing, locked by PoE2, rotated/truncated, or containing non-UTF8 bytes: watcher must recover without crashing or re-reading multi-MB logs repeatedly.
- Unknown / new Act 5–6 or endgame `Map*` / `Hideout*` area IDs: overlay displays clean fallback card with Area ID & level instead of crashing.
- Win32 hotkey (`F8`/`F9`) already registered by another app: degrade gracefully to GUI toggle buttons without crashing or leaking registered hotkeys on exit.
- Overlay dragged off-screen or negative coordinates stored in `config.json`: clamp coordinates to visible virtual screen bounds on startup.
- Corrupted `campaign_progress.json` or missing `data/campaign_zones.json`: recover safely without crashing the app.

---

### Task 1: Campaign Zone Database & Progress Store (`data/campaign_zones.json`, `poe2_helper/campaign_data.py`)
- Create `data/campaign_zones.json` covering `G1_*`..`G4_*` + Act 5–6 reward entries.
- Create `poe2_helper/campaign_data.py` (`ZoneInfo`, `load_campaign_zones`, `list_act_rewards`, `load_progress`, `save_progress`).
- Tests in `tests/test_campaign_data.py`: load zones, verify key Act 1–4 area IDs & rewards, progress round-trip, corrupted JSON fallback.

### Task 2: `Client.txt` Auto-Detector & Incremental Tailer (`poe2_helper/log_watcher.py`)
- Create `poe2_helper/log_watcher.py` (`ZoneEvent`, `parse_zone_line`, `detect_client_log`, `ClientLogWatcher`).
- Tests in `tests/test_log_watcher.py`: parse real PoE2 log lines (zh-TW/EN), initial tail scan, incremental append polling, truncation/rotation recovery, missing file resilience.

### Task 3: Config Extension & Win32 Click-Through / Hotkey Helpers (`poe2_helper/config.py`, `poe2_helper/win32_overlay.py`)
- Extend `AppConfig` with `client_log_path`, `overlay_visible`, `overlay_click_through`, `overlay_opacity`, `overlay_x`, `overlay_y`.
- Create `poe2_helper/win32_overlay.py` (`set_window_click_through`, `clamp_overlay_position`, `HotkeyManager`).
- Tests in `tests/test_win32_overlay.py` + `tests/test_config.py` backward-compatibility test.

### Task 4: Corner Overlay & Campaign Tab UI (`poe2_helper/ui/overlay.py`, `poe2_helper/ui/campaign_tab.py`, `poe2_helper/app.py`)
- Create `CampaignOverlay(tk.Toplevel)` and `CampaignTab(ttk.Frame)` and wire into `Poe2HelperApp`.
- Tests in `tests/test_campaign_ui.py`: renders both tabs, updates overlay on zone change (known reward zone, transit zone, unknown zone), toggles reward progress checkbox and updates overlay + persists `campaign_progress.json`, reset progress, clean destroy.

### Task 5: Whole-Branch Review, Live `Client.txt` Verification, `readme.txt` Update & GitHub Push
- Fresh `pro` reviewer check, fix Critical/Important findings via TDD, test live detection against `F:\SteamLibrary\steamapps\common\流亡黯道2\logs\Client.txt`, update `readme.txt`, merge to `main`, push to GitHub.
