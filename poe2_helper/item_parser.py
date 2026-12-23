from dataclasses import dataclass, field
import re

_RANGE_PAIR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:到|至|-|–)\s*(\d+(?:\.\d+)?)")
_ROLL_ANNOTATION_RE = re.compile(r"\(\s*\d+(?:\.\d+)?\s*(?:-|–|~|到|至)\s*\d+(?:\.\d+)?\s*\)")
_FIRST_NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")
_MOD_HEADER_RE = re.compile(
    r"^\{\s*(?:(?:破裂|褻瀆|工藝|附魔|Fractured|Desecrated|Crafted|Enchant)\s*)*"
    r"(前綴|後綴|固定詞綴|Prefix|Suffix|Implicit)\b.*\}$",
    re.IGNORECASE,
)
_MOD_TIER_RE = re.compile(r"(?:階層|Tier)\s*[：:]\s*(\d+)", re.IGNORECASE)

_WEAPON_CLASSES = {
    "匕首", "陷阱", "弓", "十字弓", "單手劍", "雙手劍", "單手錘", "雙手錘",
    "單手斧", "雙手斧", "細杖", "長矛", "長杖", "法杖", "權杖", "魔符", "爪",
    "daggers", "traps", "bows", "crossbows", "one hand swords", "two hand swords",
    "one hand maces", "two hand maces", "one hand axes", "two hand axes",
    "quarterstaves", "spears", "staves", "wands", "sceptres", "talismans", "claws",
}
_BOOTS_CLASSES = {"鞋子", "長靴", "boots"}
_ARMOUR_CLASSES = {
    "胸甲", "軀殼", "頭部", "頭盔", "手套", "盾牌", "盾", "輕盾", "塔盾",
    "紋章盾", "圓盾", "法器", "箭袋",
    "body armours", "helmets", "gloves", "shields", "bucklers", "crest shields",
    "tower shields", "targes", "foci", "quivers",
}
_JEWELRY_CLASSES = {
    "戒指", "項鍊", "護身符", "腰帶",
    "rings", "amulets", "belts",
}
_WAYSTONE_CLASSES = {
    "換界石", "waystones", "waystone",
}

