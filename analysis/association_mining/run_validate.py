"""
Step 4 validation runner -- writes outputs/validation_report.md.

Usage:
    python analysis/association_mining/run_validate.py
    python analysis/association_mining/run_validate.py --input Products_json --output analysis/association_mining/outputs

Runs the four checks in validate_outputs.py against the already-generated
CSVs in --output (run run_extraction.py and run_long_table.py first if
they're stale) and writes a pass/fail report with every mismatch found.
Never edits Products_json or any generated CSV to make a check pass.
"""

import argparse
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

    print("Running Check 4: product counts ...")
    c4 = vo.check_product_counts(root)

    checks = [
        ("1. Long-table round trip (value/status/unit/source vs. source JSON)", c1),
        ("2. Wide-table cells vs. long-table rows", c2),
        ("3. Status counts (long table vs. direct Products_json count)", c3),
        ("4. Product counts (group_by_product vs. known 264 vs. build_coverage_matrix.py)", c4),
    ]

    lines = ["# Pipeline B output validation report", ""]
    lines.append(f"Input: `{root}`  \nOutputs checked: `{out_dir}`")
    lines.append("")
    all_passed = True
    for title, mismatches in checks:
        status = "PASS" if not mismatches else f"FAIL ({len(mismatches)} mismatch(es))"
        if mismatches:
            all_passed = False
        lines.append(f"## {title}")
        lines.append(f"**{status}**")
        lines.append("")
        if mismatches:
            lines.append("Mismatches (nothing was changed to make this pass):")
            lines.extend(_render_mismatches(mismatches))
        else:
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
