"""
Corrective Task 1 runner -- classify long_table.py's field exceptions.

Usage:
    python analysis/association_mining/run_classify_exceptions.py
    python analysis/association_mining/run_classify_exceptions.py --input Products_json --output analysis/association_mining/outputs

Outputs (in --output directory):
    field_exception_register.csv          One row per occurrence (613 on the
                                            real data), full detail per the
                                            corrective task's column list.
    field_exception_rootcause_summary.csv  One row per unique (reason,
                                            field_path) root cause, with its
                                            occurrence count and unique
                                            product count.
    field_exception_category_summary.md    Breakdown by class, tier,
                                            category, severity and
                                            resolution status.

Recomputes the exceptions fresh from the current Products_json (does not
reuse the possibly-stale long_table_field_exceptions.csv), and reports any
difference from the previously reviewed 322/291/613 figures.
"""

import argparse
import csv
import pathlib
import sys
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from analysis.association_mining.long_table import build_long_table
from analysis.association_mining.exception_classifier import (
    classify_exceptions, group_by_root_cause,
)

PREVIOUSLY_REVIEWED = {"undocumented_field": 322, "template_field_missing_from_json": 291, "total": 613}

REGISTER_COLUMNS = [
    "product_key", "material_class", "supplier", "product_id",
    "source_json_path", "field_path", "property_name", "tier",
    "reason", "category", "severity", "resolution_status",
    "explanation", "recommended_action", "evidence", "rule_id",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Classify Pipeline B field exceptions")
    parser.add_argument("--input",  default="Products_json")
    parser.add_argument("--output", default="analysis/association_mining/outputs")
    args = parser.parse_args(argv)

    root = pathlib.Path(args.input).resolve()
    out_dir = pathlib.Path(args.output).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    result = build_long_table(root)
    field_exceptions = [e for e in result["exceptions"] if e.reason != "extraction_error"]

    by_reason = Counter(e.reason for e in field_exceptions)
    print("Recomputed field exception counts (current Products_json):")
    for reason in ("undocumented_field", "template_field_missing_from_json"):
        current = by_reason.get(reason, 0)
        prev = PREVIOUSLY_REVIEWED.get(reason, 0)
        flag = "" if current == prev else f"  <-- DIFFERS from previously reviewed {prev}"
        print(f"  {reason}: {current}{flag}")
    total = len(field_exceptions)
    flag = "" if total == PREVIOUSLY_REVIEWED["total"] else f"  <-- DIFFERS from previously reviewed {PREVIOUSLY_REVIEWED['total']}"
    print(f"  total: {total}{flag}")

    classified = classify_exceptions(field_exceptions)

    with (out_dir / "field_exception_register.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=REGISTER_COLUMNS)
        writer.writeheader()
        for c in classified:
            writer.writerow({
                "product_key": c.product_key, "material_class": c.material_class,
                "supplier": c.supplier, "product_id": c.product_id,
                "source_json_path": c.source_json_path, "field_path": c.field_path,
                "property_name": c.property_name, "tier": c.tier,
                "reason": c.reason, "category": c.category, "severity": c.severity,
                "resolution_status": c.resolution_status, "explanation": c.explanation,
                "recommended_action": c.recommended_action, "evidence": c.evidence,
                "rule_id": c.rule_id,
            })

    root_causes = group_by_root_cause(classified)
    with (out_dir / "field_exception_rootcause_summary.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(root_causes[0].keys()) if root_causes else [])
        writer.writeheader()
        writer.writerows(root_causes)

    # --- Category summary report ---
    lines = ["# Field exception category summary (Corrective Task 1)", ""]
    lines.append(f"Total occurrences: {len(classified)}  |  Unique root causes: {len(root_causes)}")
    lines.append("")

    lines.append("## By category")
    for cat, n in sorted(Counter(c.category for c in classified).items(), key=lambda x: -x[1]):
        lines.append(f"- `{cat}`: {n}")
    lines.append("")

    lines.append("## By severity")
    for sev, n in sorted(Counter(c.severity for c in classified).items(), key=lambda x: -x[1]):
        lines.append(f"- `{sev}`: {n}")
    lines.append("")

    lines.append("## By resolution status")
    for status, n in sorted(Counter(c.resolution_status for c in classified).items(), key=lambda x: -x[1]):
        lines.append(f"- `{status}`: {n}")
    lines.append("")

    lines.append("## By material class and tier")
    by_class_tier = Counter((c.material_class, c.tier) for c in classified)
    for (mc, tier), n in sorted(by_class_tier.items()):
        lines.append(f"- `{mc}` tier {tier}: {n}")
    lines.append("")

    lines.append("## Root causes (unique issues, most occurrences first)")
    for rc in root_causes:
        lines.append(
            f"- **{rc['field_path']}** ({rc['reason']}): {rc['occurrence_count']} occurrence(s) "
            f"across {rc['unique_products']} product(s) -- `{rc['category']}` / `{rc['severity']}` / "
            f"`{rc['resolution_status']}`"
        )
        lines.append(f"  - {rc['explanation']}")
        lines.append(f"  - Action: {rc['recommended_action']}")
    lines.append("")

    (out_dir / "field_exception_category_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\n{len(classified)} occurrences classified into {len(root_causes)} unique root causes.")
    print(f"Files written to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
