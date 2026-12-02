"""
Corrective Task 3.2 -- field-level validation coverage report.

For every property declared in config/properties.json, reports:
  - whether its wide-table column(s) actually exist in the generated CSV
    (a missing expected column is reported here, not silently skipped);
  - whether check_wide_matches_long() (validate_outputs.py) can validate it
    at all -- only 'text'/'value_object' kinds get a 1:1 value check today;
    'list'/'restriction_block' kinds are explicitly 'unverified', not
    silently passed.

Usage:
    python analysis/association_mining/run_validation_coverage_report.py
"""

import argparse
import csv
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from analysis.association_mining import config_loader

VERIFIED_KINDS = {"text", "value_object"}

WIDE_TABLE_FOR_CLASS = {
    "base_oil": "bo_features.csv",
    "additive_package": "ap_features.csv",
    "additive_component": "ac_features.csv",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Field-level validation coverage report")
    parser.add_argument("--output", default="analysis/association_mining/outputs")
    args = parser.parse_args(argv)
    out_dir = pathlib.Path(args.output).resolve()

    properties = config_loader.load_properties()
    rows = []

    for mat_class, specs in properties.items():
        wide_csv = out_dir / WIDE_TABLE_FOR_CLASS.get(mat_class, "")
        wide_columns: set[str] = set()
        if wide_csv.is_file():
            with wide_csv.open(newline="", encoding="utf-8") as fh:
                wide_columns = set(next(csv.reader(fh), []))

        for spec in specs:
            prefix = spec["prefix"]
            kind = spec["kind"]
            verified = kind in VERIFIED_KINDS

            if kind == "text":
                expected_cols = {prefix, f"{prefix}_status", f"{prefix}_method",
                                 f"{prefix}_temp_c", f"{prefix}_source_file", f"{prefix}_source_page"}
            elif kind == "value_object":
                expected_cols = {prefix, f"{prefix}_lb", f"{prefix}_ub", f"{prefix}_vk",
                                 f"{prefix}_unit", f"{prefix}_src", f"{prefix}_conflict",
                                 f"{prefix}_status", f"{prefix}_method", f"{prefix}_temp_c",
                                 f"{prefix}_source_file", f"{prefix}_source_page"}
            elif kind == "restriction_block":
                expected_cols = {f"{prefix}_text", f"{prefix}_status"}
            else:
                expected_cols = set()  # 'list' kind: no fixed wide-table column, summarised ad hoc

            missing_cols = sorted(expected_cols - wide_columns) if wide_columns else sorted(expected_cols)

            rows.append({
                "material_class": mat_class, "prefix": prefix, "tier": spec["tier"],
                "field_path": spec["field_path"], "kind": kind,
                "validated_by_check_wide_matches_long": verified,
                "wide_table_file": WIDE_TABLE_FOR_CLASS.get(mat_class, "<none>"),
                "expected_columns": ",".join(sorted(expected_cols)),
                "missing_columns": ",".join(missing_cols),
                "coverage_status": (
                    "unverified_no_wide_table" if not wide_columns and expected_cols else
                    "missing_expected_column" if missing_cols else
                    "validated" if verified else
                    "present_but_unverified"
                ),
            })

    out_csv = out_dir / "validation_coverage_report.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else [])
        writer.writeheader()
        writer.writerows(rows)

    by_status: dict[str, int] = {}
    for r in rows:
        by_status[r["coverage_status"]] = by_status.get(r["coverage_status"], 0) + 1

    lines = ["# Field-level validation coverage report (Corrective Task 3.2)", ""]
    lines.append(f"Total property specs inspected: {len(rows)}")
    lines.append("")
    lines.append("## By coverage status")
    for status, n in sorted(by_status.items(), key=lambda x: -x[1]):
        lines.append(f"- `{status}`: {n}")
    lines.append("")
    missing = [r for r in rows if r["coverage_status"] == "missing_expected_column"]
    if missing:
        lines.append("## Missing expected columns (reported, not silently skipped)")
        for r in missing:
            lines.append(f"- `{r['material_class']}.{r['prefix']}`: missing {r['missing_columns']}")
        lines.append("")
    unverified = [r for r in rows if r["coverage_status"] == "present_but_unverified"]
    if unverified:
        lines.append("## Present but unverified (kind not covered by check_wide_matches_long)")
        for r in unverified:
            lines.append(f"- `{r['material_class']}.{r['prefix']}` (kind={r['kind']})")
        lines.append("")

    (out_dir / "validation_coverage_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"{len(rows)} property specs inspected.")
    for status, n in sorted(by_status.items(), key=lambda x: -x[1]):
        print(f"  {status}: {n}")
    print(f"Files written to {out_dir}")
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
