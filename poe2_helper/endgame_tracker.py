from dataclasses import asdict, dataclass, field
from datetime import date, datetime
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import Callable

from poe2_helper.log_watcher import DeathEvent, WhisperEvent, ZoneEvent

_MAP_PREFIXES = (
    "map",
    "endgame",
    "pinnacle",
    "citadel",
    "breachboss",
    "deliriumboss",
    "expeditionboss",
    "ritualboss",
    "arbiter",
)
_HIDEOUT_PREFIXES = ("hideout",)

QUICK_REPLIES: tuple[tuple[str, str, str], ...] = (
    ("wait_map", "打圖中稍等", "稍等一下，打完這張圖立刻交易！"),
    ("invite", "請進藏身處", "已組隊，請進我藏身處交易～"),
    ("sold", "已售出", "抱歉，這個物品剛剛已經賣掉了。"),
    ("thanks", "感謝交易", "感謝交易，祝打寶順利！"),
    ("wait_en", "EN: 1 sec", "One sec, finishing my map!"),
    ("sold_en", "EN: Sold", "Sorry, already sold!"),
)


def classify_endgame_area(area_id: str) -> str:
    low = area_id.strip().lower()
    if not low:
        return "other"
    if any(low.startswith(p) for p in _HIDEOUT_PREFIXES):
        return "hideout"
    if any(low.startswith(p) for p in _MAP_PREFIXES):
        return "map"
    return "other"


def format_duration(seconds: float) -> str:
    secs = max(0, int(round(seconds)))
    hours, rem = divmod(secs, 3600)
    mins, sec = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{sec:02d}"
    return f"{mins:02d}:{sec:02d}"


def format_map_display_name(area_id: str) -> str:
    """Turn e.g. 'MapSavanna_NoBoss' into 'Savanna' while keeping fallback intact."""
    raw = area_id.strip()
    if raw.startswith("Map") and len(raw) > 3:
        trimmed = raw[3:]
        for suffix in ("_NoBoss", "_Boss", "_Uber"):
            if trimmed.endswith(suffix):
                trimmed = trimmed[: -len(suffix)]
        return trimmed or raw
    return raw


@dataclass
class MapRunRecord:
    area_id: str
    area_level: int
    duration_sec: float
    deaths: int = 0
    finished_at: str = ""


@dataclass
class ActiveMapRun:
    area_id: str
    area_level: int
    seed: str
    accumulated_sec: float = 0.0
    deaths: int = 0
    in_area: bool = True
    entered_at: float = 0.0


@dataclass
class EndgameSnapshot:
    area_kind: str  # "map" | "hideout" | "other"
    current_area_id: str
    current_area_level: int
    current_elapsed_sec: float
    maps_completed_today: int
    avg_map_sec: float
    total_map_sec: float
    total_hideout_sec: float
    hideout_ratio_pct: float
    deaths_today: int
    current_map_deaths: int
    recent_runs: list[MapRunRecord] = field(default_factory=list)


