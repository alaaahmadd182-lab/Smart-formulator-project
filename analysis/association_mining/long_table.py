"""
Step 4 (long format) -- complete long table for all three material classes.

Produces one row per (product, tier, field_path[, list_index]) by walking
every tier JSON's `fields` dict directly, instead of hand-picking properties
like extractor.py's wide-table functions do. Nothing in `fields` is
hardcoded here: every value-object leaf and every scalar leaf the JSON
actually contains becomes a row, whatever its name. This is what lets
additive_component (never wired into extract_all()) show up in a table for
the first time, and is what Task 5 will read to rebuild the wide tables.

Walking rules
-------------
- A dict containing a 'status' key is a "value-object-ish" leaf: it gets one
  row from whatever subset of the standard value-object keys it has, PLUS
  one row per sibling key that isn't part of that standard set (e.g.
  performance_claims' 'designation', sae_grades_documented's 'sae_grade',
  required_co_components' 'role'/'name') -- those sibling rows inherit the
  leaf's own status/source, dotted onto its field_path.
- A dict without 'status' is a plain nested block: recurse into each key,
  dotting the path (api_group_chemistry.api_group, elements.Ca, ...).
- A list: one pass per entry, carrying that entry's index as list_index
  (the field_path itself never embeds the index). An entry can itself be
  any of the above.
- A list found while already inside another list's entry (so far only
  published_formulations.ingredients / .results in the templates, and no
  real product populates them -- see Task 0/4) cannot be given a second
  list_index column, so it is preserved verbatim as a JSON blob in
  printed_text rather than flattened further. Nothing is dropped; it's
  just not atomised past one level of list nesting.
- A bare scalar (no dict/list, no 'status' context at all) becomes its own
  row with only field_path/list_index/value set.

Comparing against json_templates/
----------------------------------
For each (product, tier[, subtype]) file, the same walker (collecting only
field_path, not rows) is run over the template's `fields` dict and over the
product's own `fields` dict. Paths in the product but not the template are
'undocumented_field'; paths in the template but not the product are
'template_field_missing_from_json'. Neither is dropped -- both land in the
exceptions list returned alongside the rows.
"""

from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass
from typing import Any

from analysis.association_mining import config_loader
from analysis.association_mining.record_key import group_by_product
from analysis.association_mining.unit_registry import normalize_unit
from analysis.association_mining.value_kind import normalize_value_kind

TEMPLATES_DIR = pathlib.Path(__file__).resolve().parents[2] / "json_templates"

# Standard value-object keys (json_templates/*.json + CLAUDE.md "JSON rules").
_STD_VALUE_KEYS = frozenset({
    "value", "qualifier", "min", "max", "value_kind", "printed_text", "unit",
    "test_temperature_c", "method", "status", "calculation_note", "source",
    "basis", "notes", "alternate_entries",
    "value_final", "unit_final", "min_final", "max_final",
    "unit_conversion", "integration_flags",
})

LONG_TABLE_COLUMNS: list[str] = [
    "product_key", "material_class", "supplier", "product_id", "record_id",
    "tier", "tier_label", "field_path", "list_index",
    "status",
    "value", "qualifier", "min", "max",
    "value_kind", "value_kind_canonical", "printed_text",
    "unit", "unit_canonical",
    "value_final", "unit_final", "min_final", "max_final",
    "unit_conversion", "integration_flags",
    "test_temperature_c", "method", "basis", "calculation_note", "notes",
    "source_file", "source_page", "source_revision_date",
    "conflict_flag", "conflict_details",
]


@dataclass(frozen=True)
class FieldException:
    """One field_path that diverges between a product file and its template."""
    file: str
    product_key: str
    tier: int | None
    reason: str   # 'undocumented_field' | 'template_field_missing_from_json' | 'template_not_found'
    field_path: str
    details: str


# ---------------------------------------------------------------------------
# Field-path discovery (shared by row-building and template comparison)
# ---------------------------------------------------------------------------

def _is_value_object_ish(node: Any) -> bool:
    return isinstance(node, dict) and "status" in node


def _collect_field_paths(fields: dict, _path: str = "", _in_list: bool = False, _out: set[str] | None = None) -> set[str]:
    """Return the set of distinct field_paths discoverable in *fields*."""
    if _out is None:
        _out = set()
    _walk_paths(fields, _path, _in_list, _out)
    return _out


def _walk_paths(node: Any, path: str, in_list: bool, out: set[str]) -> None:
    if isinstance(node, dict):
        if path:
            out.add(path)
        if _is_value_object_ish(node):
            for k, v in node.items():
                if k in _STD_VALUE_KEYS:
                    continue
                _walk_paths_child(v, f"{path}.{k}" if path else k, in_list, out)
            return
        for k, v in node.items():
            _walk_paths_child(v, f"{path}.{k}" if path else k, in_list, out)
    elif isinstance(node, list):
        if path:
            out.add(path)
        for item in node:
            _walk_paths(item, path, True, out)
    # bare scalar reached directly as the root node -> caller already added it.


