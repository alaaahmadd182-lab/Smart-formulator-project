"""
Step 4 runner — extract Products_json to structured CSV tables.

Usage:
    python analysis/association_mining/run_extraction.py
    python analysis/association_mining/run_extraction.py --input Products_json --output analysis/association_mining/outputs

Outputs (in --output directory):
    bo_features.csv              Base oil properties, one row per product
    ap_features.csv              Additive package properties, one row per product
    ac_features.csv              Additive component properties, one row per product
    treat_rate.csv                Treat rate matrix, one row per (package × claim × grade)
    bo_low_temp.csv                CCS/MRV low-temperature measurements, one row per
                                   measurement (with its own test_temperature_c)
    extraction_exceptions.csv     Every file that could not be grouped/extracted, or a
                                   duplicate (product, tier) that was refused -- see
                                   record_key.GroupingException reasons.
    extraction_log.txt            Run summary, per-class counts, and exception counts.

Tables are built by wide_tables.py from config/properties.json (Task 3/5),
not hand-picked per field; see wide_tables.py's module docstring.

Does not modify any source file.
"""

import argparse
import csv
import pathlib
import sys
import time
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from analysis.association_mining.wide_tables import build_all


def _write_csv(path: pathlib.Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("(no data)\n", encoding="utf-8")
        return
    # Collect all columns in first-row order, then add any extra from later rows
    fieldnames: list[str] = list(rows[0].keys())
    seen = set(fieldnames)
    for row in rows[1:]:
        for k in row:
            if k not in seen:
                fieldnames.append(k)
                seen.add(k)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, extrasaction="ignore",
                                restval="")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Pipeline B structured table extractor")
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
    print("Extracting ...", flush=True)

    t0 = time.monotonic()
    tables = build_all(root)
    elapsed = time.monotonic() - t0

    bo_rows = tables["base_oil"]
    ap_rows = tables["additive_pkg"]
    ac_rows = tables["additive_component"]
    tr_rows = tables["treat_rate"]
    bo_low_temp_rows = tables["bo_low_temp"]
    exceptions = tables["exceptions"]
    counts = tables["counts"]

    _write_csv(out_dir / "bo_features.csv",  bo_rows)
    _write_csv(out_dir / "ap_features.csv",  ap_rows)
    _write_csv(out_dir / "ac_features.csv",  ac_rows)
    _write_csv(out_dir / "treat_rate.csv",   tr_rows)
    _write_csv(out_dir / "bo_low_temp.csv",  bo_low_temp_rows)

    with (out_dir / "extraction_exceptions.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["file", "reason", "details"])
        writer.writeheader()
        for exc in exceptions:
            writer.writerow({"file": exc.file, "reason": exc.reason, "details": exc.details})

    # --- Summary log ---
    log_lines = [
        f"Extraction completed in {elapsed:.1f}s",
        f"Input:  {root}",
        f"Output: {out_dir}",
        "",
        f"base_oil rows:            {len(bo_rows)}",
        f"additive_pkg rows:        {len(ap_rows)}",
        f"additive_component rows:  {len(ac_rows)}",
        f"treat_rate rows:          {len(tr_rows)}",
        f"bo_low_temp rows:         {len(bo_low_temp_rows)}",
    ]

    if bo_rows:
        log_lines += ["", "--- Base oil column count ---",
                      f"  {len(bo_rows[0])} columns per row (sample: first row)"]
    if ap_rows:
        log_lines += ["", "--- Additive package column count ---",
                      f"  {len(ap_rows[0])} columns per row (sample: first row)"]
    if ac_rows:
        log_lines += ["", "--- Additive component column count ---",
                      f"  {len(ac_rows[0])} columns per row (sample: first row)"]

    # Spot-check: count non-null kv40 values
    if bo_rows:
        n_kv40 = sum(1 for r in bo_rows if r.get("kv40") is not None)
        n_vi   = sum(1 for r in bo_rows if r.get("vi") is not None)
        n_dens = sum(1 for r in bo_rows if r.get("density_t1") is not None)
        n_sg   = sum(1 for r in bo_rows if r.get("specific_gravity") is not None)
        n_ccs  = sum(1 for r in bo_rows if r.get("ccs_count", 0) > 0)
        n_mrv  = sum(1 for r in bo_rows if r.get("mrv_count", 0) > 0)
        log_lines += ["", "--- Base oil coverage (non-null point values) ---",
                      f"  kv40:             {n_kv40}/{len(bo_rows)}",
                      f"  vi:               {n_vi}/{len(bo_rows)}",
                      f"  density:          {n_dens}/{len(bo_rows)}",
                      f"  specific_gravity: {n_sg}/{len(bo_rows)}",
                      f"  has ccs data:     {n_ccs}/{len(bo_rows)}",
                      f"  has mrv data:     {n_mrv}/{len(bo_rows)}"]

    if ap_rows:
        n_tbn  = sum(1 for r in ap_rows if r.get("tbn") is not None)
        n_ca   = sum(1 for r in ap_rows if r.get("ca") is not None)
        n_tr   = sum(1 for r in ap_rows if r.get("has_treat_rate_data"))
        n_kv40ap = sum(1 for r in ap_rows if r.get("kv40") is not None)
        n_sgap   = sum(1 for r in ap_rows if r.get("specific_gravity") is not None)
        log_lines += ["", "--- Additive package coverage (non-null point values) ---",
                      f"  tbn:               {n_tbn}/{len(ap_rows)}",
                      f"  ca:                {n_ca}/{len(ap_rows)}",
                      f"  kv40:              {n_kv40ap}/{len(ap_rows)}",
                      f"  specific_gravity:  {n_sgap}/{len(ap_rows)}",
                      f"  has treat-rate:    {n_tr}/{len(ap_rows)}"]

    log_lines += ["", "--- Per-class counts (files found / products grouped / products extracted) ---"]
    for mat_class in ("base_oil", "additive_package", "additive_component"):
        c = counts.get(mat_class, {})
        log_lines.append(
            f"  {mat_class:<20} files_found={c.get('files_found', 0):<4} "
            f"products_grouped={c.get('products_grouped', 0):<4} "
            f"products_extracted={c.get('products_extracted', 0)}"
        )

    log_lines += ["", f"Grouping/extraction exceptions: {len(exceptions)} "
                       f"(see {out_dir / 'extraction_exceptions.csv'})"]
    if exceptions:
        by_reason: dict[str, int] = {}
        for exc in exceptions:
            by_reason[exc.reason] = by_reason.get(exc.reason, 0) + 1
        for reason, n in sorted(by_reason.items()):
            log_lines.append(f"  {reason}: {n}")

    log_text = "\n".join(log_lines)
    (out_dir / "extraction_log.txt").write_text(log_text + "\n", encoding="utf-8")

    print(log_text)
    print(f"\nFiles written to {out_dir}")


if __name__ == "__main__":
    main()
