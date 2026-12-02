"""
Step 4 validator -- check the extraction outputs against the source JSON.

Checks 1-3 are each independent of the extraction code paths they check (so
a bug shared between the extractor and the validator can't hide a mismatch
from itself):

1. Long-table round trip: every row in property_long.csv is re-resolved
   directly against its originating JSON file (own path-walking code, not
   long_table.py's), and value/status/unit/source must match exactly.
2. Wide-table consistency: every text/value_object cell in
   bo_features.csv/ap_features.csv/ac_features.csv is checked against the
   long-table row(s) for the same (product, tier, field_path), via the same
   value_kind encoding rule the wide table itself uses (so a bound value's
   null point is expected, not a mismatch).
3. Status counts: per (material_class, tier, top-level field), the Reported/
   Calculated/Missing/... counts from the long table must match a direct,
   independently-coded count straight from Products_json.

Check 4 is split into two DELIBERATELY SEPARATE mechanisms (Corrective
Task 2, 2026-12-02):

4a. check_product_inventory_general(): dataset-size-agnostic. Does not
    assume any fixed product count -- it discovers the class registry,
    accounts for every *.json file under products_root (grouped into a
    product OR named in an exception, never neither, never both), and
    cross-checks group_by_product()'s own count against
    build_coverage_matrix.py's independently-coded traversal of the SAME
    folder. This is what should run against any future dataset, including
    ones with a different number of products, new classes, or new
    suppliers.

4b. check_old_dataset_regression(): dataset-SPECIFIC. Loads
    config/dataset_manifests/old_audited_dataset.json (recorded counts,
    file count, and a content fingerprint for the known 264-product
    dataset) and checks that reprocessing it still gives the same counts.
    A fingerprint mismatch means Products_json itself changed since the
    manifest was recorded (a fact to investigate, not necessarily a Pipeline
    B bug); a count mismatch at a matching fingerprint means Pipeline B
    regressed on data that hasn't changed.

Neither mechanism uses the extractor's own filtered output as its sole
source of expected counts -- both cross-check against build_coverage_matrix.py's
separately-written traversal, which is independent of record_key.py's
grouping code and would not share a bug with it.

This script never edits Products_json or "fixes" a mismatch -- it reports.
"""

from __future__ import annotations

import csv
import hashlib
import json
import pathlib
import sys
from collections import Counter
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from analysis.association_mining.record_key import group_by_product
from analysis.association_mining.value_kind import encode_value_object, normalize_value_kind
from analysis.association_mining.unit_registry import normalize_unit
from analysis.association_mining import config_loader

DEFAULT_MANIFEST = (
    pathlib.Path(__file__).resolve().parent / "config" / "dataset_manifests" / "old_audited_dataset.json"
)


# ---------------------------------------------------------------------------
# Loose CSV <-> JSON equality
# ---------------------------------------------------------------------------

def _loose_eq(csv_val: str, json_val: Any) -> bool:
    """True if a CSV-stored string and the original JSON value represent the
    same thing. CSV has no types, so this does the type-aware comparison a
    bare string == would get wrong."""
    if json_val is None or json_val == [] or json_val == {}:
        return csv_val in (None, "", "None")
    if isinstance(json_val, bool):
        return str(csv_val) == str(json_val)
    if isinstance(json_val, (int, float)):
        try:
            return float(csv_val) == float(json_val)
        except (TypeError, ValueError):
            return False
    if isinstance(json_val, (list, dict)):
        try:
            return json.loads(csv_val) == json_val if csv_val else json_val == []
        except (TypeError, ValueError, json.JSONDecodeError):
            return str(csv_val) == json.dumps(json_val, default=str)
    return str(csv_val) == str(json_val)


def _row_int(v: str | None) -> int | None:
    if v in (None, ""):
        return None
    try:
        return int(v)
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Check 1: long-table round trip
# ---------------------------------------------------------------------------

def _resolve_json_node(fields: dict, field_path: str, list_index: int | None) -> Any:
    """Independently re-navigate *fields* using field_path/list_index.

    Written separately from long_table.py's _walk_rows/_walk_paths so this
    check isn't just the extractor validating itself. Handles exactly one
    list hop (consuming list_index the first time a list is encountered);
    a second, nested list is returned as-is, matching long_table.py's own
    "preserved as a blob" rule for that case.
    """
    node: Any = fields
    used_index = False
    for part in field_path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(part)
        if isinstance(node, list):
            if not used_index:
                if list_index is None or not (0 <= list_index < len(node)):
                    return None
                node = node[list_index]
                used_index = True
            else:
                break  # nested list: stop, return it whole (blob case)
    return node