def _walk_paths_child(v: Any, child: str, in_list: bool, out: set[str]) -> None:
    """Dispatch one (key, value) pair the same way _walk_rows does: a list
    found while already inside another list is blobbed (path only, no
    further recursion); a dict or a top-level list recurses; anything else
    (a bare scalar) is a leaf path in its own right."""
    if isinstance(v, list) and in_list:
        out.add(child)  # blob: see _blob_row / module docstring
    elif isinstance(v, (dict, list)):
        _walk_paths(v, child, in_list, out)
    else:
        out.add(child)


# ---------------------------------------------------------------------------
# Row building
# ---------------------------------------------------------------------------

def _row_skeleton(identity: dict) -> dict[str, Any]:
    row = {col: None for col in LONG_TABLE_COLUMNS}
    row.update(identity)
    return row


def _value_object_row(identity: dict, path: str, list_index: int | None, vo: dict, conflicts_all: list[dict]) -> dict:
    row = _row_skeleton(identity)
    src = vo.get("source") or {}
    row.update({
        "field_path": path,
        "list_index": list_index,
        "status": vo.get("status"),
        "value": vo.get("value"),
        "qualifier": vo.get("qualifier"),
        "min": vo.get("min"),
        "max": vo.get("max"),
        "value_kind": vo.get("value_kind"),
        "value_kind_canonical": normalize_value_kind(vo.get("value_kind")) if "value_kind" in vo else None,
        "printed_text": vo.get("printed_text"),
        "unit": vo.get("unit"),
        "unit_canonical": normalize_unit(vo.get("unit")) if vo.get("unit") is not None else None,
        "value_final": vo.get("value_final"),
        "unit_final": vo.get("unit_final"),
        "min_final": vo.get("min_final"),
        "max_final": vo.get("max_final"),
        "unit_conversion": vo.get("unit_conversion"),
        # Written as JSON, not Python's str(list) repr (single-quoted, not
        # valid JSON) -- a downstream consumer parsing this column as JSON
        # must not fail. See Corrective Task 3.1 (2026-12-02).
        "integration_flags": json.dumps(vo["integration_flags"], default=str) if vo.get("integration_flags") else None,
        "test_temperature_c": vo.get("test_temperature_c"),
        "method": vo.get("method"),
        "basis": vo.get("basis"),
        "calculation_note": vo.get("calculation_note"),
        "notes": vo.get("notes"),
        "source_file": src.get("file"),
        "source_page": src.get("page"),
        "source_revision_date": src.get("revision_date"),
    })
    _attach_conflicts(row, path, conflicts_all)
    return row


def _scalar_row(identity: dict, path: str, list_index: int | None, value: Any,
                 parent_vo: dict | None, conflicts_all: list[dict]) -> dict:
    row = _row_skeleton(identity)
    row["field_path"] = path
    row["list_index"] = list_index
    row["value"] = value
    if parent_vo is not None:
        src = parent_vo.get("source") or {}
        row["status"] = parent_vo.get("status")
        row["source_file"] = src.get("file")
        row["source_page"] = src.get("page")
        row["source_revision_date"] = src.get("revision_date")
    _attach_conflicts(row, path, conflicts_all)
    return row


def _blob_row(identity: dict, path: str, list_index: int | None, blob: Any, conflicts_all: list[dict]) -> dict:
    """A list encountered inside another list's entry: preserved verbatim, not flattened further."""
    row = _row_skeleton(identity)
    row["field_path"] = path
    row["list_index"] = list_index
    row["printed_text"] = json.dumps(blob, default=str)
    _attach_conflicts(row, path, conflicts_all)
    return row


def _attach_conflicts(row: dict, path: str, conflicts_all: list[dict]) -> None:
    top_level = path.split(".", 1)[0]
    matched = _field_conflicts(conflicts_all, top_level)
    row["conflict_flag"] = bool(matched)
    row["conflict_details"] = json.dumps(matched, default=str) if matched else None


def _field_conflicts(conflicts_list: list[dict], field_name: str) -> list[dict]:
    """Mirrors extractor.py's _field_conflicts matching convention."""
    out = []
    for c in conflicts_list:
        if not isinstance(c, dict):
            continue
        f = c.get("field") or ""
        if f in (field_name, "", "?") or f.endswith(f".{field_name}"):
            out.append(c)
    return out