class MapSessionTracker:
    """Tracks endgame Map runs, hideout time ratio, and daily death count."""

    def __init__(
        self,
        stats_path: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        today_fn: Callable[[], str] | None = None,
    ) -> None:
        self._stats_path = stats_path
        self._clock = clock
        self._today_fn = today_fn or (lambda: date.today().isoformat())

        self._day: str = self._today_fn()
        self._completed_runs: list[MapRunRecord] = []
        self._total_map_sec: float = 0.0
        self._total_hideout_sec: float = 0.0
        self._deaths_today: int = 0

        self._current_area_id: str = ""
        self._current_area_level: int = 0
        self._current_area_kind: str = "other"
        self._current_area_since: float = self._clock()
        self._active_run: ActiveMapRun | None = None

        if self._stats_path is not None:
            self._load_daily_stats()

    def _rollover_if_new_day(self) -> None:
        today = self._today_fn()
        if today != self._day:
            self._day = today
            self._completed_runs.clear()
            self._total_map_sec = 0.0
            self._total_hideout_sec = 0.0
            self._deaths_today = 0
            self._active_run = None
            self._save_daily_stats()

    def _load_daily_stats(self) -> None:
        if self._stats_path is None or not self._stats_path.exists():
            return
        try:
            raw = json.loads(self._stats_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict) or raw.get("day") != self._day:
            return
        runs: list[MapRunRecord] = []
        for entry in raw.get("runs", []) if isinstance(raw.get("runs"), list) else []:
            if not isinstance(entry, dict):
                continue
            aid = entry.get("area_id")
            if not isinstance(aid, str) or not aid:
                continue
            try:
                runs.append(
                    MapRunRecord(
                        area_id=aid,
                        area_level=int(entry.get("area_level", 0)),
                        duration_sec=max(0.0, float(entry.get("duration_sec", 0.0))),
                        deaths=max(0, int(entry.get("deaths", 0))),
                        finished_at=str(entry.get("finished_at", "")),
                    )
                )
            except (TypeError, ValueError):
                continue
        self._completed_runs = runs[-200:]
        try:
            self._total_map_sec = max(0.0, float(raw.get("total_map_sec", 0.0)))
            self._total_hideout_sec = max(0.0, float(raw.get("total_hideout_sec", 0.0)))
            self._deaths_today = max(0, int(raw.get("deaths_today", 0)))
        except (TypeError, ValueError):
            pass

    def _save_daily_stats(self) -> None:
        if self._stats_path is None:
            return
        self._stats_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {
                "day": self._day,
                "total_map_sec": round(self._total_map_sec, 1),
                "total_hideout_sec": round(self._total_hideout_sec, 1),
                "deaths_today": self._deaths_today,
                "runs": [asdict(r) for r in self._completed_runs[-200:]],
            },
            indent=2,
            ensure_ascii=False,
        )
        fd, tmp_name = tempfile.mkstemp(dir=str(self._stats_path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(payload)
            os.replace(tmp_name, self._stats_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def _finalize_active_run(self, finished_at: str = "") -> None:
        run = self._active_run
        if run is None:
            return
        self._active_run = None
        if run.accumulated_sec >= 5.0:
            ts = finished_at or datetime.now().strftime("%H:%M:%S")
            self._completed_runs.append(
                MapRunRecord(
                    area_id=run.area_id,
                    area_level=run.area_level,
                    duration_sec=round(run.accumulated_sec, 1),
                    deaths=run.deaths,
                    finished_at=ts,
                )
            )
            self._completed_runs = self._completed_runs[-200:]
            self._save_daily_stats()

    def on_zone_event(self, event: ZoneEvent, is_initial_scan: bool = False) -> None:
        self._rollover_if_new_day()
        now = self._clock()
        kind = classify_endgame_area(event.area_id)

        if is_initial_scan:
            self._current_area_id = event.area_id
            self._current_area_level = event.area_level
            self._current_area_kind = kind
            self._current_area_since = now
            if kind == "map":
                self._active_run = ActiveMapRun(
                    area_id=event.area_id,
                    area_level=event.area_level,
                    seed=event.seed,
                    accumulated_sec=0.0,
                    deaths=0,
                    in_area=True,
                    entered_at=now,
                )
            else:
                self._active_run = None
            return

        # Account elapsed time in previous area
        elapsed = max(0.0, now - self._current_area_since)
        if self._current_area_kind == "map" and self._active_run is not None and self._active_run.in_area:
            self._active_run.accumulated_sec += elapsed
            self._active_run.in_area = False
            self._total_map_sec += elapsed
        elif self._current_area_kind == "hideout" and (self._completed_runs or self._active_run is not None):
            self._total_hideout_sec += elapsed

        finished_ts = event.timestamp.split()[-1] if event.timestamp else ""

        if kind == "map":
            same_instance = (
                self._active_run is not None
                and self._active_run.area_id == event.area_id
                and bool(event.seed)
                and self._active_run.seed == event.seed
            )
            if same_instance and self._active_run is not None:
                # Portal back into the exact same map instance
                self._active_run.in_area = True
                self._active_run.entered_at = now
            else:
                # Entering a brand-new map -> finalize any previous unfinished map run first
                self._finalize_active_run(finished_at=finished_ts)
                self._active_run = ActiveMapRun(
                    area_id=event.area_id,
                    area_level=event.area_level,
                    seed=event.seed,
                    accumulated_sec=0.0,
                    deaths=0,
                    in_area=True,
                    entered_at=now,
                )
        elif kind == "hideout":
            # Keep active_run paused in case player portals back to same seed;
            # if there is no seed to identify resumption, finalize immediately.
            if self._active_run is not None and not self._active_run.seed:
                self._finalize_active_run(finished_at=finished_ts)
            self._save_daily_stats()
        else:
            # Left endgame to town/campaign -> finalize active run
            self._finalize_active_run(finished_at=finished_ts)

        self._current_area_id = event.area_id
        self._current_area_level = event.area_level
        self._current_area_kind = kind
        self._current_area_since = now

    def on_death(self, _event: DeathEvent) -> None:
        self._rollover_if_new_day()
        self._deaths_today += 1
        if self._current_area_kind == "map" and self._active_run is not None:
            self._active_run.deaths += 1
        self._save_daily_stats()

    def reset_today(self) -> None:
        now = self._clock()
        self._day = self._today_fn()
        self._completed_runs.clear()
        self._total_map_sec = 0.0
        self._total_hideout_sec = 0.0
        self._deaths_today = 0
        self._current_area_since = now
        if self._current_area_kind == "map" and self._active_run is not None:
            self._active_run.accumulated_sec = 0.0
            self._active_run.deaths = 0
            self._active_run.entered_at = now
        else:
            self._active_run = None
        self._save_daily_stats()

    def snapshot(self) -> EndgameSnapshot:
        self._rollover_if_new_day()
        now = self._clock()
        live_elapsed = max(0.0, now - self._current_area_since)

        total_map_sec = self._total_map_sec
        total_hideout_sec = self._total_hideout_sec
        current_elapsed = live_elapsed
        current_map_deaths = 0

        if self._current_area_kind == "map" and self._active_run is not None:
            current_elapsed = self._active_run.accumulated_sec + live_elapsed
            total_map_sec += live_elapsed
            current_map_deaths = self._active_run.deaths
        elif self._current_area_kind == "hideout" and (self._completed_runs or self._active_run is not None):
            total_hideout_sec += live_elapsed

        completed_count = len(self._completed_runs)
        avg_sec = (
            sum(r.duration_sec for r in self._completed_runs) / completed_count
            if completed_count > 0
            else 0.0
        )
        total_endgame_sec = total_map_sec + total_hideout_sec
        hideout_ratio = (total_hideout_sec / total_endgame_sec * 100.0) if total_endgame_sec > 0 else 0.0

        return EndgameSnapshot(
            area_kind=self._current_area_kind,
            current_area_id=self._current_area_id,
            current_area_level=self._current_area_level,
            current_elapsed_sec=current_elapsed,
            maps_completed_today=completed_count,
            avg_map_sec=avg_sec,
            total_map_sec=total_map_sec,
            total_hideout_sec=total_hideout_sec,
            hideout_ratio_pct=round(hideout_ratio, 1),
            deaths_today=self._deaths_today,
            current_map_deaths=current_map_deaths,
            recent_runs=list(reversed(self._completed_runs[-20:])),
        )


class TradeWhisperStore:
    """Keeps recent incoming whispers and builds ToS-safe clipboard quick replies."""

    def __init__(self, max_items: int = 50) -> None:
        self._max_items = max(5, int(max_items))
        self.whispers: list[WhisperEvent] = []

    def add(self, event: WhisperEvent) -> None:
        self.whispers.insert(0, event)
        if len(self.whispers) > self._max_items:
            del self.whispers[self._max_items :]

    def clear(self) -> None:
        self.whispers.clear()

    @staticmethod
    def build_reply_text(sender: str, message_body: str) -> str:
        clean_sender = sender.strip()
        clean_body = message_body.strip()
        if not clean_sender:
            return clean_body
        return f"@{clean_sender} {clean_body}"


def play_trade_alert_sound() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winsound

        winsound.MessageBeep(winsound.MB_ICONASTERISK)
        return True
    except Exception:
        return False
