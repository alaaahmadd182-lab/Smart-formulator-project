"""
Corrective Task 4 tests: the approved automatic data-preparation entry
point must gate promotion on validation and never clobber existing good
outputs on a failed run.
"""

import json
import pathlib

import pytest

from analysis.association_mining.run_data_preparation import main as run_data_prep

PRODUCTS_ROOT = pathlib.Path(__file__).resolve().parents[3] / "Products_json"


@pytest.mark.skipif(not PRODUCTS_ROOT.is_dir(), reason="Products_json not present")
class TestDataPreparationSuccess:
    def test_clean_run_promotes_outputs(self, tmp_path):
        out_dir = tmp_path / "outputs"
        code = run_data_prep(["--json-input", str(PRODUCTS_ROOT), "--output", str(out_dir)])
        assert code == 0
        for expected in ("bo_features.csv", "ap_features.csv", "ac_features.csv",
                         "property_long.csv", "validation_report.md",
                         "field_exception_register.csv", "missing_status_assessment.md",
                         "validation_coverage_report.md"):
            assert (out_dir / expected).is_file(), f"{expected} was not promoted"

    def test_no_staging_directory_left_behind_on_success(self, tmp_path):
        import tempfile
        before = set(pathlib.Path(tempfile.gettempdir()).glob("pipelineb_staging_*"))
        out_dir = tmp_path / "outputs"
        run_data_prep(["--json-input", str(PRODUCTS_ROOT), "--output", str(out_dir)])
        after = set(pathlib.Path(tempfile.gettempdir()).glob("pipelineb_staging_*"))
        assert after <= before  # no NEW staging dirs survive


@pytest.mark.skipif(not PRODUCTS_ROOT.is_dir(), reason="Products_json not present")
class TestDataPreparationFailureDoesNotClobberExistingOutputs:
    def test_failing_manifest_blocks_promotion_and_preserves_existing_outputs(self, tmp_path):
        out_dir = tmp_path / "outputs"
        out_dir.mkdir()
        sentinel = out_dir / "bo_features.csv"
        sentinel.write_text("PRE-EXISTING GOOD OUTPUT -- MUST SURVIVE", encoding="utf-8")
        other_sentinel = out_dir / "SENTINEL.txt"
        other_sentinel.write_text("must also survive", encoding="utf-8")

        bad_manifest = tmp_path / "bad_manifest.json"
        bad_manifest.write_text(json.dumps({
            "fingerprint": "deadbeef",
            "expected_counts": {"base_oil": 999999},
            "expected_total_products": 999999,
            "expected_source_file_count": 999999,
        }), encoding="utf-8")

        code = run_data_prep([
            "--json-input", str(PRODUCTS_ROOT), "--output", str(out_dir),
            "--manifest", str(bad_manifest), "--check-regression",
        ])

        assert code == 1
        assert sentinel.read_text(encoding="utf-8") == "PRE-EXISTING GOOD OUTPUT -- MUST SURVIVE"
        assert other_sentinel.read_text(encoding="utf-8") == "must also survive"

    def test_missing_input_directory_exits_before_touching_anything(self, tmp_path):
        out_dir = tmp_path / "outputs"
        out_dir.mkdir()
        (out_dir / "bo_features.csv").write_text("survive", encoding="utf-8")
        code = run_data_prep(["--json-input", str(tmp_path / "does_not_exist"), "--output", str(out_dir)])
        assert code == 2
        assert (out_dir / "bo_features.csv").read_text(encoding="utf-8") == "survive"


class TestDataPreparationOnSyntheticTree:
    def test_small_valid_tree_promotes_cleanly_by_default(self, tmp_path):
        """Not the known 264-product dataset, and a different product count
        -- must still pass and promote, because check 4b (the dataset-
        specific regression check) is off by default."""
        root = tmp_path / "Products_json"

        def write(path, content):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(content), encoding="utf-8")

        write(root / "Base_oils_json" / "Sup" / "B1" / "t1.json", {
            "material_class": "base_oil", "tier": 1, "tier_label": "x",
            "record_id": "B1", "fields": {}, "conflicts": [],
        })
        out_dir = tmp_path / "outputs"
        code = run_data_prep(["--json-input", str(root), "--output", str(out_dir)])
        assert code == 0
        assert (out_dir / "bo_features.csv").is_file()

    @pytest.mark.skipif(not PRODUCTS_ROOT.is_dir(), reason="Products_json not present")
    def test_check_regression_flag_opts_into_the_known_dataset_gate(self, tmp_path):
        """With --check-regression, a synthetic (different-count, non-264)
        tree correctly fails the gate -- proving the flag actually wires
        check 4b into the critical path when asked for."""
        root = tmp_path / "Products_json"

        def write(path, content):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(content), encoding="utf-8")

        write(root / "Base_oils_json" / "Sup" / "B1" / "t1.json", {
            "material_class": "base_oil", "tier": 1, "tier_label": "x",
            "record_id": "B1", "fields": {}, "conflicts": [],
        })
        out_dir = tmp_path / "outputs"
        code = run_data_prep([
            "--json-input", str(root), "--output", str(out_dir), "--check-regression",
        ])
        assert code == 1

    @pytest.mark.skipif(not PRODUCTS_ROOT.is_dir(), reason="Products_json not present")
    def test_check_regression_flag_passes_on_the_real_known_dataset(self, tmp_path):
        out_dir = tmp_path / "outputs"
        code = run_data_prep([
            "--json-input", str(PRODUCTS_ROOT), "--output", str(out_dir), "--check-regression",
        ])
        assert code == 0
