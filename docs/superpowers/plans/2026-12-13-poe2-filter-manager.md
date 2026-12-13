# PoE2 Filter Manager (Phase 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a zero-dependency Python 3.12 Tkinter desktop app (tabbed for future Phase 2/3 modules) that auto-updates NeverSink's PoE2 filter from GitHub, prepends safe class/leveling highlight rules (defaulting to Shadow leveling), and atomically writes `PoE2_Auto_Active.filter` to the user's PoE2 folder.

**Architecture:** Clean 4-module split under `poe2_helper/`: `config.py` handles persistent user settings and PoE2 folder detection; `neversink.py` handles GitHub release version checking, raw `.filter` downloads, response validation, and local caching; `filter_builder.py` defines class/strictness presets and builds the final `.filter` text with atomic write; `ui/filter_tab.py` + `app.py` render the tabbed Tkinter GUI with background network threads.

**Tech Stack:** Python 3.12 standard library only (`tkinter`, `tkinter.ttk`, `urllib.request`, `json`, `pathlib`, `threading`, `unittest`, `os`, `re`).

**Spec:** `docs/superpowers/specs/2026-12-13-poe2-filter-manager-design.md`

## Global Constraints

- Project root: `E:\antigravity\scratch\poe2-helper\`
- Python 3.12 standard library only — no third-party `pip` packages required.
- Default output path: `<Documents>\My Games\Path of Exile 2\PoE2_Auto_Active.filter` (resolves to `C:\Users\Yuan\Documents\My Games\Path of Exile 2\PoE2_Auto_Active.filter`).
- Never overwrite or shadow `Rarity Unique`, `UnidentifiedItemTier >= 2`, Currency, Gems, Waystones, or Quest Items.
- Highlight rules must only use verified PoE2 1.0 keywords (`Class`, `Rarity`, `UnidentifiedItemTier`, `AreaLevel`, `BaseEvasion`, `BaseEnergyShield`, `BaseArmour`, `SetBorderColor`, `SetFontSize`, `PlayEffect`, `MinimapIcon`) — no hardcoded item `BaseType` names.
- All user-facing UI labels and messages in Traditional Chinese.

## Review Focus

- GitHub API HTTP 403 rate limit or network offline: fall back to raw file `# VERSION:` header or local cache cleanly without raising unhandled exceptions.
- Corrupted or partial `config.json` (invalid JSON, missing keys, unknown class/strictness): recover with safe Shadow leveling defaults instead of crashing startup.
- Invalid/HTML error download body from GitHub: reject payloads lacking NeverSink filter markers so corrupted content is never cached or written over the active filter.
- Atomic filter output & missing output directory: create missing parent directory and write via temp file + `os.replace` so PoE2 never sees a half-written `.filter`.
- Generated highlight block safety: every emitted `Show` block restricts `Rarity` to exclude `Unique`, includes `UnidentifiedItemTier <= 1`, and only targets equipment `Class ==` lines.

---

### Task 1: Project Configuration & Persistence (`poe2_helper/config.py`)

**Files:**
- Create: `poe2_helper/__init__.py`
- Create: `poe2_helper/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: none
- Produces:
  - `AppConfig` (dataclass): `class_id: str`, `weapon_focus: str`, `strictness: str`, `highlight_defense: bool`, `highlight_boots: bool`, `output_dir: str`, `cached_version: str`
  - `default_poe2_dir() -> Path`
  - `load_config(path: Path) -> AppConfig`
  - `save_config(path: Path, cfg: AppConfig) -> None`
  - `ACTIVE_FILTER_FILENAME = "PoE2_Auto_Active.filter"`

- [ ] **Step 1: Write failing tests in `tests/test_config.py`**

```python
import json
import tempfile
import unittest
from pathlib import Path
from poe2_helper.config import AppConfig, load_config, save_config, ACTIVE_FILTER_FILENAME

