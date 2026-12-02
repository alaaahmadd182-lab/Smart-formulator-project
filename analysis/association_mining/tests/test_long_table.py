import json
import pathlib

import pytest

from analysis.association_mining.long_table import build_long_table, LONG_TABLE_COLUMNS
from analysis.association_mining.record_key import ProductKey


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _write(path: pathlib.Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


def _bo_tier1(**fields) -> dict:
    return {
        "material_class": "base_oil", "tier": 1, "tier_label": "Blocking",
        "record_id": "BO-1", "fields": fields, "conflicts": [],
    }


# ---------------------------------------------------------------------------
# Basic value-object rows
# ---------------------------------------------------------------------------

class TestValueObjectRows:
    def test_simple_value_object_becomes_one_row(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "P1" / "t1.json", _bo_tier1(
            kv40={"value": 100.0, "qualifier": None, "min": None, "max": None,
                  "value_kind": "typical", "printed_text": "100", "unit": "cSt",
                  "test_temperature_c": None, "method": "ASTM D445", "status": "Reported",
                  "calculation_note": None, "source": {"file": "f.pdf", "page": 2, "revision_date": "2020"}},
        ))
        result = build_long_table(root)
        rows = [r for r in result["rows"] if r["field_path"] == "kv40"]
        assert len(rows) == 1
        r = rows[0]
        assert r["value"] == 100.0
        assert r["status"] == "Reported"
        assert r["unit"] == "cSt"
        assert r["unit_canonical"] == "mm²/s"
        assert r["value_kind"] == "typical"
        assert r["value_kind_canonical"] == "typical"
        assert r["source_file"] == "f.pdf"
        assert r["source_page"] == 2
        assert r["method"] == "ASTM D445"
        assert r["list_index"] is None

    def test_nested_block_gets_dotted_path(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "P1" / "t1.json", _bo_tier1(
            api_group_chemistry={
                "api_group": {"value": "Group II", "status": "Reported",
                               "source": {"file": None, "page": None, "revision_date": None}},
                "chemistry": {"value": "Mineral", "status": "Reported",
                               "source": {"file": None, "page": None, "revision_date": None}},
            },
        ))
        result = build_long_table(root)
        paths = {r["field_path"] for r in result["rows"]}
        assert "api_group_chemistry.api_group" in paths
        assert "api_group_chemistry.chemistry" in paths

    def test_missing_status_value_is_still_a_row(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "P1" / "t1.json", _bo_tier1(
            kv40={"value": None, "status": "Missing", "unit": "cSt",
                  "source": {"file": None, "page": None, "revision_date": None}},
        ))
        result = build_long_table(root)
        rows = [r for r in result["rows"] if r["field_path"] == "kv40"]
        assert len(rows) == 1
        assert rows[0]["status"] == "Missing"
        assert rows[0]["value"] is None

    def test_integration_keys_captured_not_dropped(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "P1" / "t1.json", _bo_tier1(
            kv40={"value": 100.0, "status": "Reported", "unit": "cSt",
                  "value_final": 101.0, "unit_final": "mm2/s",
                  "min_final": None, "max_final": None,
                  "unit_conversion": "none", "integration_flags": ["resolved"],
                  "source": {"file": None, "page": None, "revision_date": None}},
        ))
        result = build_long_table(root)
        row = next(r for r in result["rows"] if r["field_path"] == "kv40")
        assert row["value_final"] == 101.0
        assert row["unit_final"] == "mm2/s"
        assert row["unit_conversion"] == "none"
        assert row["integration_flags"] == '["resolved"]'  # JSON, not Python's str(list) repr


# ---------------------------------------------------------------------------
# List fields
# ---------------------------------------------------------------------------

class TestListFields:
    def test_list_of_value_objects_one_row_per_entry(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "P1" / "t1.json", _bo_tier1(
            ccs=[
                {"value": -20.0, "test_temperature_c": -20, "unit": "mPa.s", "status": "Reported",
                 "source": {"file": None, "page": None, "revision_date": None}},
                {"value": -25.0, "test_temperature_c": -25, "unit": "mPa.s", "status": "Reported",
                 "source": {"file": None, "page": None, "revision_date": None}},
            ],
        ))
        result = build_long_table(root)
        rows = [r for r in result["rows"] if r["field_path"] == "ccs"]
        assert len(rows) == 2
        assert {r["list_index"] for r in rows} == {0, 1}
        assert {r["value"] for r in rows} == {-20.0, -25.0}

    def test_list_entry_without_top_level_status_recurses(self, tmp_path):
        """e.g. treat_rate_matrix: {claim, sae_grade, treat_rate_wt_pct{...}}."""
        root = tmp_path / "Products_json"
        _write(root / "Additive_packages_json" / "Sup" / "P1" / "t1.json", {
            "material_class": "additive_package", "tier": 1, "tier_label": "Route-defining",
            "record_id": "AP-1", "conflicts": [],
            "fields": {
                "treat_rate_matrix": [
                    {"claim": "API CI-4", "sae_grade": "15W-40",
                     "treat_rate_wt_pct": {"value": 10.5, "unit": "wt.%", "status": "Reported",
                                           "source": {"file": None, "page": None, "revision_date": None}}},
                ],
            },
        })
        result = build_long_table(root)
        paths = {(r["field_path"], r["list_index"]) for r in result["rows"]}
        assert ("treat_rate_matrix.claim", 0) in paths
        assert ("treat_rate_matrix.sae_grade", 0) in paths
        assert ("treat_rate_matrix.treat_rate_wt_pct", 0) in paths
        claim_row = next(r for r in result["rows"] if r["field_path"] == "treat_rate_matrix.claim")
        assert claim_row["value"] == "API CI-4"

    def test_sibling_scalar_inherits_status_of_its_value_object_like_parent(self, tmp_path):
        """e.g. sae_grades_documented: {sae_grade, status, source} -- no 'value' key."""
        root = tmp_path / "Products_json"
        _write(root / "Additive_packages_json" / "Sup" / "P1" / "t1.json", {
            "material_class": "additive_package", "tier": 1, "tier_label": "Route-defining",
            "record_id": "AP-1", "conflicts": [],
            "fields": {
                "sae_grades_documented": [
                    {"sae_grade": "15W-40", "status": "Reported",
                     "source": {"file": "x.pdf", "page": 1, "revision_date": None}},
                ],
            },
        })
        result = build_long_table(root)
        grade_row = next(r for r in result["rows"] if r["field_path"] == "sae_grades_documented.sae_grade")
        assert grade_row["value"] == "15W-40"
        assert grade_row["status"] == "Reported"
        assert grade_row["source_file"] == "x.pdf"

    def test_nested_list_inside_list_entry_is_preserved_as_blob(self, tmp_path):
        """published_formulations.ingredients is a list inside a list entry."""
        root = tmp_path / "Products_json"
        _write(root / "Additive_packages_json" / "Sup" / "P1" / "t1.json", {
            "material_class": "additive_package", "tier": 1, "tier_label": "Route-defining",
            "record_id": "AP-1", "conflicts": [],
            "fields": {
                "published_formulations": [
                    {"formulation_id": "F1",
                     "ingredients": [{"name": "X", "wt_pct": 1.0}],
                     "status": "Reported",
                     "source": {"file": None, "page": None, "revision_date": None}},
                ],
            },
        })
        result = build_long_table(root)
        blob_row = next(r for r in result["rows"] if r["field_path"] == "published_formulations.ingredients")
        assert blob_row["printed_text"] is not None
        assert "X" in blob_row["printed_text"]
        assert blob_row["list_index"] == 0


# ---------------------------------------------------------------------------
# All three classes, including additive_component
# ---------------------------------------------------------------------------

class TestAllThreeClasses:
    def test_additive_component_included(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Additive_components_json" / "Sup" / "C1" / "general.json", {
            "material_class": "additive_component", "tier": 1,
            "tier_label": "Every component (general block)",
            "record_id": "C1", "component_subtype": None, "conflicts": [],
            "fields": {
                "function": {
                    "primary": {"value": "Detergent", "status": "Reported", "unit": None,
                                "source": {"file": None, "page": None, "revision_date": None}},
                },
            },
        })
        result = build_long_table(root)
        ac_rows = [r for r in result["rows"] if r["material_class"] == "additive_component"]
        assert len(ac_rows) >= 1
        assert any(r["field_path"] == "function.primary" and r["value"] == "Detergent" for r in ac_rows)

    def test_tree_with_all_three_classes_covers_all(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "B1" / "t1.json", _bo_tier1(kv40={"value": 1.0, "status": "Reported", "unit": "cSt", "source": {}}))
        _write(root / "Additive_packages_json" / "Sup" / "A1" / "t1.json", {
            "material_class": "additive_package", "tier": 1, "tier_label": "Route-defining",
            "record_id": "A1", "fields": {}, "conflicts": [],
        })
        _write(root / "Additive_components_json" / "Sup" / "C1" / "general.json", {
            "material_class": "additive_component", "tier": 1, "tier_label": "General",
            "record_id": "C1", "component_subtype": None, "fields": {}, "conflicts": [],
        })
        result = build_long_table(root)
        classes = {r["material_class"] for r in result["rows"]}
        assert classes == {"base_oil"}  # the other two have empty `fields`, so no rows -- but no crash
        assert result["grouping_exceptions"] == []


