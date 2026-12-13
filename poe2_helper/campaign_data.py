from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile


@dataclass(frozen=True)
class ZoneInfo:
    area_id: str
    act: int
    name_zh: str
    name_en: str
    level: int
    reward_id: str = ""
    reward_text: str = ""
    boss: str = ""
    layout_tip: str = ""
    is_town: bool = False


def default_zones_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "campaign_zones.json"


def load_campaign_zones(path: Path) -> dict[str, ZoneInfo]:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, list):
        return {}

    zones: dict[str, ZoneInfo] = {}
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        area_id = entry.get("area_id")
        if not isinstance(area_id, str) or not area_id.strip():
            continue
        try:
            zones[area_id] = ZoneInfo(
                area_id=area_id,
                act=int(entry.get("act", 0)),
                name_zh=str(entry.get("name_zh", area_id)),
                name_en=str(entry.get("name_en", "")),
                level=int(entry.get("level", 0)),
                reward_id=str(entry.get("reward_id", "")),
                reward_text=str(entry.get("reward_text", "")),
                boss=str(entry.get("boss", "")),
                layout_tip=str(entry.get("layout_tip", "")),
                is_town=bool(entry.get("is_town", False)),
            )
        except (TypeError, ValueError):
            continue
    return zones


def list_act_rewards(zones: dict[str, ZoneInfo], act: int) -> list[ZoneInfo]:
    seen: set[str] = set()
    items: list[ZoneInfo] = []
    for z in zones.values():
        if z.act == act and z.reward_id and z.reward_id not in seen:
            seen.add(z.reward_id)
            items.append(z)
    items.sort(key=lambda z: (z.level, z.area_id))
    return items


def load_progress(path: Path) -> set[str]:
    if not path.exists():
        return set()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    if not isinstance(raw, dict):
        return set()
    completed = raw.get("completed")
    if not isinstance(completed, list):
        return set()
    return {item for item in completed if isinstance(item, str) and item}


def save_progress(path: Path, completed: set[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"completed": sorted(completed)}, indent=2, ensure_ascii=False)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(payload)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
