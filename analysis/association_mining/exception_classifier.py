"""
Corrective Task 1 -- classify long_table.py's field exceptions into
meaningful categories instead of treating every one as an ingestion error.

Rules live in config/exception_classification_rules.json (not hardcoded
here), so a future dataset's new exception patterns get classified the
same way once a rule is added -- and anything that matches no rule is
explicitly 'other_unresolved' / 'needs_manual_review', never silently
dropped or auto-labelled as an error.

Each FieldException (see long_table.py) becomes one enriched register row
with: product identifier, material_class, supplier, product_id, source
JSON path, field_path, tier, category, severity, resolution_status,
explanation, recommended_action, and a short evidence sample pulled
directly from the source JSON (never fabricated).
"""

from __future__ import annotations

import json
import pathlib
import re
from dataclasses import dataclass
from typing import Any

from analysis.association_mining.long_table import FieldException

DEFAULT_RULES_PATH = pathlib.Path(__file__).resolve().parent / "config" / "exception_classification_rules.json"


class RulesError(RuntimeError):
    """Raised when the classification rules file is missing or malformed."""


def load_rules(path: pathlib.Path | str | None = None) -> dict[str, Any]:
    p = pathlib.Path(path) if path is not None else DEFAULT_RULES_PATH
    if not p.is_file():
        raise RulesError(f"Missing classification rules file: {p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RulesError(f"Malformed JSON in {p}: {exc}") from exc
    if "rules" not in data or "_fallback" not in data:
        raise RulesError(f"{p} must have 'rules' and '_fallback' keys")
    return data


@dataclass(frozen=True)
class ClassifiedException:
    product_key: str
    material_class: str
    supplier: str
    product_id: str
    source_json_path: str
    field_path: str
    property_name: str
    tier: int | None
    reason: str
    category: str
    severity: str
    resolution_status: str
    explanation: str
    recommended_action: str
    evidence: str
    rule_id: str


# ---------------------------------------------------------------------------
# Rule matching
# ---------------------------------------------------------------------------

def _rule_matches(rule: dict, exc: FieldException, material_class: str) -> bool:
    m = rule["match"]
    if m.get("reason") is not None and m["reason"] != exc.reason:
        return False
    if m.get("material_class") is not None and m["material_class"] != material_class:
        return False
    if m.get("field_path") is not None and m["field_path"] != exc.field_path:
        return False
    if m.get("field_path_not") is not None and m["field_path_not"] == exc.field_path:
        return False
    if m.get("field_path_suffix") is not None and not exc.field_path.endswith(m["field_path_suffix"]):
        return False
    if m.get("field_path_in") is not None and exc.field_path not in m["field_path_in"]:
        return False
    if m.get("field_path_pattern") is not None and not re.search(m["field_path_pattern"], exc.field_path):
        return False
    return True


def classify_one(exc: FieldException, material_class: str, rules: dict) -> tuple[dict, str]:
    """Return (classification_dict, rule_id) for one exception."""
    for rule in rules["rules"]:
        if _rule_matches(rule, exc, material_class):
            return rule, rule["id"]
    return rules["_fallback"], "_fallback"


# ---------------------------------------------------------------------------
# Evidence extraction (reads the source JSON; never invents a value)
# ---------------------------------------------------------------------------

def _sample_evidence(file_path: str, field_path: str) -> str:
    try:
        data = json.loads(pathlib.Path(file_path).read_bytes())
    except (OSError, json.JSONDecodeError) as exc:
        return f"<could not read source file: {exc}>"
    node: Any = data.get("fields", {})
    for part in field_path.split("."):
        if isinstance(node, list):
            return f"<list, {len(node)} entries; stopped at {part!r}>"
        if not isinstance(node, dict):
            return "<field not found>"
        if part not in node:
            return "<field absent>"
        node = node[part]
    if isinstance(node, dict):
        return json.dumps(node, default=str)[:200]
    if isinstance(node, list):
        return f"<list, {len(node)} entries>"
    return repr(node)[:200]


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def classify_exceptions(
    exceptions: list[FieldException],
    rules_path: pathlib.Path | str | None = None,
) -> list[ClassifiedException]:
    rules = load_rules(rules_path)
    out: list[ClassifiedException] = []

    for exc in exceptions:
        try:
            mat_class, rest = exc.product_key.split("::", 1)
            supplier, product_id = rest.split("/", 1)
        except ValueError:
            mat_class, supplier, product_id = "", "", ""

        rule, rule_id = classify_one(exc, mat_class, rules)
        property_name = exc.field_path.split(".")[0]
        evidence = _sample_evidence(exc.file, exc.field_path) if exc.reason != "template_field_missing_from_json" else "<key absent from JSON>"

        out.append(ClassifiedException(
            product_key=exc.product_key,
            material_class=mat_class,
            supplier=supplier,
            product_id=product_id,
            source_json_path=exc.file,
            field_path=exc.field_path,
            property_name=property_name,
            tier=exc.tier,
            reason=exc.reason,
            category=rule["category"],
            severity=rule["severity"],
            resolution_status=rule["resolution_status"],
            explanation=rule["explanation"],
            recommended_action=rule["recommended_action"],
            evidence=evidence,
            rule_id=rule_id,
        ))

    return out


def group_by_root_cause(classified: list[ClassifiedException]) -> list[dict]:
    """One row per unique (reason, field_path) root cause, with its occurrence
    count and the product list, not just the count -- distinguishes total
    occurrences from unique underlying issues."""
    groups: dict[tuple[str, str], list[ClassifiedException]] = {}
    for c in classified:
        groups.setdefault((c.reason, c.field_path), []).append(c)

    rows = []
    for (reason, field_path), items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        first = items[0]
        rows.append({
            "reason": reason,
            "field_path": field_path,
            "category": first.category,
            "severity": first.severity,
            "resolution_status": first.resolution_status,
            "rule_id": first.rule_id,
            "occurrence_count": len(items),
            "unique_products": len({c.product_key for c in items}),
            "explanation": first.explanation,
            "recommended_action": first.recommended_action,
            "example_product": first.product_key,
            "example_evidence": first.evidence,
        })
    return rows
