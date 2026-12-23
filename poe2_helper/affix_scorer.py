from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import tempfile

from poe2_helper.item_parser import ParsedItem


@dataclass(frozen=True)
class AffixRule:
    rule_id: str
    label: str
    slots: tuple[str, ...]
    patterns: tuple[re.Pattern, ...]
    exclude_patterns: tuple[re.Pattern, ...] = ()
    max_matches: int = 1


@dataclass(frozen=True)
class BuildProfile:
    profile_id: str
    label: str
    keep_threshold: int
    consider_threshold: int
    weights: dict[str, int]
    class_id: str = "other"
    class_label: str = "其他"
    build_label: str = ""


@dataclass(frozen=True)
class AffixMatch:
    rule_id: str
    label: str
    weight: int
    mod_text: str
    tier: int | None = None


@dataclass(frozen=True)
class EvaluationResult:
    item: ParsedItem
    verdict: str  # "keep" | "consider" | "salvage" | "unique" | "unid" | "skip"
    verdict_label: str
    score: int
    keep_threshold: int
    consider_threshold: int
    matches: list[AffixMatch]


@dataclass
class AffixSettings:
    profile_id: str = "shadow_leveling"
    keep_threshold: int = 4
    consider_threshold: int = 2
    weight_overrides: dict[str, int] = field(default_factory=dict)


def default_profiles_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "affix_profiles.json"


def _builtin_fallback_catalog() -> tuple[dict[str, AffixRule], dict[str, BuildProfile]]:
    fallback_raw = {
        "rules": [
            {"rule_id": "phys_dmg", "label": "物理傷害", "slots": ["weapon", "armour", "jewelry"], "max_matches": 2,
             "exclude_patterns": ["反射", "Reflect", "召喚物", "Minion"], "patterns": ["(?:增加|附加).*物理傷害", "物理傷害.*增加", "Physical Damage"]},
            {"rule_id": "attack_speed", "label": "攻擊 / 施放速度", "slots": ["weapon", "armour", "jewelry"], "max_matches": 1,
             "exclude_patterns": ["召喚物", "Minion"], "patterns": ["(?:攻擊|施放|施法)速度", "(?:Attack|Cast) Speed"]},
            {"rule_id": "crit", "label": "暴擊率 / 暴擊傷害", "slots": ["weapon", "armour", "jewelry"], "max_matches": 2,
             "exclude_patterns": ["承受", "taken", "召喚物", "Minion"], "patterns": ["暴擊(?:率|機率|傷害)", "Critical"]},
            {"rule_id": "move_speed", "label": "移動速度（鞋子）", "slots": ["boots"], "max_matches": 1,
             "exclude_patterns": [], "patterns": ["移動速度", "Movement Speed"]},
            {"rule_id": "life", "label": "最大生命", "slots": ["boots", "armour", "jewelry"], "max_matches": 1,
             "exclude_patterns": ["回復", "再生", "偷取", "擊殺", "Regen", "Leech", "on Kill", "召喚物", "Minion"], "patterns": ["最大生命", "Maximum Life"]},
            {"rule_id": "ele_res", "label": "元素抗性", "slots": ["boots", "armour", "jewelry"], "max_matches": 3,
             "exclude_patterns": ["召喚物", "Minion"], "patterns": ["(?:火焰|冰冷|閃電|全部元素|所有元素)抗性", "(?:Fire|Cold|Lightning|all Elemental) Resistance"]},
            {"rule_id": "spirit", "label": "精魂", "slots": ["weapon", "armour", "jewelry"], "max_matches": 1,
             "exclude_patterns": [], "patterns": ["精魂", "\\bSpirit\\b"]},
        ],
        "profiles": [
            {
                "profile_id": "shadow_leveling",
                "class_id": "shadow",
                "class_label": "暗影刺客 (Shadow)",
                "build_label": "拓荒通用（內建備援）",
                "label": "暗影刺客 — 拓荒通用（內建備援）",
                "keep_threshold": 4,
                "consider_threshold": 2,
                "weights": {"phys_dmg": 2, "attack_speed": 2, "crit": 2, "move_speed": 2, "life": 2, "ele_res": 2, "spirit": 2},
            }
        ],
    }
    return _parse_catalog_dict(fallback_raw)


