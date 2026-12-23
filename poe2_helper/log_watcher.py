from dataclasses import dataclass, field
from pathlib import Path
import re

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows fallback
    winreg = None

_ZONE_RE = re.compile(
    r'^(?:(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s+)?.*Generating level (\d+) area "([^"]+)"(?:\s+with seed (\d+))?'
)
_WHISPER_RE = re.compile(
    r"^(?:(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s+)?.*\[INFO Client \d+\]\s+@(?:From|來自)\s+(?:<[^>]+>\s+)?([^:：]+)[:：]\s*(.+)$"
)
_DEATH_RE = re.compile(
    r"^(?:(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s+)?.*\[INFO Client \d+\]\s*:\s+([^\s:：]+)\s+(?:has been slain|has committed suicide|已死亡|已被擊殺|被擊殺了|已自殺)[。.]?\s*$"
)
_EN_TRADE_RE = re.compile(
    r"(?:Hi,\s*)?I(?:'d| would) like to buy your\s+(.+?)(?:\s+listed for\s+(.+?))(?:\s+in\s+.+?)?(?:\s*\(stash tab \"([^\"]+)\";\s*position:\s*left\s*(\d+),\s*top\s*(\d+)\))?\s*$",
    re.IGNORECASE,
)
_EN_TRADE_BULK_RE = re.compile(
    r"(?:Hi,\s*)?I(?:'d| would) like to buy your\s+(.+?)\s+for my\s+(.+?)(?:\s+in\s+.+)?$",
    re.IGNORECASE,
)
_ZH_TRADE_RE = re.compile(
    r"(?:你好[，,]?\s*)?(?:我想購買你的|我想買你的)\s*(.+?)(?:\s*[，,]?\s*(?:標價|價格為|價格)\s*(.+?))(?:\s+在\s+.+?)?(?:\s*[\(（]倉庫頁\s*\"([^\"]+)\"[;；]\s*位置[:：]\s*左\s*(\d+)[,，]\s*上\s*(\d+)[\)）])?\s*$"
)
_ZH_STASH_RE = re.compile(
    r"[\(（]倉庫頁\s*\"([^\"]+)\"[;；]\s*位置[:：]\s*左\s*(\d+)[,，]\s*上\s*(\d+)[\)）]"
)
_EN_STASH_RE = re.compile(
    r'\(stash tab "([^"]+)";\s*position:\s*left\s*(\d+),\s*top\s*(\d+)\)',
    re.IGNORECASE,
)
_TRADE_KEYWORDS = (
    "would like to buy your",
    "like to buy your",
    "listed for",
    "stash tab",
    "我想購買你的",
    "我想買你的",
    "倉庫頁",
    "標價",
)
_VDF_PATH_RE = re.compile(r'"path"\s+"([^"]+)"', re.IGNORECASE)
_POE2_FOLDER_NAMES = ("流亡黯道2", "Path of Exile 2")
_INITIAL_TAIL_BYTES = 512 * 1024


@dataclass(frozen=True)
class ZoneEvent:
    area_id: str
    area_level: int
    timestamp: str = ""
    seed: str = ""


@dataclass(frozen=True)
class DeathEvent:
    character: str
    timestamp: str = ""


@dataclass(frozen=True)
class WhisperEvent:
    sender: str
    message: str
    timestamp: str = ""
    is_trade: bool = False
    item_name: str = ""
    price: str = ""
    stash_info: str = ""


@dataclass
class LogPollResult:
    zone_events: list[ZoneEvent] = field(default_factory=list)
    whispers: list[WhisperEvent] = field(default_factory=list)
    deaths: list[DeathEvent] = field(default_factory=list)
    is_initial_scan: bool = False


def parse_zone_line(line: str) -> ZoneEvent | None:
    m = _ZONE_RE.search(line)
    if not m:
        return None
    ts = m.group(1) or ""
    seed = m.group(4) or ""
    return ZoneEvent(area_id=m.group(3), area_level=int(m.group(2)), timestamp=ts, seed=seed)


def parse_death_line(line: str) -> DeathEvent | None:
    m = _DEATH_RE.search(line)
    if not m:
        return None
    return DeathEvent(character=m.group(2).strip(), timestamp=m.group(1) or "")


