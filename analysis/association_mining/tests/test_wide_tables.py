"""
Tests for wide_tables.py (Task 5): config-driven wide tables.

TestMatchesExtractorOnRealData is the regression guard for the permanent
rule "keep the existing output columns of bo_features.csv, ap_features.csv
and treat_rate.csv working" -- it runs both the old extractor.py and the
new wide_tables.py over the real Products_json and asserts every column
extractor.py produces is present in wide_tables.py's output with the exact
same value, for every product. New columns are allowed; existing ones must
not change.
"""

import json
import pathlib

import pytest

from analysis.association_mining import extractor, wide_tables
from analysis.association_mining.record_key import group_by_product, ProductKey, TierGroup

PRODUCTS_ROOT = pathlib.Path(__file__).resolve().parents[3] / "Products_json"


def _write(path: pathlib.Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


# ---------------------------------------------------------------------------
# Byte-for-byte compatibility with extractor.py, on the real dataset
#
# EXCEPTION: base_oil's specific_gravity* columns are excluded from the
# base-oil check. This is the Task 5 bug fix (extractor.py reads it from
# Tier 2, where it's always absent; wide_tables.py reads it from Tier 1,
# per the json_templates/ ground truth) -- a deliberate value change, not a
# regression. Every other column, for every one of the 264 real products,
# must still match exactly.
# ---------------------------------------------------------------------------

_SPECIFIC_GRAVITY_COLS = {
    "specific_gravity", "specific_gravity_lb", "specific_gravity_ub",
    "specific_gravity_vk", "specific_gravity_unit", "specific_gravity_src",
    "specific_gravity_conflict", "specific_gravity_status",
    "specific_gravity_method", "specific_gravity_temp_c",
    "specific_gravity_source_file", "specific_gravity_source_page",
}


@pytest.mark.skipif(not PRODUCTS_ROOT.is_dir(), reason="Products_json not present")
class TestMatchesExtractorOnRealData:
    def test_base_oil_columns_unchanged(self):
        groups, _ = group_by_product(PRODUCTS_ROOT)
        config = _load_bo_properties()
        checked = 0
        for key, group in groups.items():
            if key.material_class != "base_oil":
                continue
            old = extractor.extract_base_oil(group)
            new = wide_tables.build_bo_features(group, config)
            if old is None:
                assert new is None
                continue
            for col, old_val in old.items():
                if col in _SPECIFIC_GRAVITY_COLS:
                    continue
                assert col in new, f"{key}: column {col!r} missing from wide_tables output"
                assert new[col] == old_val, f"{key}: column {col!r} changed ({old_val!r} -> {new[col]!r})"
            checked += 1
        assert checked == 181

    def test_base_oil_specific_gravity_fix_improves_coverage(self):
        """The one intentional change: specific_gravity now reads Tier 1
        (per the template), so coverage should only go up, never down, and
        every newly-populated row must have had a null old value."""
        groups, _ = group_by_product(PRODUCTS_ROOT)
        config = _load_bo_properties()
        old_covered = new_covered = 0
        for key, group in groups.items():
            if key.material_class != "base_oil":
                continue
            old = extractor.extract_base_oil(group)
            new = wide_tables.build_bo_features(group, config)
            if old is None:
                continue
            if old["specific_gravity"] is not None:
                old_covered += 1
                assert new["specific_gravity"] == old["specific_gravity"]
            if new["specific_gravity"] is not None:
                new_covered += 1
        assert old_covered == 0    # confirmed in Task 0: extractor.py reads the wrong tier
        assert new_covered == 87   # confirmed by inspection in this task

    def test_additive_package_columns_unchanged(self):
        groups, _ = group_by_product(PRODUCTS_ROOT)
        config = _load_ap_properties()
        elements = _load_elements()
        checked = 0
        for key, group in groups.items():
            if key.material_class != "additive_package":
                continue
            old = extractor.extract_additive_package(group)
            new = wide_tables.build_ap_features(group, config, elements)
            if old is None:
                assert new is None
                continue
            for col, old_val in old.items():
                assert col in new, f"{key}: column {col!r} missing from wide_tables output"
                assert new[col] == old_val, f"{key}: column {col!r} changed ({old_val!r} -> {new[col]!r})"
            checked += 1
        assert checked == 78

    def test_treat_rate_rows_unchanged_plus_new_columns(self):
        groups, _ = group_by_product(PRODUCTS_ROOT)
        checked = 0
        for key, group in groups.items():
            if key.material_class != "additive_package":
                continue
            old_rows = extractor.extract_treat_rate_rows(group)
            new_rows = wide_tables.extract_treat_rate_rows(group)
            assert len(old_rows) == len(new_rows)
            for old, new in zip(old_rows, new_rows):
                for col, old_val in old.items():
                    assert new[col] == old_val
                assert "status" in new
                assert "method" in new
            checked += len(old_rows)
        assert checked == 242


def _load_bo_properties():
    from analysis.association_mining import config_loader
    return config_loader.load_properties()["base_oil"]


def _load_ap_properties():
    from analysis.association_mining import config_loader
    return config_loader.load_properties()["additive_package"]


def _load_elements():
    from analysis.association_mining import config_loader
    return config_loader.element_list("additive_package")


# ---------------------------------------------------------------------------
# New behaviour: specific_gravity fix, new fields, new columns
# ---------------------------------------------------------------------------

def _bo_group(tmp_path, t1_fields=None, t2_fields=None, t3_fields=None) -> TierGroup:
    root = tmp_path / "Products_json"
    key = ProductKey("base_oil", "Sup", "P1")
    for tier, fields in ((1, t1_fields), (2, t2_fields), (3, t3_fields)):
        _write(root / "Base_oils_json" / "Sup" / "P1" / f"t{tier}.json", {
            "material_class": "base_oil", "tier": tier, "tier_label": "x",
            "record_id": "BO-1", "fields": fields or {}, "conflicts": [],
        })
    groups, _ = group_by_product(root)
    return groups[key]


def _vo(value=None, status="Reported", unit=None, **extra):
    vo = {"value": value, "status": status, "unit": unit,
          "source": {"file": None, "page": None, "revision_date": None}}
    vo.update(extra)
    return vo


class TestSpecificGravityFix:
    def test_reads_from_tier1_not_tier2(self, tmp_path):
        group = _bo_group(tmp_path, t1_fields={
            "specific_gravity": _vo(value=0.87, unit="dimensionless"),
        })
        properties = _load_bo_properties()
        row = wide_tables.build_bo_features(group, properties)
        assert row["specific_gravity"] == 0.87
        assert row["specific_gravity_status"] == "Reported"


class TestNewBaseOilFields:
    def test_cloud_point_and_wax_content_columns_exist(self, tmp_path):
        group = _bo_group(tmp_path, t3_fields={
            "cloud_point": _vo(value=None, status="Missing", unit="°C"),
            "wax_content": _vo(value=None, status="Missing", unit="wt.%"),
        })
        properties = _load_bo_properties()
        row = wide_tables.build_bo_features(group, properties)
        assert "cloud_point" in row and "cloud_point_status" in row
        assert "wax_content" in row and "wax_content_status" in row
        assert row["cloud_point_status"] == "Missing"

    def test_ccs_count_and_low_temp_rows(self, tmp_path):
        group = _bo_group(tmp_path, t1_fields={
            "ccs": [
                _vo(value=-20.0, unit="mPa.s", test_temperature_c=-20),
                _vo(value=None, status="Missing", unit="mPa.s", test_temperature_c=-25),
            ],
        })
        properties = _load_bo_properties()
        row = wide_tables.build_bo_features(group, properties)
        assert row["ccs_count"] == 1
        low_temp = wide_tables.build_bo_low_temp_rows(group)
        ccs_rows = [r for r in low_temp if r["measurement"] == "ccs"]
        assert len(ccs_rows) == 2
        assert {r["test_temperature_c"] for r in ccs_rows} == {-20, -25}


class TestNewAdditivePackageFields:
    def _ap_group(self, tmp_path, t1_fields=None, t2_fields=None) -> TierGroup:
        root = tmp_path / "Products_json"
        key = ProductKey("additive_package", "Sup", "P1")
        _write(root / "Additive_packages_json" / "Sup" / "P1" / "t1.json", {
            "material_class": "additive_package", "tier": 1, "tier_label": "x",
            "record_id": "AP-1", "fields": t1_fields or {}, "conflicts": [],
        })
        _write(root / "Additive_packages_json" / "Sup" / "P1" / "t2.json", {
            "material_class": "additive_package", "tier": 2, "tier_label": "x",
            "record_id": "AP-1", "fields": t2_fields or {}, "conflicts": [],
        })
        groups, _ = group_by_product(root)
        return groups[key]

    def test_kv40_and_specific_gravity_now_extracted(self, tmp_path):
        group = self._ap_group(tmp_path, t2_fields={
            "kv40": _vo(value=50.0, unit="cSt"),
            "specific_gravity": _vo(value=0.9, unit="dimensionless"),
        })
        properties = _load_ap_properties()
        elements = _load_elements()
        row = wide_tables.build_ap_features(group, properties, elements)
        assert row["kv40"] == 50.0
        assert row["specific_gravity"] == 0.9

    def test_restriction_fields_as_text(self, tmp_path):
        group = self._ap_group(tmp_path, t1_fields={
            "permitted_base_oils_restrictions": {
                "permitted_api_groups": ["Group II", "Group III"],
                "exclusions": [], "allowed_combinations": [], "permitted_grades": [],
                "status": "Reported",
                "source": {"file": None, "page": None, "revision_date": None},
            },
        })
        properties = _load_ap_properties()
        elements = _load_elements()
        row = wide_tables.build_ap_features(group, properties, elements)
        assert row["permitted_base_oils_restrictions_text"] == "permitted_api_groups=Group II,Group III"
        assert row["permitted_base_oils_restrictions_status"] == "Reported"


# ---------------------------------------------------------------------------
# additive_component (new table)
# ---------------------------------------------------------------------------

class TestAdditiveComponentFeatures:
    def test_general_only_component(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Additive_components_json" / "Sup" / "C1" / "general.json", {
            "material_class": "additive_component", "tier": 1, "tier_label": "General",
            "record_id": "C1", "component_subtype": None, "conflicts": [],
            "fields": {
                "function": {"primary": _vo(value="Detergent")},
                "treat_rate": _vo(value=5.0, unit="%"),
            },
        })
        groups, _ = group_by_product(root)
        key = ProductKey("additive_component", "Sup", "C1")
        from analysis.association_mining import config_loader
        properties = config_loader.load_properties()["additive_component"]
        row = wide_tables.build_ac_features(groups[key], properties)
        assert row["function_primary"] == "Detergent"
        assert row["treat_rate"] == 5.0
        assert row["component_subtype"] is None

    def test_subtype_tagged_spec_only_applies_to_matching_subtype(self, tmp_path):
        """properties.json has no Tier 2/VM entries today (Task 5 found the
        VM template's active_polymer/shear_stability/thickening_response are
        nested/list-shaped, not flat value objects -- see the
        _additive_component_note in config/properties.json), but
        build_ac_features()'s subtype filter is still exercised directly
        with a synthetic spec here."""
        root = tmp_path / "Products_json"
        _write(root / "Additive_components_json" / "Sup" / "C1" / "general.json", {
            "material_class": "additive_component", "tier": 1, "tier_label": "General",
            "record_id": "C1", "component_subtype": "VM", "conflicts": [], "fields": {},
        })
        _write(root / "Additive_components_json" / "Sup" / "C1" / "vm.json", {
            "material_class": "additive_component", "tier": 2,
            "tier_label": "Viscosity modifier - adds to the general block",
            "record_id": "C1", "component_subtype": "VM", "conflicts": [],
            "fields": {"vm_only_marker": _vo(value=42.0, unit="wt.%")},
        })
        groups, _ = group_by_product(root)
        key = ProductKey("additive_component", "Sup", "C1")
        properties = [
            {"prefix": "vm_only_marker", "tier": 2, "field_path": "vm_only_marker",
             "kind": "value_object", "subtype": "VM"},
            {"prefix": "ppd_only_marker", "tier": 2, "field_path": "ppd_only_marker",
             "kind": "value_object", "subtype": "PPD"},
        ]
        row = wide_tables.build_ac_features(groups[key], properties)
        assert row["vm_only_marker"] == 42.0
        assert "ppd_only_marker" not in row  # subtype didn't match -> spec skipped entirely


# ---------------------------------------------------------------------------
# build_all()
# ---------------------------------------------------------------------------

class TestBuildAll:
    def test_returns_all_tables(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "B1" / "t1.json", {
            "material_class": "base_oil", "tier": 1, "tier_label": "x",
            "record_id": "B1", "fields": {}, "conflicts": [],
        })
        result = wide_tables.build_all(root)
        assert set(result.keys()) >= {
            "base_oil", "additive_pkg", "additive_component",
            "treat_rate", "bo_low_temp", "exceptions", "counts",
        }
        assert len(result["base_oil"]) == 1
