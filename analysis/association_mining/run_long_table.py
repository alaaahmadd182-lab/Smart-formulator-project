"""
Step 4 (long format) runner -- build outputs/property_long.csv.

Usage:
    python analysis/association_mining/run_long_table.py
    python analysis/association_mining/run_long_table.py --input Products_json --output analysis/association_mining/outputs

Outputs (in --output directory):
    property_long.csv            One row per (product, tier, field_path[, list_index]).
    long_table_field_exceptions.csv   Fields present in the JSON but not in its
                                       template, or in the template but absent
                                       from the JSON -- see long_table.py.
    long_table_log.txt           Run summary: row/exception counts per class.

Does not modify any source file.
"""

import argparse
import csv
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from analysis.association_mining.long_table import build_long_table, LONG_TABLE_COLUMNS


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Pipeline B long-format table builder")
    parser.add_argument("--input",  default="Products_json",
                        help="Path to Products_json directory")
    parser.add_argument("--output", default="analysis/association_mining/outputs",
                        help="Directory to write CSV files")
    args = parser.parse_args(argv)

    root    = pathlib.Path(args.input).resolve()
    out_dir = pathlib.Path(args.output).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if not root.is_dir():
        sys.exit(f"ERROR: input directory not found: {root}")

    print(f"Input:  {root}")
    print(f"Output: {out_dir}")
    print("Building long table ...", flush=True)

    t0 = time.monotonic()
    result = build_long_table(root)
    elapsed = time.monotonic() - t0

    rows = result["rows"]
    field_exceptions = result["exceptions"]
    grouping_exceptions = result["grouping_exceptions"]

    with (out_dir / "property_long.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=LONG_TABLE_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    with (out_dir / "long_table_field_exceptions.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "product_key", "tier", "reason", "field_path", "details"])
        writer.writeheader()
        for exc in field_exceptions:
            writer.writerow({
                "file": exc.file, "product_key": exc.product_key, "tier": exc.tier,
                "reason": exc.reason, "field_path": exc.field_path, "details": exc.details,
            })

    by_class: dict[str, int] = {}
    by_product: dict[str, set] = {}
    for row in rows:
        by_class[row["material_class"]] = by_class.get(row["material_class"], 0) + 1
        by_product.setdefault(row["material_class"], set()).add(row["product_key"])

    by_reason: dict[str, int] = {}
    for exc in field_exceptions:
        by_reason[exc.reason] = by_reason.get(exc.reason, 0) + 1

    log_lines = [
        f"Long table build completed in {elapsed:.1f}s",
        f"Input:  {root}",
        f"Output: {out_dir}",
        "",
        f"Total rows: {len(rows)}",
        "",
        "--- Rows / products with rows, per material_class ---",
    ]
    for mat_class in ("base_oil", "additive_package", "additive_component"):
        log_lines.append(
            f"  {mat_class:<20} rows={by_class.get(mat_class, 0):<8} "
            f"products={len(by_product.get(mat_class, set()))}"
        )

    log_lines += ["", f"Grouping exceptions: {len(grouping_exceptions)}"]
    log_lines += ["", f"Field exceptions: {len(field_exceptions)} "
                       f"(see {out_dir / 'long_table_field_exceptions.csv'})"]
    for reason, n in sorted(by_reason.items()):
        log_lines.append(f"  {reason}: {n}")

    log_text = "\n".join(log_lines)
    (out_dir / "long_table_log.txt").write_text(log_text + "\n", encoding="utf-8")

    print(log_text)
    print(f"\nFiles written to {out_dir}")


if __name__ == "__main__":
    main()