def parse_whisper_line(line: str) -> WhisperEvent | None:
    m = _WHISPER_RE.search(line)
    if not m:
        return None
    ts = m.group(1) or ""
    sender = m.group(2).strip()
    msg = m.group(3).strip()
    if not sender or not msg:
        return None

    low_msg = msg.lower()
    is_trade = any(kw in low_msg for kw in _TRADE_KEYWORDS)
    item_name = ""
    price = ""
    stash_info = ""

    tm_en = _EN_TRADE_RE.search(msg)
    tm_zh = _ZH_TRADE_RE.search(msg) if not tm_en else None
    tm_bulk = _EN_TRADE_BULK_RE.search(msg) if not (tm_en or tm_zh) else None

    if tm_en:
        is_trade = True
        item_name = tm_en.group(1).strip()
        price = (tm_en.group(2) or "").strip()
        if tm_en.group(3):
            stash_info = f"{tm_en.group(3)} (左{tm_en.group(4)}, 上{tm_en.group(5)})"
    elif tm_zh:
        is_trade = True
        item_name = tm_zh.group(1).strip()
        price = (tm_zh.group(2) or "").strip()
        if tm_zh.group(3):
            stash_info = f"{tm_zh.group(3)} (左{tm_zh.group(4)}, 上{tm_zh.group(5)})"
    elif tm_bulk:
        is_trade = True
        item_name = tm_bulk.group(1).strip()
        price = tm_bulk.group(2).strip()

    if not stash_info:
        sm = _ZH_STASH_RE.search(msg) or _EN_STASH_RE.search(msg)
        if sm:
            stash_info = f"{sm.group(1)} (左{sm.group(2)}, 上{sm.group(3)})"

    return WhisperEvent(
        sender=sender,
        message=msg,
        timestamp=ts,
        is_trade=is_trade,
        item_name=item_name,
        price=price,
        stash_info=stash_info,
    )


def parse_steam_library_paths(vdf_text: str) -> list[Path]:
    paths: list[Path] = []
    seen: set[str] = set()
    for m in _VDF_PATH_RE.finditer(vdf_text):
        raw = m.group(1).replace("\\\\", "\\")
        key = raw.lower()
        if key not in seen:
            seen.add(key)
            paths.append(Path(raw))
    return paths


def _steam_root_from_registry() -> Path | None:
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            val, _ = winreg.QueryValueEx(key, "SteamPath")
            if isinstance(val, str) and val.strip():
                return Path(val)
    except OSError:
        return None
    return None


def detect_client_log() -> Path | None:
    libraries: list[Path] = []
    steam_root = _steam_root_from_registry()
    if steam_root is not None:
        libraries.append(steam_root)
        vdf = steam_root / "steamapps" / "libraryfolders.vdf"
        if vdf.exists():
            try:
                libraries.extend(parse_steam_library_paths(vdf.read_text(encoding="utf-8", errors="replace")))
            except OSError:
                pass

    libraries.extend(
        [
            Path(r"C:\Program Files (x86)\Steam"),
            Path(r"D:\SteamLibrary"),
            Path(r"E:\SteamLibrary"),
            Path(r"F:\SteamLibrary"),
        ]
    )

    candidates: list[Path] = []
    seen: set[str] = set()
    for lib in libraries:
        for folder in _POE2_FOLDER_NAMES:
            p = lib / "steamapps" / "common" / folder / "logs" / "Client.txt"
            key = str(p).lower()
            if key not in seen and p.exists():
                seen.add(key)
                candidates.append(p)

    standalone = Path(r"C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2 Taiwan\logs\Client.txt")
    if str(standalone).lower() not in seen and standalone.exists():
        candidates.append(standalone)

    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


class ClientLogWatcher:
    """Incrementally tails PoE2 Client.txt for zone, whisper, and death events."""

    def __init__(self, log_path: Path | None) -> None:
        self._path: Path | None = log_path
        self._offset: int = 0
        self._initialized: bool = False

    @property
    def log_path(self) -> Path | None:
        return self._path

    def set_path(self, log_path: Path | None) -> None:
        self._path = log_path
        self._offset = 0
        self._initialized = False

    def poll_events(self) -> LogPollResult:
        if self._path is None:
            return LogPollResult()
        try:
            size = self._path.stat().st_size
        except OSError:
            return LogPollResult()

        is_initial = False
        if not self._initialized:
            start = max(0, size - _INITIAL_TAIL_BYTES)
            self._offset = start
            self._initialized = True
            is_initial = True
        elif size < self._offset:
            # File truncated or rotated
            self._offset = 0
        elif size == self._offset:
            return LogPollResult()

        try:
            with self._path.open("rb") as f:
                f.seek(self._offset)
                chunk = f.read()
        except OSError:
            return LogPollResult()

        if not chunk:
            return LogPollResult(is_initial_scan=is_initial)

        last_nl = chunk.rfind(b"\n")
        if last_nl == -1:
            # Wait for complete line unless this is initial scan of single-line file
            return LogPollResult(is_initial_scan=is_initial)

        complete = chunk[: last_nl + 1]
        self._offset += len(complete)
        text = complete.decode("utf-8", errors="replace")

        result = LogPollResult(is_initial_scan=is_initial)
        for line in text.splitlines():
            ev = parse_zone_line(line)
            if ev is not None:
                result.zone_events.append(ev)
                continue
            wev = parse_whisper_line(line)
            if wev is not None:
                result.whispers.append(wev)
                continue
            dev = parse_death_line(line)
            if dev is not None:
                result.deaths.append(dev)
        return result

    def poll(self) -> ZoneEvent | None:
        res = self.poll_events()
        return res.zone_events[-1] if res.zone_events else None