class TestConfig(unittest.TestCase):
    def test_defaults_when_missing(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = load_config(Path(td) / "config.json")
            self.assertEqual(cfg.class_id, "shadow")
            self.assertEqual(cfg.weapon_focus, "explore")
            self.assertEqual(cfg.strictness, "0-SOFT")
            self.assertTrue(cfg.highlight_defense)
            self.assertTrue(cfg.highlight_boots)
            self.assertEqual(ACTIVE_FILTER_FILENAME, "PoE2_Auto_Active.filter")

    def test_round_trip_save_and_load(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            original = AppConfig(
                class_id="ranger",
                weapon_focus="bows",
                strictness="2-SEMI-STRICT",
                highlight_defense=False,
                highlight_boots=True,
                output_dir=td,
                cached_version="1.0.0a",
            )
            save_config(p, original)
            loaded = load_config(p)
            self.assertEqual(loaded, original)

    def test_corrupted_json_falls_back_to_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            p.write_text("{not valid json", encoding="utf-8")
            cfg = load_config(p)
            self.assertEqual(cfg.class_id, "shadow")
            self.assertEqual(cfg.strictness, "0-SOFT")

    def test_partial_json_merges_with_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "config.json"
            p.write_text(json.dumps({"strictness": "1-REGULAR", "unknown": 123}), encoding="utf-8")
            cfg = load_config(p)
            self.assertEqual(cfg.strictness, "1-REGULAR")
            self.assertEqual(cfg.class_id, "shadow")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_config -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'poe2_helper'`)

- [ ] **Step 3: Implement `poe2_helper/__init__.py` and `poe2_helper/config.py`**

Implement `AppConfig`, `default_poe2_dir()` (checks `Path.home() / "Documents" / "My Games" / "Path of Exile 2"`), `load_config(path: Path) -> AppConfig` (catches `OSError`, `json.JSONDecodeError`, `TypeError`, filters to valid `AppConfig` fields), and `save_config(path: Path, cfg: AppConfig) -> None` (UTF-8 JSON with `indent=2`, `ensure_ascii=False`).

- [ ] **Step 4: Run tests to verify pass**

Run: `python -m unittest tests.test_config -v`
Expected: 4 tests PASS.

- [ ] **Step 5: Commit**

Initialize git repo in `E:\antigravity\scratch\poe2-helper` (with `.gitignore` ignoring `cache/`, `config.json`, `__pycache__/`) and commit Task 1.

---

### Task 2: NeverSink GitHub Updater & Cache (`poe2_helper/neversink.py`)

**Files:**
- Create: `poe2_helper/neversink.py`
- Test: `tests/test_neversink.py`

**Interfaces:**
- Consumes: none
- Produces:
  - `STRICTNESS_LEVELS: list[tuple[str, str, str]]` — list of `(key, zh_label, github_filename)` for `0-SOFT` through `6-UBER-PLUS-STRICT`
  - `parse_filter_version(text: str) -> str` — extracts `# VERSION: <ver>` or returns `"unknown"`
  - `is_valid_neversink_filter(text: str) -> bool` — verifies NeverSink header + at least one `Show`/`Hide` rule block
  - `fetch_latest_version(fetcher=None) -> str` — queries GitHub releases API; on HTTP 403/network error falls back to reading `0-SOFT` raw header via `fetcher`
  - `download_strictness(strictness: str, cache_dir: Path, fetcher=None) -> tuple[Path, str]` — downloads and validates `.filter`, atomically saves to `cache_dir`, returns `(cached_path, version)`
  - `get_cached_filter(strictness: str, cache_dir: Path) -> tuple[str | None, str]` — returns `(content, version)` from cache if present

- [ ] **Step 1: Write failing tests in `tests/test_neversink.py`**

```python
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from poe2_helper.neversink import (
    STRICTNESS_LEVELS,
    parse_filter_version,
    is_valid_neversink_filter,
    fetch_latest_version,
    download_strictness,
    get_cached_filter,
)

SAMPLE_FILTER = (
    "#========================================\n"
    "# NeverSink's Indepth Loot Filter - for Path of Exile 2\n"
    "# VERSION:  1.0.0a\n"
    "# TYPE:     0-SOFT\n"
    "Show\n\tClass == \"Stackable Currency\"\n\tSetFontSize 40\n"
)

class TestNeverSink(unittest.TestCase):
    def test_strictness_levels_has_all_seven(self):
        keys = [k for k, _, _ in STRICTNESS_LEVELS]
        self.assertEqual(keys[0], "0-SOFT")
        self.assertEqual(keys[-1], "6-UBER-PLUS-STRICT")
        self.assertEqual(len(keys), 7)

    def test_parse_and_validate_filter(self):
        self.assertEqual(parse_filter_version(SAMPLE_FILTER), "1.0.0a")
        self.assertTrue(is_valid_neversink_filter(SAMPLE_FILTER))
        self.assertFalse(is_valid_neversink_filter("<html>404 Not Found</html>"))

    def test_fetch_latest_version_uses_api_then_raw_fallback_on_403(self):
        def ok_api(url):
            return json.dumps({"tag_name": "1.0.0a"}).encode("utf-8")
        self.assertEqual(fetch_latest_version(fetcher=ok_api), "1.0.0a")

        def rate_limited_api(url):
            if "api.github.com" in url:
                raise HTTPError(url, 403, "rate limit", {}, None)
            return SAMPLE_FILTER.encode("utf-8")
        self.assertEqual(fetch_latest_version(fetcher=rate_limited_api), "1.0.0a")

    def test_download_validates_and_caches_filter(self):
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td)
            path, ver = download_strictness("0-SOFT", cache_dir, fetcher=lambda u: SAMPLE_FILTER.encode("utf-8"))
            self.assertEqual(ver, "1.0.0a")
            self.assertTrue(path.exists())
            content, cached_ver = get_cached_filter("0-SOFT", cache_dir)
            self.assertEqual(cached_ver, "1.0.0a")
            self.assertIn("NeverSink", content)

    def test_download_rejects_invalid_payload(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                download_strictness("0-SOFT", Path(td), fetcher=lambda u: b"<html>error</html>")
            content, ver = get_cached_filter("0-SOFT", Path(td))
            self.assertIsNone(content)
            self.assertEqual(ver, "")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_neversink -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implement `poe2_helper/neversink.py`**

Implement `STRICTNESS_LEVELS`, `parse_filter_version`, `is_valid_neversink_filter`, `fetch_latest_version`, `download_strictness` (validates payload before atomic write to `cache_dir`), and `get_cached_filter`. Default `fetcher` uses `urllib.request.urlopen` with `User-Agent: poe2-helper/1.0` and `timeout=15` and proper URL encoding for spaces in filenames.

- [ ] **Step 4: Run tests to verify pass**

Run: `python -m unittest tests.test_neversink -v`
Expected: 5 tests PASS.

- [ ] **Step 5: Commit**

Commit `poe2_helper/neversink.py` and `tests/test_neversink.py`.

---

### Task 3: Class & Leveling Highlight Filter Builder (`poe2_helper/filter_builder.py`)

**Files:**
- Create: `poe2_helper/filter_builder.py`
- Test: `tests/test_filter_builder.py`

**Interfaces:**
- Consumes: `AppConfig`, `ACTIVE_FILTER_FILENAME` from `poe2_helper.config`
- Produces:
  - `CLASS_PRESETS: dict[str, dict]` — presets for `shadow` (暗影刺客), `ranger` (遊俠), `witch` (女巫), `monk` (僧侶), `warrior` (戰士), `mercenary` (傭兵), `sorceress` (女術士); each defines `label`, `defense` (`"ev_es"`, `"ev"`, `"es"`, `"ar"`, `"ar_ev"`), and `focuses: list[tuple[str, str, list[str]]]` (`(focus_id, zh_label, poe2_weapon_classes)`) plus always supporting `"none"` ("不額外高亮（純 NeverSink）")
  - `build_highlight_block(cfg: AppConfig) -> str` — builds the PoE2 1.0 custom rule section
  - `compose_filter(base_filter_text: str, cfg: AppConfig, base_version: str = "") -> str` — prepends header + highlight block cleanly to `base_filter_text`
  - `write_active_filter(output_dir: Path, filter_text: str) -> Path` — ensures `output_dir` exists and atomically writes `PoE2_Auto_Active.filter` via temp file + `os.replace`

- [ ] **Step 1: Write failing tests in `tests/test_filter_builder.py`**

```python
import re
import tempfile
import unittest
from pathlib import Path
from poe2_helper.config import AppConfig, ACTIVE_FILTER_FILENAME
from poe2_helper.filter_builder import (
    CLASS_PRESETS,
    build_highlight_block,
    compose_filter,
    write_active_filter,
)

class TestFilterBuilder(unittest.TestCase):
    def test_shadow_explore_highlights_daggers_traps_ev_es_and_boots(self):
        cfg = AppConfig(class_id="shadow", weapon_focus="explore", highlight_defense=True, highlight_boots=True)
        block = build_highlight_block(cfg)
        self.assertIn('Class == "Daggers" "Traps"', block)
        self.assertIn("BaseEvasion > 0", block)
        self.assertIn("BaseEnergyShield > 0", block)
        self.assertIn('Class == "Boots"', block)
        self.assertIn("AreaLevel <= 65", block)

    def test_none_focus_with_toggles_off_produces_empty_rules(self):
        cfg = AppConfig(class_id="shadow", weapon_focus="none", highlight_defense=False, highlight_boots=False)
        block = build_highlight_block(cfg)
        self.assertNotIn("\nShow\n", "\n" + block)

    def test_every_show_block_never_shadows_uniques_or_high_tier_unid(self):
        for cid, preset in CLASS_PRESETS.items():
            for fid, _, _ in preset["focuses"]:
                cfg = AppConfig(class_id=cid, weapon_focus=fid, highlight_defense=True, highlight_boots=True)
                block = build_highlight_block(cfg)
                show_blocks = [b for b in re.split(r"(?m)^Show\s*$", block)[1:]]
                for sb in show_blocks:
                    self.assertIn("Rarity", sb)
                    self.assertNotIn("Unique", sb)
                    self.assertIn("UnidentifiedItemTier <= 1", sb)
                    self.assertIn("Class ==", sb)
                    self.assertNotIn("BaseType", sb)

    def test_compose_prepends_above_base_and_atomic_write_creates_dir(self):
        cfg = AppConfig(class_id="shadow", weapon_focus="daggers")
        base = "# NeverSink base\nShow\n\tClass == \"Stackable Currency\"\n"
        out_text = compose_filter(base, cfg, base_version="1.0.0a")
        self.assertLess(out_text.index('Class == "Daggers"'), out_text.index("# NeverSink base"))
        with tempfile.TemporaryDirectory() as td:
            nested = Path(td) / "new_sub"
            written = write_active_filter(nested, out_text)
            self.assertEqual(written.name, ACTIVE_FILTER_FILENAME)
            self.assertEqual(written.read_text(encoding="utf-8"), out_text)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_filter_builder -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implement `poe2_helper/filter_builder.py`**

Define `CLASS_PRESETS` (with `shadow` having `explore` -> `["Daggers", "Traps"]`, `daggers` -> `["Daggers"]`, `traps` -> `["Traps"]`, `none` -> `[]`; plus presets for `ranger`, `witch`, `monk`, `warrior`, `mercenary`, `sorceress`). Implement `build_highlight_block`, `compose_filter`, and `write_active_filter` (using temp file in `output_dir` + `os.replace` with UTF-8 encoding).

- [ ] **Step 4: Run tests to verify pass**

Run: `python -m unittest tests.test_filter_builder -v`
Expected: 4 tests PASS.

- [ ] **Step 5: Commit**

Commit `poe2_helper/filter_builder.py` and `tests/test_filter_builder.py`.

---

### Task 4: Tabbed Desktop GUI & Launcher (`poe2_helper/ui/filter_tab.py`, `poe2_helper/app.py`, `main.py`, `start.bat`)

**Files:**
- Create: `poe2_helper/ui/__init__.py`
- Create: `poe2_helper/ui/filter_tab.py`
- Create: `poe2_helper/app.py`
- Create: `main.py`
- Create: `start.bat`
- Test: `tests/test_app_smoke.py`

**Interfaces:**
- Consumes:
  - `AppConfig`, `load_config`, `save_config`, `ACTIVE_FILTER_FILENAME` from `poe2_helper.config`
  - `STRICTNESS_LEVELS`, `fetch_latest_version`, `download_strictness`, `get_cached_filter` from `poe2_helper.neversink`
  - `CLASS_PRESETS`, `compose_filter`, `write_active_filter` from `poe2_helper.filter_builder`
- Produces:
  - `FilterTab(ttk.Frame)` in `poe2_helper/ui/filter_tab.py`
  - `Poe2HelperApp(tk.Tk)` in `poe2_helper/app.py` with `ttk.Notebook` hosting `FilterTab` (and clean hook for Phase 2 & 3 tabs)

- [ ] **Step 1: Write smoke test in `tests/test_app_smoke.py`**

```python
import tempfile
import unittest
from pathlib import Path
from poe2_helper.app import Poe2HelperApp

class TestAppSmoke(unittest.TestCase):
    def test_app_initializes_and_renders_filter_tab(self):
        with tempfile.TemporaryDirectory() as td:
            app = Poe2HelperApp(data_dir=Path(td), auto_check=False)
            try:
                app.update_idletasks()
                tab_titles = [app.notebook.tab(t, "text") for t in app.notebook.tabs()]
                self.assertIn("過濾器管理", tab_titles)
                self.assertEqual(app.filter_tab.get_current_config().class_id, "shadow")
            finally:
                app.destroy()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_app_smoke -v`
Expected: FAIL (`ModuleNotFoundError`)

- [ ] **Step 3: Implement `FilterTab`, `Poe2HelperApp`, `main.py`, and `start.bat`**

- `FilterTab` renders:
  - Version row: cached version + latest GitHub version + 「檢查並更新」 button (runs on a daemon thread, marshals UI updates via `self.after(0, ...)`).
  - Class dropdown (`暗影刺客 (Shadow)` default) + Strictness dropdown (`0-SOFT (拓荒推薦)` default).
  - Weapon focus radio buttons dynamically rebuilt when class changes (defaults to `拓荒摸索（匕首 + 陷阱）` for Shadow).
  - Defense highlight checkbox (label reflects selected class defense type, e.g. `閃避 / 護盾防具高亮（拓荒 AreaLevel <= 65）`) + Boots leveling checkbox (`拓荒跑速鞋提示`).
  - Output path row with 「變更資料夾」 (`filedialog.askdirectory`) and 「開啟資料夾」 (`os.startfile`) buttons.
  - Primary 「套用並產生過濾器」 button: uses cached NeverSink file if present (or auto-downloads on background thread if missing), composes with highlight block, atomically writes `PoE2_Auto_Active.filter`, saves `config.json`, and updates status label with reminder to click「重新載入」in PoE2.
- `Poe2HelperApp` creates `ttk.Notebook` with `過濾器管理` tab (and saves config on close).
- `main.py` launches `Poe2HelperApp(data_dir=Path(__file__).resolve().parent)`.
- `start.bat` launches `pythonw main.py` (or `python main.py` fallback) from `%~dp0`.

- [ ] **Step 4: Run full test suite and real end-to-end verification**

Run: `python -m unittest discover -s tests -v`
Expected: All unit + smoke tests PASS.

Also perform live smoke check: download NeverSink `0-SOFT` into `cache/` and verify `compose_filter` produces a valid `.filter` file ready for PoE2 1.0.

- [ ] **Step 5: Commit**

Commit UI, launcher, and smoke test.