def check_long_table_roundtrip(products_root: pathlib.Path, long_table_csv: pathlib.Path) -> list[dict]:
    mismatches: list[dict] = []
    json_cache: dict[str, dict] = {}

    with long_table_csv.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            file_path = _file_for_row(products_root, row)
            if file_path is None:
                mismatches.append({"row": row, "reason": "cannot_locate_source_file"})
                continue
            key = str(file_path)
            if key not in json_cache:
                try:
                    json_cache[key] = json.loads(file_path.read_bytes())
                except (OSError, json.JSONDecodeError) as exc:
                    mismatches.append({"row": row, "reason": f"cannot_read_source_file: {exc}"})
                    continue
            data = json_cache[key]
            fields = data.get("fields", {}) or {}
            list_index = _row_int(row.get("list_index"))
            node = _resolve_json_node(fields, row["field_path"], list_index)

            if isinstance(node, dict):
                src = node.get("source") or {}
                checks = {
                    # Printed-as-is fields (Corrective Task 3.1: every standard
                    # value-object key gets its own check, not just value/status/unit).
                    "value": node.get("value"), "qualifier": node.get("qualifier"),
                    "min": node.get("min"), "max": node.get("max"),
                    "value_kind": node.get("value_kind"), "printed_text": node.get("printed_text"),
                    "unit": node.get("unit"), "status": node.get("status"),
                    "test_temperature_c": node.get("test_temperature_c"), "method": node.get("method"),
                    "basis": node.get("basis"), "calculation_note": node.get("calculation_note"),
                    "notes": node.get("notes"),
                    "source_file": src.get("file"), "source_page": src.get("page"),
                    "source_revision_date": src.get("revision_date"),
                    # Integration metadata (value_final etc.) -- not the
                    # authoritative value (see DATA_DICTIONARY.md), but still
                    # carried as its own column and must round-trip exactly.
                    "value_final": node.get("value_final"), "unit_final": node.get("unit_final"),
                    "min_final": node.get("min_final"), "max_final": node.get("max_final"),
                    "unit_conversion": node.get("unit_conversion"),
                    "integration_flags": node.get("integration_flags"),
                }
                for col, expected in checks.items():
                    if not _loose_eq(row.get(col, ""), expected):
                        mismatches.append({
                            "product_key": row["product_key"], "tier": row["tier"],
                            "field_path": row["field_path"], "list_index": row.get("list_index"),
                            "column": col, "csv_value": row.get(col), "json_value": expected,
                        })
                # Derived/canonicalised columns: checked against the canonicalisation
                # functions, not raw equality, since they're not printed-as-is.
                expected_vk_canon = normalize_value_kind(node.get("value_kind")) if "value_kind" in node else None
                if expected_vk_canon is not None and row.get("value_kind_canonical", "") != expected_vk_canon:
                    mismatches.append({
                        "product_key": row["product_key"], "tier": row["tier"],
                        "field_path": row["field_path"], "list_index": row.get("list_index"),
                        "column": "value_kind_canonical",
                        "csv_value": row.get("value_kind_canonical"), "json_value": expected_vk_canon,
                    })
                if node.get("unit") is not None:
                    expected_unit_canon = normalize_unit(node.get("unit"))
                    if not _loose_eq(row.get("unit_canonical", ""), expected_unit_canon):
                        mismatches.append({
                            "product_key": row["product_key"], "tier": row["tier"],
                            "field_path": row["field_path"], "list_index": row.get("list_index"),
                            "column": "unit_canonical",
                            "csv_value": row.get("unit_canonical"), "json_value": expected_unit_canon,
                        })
            elif isinstance(node, list):
                if not _loose_eq(row.get("printed_text", ""), node):
                    mismatches.append({
                        "product_key": row["product_key"], "tier": row["tier"],
                        "field_path": row["field_path"], "list_index": row.get("list_index"),
                        "column": "printed_text", "csv_value": row.get("printed_text"), "json_value": node,
                    })
            else:
                if not _loose_eq(row.get("value", ""), node):
                    mismatches.append({
                        "product_key": row["product_key"], "tier": row["tier"],
                        "field_path": row["field_path"], "list_index": row.get("list_index"),
                        "column": "value", "csv_value": row.get("value"), "json_value": node,
                    })
    return mismatches


