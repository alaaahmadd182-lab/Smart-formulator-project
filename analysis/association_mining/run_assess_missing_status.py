"""
Corrective Task 3.3 runner -- classify property_long.csv's status-less rows.

Usage:
    python analysis/association_mining/run_assess_missing_status.py

Outputs (in --output directory):
    missing_status_register.csv     One row per status-less occurrence,
                                      with its classification.
    missing_status_assessment.md     Summary by category and field_path.

Never assigns a fabricated status -- classifies WHY each row has none.
"""

import argparse
import csv
import pathlib
import sys
from collections import Counter

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from analysis.association_mining.missing_status_classifier import classify_rows

REGISTER_COLUMNS = [
    "product_key", "material_class", "tier", "field_path", "list_index",
    "value", "printed_text", "missing_status_category",
    "missing_status_explanation", "missing_status_rule_id",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assess property_long.csv rows with no status")
    parser.add_argument("--output", default="analysis/association_mining/outputs")
    args = parser.parse_args(argv)

    out_dir = pathlib.Path(args.output).resolve()
    long_table_csv = out_dir / "property_long.csv"
    if not long_table_csv.is_file():
        sys.exit(f"ERROR: {long_table_csv} not found; run run_long_table.py first")

    with long_table_csv.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    total_rows = len(rows)
    no_status = [r for r in rows if not r.get("status")]
    classified = classify_rows(no_status)

    with (out_dir / "missing_status_register.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=REGISTER_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(classified)

    by_cat = Counter(c["missing_status_category"] for c in classified)
    by_field = Counter(c["field_path"] for c in classified)
    needs_review = [c for c in classified if c["missing_status_rule_id"] == "_fallback"]

    lines = ["# Missing-status assessment (Corrective Task 3.3)", ""]
    lines.append(f"Total long-table rows: {total_rows}")
    lines.append(f"Rows with no status: {len(no_status)} ({len(no_status) / total_rows:.1%})")
    lines.append(f"Classified: {len(classified)}  |  Needing manual review: {len(needs_review)}")
    lines.append("")

    lines.append("## By category")
    for cat, n in sorted(by_cat.items(), key=lambda x: -x[1]):
        lines.append(f"- `{cat}`: {n}")
    lines.append("")

    if needs_review:
        lines.append("## Needing manual review (matched no rule)")
        for c in needs_review[:50]:
            lines.append(f"- {c['product_key']} tier {c['tier']} `{c['field_path']}`")
        lines.append("")

    lines.append("## By field_path (unique patterns, most occurrences first)")
    for fp, n in sorted(by_field.items(), key=lambda x: -x[1]):
        cat = next(c["missing_status_category"] for c in classified if c["field_path"] == fp)
        lines.append(f"- **{fp}**: {n} occurrence(s) -- `{cat}`")
    lines.append("")

    (out_dir / "missing_status_assessment.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"{len(no_status)}/{total_rows} rows have no status; all classified "
          f"({len(needs_review)} need manual review).")
    print(f"Files written to {out_dir}")
    return 0 if not needs_review else 1


if __name__ == "__main__":
    sys.exit(main())
