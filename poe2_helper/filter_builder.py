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
        "weapon_options": [
            ("daggers", "匕首", ["Daggers"]),
            ("traps", "陷阱", ["Traps"]),
            ("wands", "法杖", ["Wands"]),
            ("staves", "長杖", ["Staves"]),
            ("foci", "法器", ["Foci"]),
            ("bucklers", "輕盾", ["Bucklers"]),
        ],
        "default_weapons": ["daggers", "traps"],
        "legacy_focuses": {
            "explore": ["daggers", "traps"],
            "daggers": ["daggers"],
            "traps": ["traps"],
            "caster": ["wands", "staves", "foci"],
            "none": [],
        },
    },
    "ranger": {
        "label": "遊俠 (Ranger)",
        "defense": "ev",
        "weapon_options": [
            ("bows", "弓箭", ["Bows"]),
            ("quivers", "箭袋", ["Quivers"]),
            ("spears", "長矛", ["Spears"]),
            ("bucklers", "輕盾", ["Bucklers"]),
            ("crossbows", "十字弓", ["Crossbows"]),
        ],
        "default_weapons": ["bows", "quivers"],
        "legacy_focuses": {
            "bows": ["bows", "quivers"],
            "spears": ["spears", "bucklers"],
            "none": [],
        },
    },
    "huntress": {
        "label": "女獵人 (Huntress)",
        "defense": "ev",
        "weapon_options": [
            ("spears", "長矛", ["Spears"]),
            ("bucklers", "輕盾", ["Bucklers"]),
            ("bows", "弓箭", ["Bows"]),
            ("quivers", "箭袋", ["Quivers"]),
            ("sceptres", "權杖（同伴）", ["Sceptres"]),
        ],
        "default_weapons": ["spears", "bucklers"],
        "legacy_focuses": {
            "spears": ["spears", "bucklers"],
            "none": [],
        },
    },
    "monk": {
        "label": "僧侶 (Monk)",
        "defense": "ev_es",
        "weapon_options": [
            ("quarterstaves", "細杖", ["Quarterstaves"]),
            ("daggers", "匕首", ["Daggers"]),
            ("wands", "法杖", ["Wands"]),
            ("staves", "長杖", ["Staves"]),
            ("foci", "法器", ["Foci"]),
            ("bucklers", "輕盾", ["Bucklers"]),
        ],
        "default_weapons": ["quarterstaves"],
        "legacy_focuses": {
            "quarterstaves": ["quarterstaves"],
            "none": [],
        },
    },
    "witch": {
        "label": "女巫 (Witch)",
        "defense": "es",
        "weapon_options": [
            ("sceptres", "權杖", ["Sceptres"]),
            ("wands", "法杖", ["Wands"]),
            ("foci", "法器", ["Foci"]),
            ("staves", "長杖", ["Staves"]),
            ("shields", "盾牌", ["Crest Shields", "Tower Shields"]),
        ],
        "default_weapons": ["sceptres", "wands", "foci"],
        "legacy_focuses": {
            "minions": ["sceptres", "wands", "foci"],
            "spells": ["wands", "staves", "foci"],
            "none": [],
        },
    },
    "sorceress": {
        "label": "女術士 (Sorceress)",
        "defense": "es",
        "weapon_options": [
            ("wands", "法杖", ["Wands"]),
            ("staves", "長杖", ["Staves"]),
            ("foci", "法器", ["Foci"]),
            ("sceptres", "權杖（精魂）", ["Sceptres"]),
            ("shields", "盾牌", ["Crest Shields", "Tower Shields"]),
        ],
        "default_weapons": ["wands", "staves", "foci"],
        "legacy_focuses": {
            "spells": ["wands", "staves", "foci"],
            "none": [],
        },
    },
    "warrior": {
        "label": "戰士 (Warrior)",
        "defense": "ar",
        "weapon_options": [
            ("one_hand_maces", "單手錘", ["One Hand Maces"]),
            ("two_hand_maces", "雙手錘", ["Two Hand Maces"]),
            ("shields", "盾牌", ["Tower Shields", "Targes", "Crest Shields"]),
            ("one_hand_swords", "單手劍", ["One Hand Swords"]),
            ("two_hand_swords", "雙手劍", ["Two Hand Swords"]),
            ("crossbows", "十字弓", ["Crossbows"]),
        ],
        "default_weapons": ["one_hand_maces", "two_hand_maces", "shields"],
        "legacy_focuses": {
            "maces": ["one_hand_maces", "two_hand_maces", "shields"],
            "swords": ["one_hand_swords", "two_hand_swords"],
            "none": [],
        },
    },
    "mercenary": {
        "label": "傭兵 (Mercenary)",
        "defense": "ar_ev",
        "weapon_options": [
            ("crossbows", "十字弓", ["Crossbows"]),
            ("bows", "弓箭", ["Bows"]),
            ("quivers", "箭袋", ["Quivers"]),
            ("one_hand_swords", "單手劍", ["One Hand Swords"]),
            ("two_hand_swords", "雙手劍", ["Two Hand Swords"]),
            ("shields", "盾牌", ["Targes", "Tower Shields", "Bucklers"]),
        ],
        "default_weapons": ["crossbows"],
        "legacy_focuses": {
            "crossbows": ["crossbows"],
            "none": [],
        },
    },
    "druid": {
        "label": "德魯伊 (Druid)",
        "defense": "ar_es",
        "weapon_options": [
            ("talismans", "變形魔符", ["Talismans"]),
            ("staves", "長杖", ["Staves"]),
            ("wands", "法杖", ["Wands"]),
            ("foci", "法器", ["Foci"]),
            ("sceptres", "權杖", ["Sceptres"]),
            ("shields", "盾牌", ["Crest Shields", "Tower Shields"]),
        ],
        "default_weapons": ["talismans"],
        "legacy_focuses": {
            "talismans": ["talismans"],
            "spells": ["staves", "wands", "foci"],
            "none": [],
        },
    },
    "duelist": {
        "label": "決鬥者 (Duelist)",
        "defense": "ar_ev",
        "weapon_options": [
            ("one_hand_swords", "單手劍", ["One Hand Swords"]),
            ("two_hand_swords", "雙手劍", ["Two Hand Swords"]),
            ("shields", "盾牌", ["Targes", "Bucklers", "Tower Shields", "Crest Shields"]),
            ("spears", "長矛", ["Spears"]),
            ("one_hand_maces", "單手錘", ["One Hand Maces"]),
            ("crossbows", "十字弓", ["Crossbows"]),
        ],
        "default_weapons": ["one_hand_swords", "two_hand_swords", "shields"],
        "legacy_focuses": {
            "swords": ["one_hand_swords", "two_hand_swords", "shields"],
            "none": [],
        },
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


def summarize_weapon_selection(class_id: str, selected_ids: list[str]) -> tuple[str, str, list[str]]:
    """Return (focus_key, summary_label, poe2_item_classes) for selected option IDs."""
    preset = CLASS_PRESETS[class_id]
    option_order = [opt[0] for opt in preset["weapon_options"]]
    option_map = {opt[0]: opt for opt in preset["weapon_options"]}
    normalized = [oid for oid in option_order if oid in selected_ids]

    labels: list[str] = []
    weapon_classes: list[str] = []
    seen: set[str] = set()
    for oid in normalized:
        _, label, classes = option_map[oid]
        labels.append(label)
        for cls_name in classes:
            if cls_name not in seen:
                seen.add(cls_name)
                weapon_classes.append(cls_name)

    summary_label = " + ".join(labels) if labels else "不額外高亮（純 NeverSink）"

    focus_key = ""
    for legacy_key, legacy_ids in preset["legacy_focuses"].items():
        if normalized == legacy_ids:
            focus_key = legacy_key
            break
    if not focus_key:
        if not normalized:
            focus_key = "none"
        elif len(normalized) == 1:
            focus_key = normalized[0]
        else:
            focus_key = "custom"

    return focus_key, summary_label, weapon_classes


def resolve_weapon_selection(
    cfg: AppConfig,
) -> tuple[str, dict, list[str], str, str, list[str]]:
    """Resolve class preset and active weapon option IDs, focus key, label, and PoE2 classes."""
    class_id = cfg.class_id if cfg.class_id in CLASS_PRESETS else "shadow"
    preset = CLASS_PRESETS[class_id]
    option_order = [opt[0] for opt in preset["weapon_options"]]
    option_set = set(option_order)

    if cfg.weapon_highlights is not None:
        if len(cfg.weapon_highlights) == 0:
            selected_ids: list[str] = []
        else:
            valid = [oid for oid in option_order if oid in cfg.weapon_highlights]
            selected_ids = valid if valid else list(preset["default_weapons"])
    else:
        legacy_focuses = preset["legacy_focuses"]
        if cfg.weapon_focus in legacy_focuses:
            selected_ids = list(legacy_focuses[cfg.weapon_focus])
        elif cfg.weapon_focus in option_set:
            selected_ids = [cfg.weapon_focus]
        else:
            selected_ids = list(preset["default_weapons"])

    focus_key, summary_label, weapon_classes = summarize_weapon_selection(class_id, selected_ids)
    return class_id, preset, selected_ids, focus_key, summary_label, weapon_classes


def resolve_preset(cfg: AppConfig) -> tuple[str, dict, tuple[str, str, list[str]]]:
    class_id, preset, _, focus_key, summary_label, weapon_classes = resolve_weapon_selection(cfg)
    return class_id, preset, (focus_key, summary_label, weapon_classes)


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