# ---------------------------------------------------------------------------
# Template comparison / field exceptions
# ---------------------------------------------------------------------------

class TestTemplateComparison:
    def test_field_not_in_template_is_an_exception(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "P1" / "t1.json", _bo_tier1(
            kv40={"value": 1.0, "status": "Reported", "unit": "cSt",
                  "source": {"file": None, "page": None, "revision_date": None}},
            mystery_field={"value": 1.0, "status": "Reported",
                            "source": {"file": None, "page": None, "revision_date": None}},
        ))
        result = build_long_table(root)
        undoc = [e for e in result["exceptions"] if e.reason == "undocumented_field"]
        assert any(e.field_path == "mystery_field" for e in undoc)

    def test_template_field_absent_from_json_is_an_exception(self, tmp_path):
        root = tmp_path / "Products_json"
        # Omit every Tier 1 field the real template declares.
        _write(root / "Base_oils_json" / "Sup" / "P1" / "t1.json", _bo_tier1())
        result = build_long_table(root)
        missing = [e for e in result["exceptions"] if e.reason == "template_field_missing_from_json"]
        assert any(e.field_path == "kv40" for e in missing)

    def test_matching_file_has_no_exceptions(self, tmp_path):
        import importlib
        from analysis.association_mining import long_table as lt
        root = tmp_path / "Products_json"
        template = lt._load_template("base_oil_tier1_blocking.json")
        _write(root / "Base_oils_json" / "Sup" / "P1" / "t1.json", {
            "material_class": "base_oil", "tier": 1, "tier_label": "Blocking",
            "record_id": "BO-1", "conflicts": [],
            "fields": json.loads(json.dumps(template["fields"])),
        })
        result = build_long_table(root)
        assert result["exceptions"] == []

    def test_additive_component_vm_subtype_uses_vm_template(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Additive_components_json" / "Sup" / "C1" / "general.json", {
            "material_class": "additive_component", "tier": 1, "tier_label": "General",
            "record_id": "C1", "component_subtype": "VM", "fields": {}, "conflicts": [],
        })
        _write(root / "Additive_components_json" / "Sup" / "C1" / "vm.json", {
            "material_class": "additive_component", "tier": 2,
            "tier_label": "Viscosity modifier - adds to the general block",
            "record_id": "C1", "component_subtype": "VM", "fields": {}, "conflicts": [],
        })
        result = build_long_table(root)
        tnf = [e for e in result["exceptions"] if e.reason == "template_not_found"]
        assert tnf == []  # both tier 1 and tier 2/VM resolve to a template


