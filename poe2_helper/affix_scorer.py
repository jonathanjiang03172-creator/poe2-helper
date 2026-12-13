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


def load_affix_catalog(path: Path) -> tuple[dict[str, AffixRule], dict[str, BuildProfile]]:
    if not path.exists():
        return {}, {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, {}
    if not isinstance(raw, dict):
        return {}, {}

    rules: dict[str, AffixRule] = {}
    for entry in raw.get("rules", []):
        if not isinstance(entry, dict):
            continue
        rid = entry.get("rule_id")
        if not isinstance(rid, str) or not rid.strip():
            continue
        try:
            pats = tuple(re.compile(p, re.IGNORECASE) for p in entry.get("patterns", []) if isinstance(p, str))
            ex_pats = tuple(
                re.compile(p, re.IGNORECASE) for p in entry.get("exclude_patterns", []) if isinstance(p, str)
            )
            slots = tuple(str(s) for s in entry.get("slots", []))
            rules[rid] = AffixRule(
                rule_id=rid,
                label=str(entry.get("label", rid)),
                slots=slots,
                patterns=pats,
                exclude_patterns=ex_pats,
                max_matches=max(1, int(entry.get("max_matches", 1))),
            )
        except (re.error, TypeError, ValueError):
            continue

    profiles: dict[str, BuildProfile] = {}
    for entry in raw.get("profiles", []):
        if not isinstance(entry, dict):
            continue
        pid = entry.get("profile_id")
        if not isinstance(pid, str) or not pid.strip():
            continue
        weights_raw = entry.get("weights", {})
        weights = (
            {str(k): int(v) for k, v in weights_raw.items() if isinstance(v, int) and not isinstance(v, bool)}
            if isinstance(weights_raw, dict)
            else {}
        )
        try:
            profiles[pid] = BuildProfile(
                profile_id=pid,
                label=str(entry.get("label", pid)),
                keep_threshold=max(1, int(entry.get("keep_threshold", 4))),
                consider_threshold=max(1, int(entry.get("consider_threshold", 2))),
                weights=weights,
            )
        except (TypeError, ValueError):
            continue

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

    return AffixSettings(
        profile_id=pid if isinstance(pid, str) and pid.strip() else defaults.profile_id,
        keep_threshold=keep if type(keep) is int and keep >= 1 else defaults.keep_threshold,
        consider_threshold=consider if type(consider) is int and consider >= 1 else defaults.consider_threshold,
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
    if item.slot_group == "other":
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