def _file_for_row(products_root: pathlib.Path, row: dict) -> pathlib.Path | None:
    """product_key is '<material_class>::<supplier>/<product_id>'; re-derive the
    folder, then pick the file whose own 'tier' matches the row's tier."""
    try:
        mat_class, rest = row["product_key"].split("::", 1)
        supplier, product_id = rest.split("/", 1)
    except ValueError:
        return None
    from analysis.association_mining import config_loader
    folder = config_loader.class_folder_map().get(mat_class)
    if folder is None:
        return None
    product_dir = products_root / folder / supplier / product_id
    if not product_dir.is_dir():
        return None
    target_tier = _row_int(row.get("tier"))
    for f in sorted(product_dir.glob("*.json")):
        try:
            data = json.loads(f.read_bytes())
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("tier") == target_tier:
            return f
    return None


# ---------------------------------------------------------------------------
# Check 2: wide table vs long table
# ---------------------------------------------------------------------------

def check_wide_matches_long(
    long_table_csv: pathlib.Path, wide_csv: pathlib.Path, properties: list[dict],
) -> list[dict]:
    """For every text/value_object spec, compare the wide-table cell against
    the matching long-table row, applying the same value_kind encoding the
    wide table itself uses (so a bound value's null point is expected)."""
    mismatches: list[dict] = []

    long_by_key: dict[tuple[str, int, str], dict] = {}
    with long_table_csv.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("list_index"):
                continue  # wide-table scalar properties are never list entries
            tier = _row_int(row["tier"])
            long_by_key[(row["product_key"], tier, row["field_path"])] = row

    with wide_csv.open(newline="", encoding="utf-8") as fh:
        wide_rows = list(csv.DictReader(fh))

    for wrow in wide_rows:
        for spec in properties:
            if spec["kind"] not in ("text", "value_object"):
                continue
            prefix = spec["prefix"]
            if prefix not in wrow:
                continue
            long_row = long_by_key.get((wrow["product_key"], spec["tier"], spec["field_path"]))

            if spec["kind"] == "text":
                expected = long_row["value"] if long_row else None
                if not _loose_eq(wrow.get(prefix, ""), expected if expected else None):
                    mismatches.append({
                        "product_key": wrow["product_key"], "prefix": prefix, "kind": "text",
                        "wide_value": wrow.get(prefix), "long_value": expected,
                    })
            else:
                expected_point, expected_lb, expected_ub = _expected_numeric(long_row)
                wide_point = wrow.get(prefix)
                wide_lb = wrow.get(f"{prefix}_lb")
                wide_ub = wrow.get(f"{prefix}_ub")
                if not (_loose_eq(wide_point or "", expected_point)
                        and _loose_eq(wide_lb or "", expected_lb)
                        and _loose_eq(wide_ub or "", expected_ub)):
                    mismatches.append({
                        "product_key": wrow["product_key"], "prefix": prefix, "kind": "value_object",
                        "wide": (wide_point, wide_lb, wide_ub),
                        "expected": (expected_point, expected_lb, expected_ub),
                    })
    return mismatches


def _expected_numeric(long_row: dict | None) -> tuple[Any, Any, Any]:
    if long_row is None:
        return None, None, None
    vo = {
        "value": long_row.get("value") or None,
        "qualifier": long_row.get("qualifier") or None,
        "min": long_row.get("min") or None,
        "max": long_row.get("max") or None,
        "value_kind": long_row.get("value_kind") or None,
        "unit": long_row.get("unit") or None,
        "status": long_row.get("status") or None,
        "source": {"file": long_row.get("source_file"), "page": long_row.get("source_page")},
        "alternate_entries": [],
    }
    enc = encode_value_object(vo, field_conflicts=None)
    if enc is None:
        return None, None, None
    return enc.value, enc.lb, enc.ub


# ---------------------------------------------------------------------------
# Check 3: status counts
# ---------------------------------------------------------------------------