def _walk_rows(node: Any, path: str, list_index: int | None, in_list: bool,
               identity: dict, conflicts_all: list[dict], out: list[dict]) -> None:
    if isinstance(node, dict):
        if _is_value_object_ish(node):
            out.append(_value_object_row(identity, path, list_index, node, conflicts_all))
            for k, v in node.items():
                if k in _STD_VALUE_KEYS:
                    continue
                child = f"{path}.{k}" if path else k
                if isinstance(v, list) and in_list:
                    out.append(_blob_row(identity, child, list_index, v, conflicts_all))
                elif isinstance(v, (dict, list)):
                    _walk_rows(v, child, list_index, in_list, identity, conflicts_all, out)
                else:
                    out.append(_scalar_row(identity, child, list_index, v, node, conflicts_all))
            return
        for k, v in node.items():
            child = f"{path}.{k}" if path else k
            if isinstance(v, list) and in_list:
                out.append(_blob_row(identity, child, list_index, v, conflicts_all))
            else:
                _walk_rows(v, child, list_index, in_list, identity, conflicts_all, out)
    elif isinstance(node, list):
        for i, item in enumerate(node):
            _walk_rows(item, path, i, True, identity, conflicts_all, out)
    else:
        out.append(_scalar_row(identity, path, list_index, node, None, conflicts_all))


# ---------------------------------------------------------------------------
# Template lookup
# ---------------------------------------------------------------------------

_TEMPLATE_CACHE: dict[str, dict] = {}


def _load_template(filename: str) -> dict:
    if filename not in _TEMPLATE_CACHE:
        path = TEMPLATES_DIR / filename
        _TEMPLATE_CACHE[filename] = json.loads(path.read_text(encoding="utf-8"))
    return _TEMPLATE_CACHE[filename]


def _template_filename(registry: dict, material_class: str, tier: int, subtype: str | None) -> str | None:
    entry = registry.get(material_class, {})
    tier_entry = entry.get("tiers", {}).get(str(tier))
    if tier_entry is None:
        return None
    required_subtype = tier_entry.get("subtype")
    if required_subtype is not None and required_subtype != subtype:
        return None
    return tier_entry.get("template")


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def build_long_table(
    products_root: pathlib.Path, config_dir: pathlib.Path | str | None = None,
) -> dict[str, Any]:
    """Return {'rows': [...], 'exceptions': [...], 'grouping_exceptions': [...]}."""
    registry = config_loader.load_class_registry(config_dir)
    groups, grouping_exceptions = group_by_product(products_root, config_dir=config_dir)

    rows: list[dict] = []
    exceptions: list[FieldException] = []

    for key, group in sorted(groups.items(), key=lambda kv: str(kv[0])):
        for tier, tier_path in sorted(group.tiers.items()):
            try:
                data = json.loads(tier_path.read_bytes())
            except (json.JSONDecodeError, OSError):
                continue  # already reported as a grouping exception

            subtype = data.get("component_subtype")
            fields = data.get("fields", {}) or {}
            conflicts_all = data.get("conflicts", []) or []
            record_id = data.get("record_id", "")

            identity = {
                "product_key": str(key),
                "material_class": key.material_class,
                "supplier": key.supplier,
                "product_id": key.product_id,
                "record_id": record_id,
                "tier": tier,
                "tier_label": data.get("tier_label"),
            }

            file_rows: list[dict] = []
            _walk_rows(fields, "", None, False, identity, conflicts_all, file_rows)
            rows.extend(file_rows)

            # --- Compare against json_templates/ ---
            template_name = _template_filename(registry, key.material_class, tier, subtype)
            if template_name is None:
                exceptions.append(FieldException(
                    file=str(tier_path), product_key=str(key), tier=tier,
                    reason="template_not_found", field_path="",
                    details=f"No template configured for material_class={key.material_class!r} "
                            f"tier={tier!r} component_subtype={subtype!r}",
                ))
                continue

            template = _load_template(template_name)
            template_paths = _collect_field_paths(template.get("fields", {}) or {})
            json_paths = _collect_field_paths(fields)

            for extra in sorted(json_paths - template_paths):
                exceptions.append(FieldException(
                    file=str(tier_path), product_key=str(key), tier=tier,
                    reason="undocumented_field", field_path=extra,
                    details=f"Present in the JSON but not in template {template_name}",
                ))
            for missing in sorted(template_paths - json_paths):
                exceptions.append(FieldException(
                    file=str(tier_path), product_key=str(key), tier=tier,
                    reason="template_field_missing_from_json", field_path=missing,
                    details=f"Present in template {template_name} but not in this JSON file",
                ))

    return {
        "rows": rows,
        "exceptions": exceptions,
        "grouping_exceptions": grouping_exceptions,
    }