_META_PREFIXES = (
    "物品種類:", "物品類別:", "稀有度:", "物品等級:", "品質:", "需求:", "插槽:",
    "物理傷害:", "元素傷害:", "火焰傷害:", "冰冷傷害:", "閃電傷害:", "混沌傷害:",
    "暴擊率:", "暴擊機率:", "每秒攻擊次數:", "攻擊速度:", "武器範圍:",
    "閃避值:", "能量護盾:", "護甲:", "護甲值:", "格擋機率:", "格擋率:", "堆疊數量:",
    "精魂:", "賦予技能:", "賜予技能:", "備註:",
    "換界石階級:", "換界石掉落機率:", "物品數量:", "物品稀有度:", "怪物群大小:", "復活次數:", "地圖階級:",
    "item class:", "rarity:", "item level:", "quality:", "requirements:", "sockets:",
    "physical damage:", "elemental damage:", "fire damage:", "cold damage:",
    "lightning damage:", "chaos damage:", "critical hit chance:", "critical strike chance:",
    "attacks per second:", "weapon range:", "evasion rating:", "energy shield:",
    "armour:", "block chance:", "stack size:",
    "spirit:", "grants skill:", "note:",
    "waystone tier:", "waystone drop chance:", "item quantity:", "item rarity:",
    "monster pack size:", "revives available:", "map tier:",
)
_SKIP_EXACT = {
    "未鑑定", "已汙染", "已腐化", "已複製",
    "unidentified", "corrupted", "mirrored",
}
_STAT_REQUIREMENT_RE = re.compile(r"^(?:等級|力量|敏捷|智慧|Level|Str|Dex|Int)\s*[:：]?\s*\d+", re.IGNORECASE)
_WAYSTONE_HELP_RE = re.compile(
    r"(?:可用於地圖裝置|將此.*放入地圖裝置|地圖裝置.*開啟|Can be used in a Map Device|Place into a Map Device)",
    re.IGNORECASE,
)
_DELIRIUM_PCT_RE = re.compile(r"(?:陷入\s*(\d+)%\s*譫妄|(\d+)%\s*Delirious)", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedMod:
    raw: str
    cleaned: str
    tier: int | None = None
    affix_type: str = ""
    is_implicit: bool = False


@dataclass
class ParsedItem:
    item_class: str
    slot_group: str
    rarity: str
    name: str
    item_level: int = 0
    phys_dps: float = 0.0
    ele_dps: float = 0.0
    chaos_dps: float = 0.0
    total_dps: float = 0.0
    aps: float = 0.0
    crit_chance: float = 0.0
    evasion: int = 0
    energy_shield: int = 0
    armour: int = 0
    unidentified: bool = False
    corrupted: bool = False
    waystone_tier: int = 0
    waystone_drop_chance: int = 0
    item_quantity: int = 0
    item_rarity: int = 0
    pack_size: int = 0
    revives: int | None = None
    delirium_pct: int = 0
    mods: list[ParsedMod] = field(default_factory=list)


def is_poe2_item_text(text: str) -> bool:
    if not text or "--------" not in text:
        return False
    first_lines = [ln.strip() for ln in text.splitlines()[:5] if ln.strip()]
    return any(
        ln.startswith(("物品種類:", "物品類別:", "Item Class:", "稀有度:", "Rarity:"))
        for ln in first_lines
    )


def _classify_slot(item_class: str) -> str:
    norm = item_class.strip().lower()
    if norm in _WAYSTONE_CLASSES:
        return "waystone"
    if norm in _BOOTS_CLASSES:
        return "boots"
    if norm in _WEAPON_CLASSES:
        return "weapon"
    if norm in _ARMOUR_CLASSES:
        return "armour"
    if norm in _JEWELRY_CLASSES:
        return "jewelry"
    return "other"


def _sum_range_averages(val: str) -> float:
    total = 0.0
    for m in _RANGE_PAIR_RE.finditer(val):
        lo = float(m.group(1))
        hi = float(m.group(2))
        total += (lo + hi) / 2.0
    return total


def _first_float(val: str) -> float:
    m = _FIRST_NUM_RE.search(val)
    return float(m.group(1)) if m else 0.0


def _clean_mod_text(line: str) -> str:
    cleaned = _ROLL_ANNOTATION_RE.sub("", line)
    cleaned = re.sub(r"\s*\((?:implicit|fractured|desecrated|crafted|enchant|rune)\)\s*$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def parse_item_text(text: str) -> ParsedItem | None:
    if not is_poe2_item_text(text):
        return None

    sections = [
        [ln.strip() for ln in block.splitlines() if ln.strip()]
        for block in text.replace("\r\n", "\n").split("--------")
    ]
    sections = [s for s in sections if s]
    if not sections:
        return None

    item_class = ""
    rarity = ""
    name_lines: list[str] = []
    for ln in sections[0]:
        if ln.startswith(("物品種類:", "物品類別:")):
            item_class = ln.split(":", 1)[1].strip()
        elif ln.lower().startswith("item class:"):
            item_class = ln.split(":", 1)[1].strip()
        elif ln.startswith("稀有度:"):
            rarity = ln.split(":", 1)[1].strip()
        elif ln.lower().startswith("rarity:"):
            rarity = ln.split(":", 1)[1].strip()
        else:
            name_lines.append(ln)

    name = " ".join(name_lines).strip() or item_class or "未知裝備"
    slot_group = _classify_slot(item_class)

    phys_avg = 0.0
    ele_avg = 0.0
    chaos_avg = 0.0
    aps = 0.0
    crit = 0.0
    evasion = 0
    es = 0
    armour = 0
    ilvl = 0
    unidentified = False
    corrupted = False
    waystone_tier = 0
    waystone_drop_chance = 0
    item_quantity = 0
    item_rarity = 0
    pack_size = 0
    revives: int | None = None
    delirium_pct = 0
    mods: list[ParsedMod] = []

    seen_ilvl_or_mods_start = False

    for sec in sections[1:]:
        is_req_section = sec[0].startswith(("需求:", "Requirements:"))
        is_prop_section = any(
            ln.lower().startswith(_META_PREFIXES) for ln in sec
        )

        # Extract numeric stats & ilvl from property/meta sections
        for ln in sec:
            low = ln.lower()
            if low in _SKIP_EXACT:
                if low in ("未鑑定", "unidentified"):
                    unidentified = True
                elif low in ("已汙染", "已腐化", "corrupted"):
                    corrupted = True
                continue
            if ln.startswith(("物理傷害:")) or low.startswith("physical damage:"):
                phys_avg += _sum_range_averages(ln.split(":", 1)[1])
            elif ln.startswith(("元素傷害:", "火焰傷害:", "冰冷傷害:", "閃電傷害:")) or low.startswith(
                ("elemental damage:", "fire damage:", "cold damage:", "lightning damage:")
            ):
                ele_avg += _sum_range_averages(ln.split(":", 1)[1])
            elif ln.startswith("混沌傷害:") or low.startswith("chaos damage:"):
                chaos_avg += _sum_range_averages(ln.split(":", 1)[1])
            elif ln.startswith(("每秒攻擊次數:", "攻擊速度:")) or low.startswith("attacks per second:"):
                aps = _first_float(ln.split(":", 1)[1])
            elif ln.startswith(("暴擊率:", "暴擊機率:")) or low.startswith(
                ("critical hit chance:", "critical strike chance:")
            ):
                crit = _first_float(ln.split(":", 1)[1])
            elif ln.startswith("閃避值:") or low.startswith("evasion rating:"):
                evasion = int(_first_float(ln.split(":", 1)[1]))
            elif ln.startswith("能量護盾:") or low.startswith("energy shield:"):
                es = int(_first_float(ln.split(":", 1)[1]))
            elif ln.startswith(("護甲:", "護甲值:")) or low.startswith("armour:"):
                armour = int(_first_float(ln.split(":", 1)[1]))
            elif ln.startswith("物品等級:") or low.startswith("item level:"):
                ilvl = int(_first_float(ln.split(":", 1)[1]))
                seen_ilvl_or_mods_start = True
            elif ln.startswith(("換界石階級:", "地圖階級:")) or low.startswith(("waystone tier:", "map tier:")):
                waystone_tier = int(_first_float(ln.split(":", 1)[1]))
                seen_ilvl_or_mods_start = True
            elif ln.startswith("換界石掉落機率:") or low.startswith("waystone drop chance:"):
                waystone_drop_chance = int(_first_float(ln.split(":", 1)[1]))
            elif ln.startswith("物品數量:") or low.startswith("item quantity:"):
                item_quantity = int(_first_float(ln.split(":", 1)[1]))
            elif ln.startswith("物品稀有度:") or low.startswith("item rarity:"):
                item_rarity = int(_first_float(ln.split(":", 1)[1]))
            elif ln.startswith("怪物群大小:") or low.startswith("monster pack size:"):
                pack_size = int(_first_float(ln.split(":", 1)[1]))
            elif ln.startswith("復活次數:") or low.startswith("revives available:"):
                revives = int(_first_float(ln.split(":", 1)[1]))

        if is_req_section or is_prop_section:
            continue

        # Parse modifier section (supports both normal Ctrl+C and advanced { 前綴/後綴 } lines)
        if not seen_ilvl_or_mods_start and slot_group == "other":
            continue

        # Skip Unique flavor-text prose sections (no digits, no mod headers, no implicit/fractured markers)
        if rarity.strip().lower() in ("傳奇", "unique"):
            has_mod_signal = any(
                re.search(r"\d", ln)
                or (ln.startswith("{") and ln.endswith("}"))
                or "(implicit)" in ln.lower()
                or "(fractured)" in ln.lower()
                for ln in sec
            )
            if not has_mod_signal:
                continue

        pending_tier: int | None = None
        pending_type = ""
        pending_implicit = False
        for ln in sec:
            low = ln.lower()
            if low in _SKIP_EXACT or _STAT_REQUIREMENT_RE.match(ln):
                continue
            if slot_group == "waystone" and _WAYSTONE_HELP_RE.search(ln):
                continue
            hm = _MOD_HEADER_RE.match(ln)
            if hm:
                kind = hm.group(1).lower()
                if kind in ("前綴", "prefix"):
                    pending_type = "prefix"
                    pending_implicit = False
                elif kind in ("後綴", "suffix"):
                    pending_type = "suffix"
                    pending_implicit = False
                else:
                    pending_type = "implicit"
                    pending_implicit = True
                tm = _MOD_TIER_RE.search(ln)
                pending_tier = int(tm.group(1)) if tm else None
                continue
            if ln.startswith("{") and ln.endswith("}"):
                # Reset pending metadata so unrecognized headers never bleed previous tier/type
                pending_tier = None
                pending_type = ""
                pending_implicit = False
                continue
            if "(implicit)" in low:
                pending_implicit = True
            cleaned = _clean_mod_text(ln)
            if cleaned:
                if slot_group == "waystone":
                    dm = _DELIRIUM_PCT_RE.search(cleaned)
                    if dm:
                        delirium_pct = int(dm.group(1) or dm.group(2))
                mods.append(
                    ParsedMod(
                        raw=ln,
                        cleaned=cleaned,
                        tier=pending_tier,
                        affix_type=pending_type,
                        is_implicit=pending_implicit,
                    )
                )

    phys_dps = round(phys_avg * aps, 2) if aps > 0 else 0.0
    ele_dps = round(ele_avg * aps, 2) if aps > 0 else 0.0
    chaos_dps = round(chaos_avg * aps, 2) if aps > 0 else 0.0
    total_dps = round(phys_dps + ele_dps + chaos_dps, 2)

    return ParsedItem(
        item_class=item_class,
        slot_group=slot_group,
        rarity=rarity,
        name=name,
        item_level=ilvl,
        phys_dps=phys_dps,
        ele_dps=ele_dps,
        chaos_dps=chaos_dps,
        total_dps=total_dps,
        aps=aps,
        crit_chance=crit,
        evasion=evasion,
        energy_shield=es,
        armour=armour,
        unidentified=unidentified,
        corrupted=corrupted,
        waystone_tier=waystone_tier,
        waystone_drop_chance=waystone_drop_chance,
        item_quantity=item_quantity,
        item_rarity=item_rarity,
        pack_size=pack_size,
        revives=revives,
        delirium_pct=delirium_pct,
        mods=mods,
    )
