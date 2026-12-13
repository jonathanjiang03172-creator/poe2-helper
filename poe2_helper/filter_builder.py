import os
from pathlib import Path
import tempfile

from poe2_helper.config import ACTIVE_FILTER_FILENAME, AppConfig

DEFENSE_LABELS: dict[str, str] = {
    "ev_es": "閃避 / 護盾防具高亮（拓荒 AreaLevel <= 65）",
    "ev": "閃避防具高亮（拓荒 AreaLevel <= 65）",
    "es": "護盾防具高亮（拓荒 AreaLevel <= 65）",
    "ar": "護甲防具高亮（拓荒 AreaLevel <= 65）",
    "ar_ev": "護甲 / 閃避防具高亮（拓荒 AreaLevel <= 65）",
    "ar_es": "護甲 / 護盾防具高亮（拓荒 AreaLevel <= 65）",
}

CLASS_PRESETS: dict[str, dict] = {
    "shadow": {
        "label": "暗影刺客 (Shadow)",
        "defense": "ev_es",
        "focuses": [
            ("explore", "拓荒摸索（匕首 + 陷阱）", ["Daggers", "Traps"]),
            ("daggers", "純匕首（近戰 / 毒 / 暴擊）", ["Daggers"]),
            ("traps", "純陷阱", ["Traps"]),
            ("caster", "法術路線（法杖 / 長杖 / 法器）", ["Wands", "Staves", "Foci"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
    "ranger": {
        "label": "遊俠 (Ranger)",
        "defense": "ev",
        "focuses": [
            ("bows", "弓箭 + 箭袋", ["Bows", "Quivers"]),
            ("spears", "長矛 + 輕盾", ["Spears", "Bucklers"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
    "huntress": {
        "label": "女獵人 (Huntress)",
        "defense": "ev",
        "focuses": [
            ("spears", "長矛 + 輕盾", ["Spears", "Bucklers"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
    "monk": {
        "label": "僧侶 (Monk)",
        "defense": "ev_es",
        "focuses": [
            ("quarterstaves", "細杖（Quarterstaves）", ["Quarterstaves"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
    "witch": {
        "label": "女巫 (Witch)",
        "defense": "es",
        "focuses": [
            ("minions", "召喚 / 權杖 + 法杖", ["Sceptres", "Wands", "Foci"]),
            ("spells", "法術（法杖 / 長杖 / 法器）", ["Wands", "Staves", "Foci"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
    "sorceress": {
        "label": "女術士 (Sorceress)",
        "defense": "es",
        "focuses": [
            ("spells", "元素法術（法杖 / 長杖 / 法器）", ["Wands", "Staves", "Foci"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
    "warrior": {
        "label": "戰士 (Warrior)",
        "defense": "ar",
        "focuses": [
            ("maces", "單手 / 雙手錘 + 盾", ["One Hand Maces", "Two Hand Maces", "Tower Shields"]),
            ("swords", "單手 / 雙手劍", ["One Hand Swords", "Two Hand Swords"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
    "mercenary": {
        "label": "傭兵 (Mercenary)",
        "defense": "ar_ev",
        "focuses": [
            ("crossbows", "十字弓（Crossbows）", ["Crossbows"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
    "druid": {
        "label": "德魯伊 (Druid)",
        "defense": "ar_es",
        "focuses": [
            ("talismans", "變形魔符（Talismans）", ["Talismans"]),
            ("spells", "自然法術（長杖 / 法杖 / 法器）", ["Staves", "Wands", "Foci"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
    "duelist": {
        "label": "決鬥者 (Duelist)",
        "defense": "ar_ev",
        "focuses": [
            ("swords", "單手 / 雙手劍 + 盾", ["One Hand Swords", "Two Hand Swords", "Bucklers", "Crest Shields"]),
            ("none", "不額外高亮（純 NeverSink）", []),
        ],
    },
}

_ARMOUR_CLASSES = '"Body Armours" "Helmets" "Gloves" "Boots"'

# Keep leveling highlights strictly scoped so NeverSink's endgame strictness
# and high-value Exceptional/Exotic rules (Quality>=21, Sockets>=2, Corrupted,
# Enchanted, Identified special mods, UnidentifiedItemTier>=2) are never shadowed.
_SAFE_LEVELING_GUARDS = (
    "\tUnidentifiedItemTier <= 1\n"
    "\tAreaLevel <= 65\n"
    "\tIdentified False\n"
    "\tCorrupted False\n"
    "\tAnyEnchantment False\n"
    "\tQuality < 20\n"
    "\tSockets <= 1\n"
)


def resolve_preset(cfg: AppConfig) -> tuple[str, dict, tuple[str, str, list[str]]]:
    class_id = cfg.class_id if cfg.class_id in CLASS_PRESETS else "shadow"
    preset = CLASS_PRESETS[class_id]
    focus_map = {item[0]: item for item in preset["focuses"]}
    focus = focus_map.get(cfg.weapon_focus, preset["focuses"][0])
    return class_id, preset, focus


def _defense_rules(defense_type: str) -> list[str]:
    rules: list[str] = []
    if defense_type == "ev_es":
        rules.append(
            "Show # PoE2Helper - Leveling Hybrid EV/ES Armour\n"
            f"\tClass == {_ARMOUR_CLASSES}\n"
            "\tRarity Magic Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tBaseEvasion > 0\n"
            "\tBaseEnergyShield > 0\n"
            "\tSetBorderColor 80 220 255 255\n"
            "\tSetFontSize 38\n"
            "\tMinimapIcon 2 Cyan Circle"
        )
        rules.append(
            "Show # PoE2Helper - Leveling Rare Evasion Armour\n"
            f"\tClass == {_ARMOUR_CLASSES}\n"
            "\tRarity Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tBaseEvasion > 0\n"
            "\tSetBorderColor 80 220 180 255\n"
            "\tSetFontSize 36"
        )
        rules.append(
            "Show # PoE2Helper - Leveling Rare Energy Shield Armour\n"
            f"\tClass == {_ARMOUR_CLASSES}\n"
            "\tRarity Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tBaseEnergyShield > 0\n"
            "\tSetBorderColor 100 180 255 255\n"
            "\tSetFontSize 36"
        )
    elif defense_type == "ev":
        rules.append(
            "Show # PoE2Helper - Leveling Evasion Armour\n"
            f"\tClass == {_ARMOUR_CLASSES}\n"
            "\tRarity Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tBaseEvasion > 0\n"
            "\tSetBorderColor 80 230 140 255\n"
            "\tSetFontSize 38\n"
            "\tMinimapIcon 2 Green Circle"
        )
    elif defense_type == "es":
        rules.append(
            "Show # PoE2Helper - Leveling Energy Shield Armour\n"
            f"\tClass == {_ARMOUR_CLASSES}\n"
            "\tRarity Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tBaseEnergyShield > 0\n"
            "\tSetBorderColor 100 180 255 255\n"
            "\tSetFontSize 38\n"
            "\tMinimapIcon 2 Blue Circle"
        )
    elif defense_type == "ar":
        rules.append(
            "Show # PoE2Helper - Leveling Armour Gear\n"
            f"\tClass == {_ARMOUR_CLASSES}\n"
            "\tRarity Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tBaseArmour > 0\n"
            "\tSetBorderColor 240 160 80 255\n"
            "\tSetFontSize 38\n"
            "\tMinimapIcon 2 Orange Circle"
        )
    elif defense_type == "ar_ev":
        rules.append(
            "Show # PoE2Helper - Leveling Hybrid AR/EV Armour\n"
            f"\tClass == {_ARMOUR_CLASSES}\n"
            "\tRarity Magic Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tBaseArmour > 0\n"
            "\tBaseEvasion > 0\n"
            "\tSetBorderColor 220 200 90 255\n"
            "\tSetFontSize 38\n"
            "\tMinimapIcon 2 Yellow Circle"
        )
    elif defense_type == "ar_es":
        rules.append(
            "Show # PoE2Helper - Leveling Hybrid AR/ES Armour\n"
            f"\tClass == {_ARMOUR_CLASSES}\n"
            "\tRarity Magic Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tBaseArmour > 0\n"
            "\tBaseEnergyShield > 0\n"
            "\tSetBorderColor 200 160 255 255\n"
            "\tSetFontSize 38\n"
            "\tMinimapIcon 2 Purple Circle"
        )
    return rules


def build_highlight_block(cfg: AppConfig) -> str:
    _, preset, (_, focus_label, weapon_classes) = resolve_preset(cfg)
    blocks: list[str] = []

    if weapon_classes:
        class_expr = " ".join(f'"{c}"' for c in weapon_classes)
        blocks.append(
            "Show # PoE2Helper - Leveling Rare Weapons\n"
            f"\tClass == {class_expr}\n"
            "\tRarity Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tSetBorderColor 0 255 210 255\n"
            "\tSetFontSize 42\n"
            "\tPlayEffect Cyan Temp\n"
            "\tMinimapIcon 1 Cyan Star"
        )
        blocks.append(
            "Show # PoE2Helper - Leveling Magic Weapons\n"
            f"\tClass == {class_expr}\n"
            "\tRarity Magic\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tSetBorderColor 90 210 255 255\n"
            "\tSetFontSize 38\n"
            "\tMinimapIcon 2 Cyan Triangle"
        )

    if cfg.highlight_boots:
        blocks.append(
            "Show # PoE2Helper - Leveling Boots (Check Movement Speed)\n"
            '\tClass == "Boots"\n'
            "\tRarity Magic Rare\n"
            f"{_SAFE_LEVELING_GUARDS}"
            "\tSetBorderColor 255 215 0 255\n"
            "\tSetFontSize 40\n"
            "\tPlayEffect Yellow Temp\n"
            "\tMinimapIcon 2 Yellow Diamond"
        )

    if cfg.highlight_defense:
        blocks.extend(_defense_rules(preset["defense"]))

    if not blocks:
        return (
            "# === PoE2 Helper Custom Layer: Disabled (Pure NeverSink) ===\n"
        )

    header = (
        "#====================================================================\n"
        f"# PoE2 Helper Custom Highlight Layer — {preset['label']} / {focus_label}\n"
        "# Scoped to leveling (AreaLevel <= 65) non-exotic Magic/Rare gear.\n"
        "# Never shadows Uniques, Exotic/Exceptional drops, Currency, or Endgame.\n"
        "#====================================================================\n"
    )
    return header + "\n\n".join(blocks) + "\n\n#=== End PoE2 Helper Custom Layer ===\n"


def compose_filter(base_filter_text: str, cfg: AppConfig, base_version: str = "") -> str:
    _, preset, (_, focus_label, _) = resolve_preset(cfg)
    meta = (
        "# Generated by PoE2 Helper\n"
        f"# Base: NeverSink {cfg.strictness} (v{base_version or 'unknown'})\n"
        f"# Profile: {preset['label']} | {focus_label}\n\n"
    )
    highlight = build_highlight_block(cfg)
    return meta + highlight + "\n" + base_filter_text


def write_active_filter(output_dir: Path, filter_text: str) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / ACTIVE_FILTER_FILENAME
    try:
        fd, tmp_name = tempfile.mkstemp(dir=str(output_dir), suffix=".tmp")
    except (PermissionError, FileNotFoundError) as exc:
        if output_dir.exists():
            raise PermissionError(
                f"寫入 {output_dir} 被系統阻擋（通常是 Windows 安全性「受控資料夾存取」封鎖了 python.exe / pythonw.exe）。"
                "請在 Windows 安全性允許 Python 存取受控資料夾，或先改輸出到其他資料夾再複製。"
            ) from exc
        raise
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(filter_text)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return target