def check_status_counts(products_root: pathlib.Path, long_table_csv: pathlib.Path) -> list[dict]:
    """Per (material_class, tier, top-level field), compare the long table's
    status tally against an independent direct count from Products_json
    (walking only top-level `fields` keys that are themselves a status-
    bearing dict -- a narrower, separately-coded check, not a re-run of
    long_table.py's walker)."""
    long_counts: Counter[tuple[str, int, str, str]] = Counter()
    with long_table_csv.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if "." in row["field_path"] or row.get("list_index"):
                continue  # scope: direct top-level fields only
            if not row.get("status"):
                continue
            tier = _row_int(row["tier"])
            long_counts[(row["material_class"], tier, row["field_path"], row["status"])] += 1

    direct_counts: Counter[tuple[str, int, str, str]] = Counter()
    for json_file in products_root.rglob("*.json"):
        try:
            data = json.loads(json_file.read_bytes())
        except (OSError, json.JSONDecodeError):
            continue
        mat_class = data.get("material_class")
        tier = data.get("tier")
        for field, vo in (data.get("fields") or {}).items():
            if isinstance(vo, dict) and "status" in vo:
                direct_counts[(mat_class, tier, field, vo["status"])] += 1

    mismatches = []
    for key in set(long_counts) | set(direct_counts):
        if long_counts[key] != direct_counts[key]:
            mat_class, tier, field, status = key
            mismatches.append({
                "material_class": mat_class, "tier": tier, "field_path": field, "status": status,
                "long_table_count": long_counts[key], "direct_count": direct_counts[key],
            })
    return mismatches


# ---------------------------------------------------------------------------
# Check 4a: general product inventory (dataset-size-agnostic)
# ---------------------------------------------------------------------------

def _run_build_coverage_matrix(products_root: pathlib.Path):
    """Run build_coverage_matrix.py's own, separately-written traversal of
    products_root and return its module (with .records/.issues/.json_count
    populated). Resets its module-level state first since that module was
    written as a script, not a reusable function."""
    import build_coverage_matrix as bcm
    bcm.records.clear()
    bcm.issues.clear()
    bcm.json_count = 0
    bcm.load(products_root.resolve())
    return bcm


def check_product_inventory_general(
    products_root: pathlib.Path,
    class_row_counts: dict[str, int] | None = None,
) -> list[dict]:
    """Dataset-size-agnostic inventory check -- no fixed product count is
    assumed anywhere in this function. Pass class_row_counts (e.g.
    {'base_oil': len(bo_rows), ...}) to also reconcile wide-table row
    counts against the grouped product counts; omit it to check grouping
    alone.
    """
    mismatches: list[dict] = []
    groups, exceptions = group_by_product(products_root)

    # --- Every *.json file is accounted for exactly once: grouped into a
    # product, or named in an exception. Never neither (silent loss), never
    # both (double-counted). ---
    total_files = sum(1 for _ in products_root.rglob("*.json"))
    files_in_groups = sum(len(g.tiers) for g in groups.values())
    files_in_exceptions = len(exceptions)
    if files_in_groups + files_in_exceptions != total_files:
        mismatches.append({
            "check": "file_accounting", "severity": "fail", "total_files_found": total_files,
            "files_in_groups": files_in_groups, "files_in_exceptions": files_in_exceptions,
            "unaccounted": total_files - files_in_groups - files_in_exceptions,
        })

    # --- Report (never silently drop) any exception, grouped by reason ---
    by_reason: Counter[str] = Counter(e.reason for e in exceptions)
    for reason, n in by_reason.items():
        mismatches.append({
            "check": "exceptions_present", "severity": "info", "reason": reason, "count": n,
            "note": "Reported, not necessarily a failure -- see run_validate.py's full exception list.",
        })

    # --- Only classes in class_registry.json should ever be grouped; an
    # unknown_class_folder exception already reports an unsupported class,
    # this additionally confirms every *grouped* class is a known one. ---
    known_classes = set(config_loader.load_class_registry().keys())
    counted: Counter[str] = Counter(key.material_class for key in groups)
    unsupported = set(counted) - known_classes
    if unsupported:
        mismatches.append({"check": "unsupported_class_grouped", "severity": "fail", "classes": sorted(unsupported)})

    # --- Independent cross-check against build_coverage_matrix.py's own,
    # separately-coded traversal -- not against any fixed number, so this
    # works for a dataset of any size. ---
    try:
        bcm = _run_build_coverage_matrix(products_root)
    except ImportError as exc:
        mismatches.append({"check": "coverage_matrix_import", "severity": "fail", "error": str(exc)})
        return mismatches

    if bcm.json_count != total_files:
        mismatches.append({
            "check": "coverage_matrix_file_count", "severity": "fail",
            "build_coverage_matrix": bcm.json_count, "rglob_count": total_files,
        })
    bcm_counted = Counter(cl for cl, _folder in bcm.records)
    for mat_class in known_classes | set(bcm_counted) | set(counted):
        a, b = counted.get(mat_class, 0), bcm_counted.get(mat_class, 0)
        if a != b:
            mismatches.append({
                "check": "coverage_matrix_count_mismatch", "severity": "fail", "material_class": mat_class,
                "group_by_product": a, "build_coverage_matrix": b,
            })
    if len(bcm.records) != len(groups):
        mismatches.append({
            "check": "coverage_matrix_vs_group_by_product_total", "severity": "fail",
            "build_coverage_matrix": len(bcm.records), "group_by_product": len(groups),
        })

    # --- Reconcile generated wide-table row counts against grouped
    # products that actually have a Tier 1 file (the one tier every class
    # requires before it can produce a row -- see build_bo/ap/ac_features). ---
    if class_row_counts is not None:
        extractable: Counter[str] = Counter()
        for key, g in groups.items():
            if 1 in g.tiers:
                extractable[key.material_class] += 1
        for mat_class, row_count in class_row_counts.items():
            expected = extractable.get(mat_class, 0)
            if row_count != expected:
                mismatches.append({
                    "check": "wide_table_row_count_mismatch", "severity": "fail", "material_class": mat_class,
                    "expected_from_grouping": expected, "found_in_wide_table": row_count,
                })

    return mismatches


