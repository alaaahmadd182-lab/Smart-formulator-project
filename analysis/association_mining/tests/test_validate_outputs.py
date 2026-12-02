import csv
import json
import pathlib

import pytest

from analysis.association_mining import validate_outputs as vo

PRODUCTS_ROOT = pathlib.Path(__file__).resolve().parents[3] / "Products_json"
OUTPUTS = pathlib.Path(__file__).resolve().parents[1] / "outputs"


def _write(path: pathlib.Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content), encoding="utf-8")


# ---------------------------------------------------------------------------
# _loose_eq
# ---------------------------------------------------------------------------

class TestLooseEq:
    def test_none_matches_empty_string(self):
        assert vo._loose_eq("", None)
        assert vo._loose_eq("None", None)

    def test_numeric_string_matches_float(self):
        assert vo._loose_eq("100.0", 100.0)
        assert vo._loose_eq("100", 100.0)

    def test_numeric_mismatch(self):
        assert not vo._loose_eq("101.0", 100.0)

    def test_bool_matches_string(self):
        assert vo._loose_eq("True", True)

    def test_list_matches_json_dump(self):
        assert vo._loose_eq('[1, 2]', [1, 2])

    def test_plain_string_match(self):
        assert vo._loose_eq("Group II", "Group II")


# ---------------------------------------------------------------------------
# _resolve_json_node
# ---------------------------------------------------------------------------

class TestResolveJsonNode:
    def test_scalar_field(self):
        fields = {"kv40": {"value": 100.0, "status": "Reported"}}
        node = vo._resolve_json_node(fields, "kv40", None)
        assert node == {"value": 100.0, "status": "Reported"}

    def test_nested_path(self):
        fields = {"api_group_chemistry": {"api_group": {"value": "Group II", "status": "Reported"}}}
        node = vo._resolve_json_node(fields, "api_group_chemistry.api_group", None)
        assert node == {"value": "Group II", "status": "Reported"}

    def test_list_entry_by_index(self):
        fields = {"ccs": [{"value": -20.0}, {"value": -25.0}]}
        assert vo._resolve_json_node(fields, "ccs", 0) == {"value": -20.0}
        assert vo._resolve_json_node(fields, "ccs", 1) == {"value": -25.0}

    def test_dotted_path_through_list_entry(self):
        fields = {"treat_rate_matrix": [{"claim": "X", "treat_rate_wt_pct": {"value": 5.0}}]}
        assert vo._resolve_json_node(fields, "treat_rate_matrix.claim", 0) == "X"
        assert vo._resolve_json_node(fields, "treat_rate_matrix.treat_rate_wt_pct", 0) == {"value": 5.0}

    def test_nested_list_returned_whole(self):
        fields = {"published_formulations": [{"ingredients": [{"name": "A"}]}]}
        node = vo._resolve_json_node(fields, "published_formulations.ingredients", 0)
        assert node == [{"name": "A"}]

    def test_out_of_range_index_returns_none(self):
        fields = {"ccs": [{"value": -20.0}]}
        assert vo._resolve_json_node(fields, "ccs", 5) is None