def _parse_catalog_dict(raw: dict) -> tuple[dict[str, AffixRule], dict[str, BuildProfile]]:
    rules: dict[str, AffixRule] = {}
    for entry in raw.get("rules", []) if isinstance(raw.get("rules"), list) else []:
        if not isinstance(entry, dict):
            continue
        rid = entry.get("rule_id")
        if not isinstance(rid, str) or not rid.strip():
            continue
        pats_raw = entry.get("patterns", [])
        ex_raw = entry.get("exclude_patterns", [])
        slots_raw = entry.get("slots", [])
        if not (isinstance(pats_raw, list) and isinstance(ex_raw, list) and isinstance(slots_raw, list)):
            continue
        max_m = entry.get("max_matches", 1)
        if type(max_m) is not int:
            max_m = 1
        try:
            pats = tuple(re.compile(p, re.IGNORECASE) for p in pats_raw if isinstance(p, str))
            ex_pats = tuple(re.compile(p, re.IGNORECASE) for p in ex_raw if isinstance(p, str))
            slots = tuple(str(s) for s in slots_raw if isinstance(s, str))
            rules[rid] = AffixRule(
                rule_id=rid,
                label=str(entry.get("label", rid)),
                slots=slots,
                patterns=pats,
                exclude_patterns=ex_pats,
                max_matches=max(1, max_m),
            )
        except re.error:
            continue

    profiles: dict[str, BuildProfile] = {}
    for entry in raw.get("profiles", []) if isinstance(raw.get("profiles"), list) else []:
        if not isinstance(entry, dict):
            continue
        pid = entry.get("profile_id")
        if not isinstance(pid, str) or not pid.strip():
            continue
        weights_raw = entry.get("weights", {})
        weights = (
            {str(k): v for k, v in weights_raw.items() if type(v) is int}
            if isinstance(weights_raw, dict)
            else {}
        )
        keep_t = entry.get("keep_threshold", 4)
        consider_t = entry.get("consider_threshold", 2)
        keep_val = max(1, keep_t) if type(keep_t) is int else 4
        consider_val = max(1, min(keep_val, consider_t)) if type(consider_t) is int else min(keep_val, 2)
        label = str(entry.get("label", pid))
        raw_cid = entry.get("class_id")
        class_id = raw_cid.strip() if isinstance(raw_cid, str) and raw_cid.strip() else "other"
        raw_clbl = entry.get("class_label")
        if isinstance(raw_clbl, str) and raw_clbl.strip():
            class_label = raw_clbl.strip()
        elif "—" in label:
            class_label = label.split("—", 1)[0].strip() or "其他"
        else:
            class_label = "其他"
        raw_blbl = entry.get("build_label")
        if isinstance(raw_blbl, str) and raw_blbl.strip():
            build_label = raw_blbl.strip()
        elif "—" in label:
            build_label = label.split("—", 1)[1].strip() or label
        else:
            build_label = label
        profiles[pid] = BuildProfile(
            profile_id=pid,
            label=label,
            keep_threshold=keep_val,
            consider_threshold=consider_val,
            weights=weights,
            class_id=class_id,
            class_label=class_label,
            build_label=build_label,
        )

    return rules, profiles


def load_affix_catalog(path: Path) -> tuple[dict[str, AffixRule], dict[str, BuildProfile]]:
    if not path.exists():
        return _builtin_fallback_catalog()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _builtin_fallback_catalog()
    if not isinstance(raw, dict):
        return _builtin_fallback_catalog()
    rules, profiles = _parse_catalog_dict(raw)
    if not rules or not profiles:
        return _builtin_fallback_catalog()
    return rules, profiles


