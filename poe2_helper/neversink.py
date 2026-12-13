import json
import os
from pathlib import Path
import re
import tempfile
from typing import Callable
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

REPO = "NeverSinkDev/NeverSink-Filter-for-PoE2"
RELEASES_API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RAW_BASE_URL = f"https://raw.githubusercontent.com/{REPO}/main"
USER_AGENT = "poe2-helper/1.0"

STRICTNESS_LEVELS: list[tuple[str, str, str]] = [
    ("0-SOFT", "0-SOFT（拓荒推薦）", "NeverSink's filter 2 - 0-SOFT.filter"),
    ("1-REGULAR", "1-REGULAR（拓荒後期 / 初進圖）", "NeverSink's filter 2 - 1-REGULAR.filter"),
    ("2-SEMI-STRICT", "2-SEMI-STRICT（一般刷圖）", "NeverSink's filter 2 - 2-SEMI-STRICT.filter"),
    ("3-STRICT", "3-STRICT（中階刷圖）", "NeverSink's filter 2 - 3-STRICT.filter"),
    ("4-VERY-STRICT", "4-VERY-STRICT（高階速刷）", "NeverSink's filter 2 - 4-VERY-STRICT.filter"),
    ("5-UBER-STRICT", "5-UBER-STRICT（極限速刷）", "NeverSink's filter 2 - 5-UBER-STRICT.filter"),
    ("6-UBER-PLUS-STRICT", "6-UBER-PLUS-STRICT（只撿高價）", "NeverSink's filter 2 - 6-UBER-PLUS-STRICT.filter"),
]

_STRICTNESS_FILE_MAP: dict[str, str] = {key: fname for key, _, fname in STRICTNESS_LEVELS}
_VERSION_RE = re.compile(r"^#\s*VERSION:\s*([^\r\n]+)", re.MULTILINE)
_RULE_RE = re.compile(r"^(?:Show|Hide)(?:\s|$)", re.MULTILINE)


def _default_fetch(url: str) -> bytes:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=15) as resp:
        return resp.read()


def raw_url_for(strictness: str) -> str:
    fname = _STRICTNESS_FILE_MAP[strictness]
    return f"{RAW_BASE_URL}/{quote(fname)}"


def parse_filter_version(text: str) -> str:
    m = _VERSION_RE.search(text)
    return m.group(1).strip() if m else "unknown"


def is_valid_neversink_filter(text: str) -> bool:
    if not text or "NeverSink" not in text[:1000]:
        return False
    return _RULE_RE.search(text) is not None


def fetch_latest_version(fetcher: Callable[[str], bytes] | None = None) -> str:
    fetch = fetcher or _default_fetch
    try:
        data = json.loads(fetch(RELEASES_API_URL).decode("utf-8"))
        tag = str(data.get("tag_name", "")).strip()
        if tag:
            return tag
    except (OSError, URLError, json.JSONDecodeError, UnicodeDecodeError):
        pass

    try:
        raw_text = fetch(raw_url_for("0-SOFT")).decode("utf-8", errors="replace")
        if is_valid_neversink_filter(raw_text):
            ver = parse_filter_version(raw_text)
            return "" if ver == "unknown" else ver
    except (OSError, URLError):
        pass
    return ""


def _cache_path(strictness: str, cache_dir: Path) -> Path:
    fname = _STRICTNESS_FILE_MAP[strictness]
    return cache_dir / fname


def download_strictness(
    strictness: str,
    cache_dir: Path,
    fetcher: Callable[[str], bytes] | None = None,
) -> tuple[Path, str]:
    fetch = fetcher or _default_fetch
    url = raw_url_for(strictness)
    raw_bytes = fetch(url)
    text = raw_bytes.decode("utf-8", errors="replace")
    if not is_valid_neversink_filter(text):
        raise ValueError(f"下載內容不是有效的 NeverSink 過濾器（{strictness}）")

    cache_dir.mkdir(parents=True, exist_ok=True)
    target = _cache_path(strictness, cache_dir)
    fd, tmp_name = tempfile.mkstemp(dir=str(cache_dir), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    return target, parse_filter_version(text)


def get_cached_filter(strictness: str, cache_dir: Path) -> tuple[str | None, str]:
    if strictness not in _STRICTNESS_FILE_MAP:
        return None, ""
    target = _cache_path(strictness, cache_dir)
    if not target.exists():
        return None, ""
    try:
        text = target.read_text(encoding="utf-8")
    except OSError:
        return None, ""
    if not is_valid_neversink_filter(text):
        return None, ""
    return text, parse_filter_version(text)
