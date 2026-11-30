"""
Step 4 validator -- check the extraction outputs against the source JSON.

Four checks, each independent of the extraction code paths it's checking
(so a bug shared between the extractor and the validator can't hide a
mismatch from itself):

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
4. Product counts: group_by_product()'s counts must match the known
   264 (181 base_oil / 78 additive_package / 5 additive_component), and
   independently match build_coverage_matrix.py's own grouping of the same
   folder (a second, separately-written traversal of Products_json).

This script never edits Products_json or "fixes" a mismatch -- it reports.
"""

from __future__ import annotations

import csv
import json
import pathlib
import sys
from collections import Counter
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from analysis.association_mining.record_key import group_by_product
from analysis.association_mining.value_kind import encode_value_object, normalize_value_kind
from analysis.association_mining.unit_registry import normalize_unit

KNOWN_PRODUCT_COUNTS = {"base_oil": 181, "additive_package": 78, "additive_component": 5}
KNOWN_TOTAL = 264


# ---------------------------------------------------------------------------
# Loose CSV <-> JSON equality
# ---------------------------------------------------------------------------

def _loose_eq(csv_val: str, json_val: Any) -> bool:
    """True if a CSV-stored string and the original JSON value represent the
    same thing. CSV has no types, so this does the type-aware comparison a
    bare string == would get wrong."""
    if json_val is None:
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
                checks = {
                    "value": node.get("value"), "status": node.get("status"),
                    "unit": node.get("unit"),
                }
                src = node.get("source") or {}
                checks["source_file"] = src.get("file")
                checks["source_page"] = src.get("page")
                checks["source_revision_date"] = src.get("revision_date")
                for col, expected in checks.items():
                    if not _loose_eq(row.get(col, ""), expected):
                        mismatches.append({
                            "product_key": row["product_key"], "tier": row["tier"],
                            "field_path": row["field_path"], "list_index": row.get("list_index"),
                            "column": col, "csv_value": row.get(col), "json_value": expected,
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
# Check 4: product counts
# ---------------------------------------------------------------------------

def check_product_counts(products_root: pathlib.Path) -> list[dict]:
    mismatches: list[dict] = []
    groups, exceptions = group_by_product(products_root)
    if exceptions:
        mismatches.append({"check": "no_grouping_exceptions", "found": len(exceptions)})

    counted: Counter[str] = Counter(key.material_class for key in groups)
    for mat_class, expected in KNOWN_PRODUCT_COUNTS.items():
        if counted.get(mat_class, 0) != expected:
            mismatches.append({
                "check": "known_count", "material_class": mat_class,
                "expected": expected, "found": counted.get(mat_class, 0),
            })
    if len(groups) != KNOWN_TOTAL:
        mismatches.append({"check": "known_total", "expected": KNOWN_TOTAL, "found": len(groups)})

    # Independent cross-check against build_coverage_matrix.py's own grouping
    try:
        import build_coverage_matrix as bcm
    except ImportError as exc:
        mismatches.append({"check": "coverage_matrix_import", "error": str(exc)})
        return mismatches

    bcm.records.clear()
    bcm.issues.clear()
    bcm.json_count = 0
    bcm.load(products_root.resolve())
    bcm_counted = Counter(cl for cl, _folder in bcm.records)
    for mat_class, expected in KNOWN_PRODUCT_COUNTS.items():
        if bcm_counted.get(mat_class, 0) != expected:
            mismatches.append({
                "check": "coverage_matrix_count", "material_class": mat_class,
                "expected": expected, "found": bcm_counted.get(mat_class, 0),
            })
    if len(bcm.records) != len(groups):
        mismatches.append({
            "check": "coverage_matrix_vs_group_by_product",
            "build_coverage_matrix": len(bcm.records), "group_by_product": len(groups),
        })

    return mismatches
