"""
Step 4/5 -- wide tables built from config, not hand-picked per field.

Supersedes extractor.py's extract_base_oil()/extract_additive_package() as
the source of bo_features.csv/ap_features.csv (extractor.py itself is left
untouched -- its tests still pass -- but run_extraction.py now calls this
module). Adds ac_features.csv (additive_component) for the first time.

What's config-driven vs. kind-specific
---------------------------------------
Every property's (prefix, tier, field_path, kind, target_unit) comes from
config/properties.json (Task 3) -- no field name or tier number is
hardcoded here. For 'text' and 'value_object' kinds, ONE generic function
per kind extracts the columns (see _extract_text_property /
_extract_numeric_property): this is what replaces the old one-call-per-
field code in extractor.py.

A handful of fields ('list' and 'restriction_block' kinds -- SAE grades,
performance claims, treat_rate_matrix, ccs/mrv, the two restriction
blocks) still need field-shape-specific summarisation to produce a sane
wide-table column (e.g. "how many Reported SAE grades" is not a generic
value-object concept). Their logic is kind-specific, but which field/tier
it reads is still named in properties.json, not hardcoded here.

Column compatibility
---------------------
Every column extractor.py currently produces keeps the exact same name and
value for the exact same input (verified by test_wide_tables_matches_extractor
in tests/test_wide_tables.py, which runs both over the real 264 products
and diffs every column). This module only ADDS columns:
  <prop>_status, <prop>_method, <prop>_temp_c, <prop>_source_file,
  <prop>_source_page  (for every value_object/text property)
plus the new properties Task 5 asked for (ccs/mrv summary counts +
bo_low_temp.csv, cloud_point, wax_content, AP kv40/specific_gravity, the
two restriction fields as text) and ac_features.csv.
"""

from __future__ import annotations

import pathlib
from typing import Any

from analysis.association_mining.record_key import (
    TierGroup, group_by_product, strip_tier_suffix, GroupingException,
)
from analysis.association_mining.value_kind import encode_value_object, EncodedValue
from analysis.association_mining.unit_registry import (
    normalize_unit, needs_conversion, UnregisteredConversionError,
)
from analysis.association_mining.sae_normalizer import normalize_grade
from analysis.association_mining import config_loader

# ---------------------------------------------------------------------------
# Shared helpers (byte-identical to extractor.py's, so existing columns don't change)
# ---------------------------------------------------------------------------

def _field_conflicts(conflicts_list: list[dict], field_name: str) -> list[dict]:
    out = []
    for c in conflicts_list:
        if not isinstance(c, dict):
            continue
        f = c.get("field") or ""
        if f in (field_name, "", "?") or f.endswith(f".{field_name}"):
            out.append(c)
    return out


def _short_src(path: str | None) -> str | None:
    if not path:
        return None
    return pathlib.Path(path).name if "/" not in path.replace("\\", "/")[:-1] else path


def _get_nested(fields: dict, dotted_path: str) -> Any:
    """Walk a dotted field_path through nested dicts (never through lists)."""
    node: Any = fields
    for part in dotted_path.split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(part)
    return node


