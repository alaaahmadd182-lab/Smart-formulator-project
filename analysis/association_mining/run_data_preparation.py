"""
Corrective Task 4 -- the approved, automatic data preparation entry point.

This is the ONLY entry point that should run automatically and
unattended. It performs exactly the workflow the corrective task
specifies, in order, and GATES everything after it on validation:

    Validated source JSON files
    -> input discovery and schema checks
    -> product inventory and exception detection
    -> comprehensive long-table generation
    -> class-specific wide-table generation
    -> supporting relationship/measurement tables
    -> source-to-output validation            <-- CRITICAL GATE
    -> data quality and exception reports
    -> validated standardized dataset

Check 4b (dataset-specific regression against a recorded manifest) is OFF
by default and only runs with --check-regression: it is tied to one
specific known dataset's recorded counts and content fingerprint, so
running it unconditionally would wrongly block promoting any new or
different dataset. Pass --check-regression specifically when re-running
the dataset that manifest describes (e.g. the old 264-product one) to get
Pipeline-B-regression protection; leave it off for anything else,
including a brand-new incoming dataset.

It does NOT run feature engineering, similarity/clustering, SAE
compatibility mapping, formulation ranking, or association mining --
those are downstream ML / experimental steps (see Section 9's
"Scientific Methodology Issues" and run_pipeline.py's docstring) and stay
behind their own explicit, manual invocation (run_pipeline.py --from-step 6,
or the individual run_*.py scripts). This script's whole job is to hand
those steps a dataset that has already been validated, or to refuse to
produce one.

Staging and promotion (so a failed run never silently overwrites
previously-validated outputs):
  1. Every stage writes into a TEMPORARY staging directory, never directly
     into --output.
  2. All validation checks run against the staging directory's outputs.
  3. Only if every CRITICAL ("severity": "fail") check passes does this
     script copy the staging directory over --output (the "promotion").
  4. If any critical check fails, --output is left completely untouched;
     the staging directory's path is printed so the failed run's outputs
     can still be inspected, and the process exits non-zero.
Non-critical findings (an "info"-severity note, an existing field
exception, an open classification question) do not block promotion --
they are written to the quality reports and remain visible there, per
"approved non-critical exceptions must remain visible in reports."

Usage:
    python analysis/association_mining/run_data_preparation.py
    python analysis/association_mining/run_data_preparation.py \\
        --json-input Products_json --output analysis/association_mining/outputs

Exit codes: 0 = validated dataset produced and promoted; 1 = a critical
check failed, nothing was promoted; 2 = a stage itself crashed before
validation could even run.
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from analysis.association_mining import run_extraction, run_long_table
from analysis.association_mining import run_classify_exceptions, run_assess_missing_status
from analysis.association_mining import run_validation_coverage_report
from analysis.association_mining import validate_outputs as vo
from analysis.association_mining import config_loader
from analysis.association_mining.record_key import group_by_product


def _stage_row(name: str, status: str, elapsed: float | None) -> str:
    elapsed_s = f"{elapsed:.1f}s" if elapsed is not None else "-"
    return f"  {name:<45} {status:<8} {elapsed_s:>7}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pipeline B data preparation (approved, automatic path)")
    parser.add_argument("--json-input", default="Products_json")
    parser.add_argument("--output", default="analysis/association_mining/outputs")
    parser.add_argument("--manifest", default=None,
                        help="Dataset regression manifest for check 4b (default: the old audited dataset's)")
    parser.add_argument("--check-regression", action="store_true",
                        help="Also run check 4b (dataset-specific regression against --manifest) as part "
                             "of the gate. OFF by default: 4b is tied to one specific known dataset's "
                             "recorded counts/fingerprint, so it is not meaningful for a new or different "
                             "dataset and must not block promoting one. Pass this flag when you are "
                             "specifically re-running the known dataset and want Pipeline-B-regression "
                             "protection (see DATA_DICTIONARY.md's Corrective Task 2 section).")
    args = parser.parse_args(argv)

    json_dir = pathlib.Path(args.json_input).resolve()
    out_dir = pathlib.Path(args.output).resolve()
    if not json_dir.is_dir():
        print(f"ERROR: input directory not found: {json_dir}")
        return 2

    staging = pathlib.Path(tempfile.mkdtemp(prefix="pipelineb_staging_"))
    log: list[str] = []
    stages_run: list[tuple[str, str, float | None]] = []
    t_total = time.monotonic()

    def run_stage(name, fn):
        t0 = time.monotonic()
        try:
            fn()
            elapsed = time.monotonic() - t0
            stages_run.append((name, "OK", elapsed))
            log.append(_stage_row(name, "OK", elapsed))
            return True
        except SystemExit as exc:
            elapsed = time.monotonic() - t0
            stages_run.append((name, "FAILED", elapsed))
            log.append(_stage_row(name, "FAILED", elapsed))
            log.append(f"    {exc}")
            return False
        except Exception as exc:
            elapsed = time.monotonic() - t0
            stages_run.append((name, "FAILED", elapsed))
            log.append(_stage_row(name, "FAILED", elapsed))
            log.append(f"    {type(exc).__name__}: {exc}")
            return False

    print(f"Pipeline B data preparation\n  Input:  {json_dir}\n  Output: {out_dir}\n  Staging: {staging}\n")

    # --- Stage 1: input discovery and schema checks (pre-extraction) ---
    def stage_discovery():
        groups, exceptions = group_by_product(json_dir)
        known_classes = set(config_loader.load_class_registry().keys())
        unsupported = {k.material_class for k in groups} - known_classes
        if unsupported:
            raise RuntimeError(f"Grouped products of unsupported class(es): {unsupported}")
        (staging / "discovery_log.txt").write_text(
            f"Products grouped: {len(groups)}\nGrouping exceptions: {len(exceptions)}\n"
            + "\n".join(f"  {e.reason}: {e.file}" for e in exceptions),
            encoding="utf-8",
        )

    if not run_stage("1. Input discovery and schema checks", stage_discovery):
        return _finish(2, staging, out_dir, log, t_total)

    # --- Stage 2: comprehensive long-table generation ---
    if not run_stage("2. Long-table generation", lambda: run_long_table.main(
        ["--input", str(json_dir), "--output", str(staging)])):
        return _finish(2, staging, out_dir, log, t_total)

    # --- Stage 3: class-specific wide tables + supporting tables ---
    if not run_stage("3. Wide tables + supporting tables", lambda: run_extraction.main(
        ["--input", str(json_dir), "--output", str(staging)])):
        return _finish(2, staging, out_dir, log, t_total)

    # --- Stage 4: source-to-output validation (CRITICAL GATE) ---
    validation_passed = True
    validation_detail: list[str] = []

    def stage_validation():
        nonlocal validation_passed, validation_detail
        properties = config_loader.load_properties()
        c1 = vo.check_long_table_roundtrip(json_dir, staging / "property_long.csv")
        c2 = []
        for cls, fname in (("base_oil", "bo_features.csv"), ("additive_package", "ap_features.csv"),
                           ("additive_component", "ac_features.csv")):
            c2 += vo.check_wide_matches_long(staging / "property_long.csv", staging / fname, properties[cls])
        c3 = vo.check_status_counts(json_dir, staging / "property_long.csv")
        import csv as _csv
        class_row_counts = {}
        for cls, fname in (("base_oil", "bo_features.csv"), ("additive_package", "ap_features.csv"),
                           ("additive_component", "ac_features.csv")):
            with (staging / fname).open(newline="", encoding="utf-8") as fh:
                class_row_counts[cls] = sum(1 for _ in _csv.DictReader(fh))
        c4a = vo.check_product_inventory_general(json_dir, class_row_counts)

        all_checks = {"1_roundtrip": c1, "2_wide_vs_long": c2, "3_status_counts": c3,
                      "4a_general_inventory": c4a}
        if args.check_regression:
            all_checks["4b_old_dataset_regression"] = vo.check_old_dataset_regression(json_dir, args.manifest)
        else:
            validation_detail.append(
                "  skipped  [4b_old_dataset_regression]: --check-regression not passed "
                "(this check is tied to one specific known dataset; pass --check-regression "
                "only when re-running that dataset)"
            )
        critical_failures = 0
        for check_name, mismatches in all_checks.items():
            failing = [m for m in mismatches if m.get("severity", "fail") == "fail"]
            info = [m for m in mismatches if m.get("severity") == "info"]
            if failing:
                critical_failures += len(failing)
                validation_detail.append(f"  CRITICAL [{check_name}]: {len(failing)} failing mismatch(es)")
            if info:
                validation_detail.append(f"  info     [{check_name}]: {len(info)} informational note(s)")
            if not failing and not info:
                validation_detail.append(f"  pass     [{check_name}]: no findings")

        (staging / "validation_report.md").write_text(
            "# Data preparation validation report\n\n" + "\n".join(validation_detail) + "\n",
            encoding="utf-8",
        )
        validation_passed = critical_failures == 0
        if not validation_passed:
            raise RuntimeError(f"{critical_failures} critical validation failure(s) -- see validation_report.md")

    stage4_ok = run_stage("4. Source-to-output validation (GATE)", stage_validation)
    log.extend(f"    {line}" for line in validation_detail)

    # --- Stage 5: data quality and exception reports (always run, even if
    # stage 4 failed -- these explain WHY, and "approved non-critical
    # exceptions must remain visible in reports" even on a clean run) ---
    run_stage("5a. Field exception classification", lambda: run_classify_exceptions.main(
        ["--input", str(json_dir), "--output", str(staging)]))
    run_stage("5b. Missing-status assessment", lambda: run_assess_missing_status.main(
        ["--output", str(staging)]))
    run_stage("5c. Validation coverage report", lambda: run_validation_coverage_report.main(
        ["--output", str(staging)]))

    if not stage4_ok:
        print("\n".join(log))
        print(f"\nVALIDATION FAILED. Existing outputs at {out_dir} were NOT touched.")
        print(f"Staging directory (for inspection): {staging}")
        return _finish(1, staging, out_dir, log, t_total, promote=False)

    # --- Promote: staging -> out_dir, only now, only on a clean gate ---
    out_dir.mkdir(parents=True, exist_ok=True)
    for item in staging.iterdir():
        dest = out_dir / item.name
        if dest.exists():
            if dest.is_dir():
                shutil.rmtree(dest)
            else:
                dest.unlink()
        shutil.move(str(item), str(dest))

    print("\n".join(log))
    print(f"\nVALIDATED dataset promoted to {out_dir}")
    return _finish(0, staging, out_dir, log, t_total, promote=True)


def _finish(code: int, staging: pathlib.Path, out_dir: pathlib.Path, log: list[str],
            t_total: float, promote: bool | None = None) -> int:
    total = time.monotonic() - t_total
    print(f"\nTotal time: {total:.1f}s")
    if promote:
        shutil.rmtree(staging, ignore_errors=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
