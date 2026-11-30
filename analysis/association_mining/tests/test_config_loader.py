import json
import pathlib

import pytest

from analysis.association_mining import config_loader
from analysis.association_mining.config_loader import ConfigError


# ---------------------------------------------------------------------------
# Real config/ loads cleanly
# ---------------------------------------------------------------------------

class TestRealConfigLoadsCleanly:
    def test_class_registry(self):
        registry = config_loader.load_class_registry()
        assert set(registry.keys()) == {"base_oil", "additive_package", "additive_component"}
        assert registry["base_oil"]["folder"] == "Base_oils_json"

    def test_class_folder_map(self):
        m = config_loader.class_folder_map()
        assert m["additive_component"] == "Additive_components_json"

    def test_additive_component_vm_and_ppd_are_different_tiers(self):
        """Task 4 correction (2026-11-30): additive_component_vm.json declares
        tier=2, additive_component_ppd.json declares tier=3 -- they do NOT
        share one tier number, unlike the first (wrong) Task 3 draft."""
        registry = config_loader.load_class_registry()
        tiers = registry["additive_component"]["tiers"]
        assert tiers["2"]["subtype"] == "VM"
        assert tiers["2"]["template"] == "additive_component_vm.json"
        assert tiers["3"]["subtype"] == "PPD"
        assert tiers["3"]["template"] == "additive_component_ppd.json"

    def test_folder_class_map_is_inverse(self):
        assert config_loader.folder_class_map()["Base_oils_json"] == "base_oil"

    def test_properties(self):
        props = config_loader.load_properties()
        assert "base_oil" in props and "additive_package" in props
        assert all({"prefix", "tier", "field_path", "kind"} <= set(spec) for spec in props["base_oil"])

    def test_elements(self):
        els = config_loader.element_list("additive_package")
        assert els == ["Ca", "Zn", "P", "N", "S", "Mg", "Mo", "B"]

    def test_package_types(self):
        pt = config_loader.load_package_types()
        assert pt["categories"][0] == "hdeo"
        assert "hdeo" in pt["keywords"]

    def test_sae_grades(self):
        g = config_loader.load_sae_grades()
        assert g["normalizer_overrides"]["Multi-grade"] == "multi-grade"
        assert "15W-40" in g["observed_canonical_grades"]

    def test_tbn_bands(self):
        b = config_loader.load_tbn_bands()
        assert b["tbn_low_max"] == 70.0
        assert b["tbn_high_min"] == 100.0

    def test_every_registry_tier_matches_its_own_template_file(self):
        """Catches drift between class_registry.json's declared tier number
        and the tier the referenced json_templates/ file actually declares
        (this is exactly the check that would have caught the VM=2/PPD=3
        mismatch fixed in Task 4)."""
        templates_dir = pathlib.Path(__file__).resolve().parents[3] / "json_templates"
        registry = config_loader.load_class_registry()
        for mat_class, entry in registry.items():
            for tier_str, tier_entry in entry.get("tiers", {}).items():
                template_name = tier_entry.get("template")
                if template_name is None:
                    continue  # e.g. a 'templates_by_subtype' style entry
                template = json.loads((templates_dir / template_name).read_text(encoding="utf-8"))
                assert template["tier"] == int(tier_str), (
                    f"{mat_class} tier {tier_str} points at {template_name}, "
                    f"which declares tier={template['tier']}"
                )


# ---------------------------------------------------------------------------
# Drift checks: reference-only config vs. the live Phase 2 constants it mirrors
# ---------------------------------------------------------------------------

class TestReferenceOnlyConfigMatchesLiveCode:
    """sae_grader.py and association_miner.py are Phase 2 methodology files and
    are NOT wired to config (2026-11-30 decision). These tests catch drift
    between their hardcoded constants and the config files that mirror them,
    without editing either file."""

    def test_j300_bands_match_sae_grader(self):
        from analysis.association_mining.sae_grader import HT_BANDS
        cfg_bands = config_loader.load_sae_grades()["j300_ht_bands_reference_only"]["bands"]
        live = [(g, lo, hi) for g, lo, hi in HT_BANDS]
        cfg = [(g, lo, hi if hi is not None else float("inf")) for g, lo, hi in cfg_bands]
        assert live == cfg

    def test_tbn_thresholds_match_association_miner(self):
        from analysis.association_mining.association_miner import TBN_LOW_MAX, TBN_HIGH_MIN
        bands = config_loader.load_tbn_bands()
        assert bands["tbn_low_max"] == TBN_LOW_MAX
        assert bands["tbn_high_min"] == TBN_HIGH_MIN

    def test_known_pkg_types_for_scoring_match_scorer(self):
        from analysis.association_mining.scorer import _KNOWN_PKG_TYPES
        cfg = config_loader.load_package_types()["known_categories_for_scoring_reference_only"]["categories"]
        assert set(cfg) == _KNOWN_PKG_TYPES


# ---------------------------------------------------------------------------
# Missing / malformed config -> clear ConfigError
# ---------------------------------------------------------------------------

class TestConfigErrors:
    def test_missing_file_raises_clear_error(self, tmp_path):
        with pytest.raises(ConfigError, match="Missing config file"):
            config_loader.load_class_registry(tmp_path)

    def test_malformed_json_raises_clear_error(self, tmp_path):
        (tmp_path / "class_registry.json").write_text("{not valid json", encoding="utf-8")
        with pytest.raises(ConfigError, match="Malformed JSON"):
            config_loader.load_class_registry(tmp_path)

    def test_non_object_json_raises_clear_error(self, tmp_path):
        (tmp_path / "class_registry.json").write_text("[1, 2, 3]", encoding="utf-8")
        with pytest.raises(ConfigError, match="must contain a JSON object"):
            config_loader.load_class_registry(tmp_path)

    def test_class_registry_entry_missing_folder_key_raises(self, tmp_path):
        (tmp_path / "class_registry.json").write_text(
            json.dumps({"base_oil": {"tier_scheme": "integer"}}), encoding="utf-8",
        )
        with pytest.raises(ConfigError, match="folder"):
            config_loader.load_class_registry(tmp_path)

    def test_properties_entry_not_a_list_raises(self, tmp_path):
        (tmp_path / "properties.json").write_text(
            json.dumps({"base_oil": {"not": "a list"}}), encoding="utf-8",
        )
        with pytest.raises(ConfigError, match="list of property specs"):
            config_loader.load_properties(tmp_path)

    def test_properties_spec_missing_key_raises(self, tmp_path):
        (tmp_path / "properties.json").write_text(
            json.dumps({"base_oil": [{"prefix": "kv40", "tier": 1}]}), encoding="utf-8",
        )
        with pytest.raises(ConfigError, match="missing required key"):
            config_loader.load_properties(tmp_path)

    def test_elements_missing_class_raises(self, tmp_path):
        (tmp_path / "elements.json").write_text(json.dumps({}), encoding="utf-8")
        with pytest.raises(ConfigError, match="no entry"):
            config_loader.element_list("additive_package", tmp_path)

    def test_package_types_missing_keys_raises(self, tmp_path):
        (tmp_path / "package_types.json").write_text(json.dumps({"categories": []}), encoding="utf-8")
        with pytest.raises(ConfigError, match="categories.*keywords|keywords"):
            config_loader.load_package_types(tmp_path)
