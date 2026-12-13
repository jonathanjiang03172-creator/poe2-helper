# PoE2 Personal Build Affix Quick-Filter (Phase 3) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add Tab 3 ("詞綴快篩") and a click-through auto-popup item evaluation card triggered by `Ctrl+C` / `Ctrl+Alt+C` on PoE2 items, computing weapon pDPS/eDPS/total DPS, matching customizable build affixes (with mod tiers), and issuing clear 留 / 考慮 / 拆 verdicts.

**Architecture:** Clean 4-part addition: `item_parser.py` for zh-TW/EN item text parsing and DPS calculation; `affix_scorer.py` (+ `data/affix_profiles.json`) for slot-aware rule matching, scoring, and `affix_settings.json` persistence; `config.py` + `win32_overlay.py` extensions for popup config, cursor coords, and PoE2 foreground detection; `ui/item_popup.py` + `ui/affix_tab.py` wired into `Poe2HelperApp`.

**Tech Stack:** Python 3.12 stdlib only (`tkinter`, `ctypes`, `json`, `re`, `pathlib`, `dataclasses`, `unittest`).

**Spec:** `docs/superpowers/specs/2026-12-13-poe2-affix-filter-design.md`

## Global Constraints

- Zero third-party dependencies (Python 3.12 stdlib only).
- Never read PoE2 memory or inject into game processes; foreground detection uses `GetForegroundWindow` + `GetWindowTextW` only.
- Full backward compatibility with existing Phase 1/2 `config.json`.
- All UI text in Traditional Chinese.

## Review Focus

- Clipboard empty, locked by another app, or containing non-text (image/file): `clipboard_get()` raises `tk.TclError` — must ignore silently without spamming errors.
- Advanced mod format (`增加15(10-16)%暴擊率` + `{ 後綴 "威脅之"(階層：6) — 攻擊,暴擊 }`) AND normal `Ctrl+C` format: parser must cleanly strip roll ranges without corrupting numbers, extract `T#` tiers, and handle multi-element weapon damage lines (`火焰傷害`, `冰冷傷害`, `閃電傷害`, `元素傷害` with comma-separated ranges).
- Non-equipment PoE2 items copied (Currency, Waystones, Skill Gems, Flasks, Unidentified items): handle gracefully with clear status instead of false "拆" or division-by-zero crashes.
- Rapid repeated `Ctrl+C` across multiple items: cancel previous auto-hide `after` timer and cleanly refresh popup content & position without leaking timers on `destroy()`.
- Corrupted/non-UTF8 `affix_settings.json` or `data/affix_profiles.json`: recover safely with built-in defaults.

---

### Task 1: PoE2 Item Parser & DPS Calculator (`poe2_helper/item_parser.py`, `tests/test_item_parser.py`)
- Implement `ParsedMod`, `ParsedItem`, `is_poe2_item_text`, `parse_item_text`.
- Pin real pasted zh-TW Dagger & Body Armour samples, multi-element weapons, English items, and non-equipment items in unit tests.

### Task 2: Build Affix Catalog, Scorer & Settings Store (`data/affix_profiles.json`, `poe2_helper/affix_scorer.py`, `tests/test_affix_scorer.py`)
- Implement `AffixRule`, `BuildProfile`, `AffixMatch`, `EvaluationResult`, `load_affix_catalog`, `AffixSettings`, `load_affix_settings`, `save_affix_settings`, `evaluate_item`.
- Cover Shadow presets (拓荒通用 / 匕首近戰毒暴 / 陷阱路線), slot filtering, multi-match elemental resistances, and corrupt/non-UTF8 settings fallback.

### Task 3: Config Extension & Win32 Cursor/Foreground Helpers (`poe2_helper/config.py`, `poe2_helper/win32_overlay.py`, `tests/test_win32_overlay.py`)
- Extend `AppConfig` with `affix_watch_enabled`, `affix_poe_only`, `affix_popup_mode`, `affix_popup_seconds`.
- Add `get_cursor_pos`, `get_foreground_window_title`, `is_poe2_window_title`, `is_poe2_foreground`.

### Task 4: Click-Through Item Popup & Tab 3 UI (`poe2_helper/ui/item_popup.py`, `poe2_helper/ui/affix_tab.py`, `poe2_helper/app.py`, `tests/test_affix_ui.py`)
- Build `ItemPopup`, `AffixTab`, wire into `Poe2HelperApp` + unified `save_all_config()`.
- Test all 3 tabs, clipboard evaluation flow, verdict rendering, rapid copy timer cancellation, profile/weight persistence, and clean teardown.

### Task 5: Fresh `pro` Code Review, TDD Fix Pass, `readme.txt` Update, Merge & GitHub Push