# ---------------------------------------------------------------------------
# Detects an injected mismatch (not vacuously passing)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not PRODUCTS_ROOT.is_dir(), reason="Products_json not present")
class TestDetectsInjectedMismatch:
    def test_roundtrip_catches_corrupted_value(self, tmp_path):
        from analysis.association_mining.long_table import build_long_table, LONG_TABLE_COLUMNS
        rows = [dict(r) for r in build_long_table(PRODUCTS_ROOT)["rows"]]
        target_idx = next(i for i, r in enumerate(rows) if r["field_path"] == "kv40" and r["value"] is not None)
        rows[target_idx]["value"] = rows[target_idx]["value"] + 999

        csv_path = tmp_path / "property_long.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=LONG_TABLE_COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

        mismatches = vo.check_long_table_roundtrip(PRODUCTS_ROOT, csv_path)
        assert any(
            m.get("field_path") == "kv40" and m.get("product_key") == rows[target_idx]["product_key"]
            for m in mismatches
        )

    @pytest.mark.parametrize("column,corrupt", [
        ("qualifier", "WRONG_QUALIFIER"), ("method", "WRONG_METHOD"),
        ("calculation_note", "WRONG_NOTE"), ("basis", "WRONG_BASIS"),
    ])
    def test_roundtrip_catches_corruption_in_previously_unchecked_columns(self, tmp_path, column, corrupt):
        """Corrective Task 3.1: the round trip used to check only value/status/
        unit/source -- these columns (qualifier, method, calculation_note,
        basis) are now also checked. Pick any row that actually has a non-null
        value for the column, corrupt it, and confirm it's caught."""
        from analysis.association_mining.long_table import build_long_table, LONG_TABLE_COLUMNS
        rows = [dict(r) for r in build_long_table(PRODUCTS_ROOT)["rows"]]
        target_idx = next(i for i, r in enumerate(rows) if r.get(column))
        rows[target_idx][column] = corrupt

        csv_path = tmp_path / "property_long.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=LONG_TABLE_COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

        mismatches = vo.check_long_table_roundtrip(PRODUCTS_ROOT, csv_path)
        assert any(m.get("column") == column and m.get("csv_value") == corrupt for m in mismatches)

    def test_integration_flags_round_trips_as_valid_json(self, tmp_path):
        """Regression test for the Python-repr-vs-JSON bug found in Task 3.1."""
        from analysis.association_mining.long_table import build_long_table
        (tmp_path / "Products_json" / "Base_oils_json" / "Sup" / "P1").mkdir(parents=True, exist_ok=True)
        json_path = tmp_path / "Products_json" / "Base_oils_json" / "Sup" / "P1" / "t1.json"
        json_path.write_text(json.dumps({
            "material_class": "base_oil", "tier": 1, "tier_label": "x", "record_id": "P1",
            "fields": {"kv40": {"value": 1.0, "status": "Reported", "unit": "cSt",
                                "integration_flags": ["a", "b"],
                                "source": {"file": None, "page": None, "revision_date": None}}},
            "conflicts": [],
        }), encoding="utf-8")
        result = build_long_table(tmp_path / "Products_json")
        row = next(r for r in result["rows"] if r["field_path"] == "kv40")
        assert json.loads(row["integration_flags"]) == ["a", "b"]

    def test_status_count_catches_flipped_status(self, tmp_path):
        from analysis.association_mining.long_table import build_long_table, LONG_TABLE_COLUMNS
        result = build_long_table(PRODUCTS_ROOT)
        rows = [dict(r) for r in result["rows"]]
        flipped = False
        for r in rows:
            if r["field_path"] == "kv40" and r["status"] == "Reported" and not flipped:
                r["status"] = "Missing"
                flipped = True
                break
        assert flipped

        csv_path = tmp_path / "property_long.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=LONG_TABLE_COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

        mismatches = vo.check_status_counts(PRODUCTS_ROOT, csv_path)
        assert len(mismatches) >= 1


# ---------------------------------------------------------------------------
# Check 4a: general product inventory (dataset-size-agnostic)
# ---------------------------------------------------------------------------

class TestProductInventoryGeneral:
    def test_clean_small_tree_passes_regardless_of_count(self, tmp_path):
        """Corrective Task 2 deliverable: a dataset with a DIFFERENT product
        count than the known 264 must pass general validation cleanly."""
        root = tmp_path / "Products_json"
        for i in range(3):
            _write(root / "Base_oils_json" / "Sup" / f"B{i}" / "t1.json", {
                "material_class": "base_oil", "tier": 1, "fields": {}, "conflicts": [], "record_id": f"B{i}",
            })
        _write(root / "Additive_packages_json" / "Sup" / "A1" / "t1.json", {
            "material_class": "additive_package", "tier": 1, "fields": {}, "conflicts": [], "record_id": "A1",
        })
        mismatches = vo.check_product_inventory_general(root)
        assert mismatches == []

    def test_unknown_class_folder_is_reported_not_silent(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Mystery_json" / "Sup" / "X1" / "t1.json", {
            "material_class": "mystery", "tier": 1, "fields": {}, "conflicts": [], "record_id": "X1",
        })
        mismatches = vo.check_product_inventory_general(root)
        assert any(m["check"] == "exceptions_present" and m["reason"] == "unknown_class_folder" for m in mismatches)
        # informational only -- an expected, reported exception doesn't fail the check
        assert all(m.get("severity") != "fail" for m in mismatches)

    def test_wide_table_row_count_mismatch_is_flagged(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "B1" / "t1.json", {
            "material_class": "base_oil", "tier": 1, "fields": {}, "conflicts": [], "record_id": "B1",
        })
        # Claim 2 rows were produced when grouping only supports 1 -- must be flagged.
        mismatches = vo.check_product_inventory_general(root, class_row_counts={"base_oil": 2})
        assert any(m["check"] == "wide_table_row_count_mismatch" and m["severity"] == "fail" for m in mismatches)

    def test_tier1_missing_product_excluded_from_extractable_count(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "B1" / "t2.json", {
            "material_class": "base_oil", "tier": 2, "fields": {}, "conflicts": [], "record_id": "B1",
        })
        # Grouped (1 product) but has no Tier 1, so 0 rows is correct, not a mismatch.
        mismatches = vo.check_product_inventory_general(root, class_row_counts={"base_oil": 0})
        assert mismatches == []

    @pytest.mark.skipif(not PRODUCTS_ROOT.is_dir(), reason="Products_json not present")
    def test_real_products_json_passes_general_check(self):
        mismatches = vo.check_product_inventory_general(PRODUCTS_ROOT)
        assert mismatches == []


