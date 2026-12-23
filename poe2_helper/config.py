from dataclasses import asdict, dataclass, field, fields
import json
from pathlib import Path

ACTIVE_FILTER_FILENAME = "PoE2_Auto_Active.filter"


def default_poe2_dir() -> Path:
    docs = Path.home() / "Documents" / "My Games" / "Path of Exile 2"
    if docs.exists():
        return docs
    onedrive_docs = Path.home() / "OneDrive" / "Documents" / "My Games" / "Path of Exile 2"
    if onedrive_docs.exists():
        return onedrive_docs
    return docs


@dataclass
class AppConfig:
    class_id: str = "shadow"
    weapon_focus: str = "explore"
    weapon_highlights: list[str] | None = None
    strictness: str = "0-SOFT"
    highlight_defense: bool = True
    highlight_boots: bool = True
    output_dir: str = field(default_factory=lambda: str(default_poe2_dir()))
    cached_version: str = ""
    client_log_path: str = ""
    overlay_visible: bool = True
    overlay_click_through: bool = True
    overlay_poe_only: bool = True
    overlay_opacity: float = 0.85
    overlay_font_size: int = 12
    overlay_x: int = -1
    overlay_y: int = 40
    affix_watch_enabled: bool = True
    affix_poe_only: bool = True
    affix_popup_mode: str = "cursor"
    affix_popup_seconds: int = 6
    endgame_overlay_enabled: bool = True
    waystone_check_enabled: bool = True
    trade_alert_enabled: bool = True
    trade_alert_sound: bool = True
    trade_popup_seconds: int = 12


def load_config(path: Path) -> AppConfig:
    defaults = AppConfig()
    if not path.exists():
        return defaults
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return defaults
    if not isinstance(raw, dict):
        return defaults

    kwargs = asdict(defaults)
    for f in fields(AppConfig):
        if f.name not in raw:
            continue
        val = raw[f.name]
        default_val = kwargs[f.name]
        if f.name == "weapon_highlights":
            if val is None:
                kwargs[f.name] = None
            elif isinstance(val, list) and all(isinstance(item, str) for item in val):
                kwargs[f.name] = list(val)
        elif type(val) is type(default_val):
            kwargs[f.name] = val
        elif isinstance(default_val, float) and type(val) is int:
            kwargs[f.name] = float(val)
    return AppConfig(**kwargs)


def save_config(path: Path, cfg: AppConfig) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(cfg), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