# ---------------------------------------------------------------------------
# Conflicts
# ---------------------------------------------------------------------------

class TestConflicts:
    def test_conflict_flag_and_details_set(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "P1" / "t1.json", {
            "material_class": "base_oil", "tier": 1, "tier_label": "Blocking",
            "record_id": "BO-1",
            "fields": {
                "kv40": {"value": 100.0, "status": "Reported", "unit": "cSt",
                         "source": {"file": None, "page": None, "revision_date": None}},
            },
            "conflicts": [{"field": "kv40", "value_a": 100.0, "value_b": 102.0}],
        })
        result = build_long_table(root)
        row = next(r for r in result["rows"] if r["field_path"] == "kv40")
        assert row["conflict_flag"] is True
        assert "102.0" in row["conflict_details"]


# ---------------------------------------------------------------------------
# Column schema
# ---------------------------------------------------------------------------

class TestColumnSchema:
    def test_required_columns_present(self):
        required = {
            "product_key", "material_class", "supplier", "product_id", "record_id",
            "tier", "tier_label", "field_path", "list_index", "status",
            "value", "qualifier", "min", "max", "value_kind", "value_kind_canonical",
            "printed_text", "unit", "unit_canonical",
            "value_final", "unit_final", "min_final", "max_final",
            "unit_conversion", "integration_flags",
            "test_temperature_c", "method", "basis", "calculation_note", "notes",
            "source_file", "source_page", "source_revision_date",
            "conflict_flag", "conflict_details",
        }
        assert required <= set(LONG_TABLE_COLUMNS)
