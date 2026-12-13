from dataclasses import dataclass
from pathlib import Path
import re

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows fallback
    winreg = None

_ZONE_RE = re.compile(
    r'^(?:(\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2})\s+)?.*Generating level (\d+) area "([^"]+)"'
)
_VDF_PATH_RE = re.compile(r'"path"\s+"([^"]+)"', re.IGNORECASE)
_POE2_FOLDER_NAMES = ("流亡黯道2", "Path of Exile 2")
_INITIAL_TAIL_BYTES = 512 * 1024


@dataclass(frozen=True)
class ZoneEvent:
    area_id: str
    area_level: int
    timestamp: str = ""


def parse_zone_line(line: str) -> ZoneEvent | None:
    m = _ZONE_RE.search(line)
    if not m:
        return None
    ts = m.group(1) or ""
    return ZoneEvent(area_id=m.group(3), area_level=int(m.group(2)), timestamp=ts)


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
    """Incrementally tails PoE2 Client.txt for zone-change events."""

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

    def poll(self) -> ZoneEvent | None:
        if self._path is None:
            return None
        try:
            size = self._path.stat().st_size
        except OSError:
            return None

        if not self._initialized:
            start = max(0, size - _INITIAL_TAIL_BYTES)
            self._offset = start
            self._initialized = True
        elif size < self._offset:
            # File truncated or rotated
            self._offset = 0
        elif size == self._offset:
            return None

        try:
            with self._path.open("rb") as f:
                f.seek(self._offset)
                chunk = f.read()
        except OSError:
            return None

        if not chunk:
            return None

        last_nl = chunk.rfind(b"\n")
        if last_nl == -1:
            # Wait for complete line unless this is initial scan of single-line file
            return None

        complete = chunk[: last_nl + 1]
        self._offset += len(complete)
        text = complete.decode("utf-8", errors="replace")

        latest: ZoneEvent | None = None
        for line in text.splitlines():
            ev = parse_zone_line(line)
            if ev is not None:
                latest = ev
        return latest