# ---------------------------------------------------------------------------
# Check 4b: old-dataset regression (dataset-specific, versioned manifest)
# ---------------------------------------------------------------------------

def dataset_fingerprint(products_root: pathlib.Path) -> str:
    """sha256 over every *.json file's (relative path, content hash), so any
    byte change anywhere in the dataset changes this. Workstream-B-specific;
    not the same fingerprint as tools/mandatory_properties/build_eligibility.py's
    snapshot_sha256() (that one exists for CRLF-checkout-exact eligibility
    tracking, a different purpose)."""
    root = products_root.resolve()
    parent = root.parent
    entries = []
    for f in sorted(root.rglob("*.json")):
        rel = f.relative_to(parent).as_posix()
        entries.append(f"{rel}:{hashlib.sha256(f.read_bytes()).hexdigest()}")
    return hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()


def check_old_dataset_regression(
    products_root: pathlib.Path, manifest_path: pathlib.Path | str | None = None,
) -> list[dict]:
    """Dataset-SPECIFIC regression check against a recorded manifest (see
    config/dataset_manifests/). Explains a fingerprint mismatch (the dataset
    itself changed -- investigate why) separately from a count mismatch at
    an unchanged fingerprint (Pipeline B regressed)."""
    manifest_path = pathlib.Path(manifest_path) if manifest_path else DEFAULT_MANIFEST
    if not manifest_path.is_file():
        return [{"check": "manifest_missing", "severity": "fail", "path": str(manifest_path)}]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    mismatches: list[dict] = []
    groups, exceptions = group_by_product(products_root)
    counted: Counter[str] = Counter(key.material_class for key in groups)
    total_files = sum(1 for _ in products_root.rglob("*.json"))
    current_fp = dataset_fingerprint(products_root)

    fp_changed = current_fp != manifest["fingerprint"]
    if fp_changed:
        mismatches.append({
            "check": "dataset_fingerprint_changed", "severity": "info",
            "manifest_fingerprint": manifest["fingerprint"], "current_fingerprint": current_fp,
            "note": "Products_json content differs from when this manifest was recorded "
                    f"(commit {manifest.get('recorded_at_commit')}, {manifest.get('recorded_on')}). "
                    "Investigate whether this is an expected dataset update before treating any "
                    "count difference below as a Pipeline B regression.",
        })

    for mat_class, expected in manifest["expected_counts"].items():
        found = counted.get(mat_class, 0)
        if found != expected:
            mismatches.append({
                "check": "regression_count_mismatch", "severity": "fail", "material_class": mat_class,
                "expected": expected, "found": found, "dataset_fingerprint_changed": fp_changed,
            })
    if len(groups) != manifest["expected_total_products"]:
        mismatches.append({
            "check": "regression_total_mismatch", "severity": "fail",
            "expected": manifest["expected_total_products"], "found": len(groups),
            "dataset_fingerprint_changed": fp_changed,
        })
    if total_files != manifest["expected_source_file_count"]:
        mismatches.append({
            "check": "regression_file_count_mismatch", "severity": "fail",
            "expected": manifest["expected_source_file_count"], "found": total_files,
            "dataset_fingerprint_changed": fp_changed,
        })
    if exceptions:
        mismatches.append({
            "check": "regression_unexpected_exceptions", "severity": "fail", "found": len(exceptions),
            "note": "The known dataset was clean (0 grouping exceptions) when this manifest was recorded.",
        })

    return mismatches