def _as_float(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Generic per-kind extractors
# ---------------------------------------------------------------------------

def _extract_numeric_property(
    vo: dict | None, prefix: str, conflicts_all: list[dict],
    target_unit: str | None = None, all_none_if_absent: bool = False,
) -> dict[str, Any]:
    """'value_object' kind: existing 7 columns (unchanged semantics) + 5 new ones,
    + 2 more (_needs_conv/_conv_unresolved) when target_unit is given.

    *all_none_if_absent*: when the field is entirely absent (no key in the
    JSON, matching the `optional` flag in properties.json), every column is
    None -- not the usual False/None default mix -- reproducing
    extractor.py's old density_t2-absent fallback exactly (e.g. its
    density_t2_conflict is None there, not False)."""
    p = prefix
    if not vo and all_none_if_absent:
        row = {
            p: None, f"{p}_lb": None, f"{p}_ub": None, f"{p}_vk": None,
            f"{p}_unit": None, f"{p}_src": None, f"{p}_conflict": None,
            f"{p}_status": None, f"{p}_method": None, f"{p}_temp_c": None,
            f"{p}_source_file": None, f"{p}_source_page": None,
        }
        if target_unit is not None:
            row[f"{p}_needs_conv"] = None
            row[f"{p}_conv_unresolved"] = None
        return row

    row: dict[str, Any] = {
        p: None, f"{p}_lb": None, f"{p}_ub": None, f"{p}_vk": None,
        f"{p}_unit": None, f"{p}_src": None, f"{p}_conflict": False,
        f"{p}_status": None, f"{p}_method": None, f"{p}_temp_c": None,
        f"{p}_source_file": None, f"{p}_source_page": None,
    }
    if target_unit is not None:
        row[f"{p}_needs_conv"] = False
        row[f"{p}_conv_unresolved"] = False

    if not isinstance(vo, dict):
        return row

    fc = _field_conflicts(conflicts_all, prefix)
    enc: EncodedValue | None = encode_value_object(vo, field_conflicts=fc)
    if enc is not None:
        row[p] = enc.value
        row[f"{p}_lb"] = enc.lb
        row[f"{p}_ub"] = enc.ub
        row[f"{p}_vk"] = enc.vk
        row[f"{p}_unit"] = normalize_unit(enc.unit)
        row[f"{p}_src"] = _short_src(enc.source_file)
        row[f"{p}_conflict"] = enc.conflict_flag

    row[f"{p}_status"] = vo.get("status")
    row[f"{p}_method"] = vo.get("method")
    row[f"{p}_temp_c"] = _as_float(vo.get("test_temperature_c"))
    src = vo.get("source") or {}
    row[f"{p}_source_file"] = src.get("file")
    row[f"{p}_source_page"] = src.get("page")

    if target_unit is not None:
        try:
            row[f"{p}_needs_conv"] = needs_conversion(vo.get("unit"), target_unit)
            row[f"{p}_conv_unresolved"] = False
        except UnregisteredConversionError:
            row[f"{p}_needs_conv"] = True
            row[f"{p}_conv_unresolved"] = True

    return row


def _extract_text_property(vo: dict | None, prefix: str, conflicts_all: list[dict]) -> dict[str, Any]:
    """'text' kind: {prefix} column unchanged (str(value) if truthy, else None)
    + the same 5 new columns as the numeric case, minus unit/lb/ub (not meaningful here)."""
    p = prefix
    row: dict[str, Any] = {
        p: None, f"{p}_status": None, f"{p}_method": None, f"{p}_temp_c": None,
        f"{p}_source_file": None, f"{p}_source_page": None, f"{p}_conflict": False,
    }
    if not isinstance(vo, dict):
        return row
    v = vo.get("value")
    row[p] = str(v).strip() if v else None
    row[f"{p}_status"] = vo.get("status")
    row[f"{p}_method"] = vo.get("method")
    row[f"{p}_temp_c"] = _as_float(vo.get("test_temperature_c"))
    src = vo.get("source") or {}
    row[f"{p}_source_file"] = src.get("file")
    row[f"{p}_source_page"] = src.get("page")
    row[f"{p}_conflict"] = bool(_field_conflicts(conflicts_all, prefix))
    return row


def _extract_restriction_text(vo: dict | None, prefix: str, conflicts_all: list[dict]) -> dict[str, Any]:
    """'restriction_block' kind (permitted_base_oils_restrictions,
    route_selector_restrictions): dumped as readable text, not parsed further
    -- Task 5 asks for these 'as text'."""
    p = prefix
    row: dict[str, Any] = {
        f"{p}_text": None, f"{p}_status": None, f"{p}_conflict": False,
    }
    if not isinstance(vo, dict):
        return row
    parts = []
    for k, v in vo.items():
        if k in ("status", "source", "value", "unit"):
            continue
        if isinstance(v, list) and v:
            parts.append(f"{k}={','.join(str(x) for x in v)}")
    row[f"{p}_text"] = "; ".join(parts) if parts else None
    row[f"{p}_status"] = vo.get("status")
    row[f"{p}_conflict"] = bool(_field_conflicts(conflicts_all, prefix))
    return row


def _apply_property_spec(
    row: dict, spec: dict, tier_fields: dict[int, dict], conflicts_all: list[dict],
) -> None:
    """Dispatch one properties.json spec (text/value_object kinds only --
    list/restriction_block kinds are handled by their own callers, since
    they need field-shape-specific summarisation, not a generic extractor)."""
    fields = tier_fields.get(spec["tier"], {}) or {}
    vo = _get_nested(fields, spec["field_path"])
    kind = spec["kind"]
    if kind == "text":
        row.update(_extract_text_property(vo, spec["prefix"], conflicts_all))
    elif kind == "value_object":
        row.update(_extract_numeric_property(
            vo, spec["prefix"], conflicts_all, spec.get("target_unit"),
            all_none_if_absent=spec.get("optional", False),
        ))


# ---------------------------------------------------------------------------
# Base oil
# ---------------------------------------------------------------------------

def build_bo_features(group: TierGroup, properties: list[dict]) -> dict[str, Any] | None:
    t1 = group.load_tier(1)
    if t1 is None:
        return None
    t2 = group.load_tier(2)
    t3 = group.load_tier(3)

    record_id_raw = t1.get("record_id", "")
    conflicts_all: list[dict] = []
    for td in (t1, t2, t3):
        if td:
            conflicts_all.extend(td.get("conflicts", []))

    tier_fields = {
        1: t1.get("fields", {}),
        2: (t2 or {}).get("fields", {}),
        3: (t3 or {}).get("fields", {}),
    }

    row: dict[str, Any] = {
        "product_key":   str(group.key),
        "supplier":      group.key.supplier,
        "product_id":    group.key.product_id,
        "record_id":     strip_tier_suffix(record_id_raw),
        "tiers_present": ",".join(str(t) for t in sorted(group.tiers)),
        "n_conflicts":   len(conflicts_all),
    }

    for spec in properties:
        if spec["kind"] in ("text", "value_object"):
            _apply_property_spec(row, spec, tier_fields, conflicts_all)

    # density may legitimately be absent at Tier 2 for a given product;
    # its optional=True spec still produces the full null column set above.

    # --- ccs / mrv: summary counts only (full detail in bo_low_temp.csv) ---
    ccs_entries = [e for e in (tier_fields[1].get("ccs") or []) if isinstance(e, dict)]
    row["ccs_count"] = sum(1 for e in ccs_entries if e.get("status") in ("Reported", "Calculated"))
    mrv_entries = [e for e in (tier_fields[2].get("mrv") or []) if isinstance(e, dict)]
    row["mrv_count"] = sum(
        1 for e in mrv_entries
        if isinstance(e.get("mrv_viscosity"), dict)
        and e["mrv_viscosity"].get("status") in ("Reported", "Calculated")
    )

    return row


def build_bo_low_temp_rows(group: TierGroup) -> list[dict[str, Any]]:
    """Long-format table: one row per ccs/mrv measurement, with its temperature."""
    t1 = group.load_tier(1)
    t2 = group.load_tier(2)
    out: list[dict[str, Any]] = []

    if t1 is not None:
        for entry in (t1.get("fields", {}).get("ccs") or []):
            if not isinstance(entry, dict):
                continue
            src = entry.get("source") or {}
            out.append({
                "product_key": str(group.key), "supplier": group.key.supplier,
                "product_id": group.key.product_id, "measurement": "ccs",
                "test_temperature_c": entry.get("test_temperature_c"),
                "value": entry.get("value"), "unit": entry.get("unit"),
                "status": entry.get("status"), "method": entry.get("method"),
                "source_file": src.get("file"), "source_page": src.get("page"),
            })

    if t2 is not None:
        for entry in (t2.get("fields", {}).get("mrv") or []):
            if not isinstance(entry, dict):
                continue
            vo = entry.get("mrv_viscosity") or {}
            src = vo.get("source") or {}
            out.append({
                "product_key": str(group.key), "supplier": group.key.supplier,
                "product_id": group.key.product_id, "measurement": "mrv",
                "test_temperature_c": entry.get("test_temperature_c"),
                "value": vo.get("value"), "unit": vo.get("unit"),
                "status": vo.get("status"), "method": vo.get("method"),
                "source_file": src.get("file"), "source_page": src.get("page"),
            })

    return out


# ---------------------------------------------------------------------------
# Additive package
# ---------------------------------------------------------------------------

def build_ap_features(group: TierGroup, properties: list[dict], elements: list[str]) -> dict[str, Any] | None:
    t1 = group.load_tier(1)
    if t1 is None:
        return None
    t2 = group.load_tier(2)

    record_id_raw = t1.get("record_id", "")
    conflicts_all: list[dict] = []
    for td in (t1, t2):
        if td:
            conflicts_all.extend(td.get("conflicts", []))

    tier_fields = {1: t1.get("fields", {}), 2: (t2 or {}).get("fields", {})}
    f1, f2 = tier_fields[1], tier_fields[2]

    row: dict[str, Any] = {
        "product_key":   str(group.key),
        "supplier":      group.key.supplier,
        "product_id":    group.key.product_id,
        "record_id":     strip_tier_suffix(record_id_raw),
        "tiers_present": ",".join(str(t) for t in sorted(group.tiers)),
        "n_conflicts":   len(conflicts_all),
    }

    for spec in properties:
        if spec["kind"] in ("text", "value_object"):
            _apply_property_spec(row, spec, tier_fields, conflicts_all)
        elif spec["kind"] == "restriction_block":
            vo = _get_nested(tier_fields.get(spec["tier"], {}) or {}, spec["field_path"])
            row.update(_extract_restriction_text(vo, spec["prefix"], conflicts_all))

    # --- T1 SAE grades ---
    sae_canon = _extract_sae_grades(f1.get("sae_grades_documented", []))
    row["sae_grades_canon"] = "|".join(sae_canon) if sae_canon else None
    row["n_sae_grades"]     = len(sae_canon)

    # --- T1 performance claims ---
    claims_reported = _extract_claims(f1.get("performance_claims", []))
    row["performance_claims"]   = "|".join(claims_reported) if claims_reported else None
    row["n_performance_claims"] = len(claims_reported)

    # --- T1 treat rate matrix ---
    treat_rows = _extract_treat_rates(f1.get("treat_rate_matrix", []))
    row["n_treat_rate_entries"] = len(treat_rows)
    row["has_treat_rate_data"]  = len(treat_rows) > 0

    # --- T2 elements --- (Mo gets a wt.% target_unit so it reports needs_conv/
    # conv_unresolved like density does; the other elements don't need one)
    el_fields = f2.get("elements", {}) or {}
    for el in elements:
        col = el.lower()
        vo = el_fields.get(el)
        target_unit = "wt.%" if el == "Mo" else None
        row.update(_extract_numeric_property(vo, col, conflicts_all, target_unit))
        if el == "Mo":
            row["mo_unit_raw"] = vo.get("unit") if vo else None
            row["mo_needs_conv"] = row[f"{col}_needs_conv"]
            row["mo_conv_unresolved"] = row[f"{col}_conv_unresolved"]

    return row


def _extract_sae_grades(raw_list: list | None) -> list[str]:
    if not raw_list:
        return []
    out = []
    for entry in raw_list:
        if not isinstance(entry, dict) or entry.get("status") != "Reported":
            continue
        g = entry.get("sae_grade") or entry.get("value")
        if g:
            canon = normalize_grade(str(g))
            if canon:
                out.append(canon)
    return out


def _extract_claims(raw_list: list | None) -> list[str]:
    if not raw_list:
        return []
    out = []
    for entry in raw_list:
        if not isinstance(entry, dict) or entry.get("status") != "Reported":
            continue
        d = entry.get("designation")
        if d:
            out.append(str(d).strip())
    return out


def _extract_treat_rates(raw_list: list | None) -> list[dict]:
    if not raw_list:
        return []
    return [
        e for e in raw_list
        if isinstance(e, dict)
        and isinstance(e.get("treat_rate_wt_pct"), dict)
        and e["treat_rate_wt_pct"].get("status") == "Reported"
    ]


def extract_treat_rate_rows(group: TierGroup) -> list[dict[str, Any]]:
    """Same rows as extractor.py's version, plus status/method/page columns."""
    t1 = group.load_tier(1)
    if t1 is None:
        return []
    f1 = t1.get("fields", {})
    entries = f1.get("treat_rate_matrix", [])
    if not entries:
        return []

    out = []
    for entry in entries:
        vo = entry.get("treat_rate_wt_pct", {})
        if not isinstance(vo, dict) or vo.get("status") != "Reported":
            continue
        raw_grade = entry.get("sae_grade")
        grade_canon = normalize_grade(str(raw_grade)) if raw_grade else None
        src = vo.get("source") or {}
        out.append({
            "product_key":   str(group.key),
            "supplier":      group.key.supplier,
            "product_id":    group.key.product_id,
            "claim":         entry.get("claim"),
            "sae_grade_raw": raw_grade,
            "sae_grade":     grade_canon,
            "treat_rate":    vo.get("value"),
            "treat_rate_unit": vo.get("unit"),
            "printed_text":  vo.get("printed_text"),
            "source_file":   _short_src(src.get("file")),
            "source_page":   src.get("page"),
            "status":        vo.get("status"),
            "method":        vo.get("method"),
        })
    return out


# ---------------------------------------------------------------------------
# Additive component (new)
# ---------------------------------------------------------------------------

def build_ac_features(group: TierGroup, properties: list[dict]) -> dict[str, Any] | None:
    t1 = group.load_tier(1)
    if t1 is None:
        return None

    subtype = t1.get("component_subtype")
    conflicts_all: list[dict] = list(t1.get("conflicts", []) or [])
    tier_fields: dict[int, dict] = {1: t1.get("fields", {})}
    for tier, path in group.tiers.items():
        if tier == 1:
            continue
        data = group.load_tier(tier)
        if data:
            tier_fields[tier] = data.get("fields", {})
            conflicts_all.extend(data.get("conflicts", []) or [])

    row: dict[str, Any] = {
        "product_key":        str(group.key),
        "supplier":            group.key.supplier,
        "product_id":          group.key.product_id,
        "record_id":           strip_tier_suffix(t1.get("record_id", "")),
        "component_subtype":   subtype,
        "tiers_present":       ",".join(str(t) for t in sorted(group.tiers)),
        "n_conflicts":         len(conflicts_all),
    }

    for spec in properties:
        req_subtype = spec.get("subtype")
        if req_subtype is not None and req_subtype != subtype:
            continue
        if spec["tier"] not in tier_fields:
            continue
        if spec["kind"] in ("text", "value_object"):
            _apply_property_spec(row, spec, tier_fields, conflicts_all)

    return row


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def build_all(products_root: pathlib.Path, config_dir: pathlib.Path | str | None = None) -> dict[str, Any]:
    """Like extractor.extract_all(), plus ac_features rows and bo_low_temp rows."""
    properties = config_loader.load_properties(config_dir)
    elements = config_loader.element_list("additive_package", config_dir)
    groups, exceptions = group_by_product(products_root, config_dir=config_dir)

    bo_rows: list[dict] = []
    ap_rows: list[dict] = []
    ac_rows: list[dict] = []
    tr_rows: list[dict] = []
    bo_low_temp_rows: list[dict] = []
    # Classes this function knows how to build a wide table for. A class
    # grouped by record_key.py (generic, config-driven as of Task 3) but
    # NOT in this set is reported below, not silently skipped -- a new
    # class needs its own adapter here, but must never disappear unnoticed
    # (Corrective Task 5, 2026-12-02).
    SUPPORTED_WIDE_TABLE_CLASSES = {"base_oil", "additive_package", "additive_component"}

    for key, group in sorted(groups.items(), key=lambda kv: str(kv[0])):
        try:
            if key.material_class == "base_oil":
                row = build_bo_features(group, properties.get("base_oil", []))
                if row:
                    bo_rows.append(row)
                bo_low_temp_rows.extend(build_bo_low_temp_rows(group))
            elif key.material_class == "additive_package":
                row = build_ap_features(group, properties.get("additive_package", []), elements)
                if row:
                    ap_rows.append(row)
                tr_rows.extend(extract_treat_rate_rows(group))
            elif key.material_class == "additive_component":
                row = build_ac_features(group, properties.get("additive_component", []))
                if row:
                    ac_rows.append(row)
            else:
                exceptions.append(GroupingException(
                    file=str(key), reason="no_wide_table_adapter",
                    details=f"material_class {key.material_class!r} is registered in "
                            f"class_registry.json and grouped successfully (long-table "
                            f"extraction works for it generically), but wide_tables.py has "
                            f"no build_*_features() adapter for it yet -- it produces no row "
                            f"in any wide table. Add one; do not rely on this being silent.",
                ))
        except Exception as exc:
            exceptions.append(GroupingException(
                file=str(key), reason="extraction_error", details=str(exc),
            ))

    files_found: dict[str, int] = {}
    for json_file in products_root.rglob("*.json"):
        rel_parts = json_file.relative_to(products_root).parts
        if rel_parts:
            files_found[rel_parts[0]] = files_found.get(rel_parts[0], 0) + 1

    class_labels = {v["folder"]: k for k, v in config_loader.load_class_registry(config_dir).items()}
    products_grouped: dict[str, int] = {}
    for key in groups:
        products_grouped[key.material_class] = products_grouped.get(key.material_class, 0) + 1

    products_extracted = {
        "base_oil": len(bo_rows),
        "additive_package": len(ap_rows),
        "additive_component": len(ac_rows),
    }

    counts = {}
    for folder, mat_class in class_labels.items():
        counts[mat_class] = {
            "files_found": files_found.get(folder, 0),
            "products_grouped": products_grouped.get(mat_class, 0),
            "products_extracted": products_extracted.get(mat_class, 0),
        }

    return {
        "base_oil":     bo_rows,
        "additive_pkg": ap_rows,
        "additive_component": ac_rows,
        "treat_rate":   tr_rows,
        "bo_low_temp":  bo_low_temp_rows,
        "exceptions":   exceptions,
        "counts":       counts,
    }