def load_affix_settings(path: Path) -> AffixSettings:
    defaults = AffixSettings()
    if not path.exists():
        return defaults
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    if not isinstance(raw, dict):
        return defaults

    pid = raw.get("profile_id")
    keep = raw.get("keep_threshold")
    consider = raw.get("consider_threshold")
    overrides_raw = raw.get("weight_overrides")

    overrides: dict[str, int] = {}
    if isinstance(overrides_raw, dict):
        for k, v in overrides_raw.items():
            if isinstance(k, str) and type(v) is int and 0 <= v <= 2:
                overrides[k] = v

    keep_val = keep if type(keep) is int and keep >= 1 else defaults.keep_threshold
    consider_val = consider if type(consider) is int and consider >= 1 else defaults.consider_threshold
    consider_val = min(keep_val, consider_val)

    return AffixSettings(
        profile_id=pid if isinstance(pid, str) and pid.strip() else defaults.profile_id,
        keep_threshold=keep_val,
        consider_threshold=consider_val,
        weight_overrides=overrides,
    )


def save_affix_settings(path: Path, settings: AffixSettings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(settings), indent=2, ensure_ascii=False)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(payload)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def effective_weights(profile: BuildProfile, overrides: dict[str, int]) -> dict[str, int]:
    merged = dict(profile.weights)
    merged.update(overrides)
    return merged


def evaluate_item(
    item: ParsedItem,
    rules: dict[str, AffixRule],
    weights: dict[str, int],
    keep_threshold: int = 4,
    consider_threshold: int = 2,
) -> EvaluationResult:
    if item.slot_group in ("other", "waystone"):
        return EvaluationResult(
            item=item,
            verdict="skip",
            verdict_label="— 非裝備",
            score=0,
            keep_threshold=keep_threshold,
            consider_threshold=consider_threshold,
            matches=[],
        )

    if item.unidentified:
        return EvaluationResult(
            item=item,
            verdict="unid",
            verdict_label="? 未鑑定",
            score=0,
            keep_threshold=keep_threshold,
            consider_threshold=consider_threshold,
            matches=[],
        )

    matches: list[AffixMatch] = []
    rule_hit_counts: dict[str, int] = {}

    for mod in item.mods:
        text = mod.cleaned
        for rule in rules.values():
            w = weights.get(rule.rule_id, 0)
            if w <= 0:
                continue
            if item.slot_group not in rule.slots:
                continue
            if rule_hit_counts.get(rule.rule_id, 0) >= rule.max_matches:
                continue
            if any(ep.search(text) for ep in rule.exclude_patterns):
                continue
            if any(p.search(text) for p in rule.patterns):
                rule_hit_counts[rule.rule_id] = rule_hit_counts.get(rule.rule_id, 0) + 1
                matches.append(
                    AffixMatch(
                        rule_id=rule.rule_id,
                        label=rule.label,
                        weight=w,
                        mod_text=text,
                        tier=mod.tier,
                    )
                )
                break

    score = sum(m.weight for m in matches)

    if item.rarity.strip().lower() in ("傳奇", "unique"):
        return EvaluationResult(
            item=item,
            verdict="unique",
            verdict_label="★ 傳奇（請查價）",
            score=score,
            keep_threshold=keep_threshold,
            consider_threshold=consider_threshold,
            matches=matches,
        )

    if score >= keep_threshold:
        verdict, label = "keep", "★ 留"
    elif score >= consider_threshold:
        verdict, label = "consider", "▲ 考慮"
    else:
        verdict, label = "salvage", "✕ 拆"

    return EvaluationResult(
        item=item,
        verdict=verdict,
        verdict_label=label,
        score=score,
        keep_threshold=keep_threshold,
        consider_threshold=consider_threshold,
        matches=matches,
    )
