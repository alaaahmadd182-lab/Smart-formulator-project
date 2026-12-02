"""
Corrective Task 5 -- preliminary scalability demonstration via small,
clearly-labelled SYNTHETIC fixtures. Never touches the real dataset or the
teammate's incoming one; every fixture here is built from scratch under
tmp_path. Each test maps to one bullet in the corrective task's required
list: different product counts, an unseen supplier, a new property, a
supported/unsupported unit, nested properties, duplicate products,
invalid JSON, a modified schema, and a synthetic 4th class.
"""

import json
import pathlib

import pytest

from analysis.association_mining.record_key import group_by_product, ProductKey
from analysis.association_mining.long_table import build_long_table
from analysis.association_mining import wide_tables
from analysis.association_mining import validate_outputs as vo
from analysis.association_mining.unit_registry import needs_conversion, UnregisteredConversionError, UNIT_KG_M3


def _write(path: pathlib.Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


def _bo_tier1(root: pathlib.Path, supplier: str, product_id: str, fields: dict, record_id=None) -> None:
    _write(root / "Base_oils_json" / supplier / product_id / "t1.json", {
        "material_class": "base_oil", "tier": 1, "tier_label": "Blocking",
        "record_id": record_id or product_id, "fields": fields, "conflicts": [],
    })


# ---------------------------------------------------------------------------
# 1. Different product counts
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("n_products", [1, 7, 50])
def test_arbitrary_product_counts_process_successfully(tmp_path, n_products):
    root = tmp_path / "Products_json"
    for i in range(n_products):
        _bo_tier1(root, "Sup", f"B{i}", {"kv40": {"value": float(i), "status": "Reported", "unit": "cSt",
                                                   "source": {"file": None, "page": None, "revision_date": None}}})
    groups, exceptions = group_by_product(root)
    assert exceptions == []
    assert len(groups) == n_products
    mismatches = vo.check_product_inventory_general(root)
    assert mismatches == []


# ---------------------------------------------------------------------------
# 2. A previously unseen supplier
# ---------------------------------------------------------------------------

def test_unseen_supplier_name_works_with_no_code_change(tmp_path):
    root = tmp_path / "Products_json"
    _bo_tier1(root, "Totally New Supplier Ltd. (2026)", "WEIRD_ID_99", {
        "kv40": {"value": 10.0, "status": "Reported", "unit": "cSt",
                 "source": {"file": None, "page": None, "revision_date": None}},
    })
    groups, exceptions = group_by_product(root)
    assert exceptions == []
    key = ProductKey("base_oil", "Totally New Supplier Ltd. (2026)", "WEIRD_ID_99")
    assert key in groups


# ---------------------------------------------------------------------------
# 3. A new property (not in any template)
# ---------------------------------------------------------------------------

def test_new_property_not_in_template_is_preserved_and_flagged(tmp_path):
    root = tmp_path / "Products_json"
    _bo_tier1(root, "Sup", "B1", {
        "kv40": {"value": 10.0, "status": "Reported", "unit": "cSt",
                 "source": {"file": None, "page": None, "revision_date": None}},
        "brand_new_oxidation_stability_index": {
            "value": 42.0, "status": "Reported", "unit": "hours",
            "source": {"file": None, "page": None, "revision_date": None}},
    })
    result = build_long_table(root)
    rows_for_new_field = [r for r in result["rows"] if r["field_path"] == "brand_new_oxidation_stability_index"]
    assert len(rows_for_new_field) == 1
    assert rows_for_new_field[0]["value"] == 42.0  # preserved, not dropped
    undoc = [e for e in result["exceptions"] if e.reason == "undocumented_field"
             and e.field_path == "brand_new_oxidation_stability_index"]
    assert len(undoc) == 1  # flagged, not silently absorbed either


# ---------------------------------------------------------------------------
# 4. Units: a supported one and a genuinely unsupported one
# ---------------------------------------------------------------------------

class TestUnits:
    def test_additional_already_supported_unit_spelling_works(self):
        # g/cm3 already has a registered conversion rule to kg/m3.
        assert needs_conversion("g/cm3", UNIT_KG_M3) is True

    def test_genuinely_unsupported_unit_is_flagged_not_silently_accepted(self):
        with pytest.raises(UnregisteredConversionError):
            needs_conversion("stones_per_hogshead", UNIT_KG_M3)

    def test_unsupported_unit_in_a_real_record_is_flagged_not_crashed(self, tmp_path):
        root = tmp_path / "Products_json"
        _bo_tier1(root, "Sup", "B1", {
            "density": {"value": 5.0, "status": "Reported", "unit": "stones_per_hogshead",
                        "test_temperature_c": 15,
                        "source": {"file": None, "page": None, "revision_date": None}},
        })
        groups, _ = group_by_product(root)
        key = ProductKey("base_oil", "Sup", "B1")
        properties = __import__(
            "analysis.association_mining.config_loader", fromlist=["x"]
        ).load_properties()["base_oil"]
        row = wide_tables.build_bo_features(groups[key], properties)
        assert row is not None
        assert row["density_t1_needs_conv"] is True
        assert row["density_t1_conv_unresolved"] is True  # flagged, not silently False


# ---------------------------------------------------------------------------
# 5. Nested properties
# ---------------------------------------------------------------------------

def test_deeply_nested_property_is_discovered_generically(tmp_path):
    root = tmp_path / "Products_json"
    _bo_tier1(root, "Sup", "B1", {
        "api_group_chemistry": {
            "api_group": {"value": "Group II", "status": "Reported",
                          "source": {"file": None, "page": None, "revision_date": None}},
            "a_new_nested_sub_property_never_seen_before": {
                "value": "something", "status": "Reported",
                "source": {"file": None, "page": None, "revision_date": None}},
        },
    })
    result = build_long_table(root)
    paths = {r["field_path"] for r in result["rows"]}
    assert "api_group_chemistry.a_new_nested_sub_property_never_seen_before" in paths


# ---------------------------------------------------------------------------
# 6. Duplicate products
# ---------------------------------------------------------------------------

def test_duplicate_product_tier_is_reported_not_silently_merged(tmp_path):
    root = tmp_path / "Products_json"
    _bo_tier1(root, "Sup", "B1", {"kv40": {"value": 1.0, "status": "Reported", "unit": "cSt",
                                            "source": {"file": None, "page": None, "revision_date": None}}})
    # A second Tier-1 file for the same product under a different filename.
    _write(root / "Base_oils_json" / "Sup" / "B1" / "t1_duplicate.json", {
        "material_class": "base_oil", "tier": 1, "tier_label": "Blocking",
        "record_id": "B1-DUP", "fields": {}, "conflicts": [],
    })
    groups, exceptions = group_by_product(root)
    assert any(e.reason == "duplicate_product_tier" for e in exceptions)
    key = ProductKey("base_oil", "Sup", "B1")
    assert groups[key].tier_path(1).name == "t1.json"  # first file kept


# ---------------------------------------------------------------------------
# 7. Invalid JSON files
# ---------------------------------------------------------------------------

def test_invalid_json_file_is_reported_not_crashed(tmp_path):
    root = tmp_path / "Products_json"
    bad = root / "Base_oils_json" / "Sup" / "B1" / "t1.json"
    bad.parent.mkdir(parents=True)
    bad.write_text("{not valid json at all", encoding="utf-8")
    groups, exceptions = group_by_product(root)
    assert groups == {}
    assert any(e.reason == "invalid_json" for e in exceptions)
    # The whole pipeline must not crash on this either.
    result = build_long_table(root)
    assert result["rows"] == []


# ---------------------------------------------------------------------------
# 8. A new or modified schema (extra top-level key, unexpected but harmless)
# ---------------------------------------------------------------------------

def test_unexpected_top_level_key_does_not_break_processing(tmp_path):
    root = tmp_path / "Products_json"
    _write(root / "Base_oils_json" / "Sup" / "B1" / "t1.json", {
        "material_class": "base_oil", "tier": 1, "tier_label": "Blocking",
        "record_id": "B1", "fields": {
            "kv40": {"value": 1.0, "status": "Reported", "unit": "cSt",
                    "source": {"file": None, "page": None, "revision_date": None}},
        },
        "conflicts": [],
        "schema_version": "2.0",  # not part of today's standard top-level keys
        "a_future_top_level_block_nobody_has_seen_yet": {"anything": "goes here"},
    })
    groups, exceptions = group_by_product(root)
    assert exceptions == []
    result = build_long_table(root)
    assert any(r["field_path"] == "kv40" for r in result["rows"])


# ---------------------------------------------------------------------------
# 9. A synthetic 4th product class (finished lubricants)
# ---------------------------------------------------------------------------

class TestFourthClassFinishedLubricants:
    def _build_tree_and_config(self, tmp_path):
        config_dir = tmp_path / "fake_config"
        config_dir.mkdir()
        (config_dir / "class_registry.json").write_text(json.dumps({
            "base_oil": {"folder": "Base_oils_json", "tiers": {"1": {"template": "base_oil_tier1_blocking.json"}}},
            "finished_lubricant": {"folder": "Finished_lubricants_json",
                                   "tiers": {"1": {"template": "finished_lubricant_tier1.json"}}},
        }), encoding="utf-8")
        (config_dir / "properties.json").write_text(json.dumps({
            "base_oil": [{"prefix": "kv40", "tier": 1, "field_path": "kv40", "kind": "value_object"}],
        }), encoding="utf-8")
        (config_dir / "elements.json").write_text(json.dumps({
            "additive_package": {"tier": 2, "field_path": "elements", "elements": ["Ca"]},
        }), encoding="utf-8")

        root = tmp_path / "Products_json"
        _write(root / "Finished_lubricants_json" / "Acme" / "ACME_SAE_15W40" / "t1.json", {
            "material_class": "finished_lubricant", "tier": 1, "tier_label": "General",
            "record_id": "ACME_SAE_15W40", "conflicts": [],
            "fields": {
                "sae_grade": {"value": "15W-40", "status": "Reported",
                             "source": {"file": None, "page": None, "revision_date": None}},
            },
        })

        templates_dir = tmp_path / "json_templates"
        templates_dir.mkdir()
        (templates_dir / "finished_lubricant_tier1.json").write_text(json.dumps({
            "tier": 1, "fields": {
                "sae_grade": {"value": None, "status": "Missing",
                             "source": {"file": None, "page": None, "revision_date": None}},
            },
        }), encoding="utf-8")
        return root, config_dir, templates_dir

    def test_long_table_supports_fourth_class_generically(self, tmp_path, monkeypatch):
        root, config_dir, templates_dir = self._build_tree_and_config(tmp_path)
        import analysis.association_mining.long_table as lt
        monkeypatch.setattr(lt, "TEMPLATES_DIR", templates_dir)
        lt._TEMPLATE_CACHE.clear()
        result = lt.build_long_table(root, config_dir=config_dir)
        rows = [r for r in result["rows"] if r["material_class"] == "finished_lubricant"]
        assert len(rows) == 1
        assert rows[0]["field_path"] == "sae_grade"
        assert rows[0]["value"] == "15W-40"
        assert result["exceptions"] == []  # matches its template -- no exception

    def test_wide_tables_reports_the_gap_instead_of_silently_skipping(self, tmp_path):
        root, config_dir, _templates_dir = self._build_tree_and_config(tmp_path)
        result = wide_tables.build_all(root, config_dir=config_dir)
        # No wide table exists for this class -- that's fine, it needs its
        # own adapter -- but it must be an EXPLICIT, visible exception, not
        # a silent absence.
        gap_reported = [e for e in result["exceptions"] if e.reason == "no_wide_table_adapter"]
        assert len(gap_reported) == 1
        assert "finished_lubricant" in gap_reported[0].details
        assert result["counts"]["finished_lubricant"]["products_grouped"] == 1
        assert result["counts"]["finished_lubricant"]["products_extracted"] == 0
