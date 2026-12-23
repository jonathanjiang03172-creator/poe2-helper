from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import re
import tempfile

from poe2_helper.item_parser import ParsedItem


@dataclass(frozen=True)
class WaystoneModRule:
    rule_id: str
    label: str
    severity: str  # "danger" | "caution"
    default_enabled: bool
    patterns: tuple[re.Pattern, ...]


@dataclass(frozen=True)
class WaystoneModHit:
    rule_id: str
    label: str
    severity: str  # "danger" | "caution"
    mod_text: str


@dataclass(frozen=True)
class WaystoneEvaluation:
    item: ParsedItem
    verdict: str  # "danger" | "caution" | "safe" | "unid"
    verdict_label: str
    danger_hits: list[WaystoneModHit]
    caution_hits: list[WaystoneModHit]
    total_mods: int


@dataclass
class WaystoneSettings:
    enabled_rules: dict[str, bool] = field(default_factory=dict)


def default_waystone_rules_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "waystone_mods.json"


def _builtin_fallback_rules() -> dict[str, WaystoneModRule]:
    raw = {
        "rules": [
            {
                "rule_id": "minus_max_res",
                "label": "降低玩家最大抗性",
                "severity": "danger",
                "default_enabled": True,
                "patterns": ["最大.*抗性", "maximum Resistances"],
            },
            {
                "rule_id": "less_recovery",
                "label": "降低生命／護盾回復率",
                "severity": "danger",
                "default_enabled": True,
                "patterns": ["回復率", "less Recovery Rate", "cannot Regenerate"],
            },
            {
                "rule_id": "ele_pen",
                "label": "怪物傷害穿透元素抗性",
                "severity": "danger",
                "default_enabled": True,
                "patterns": ["穿透.*元素抗性", "Penetrates.*Elemental Resistances"],
            },
            {
                "rule_id": "extra_chaos",
                "label": "怪物獲得額外混沌傷害",
                "severity": "danger",
                "default_enabled": True,
                "patterns": ["額外混沌傷害", "Extra Chaos Damage"],
            },
        ]
    }
    return _parse_rules_dict(raw)


def _parse_rules_dict(raw: dict) -> dict[str, WaystoneModRule]:
    rules: dict[str, WaystoneModRule] = {}
    entries = raw.get("rules", [])
    if not isinstance(entries, list):
        return rules
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        rid = entry.get("rule_id")
        if not isinstance(rid, str) or not rid.strip():
            continue
        pats_raw = entry.get("patterns", [])
        if not isinstance(pats_raw, list):
            continue
        severity = str(entry.get("severity", "caution")).strip().lower()
        if severity not in ("danger", "caution"):
            severity = "caution"
        try:
            pats = tuple(re.compile(p, re.IGNORECASE) for p in pats_raw if isinstance(p, str))
        except re.error:
            continue
        if not pats:
            continue
        rules[rid] = WaystoneModRule(
            rule_id=rid,
            label=str(entry.get("label", rid)),
            severity=severity,
            default_enabled=bool(entry.get("default_enabled", True)),
            patterns=pats,
        )
    return rules


def load_waystone_rules(path: Path) -> dict[str, WaystoneModRule]:
    if not path.exists():
        return _builtin_fallback_rules()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _builtin_fallback_rules()
    if not isinstance(raw, dict):
        return _builtin_fallback_rules()
    rules = _parse_rules_dict(raw)
    return rules if rules else _builtin_fallback_rules()


def default_enabled_map(rules: dict[str, WaystoneModRule]) -> dict[str, bool]:
    return {rid: rule.default_enabled for rid, rule in rules.items()}


def load_waystone_settings(path: Path, rules: dict[str, WaystoneModRule]) -> WaystoneSettings:
    enabled = default_enabled_map(rules)
    if not path.exists():
        return WaystoneSettings(enabled_rules=enabled)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return WaystoneSettings(enabled_rules=enabled)
    if not isinstance(raw, dict):
        return WaystoneSettings(enabled_rules=enabled)
    saved = raw.get("enabled_rules")
    if isinstance(saved, dict):
        for rid, val in saved.items():
            if rid in enabled and isinstance(val, bool):
                enabled[rid] = val
    return WaystoneSettings(enabled_rules=enabled)


def save_waystone_settings(path: Path, settings: WaystoneSettings) -> None:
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


def evaluate_waystone(
    item: ParsedItem,
    rules: dict[str, WaystoneModRule],
    enabled_rules: dict[str, bool],
) -> WaystoneEvaluation:
    if item.unidentified:
        return WaystoneEvaluation(
            item=item,
            verdict="unid",
            verdict_label="? 未鑑定換界石",
            danger_hits=[],
            caution_hits=[],
            total_mods=0,
        )

    danger_hits: list[WaystoneModHit] = []
    caution_hits: list[WaystoneModHit] = []
    seen_pairs: set[tuple[str, str]] = set()

    for mod in item.mods:
        text = mod.cleaned
        for rid, rule in rules.items():
            if not enabled_rules.get(rid, rule.default_enabled):
                continue
            if any(p.search(text) for p in rule.patterns):
                pair = (rid, text)
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                hit = WaystoneModHit(
                    rule_id=rid,
                    label=rule.label,
                    severity=rule.severity,
                    mod_text=text,
                )
                if rule.severity == "danger":
                    danger_hits.append(hit)
                else:
                    caution_hits.append(hit)
                break

    if danger_hits:
        verdict = "danger"
        label = f"⛔ 危險（{len(danger_hits)} 禁詞）"
    elif caution_hits:
        verdict = "caution"
        label = f"⚠ 注意（{len(caution_hits)} 詞）"
    else:
        verdict = "safe"
        label = "✓ 安全可刷"

    return WaystoneEvaluation(
        item=item,
        verdict=verdict,
        verdict_label=label,
        danger_hits=danger_hits,
        caution_hits=caution_hits,
        total_mods=len(item.mods),
    )