# ---------------------------------------------------------------------------
# Check 4b: old-dataset regression (versioned manifest)
# ---------------------------------------------------------------------------

class TestOldDatasetRegression:
    def test_missing_manifest_is_reported(self, tmp_path):
        mismatches = vo.check_old_dataset_regression(PRODUCTS_ROOT, tmp_path / "nope.json")
        assert mismatches == [{"check": "manifest_missing", "severity": "fail", "path": str(tmp_path / "nope.json")}]

    def test_fake_manifest_with_wrong_counts_is_flagged(self, tmp_path):
        root = tmp_path / "Products_json"
        _write(root / "Base_oils_json" / "Sup" / "B1" / "t1.json", {
            "material_class": "base_oil", "tier": 1, "fields": {}, "conflicts": [], "record_id": "B1",
        })
        manifest = tmp_path / "manifest.json"
        manifest.write_text(json.dumps({
            "fingerprint": "deadbeef",
            "expected_counts": {"base_oil": 999},
            "expected_total_products": 999,
            "expected_source_file_count": 999,
        }), encoding="utf-8")
        mismatches = vo.check_old_dataset_regression(root, manifest)
        assert any(m["check"] == "dataset_fingerprint_changed" and m["severity"] == "info" for m in mismatches)
        assert any(m["check"] == "regression_count_mismatch" for m in mismatches)
        assert any(m["check"] == "regression_total_mismatch" for m in mismatches)
        assert any(m["check"] == "regression_file_count_mismatch" for m in mismatches)

    @pytest.mark.skipif(not PRODUCTS_ROOT.is_dir(), reason="Products_json not present")
    def test_real_dataset_matches_its_recorded_manifest(self):
        mismatches = vo.check_old_dataset_regression(PRODUCTS_ROOT)
        assert mismatches == []

    @pytest.mark.skipif(not PRODUCTS_ROOT.is_dir(), reason="Products_json not present")
    def test_fingerprint_is_reproducible(self):
        assert vo.dataset_fingerprint(PRODUCTS_ROOT) == vo.dataset_fingerprint(PRODUCTS_ROOT)


# ---------------------------------------------------------------------------
# Full real-data run produces zero mismatches (the actual Task 6 deliverable)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(
    not (OUTPUTS / "property_long.csv").is_file(),
    reason="run run_extraction.py and run_long_table.py first",
)
class TestRealOutputsValidate:
    def test_long_table_roundtrip_passes(self):
        mismatches = vo.check_long_table_roundtrip(PRODUCTS_ROOT, OUTPUTS / "property_long.csv")
        assert mismatches == []

    def test_status_counts_pass(self):
        mismatches = vo.check_status_counts(PRODUCTS_ROOT, OUTPUTS / "property_long.csv")
        assert mismatches == []

    def test_wide_tables_match_long_table(self):
        from analysis.association_mining import config_loader
        properties = config_loader.load_properties()
        mismatches = []
        mismatches += vo.check_wide_matches_long(
            OUTPUTS / "property_long.csv", OUTPUTS / "bo_features.csv", properties["base_oil"])
        mismatches += vo.check_wide_matches_long(
            OUTPUTS / "property_long.csv", OUTPUTS / "ap_features.csv", properties["additive_package"])
        mismatches += vo.check_wide_matches_long(
            OUTPUTS / "property_long.csv", OUTPUTS / "ac_features.csv", properties["additive_component"])
        assert mismatches == []
