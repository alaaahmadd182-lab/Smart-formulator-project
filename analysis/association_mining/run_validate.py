"""
Step 4 validation runner -- writes outputs/validation_report.md.

Usage:
    python analysis/association_mining/run_validate.py
    python analysis/association_mining/run_validate.py --input Products_json --output analysis/association_mining/outputs

Runs the checks in validate_outputs.py against the already-generated
CSVs in --output (run run_extraction.py and run_long_table.py first if
they're stale) and writes a pass/fail report with every mismatch found.
Never edits Products_json or any generated CSV to make a check pass.

Check 4 is split into 4a (general, dataset-size-agnostic) and 4b (the old
264-product dataset's regression manifest) -- see validate_outputs.py's
module docstring. An entry with severity 'info' (e.g. "N exceptions
exist, reported for visibility") does not fail the overall report; only
severity 'fail' entries do.
"""

import argparse
import csv
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from analysis.association_mining import config_loader, validate_outputs as vo


def _render_mismatches(mismatches: list[dict], limit: int = 50) -> list[str]:
    lines = []
    for m in mismatches[:limit]:
        lines.append(f"  - {m}")
    if len(mismatches) > limit:
        lines.append(f"  - ... and {len(mismatches) - limit} more")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pipeline B output validator")
    parser.add_argument("--input",  default="Products_json")
    parser.add_argument("--output", default="analysis/association_mining/outputs")
    args = parser.parse_args(argv)

    root = pathlib.Path(args.input).resolve()
    out_dir = pathlib.Path(args.output).resolve()

    required = ["property_long.csv", "bo_features.csv", "ap_features.csv", "ac_features.csv"]
    missing = [f for f in required if not (out_dir / f).is_file()]
    if missing:
        sys.exit(f"ERROR: missing required outputs {missing}; run run_extraction.py and "
                  f"run_long_table.py first")

    print("Running Check 1: long-table round trip ...")
    c1 = vo.check_long_table_roundtrip(root, out_dir / "property_long.csv")

    print("Running Check 2: wide table vs long table ...")
    properties = config_loader.load_properties()
    c2 = []
    c2 += vo.check_wide_matches_long(out_dir / "property_long.csv", out_dir / "bo_features.csv", properties["base_oil"])
    c2 += vo.check_wide_matches_long(out_dir / "property_long.csv", out_dir / "ap_features.csv", properties["additive_package"])
    c2 += vo.check_wide_matches_long(out_dir / "property_long.csv", out_dir / "ac_features.csv", properties["additive_component"])

    print("Running Check 3: status counts ...")
    c3 = vo.check_status_counts(root, out_dir / "property_long.csv")

    print("Running Check 4a: general product inventory (dataset-size-agnostic) ...")
    class_row_counts = {}
    for cls, fname in (("base_oil", "bo_features.csv"), ("additive_package", "ap_features.csv"),
                       ("additive_component", "ac_features.csv")):
        with (out_dir / fname).open(newline="", encoding="utf-8") as fh:
            class_row_counts[cls] = sum(1 for _ in csv.DictReader(fh))
    c4a = vo.check_product_inventory_general(root, class_row_counts)

    print("Running Check 4b: old-dataset regression (versioned manifest) ...")
    c4b = vo.check_old_dataset_regression(root)

    checks = [
        ("1. Long-table round trip (value/status/unit/source vs. source JSON)", c1),
        ("2. Wide-table cells vs. long-table rows", c2),
        ("3. Status counts (long table vs. direct Products_json count)", c3),
        ("4a. General product inventory (dataset-size-agnostic)", c4a),
        ("4b. Old-dataset regression (config/dataset_manifests/old_audited_dataset.json)", c4b),
    ]

    lines = ["# Pipeline B output validation report", ""]
    lines.append(f"Input: `{root}`  \nOutputs checked: `{out_dir}`")
    lines.append("")
    all_passed = True
    for title, mismatches in checks:
        failing = [m for m in mismatches if m.get("severity", "fail") == "fail"]
        info = [m for m in mismatches if m.get("severity") == "info"]
        status = "PASS" if not failing else f"FAIL ({len(failing)} failing mismatch(es))"
        if failing:
            all_passed = False
        lines.append(f"## {title}")
        lines.append(f"**{status}**" + (f"  ({len(info)} informational note(s))" if info else ""))
        lines.append("")
        if failing:
            lines.append("Failing mismatches (nothing was changed to make this pass):")
            lines.extend(_render_mismatches(failing))
        if info:
            lines.append("Informational (does not affect PASS/FAIL):")
            lines.extend(_render_mismatches(info))
        if not failing and not info:
            lines.append("No mismatches found.")
        lines.append("")

    lines.append("## Overall")
    lines.append("**PASS**" if all_passed else "**FAIL**")
    lines.append("")

    report_path = out_dir / "validation_report.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("\n".join(lines))
    print(f"\nReport written to {report_path}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
