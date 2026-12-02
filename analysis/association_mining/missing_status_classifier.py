"""
Corrective Task 3.3 -- classify property_long.csv rows that have no status.

Never assigns a fabricated status to a row -- this module only classifies
WHY a row has an empty status column (per the corrective task's own
category list), leaving the value exactly as extracted. Rules live in
config/missing_status_classification_rules.json, matched by field_path, so
a future dataset's new status-less patterns get classified the same way
once a rule covers them; anything that matches no rule is explicitly
'actual_missing_status_issue_candidate' for human review, never silently
assumed to be fine.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

DEFAULT_RULES_PATH = (
    pathlib.Path(__file__).resolve().parent / "config" / "missing_status_classification_rules.json"
)


class RulesError(RuntimeError):
    pass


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


def classify_field_path(field_path: str, rules: dict) -> tuple[str, str, str]:
    """Return (category, explanation, rule_id) for one status-less field_path."""
    for rule in rules["rules"]:
        m = rule["match"]
        if m.get("field_path_in") is not None and field_path in m["field_path_in"]:
            return rule["category"], rule["explanation"], rule["id"]
        if m.get("field_path_suffix_in") is not None and any(
            field_path.endswith(suf) for suf in m["field_path_suffix_in"]
        ):
            return rule["category"], rule["explanation"], rule["id"]
    fb = rules["_fallback"]
    return fb["category"], fb["explanation"], "_fallback"


def classify_rows(rows: list[dict], rules_path: pathlib.Path | str | None = None) -> list[dict]:
    """rows: property_long.csv rows (dicts) with an empty/missing 'status'.
    Returns one enriched dict per row with category/explanation/rule_id added.
    Rows that DO have a status are passed through unchanged (not re-classified)."""
    rules = load_rules(rules_path)
    cache: dict[str, tuple[str, str, str]] = {}
    out = []
    for row in rows:
        if row.get("status"):
            continue
        fp = row["field_path"]
        if fp not in cache:
            cache[fp] = classify_field_path(fp, rules)
        category, explanation, rule_id = cache[fp]
        enriched = dict(row)
        enriched["missing_status_category"] = category
        enriched["missing_status_explanation"] = explanation
        enriched["missing_status_rule_id"] = rule_id
        out.append(enriched)
    return out
