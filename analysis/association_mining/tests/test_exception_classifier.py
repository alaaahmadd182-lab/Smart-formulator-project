import json
import pathlib

import pytest

from analysis.association_mining.long_table import FieldException
from analysis.association_mining.exception_classifier import (
    load_rules, classify_one, classify_exceptions, group_by_root_cause,
    RulesError, _sample_evidence,
)


class TestLoadRules:
    def test_real_rules_load(self):
        rules = load_rules()
        assert "rules" in rules and "_fallback" in rules
        assert len(rules["rules"]) >= 5

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(RulesError, match="Missing"):
            load_rules(tmp_path / "nope.json")

    def test_malformed_json_raises(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text("{not json", encoding="utf-8")
        with pytest.raises(RulesError, match="Malformed"):
            load_rules(p)

    def test_missing_required_keys_raises(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text(json.dumps({"rules": []}), encoding="utf-8")
        with pytest.raises(RulesError, match="_fallback"):
            load_rules(p)


class TestClassifyOne:
    def test_flash_method_stray_matches(self):
        rules = load_rules()
        exc = FieldException(file="x.json", product_key="base_oil::Sup/P1", tier=1,
                             reason="undocumented_field", field_path="kv40.flash_method", details="")
        rule, rule_id = classify_one(exc, "base_oil", rules)
        assert rule_id == "flash_method_stray_on_non_flash_point_field"
        assert rule["category"] == "incorrect_property_placement"

    def test_flash_point_flash_method_does_not_match_stray_rule(self):
        rules = load_rules()
        exc = FieldException(file="x.json", product_key="base_oil::Sup/P1", tier=2,
                             reason="undocumented_field", field_path="flash_point.flash_method", details="")
        rule, rule_id = classify_one(exc, "base_oil", rules)
        assert rule_id == "flash_point_flash_method_is_templated"

    def test_resolution_matches(self):
        rules = load_rules()
        exc = FieldException(file="x.json", product_key="base_oil::Sup/P1", tier=1,
                             reason="undocumented_field", field_path="density.resolution", details="")
        rule, rule_id = classify_one(exc, "base_oil", rules)
        assert rule_id == "resolution_is_source_selection_provenance"
        assert rule["category"] == "legitimate_additional_property"

    def test_additive_component_vm_marker_requires_matching_class(self):
        rules = load_rules()
        exc = FieldException(file="x.json", product_key="additive_component::Sup/P1", tier=1,
                             reason="undocumented_field", field_path="active_polymer", details="")
        rule, rule_id = classify_one(exc, "additive_component", rules)
        assert rule_id == "additive_component_vm_markers_pending_subtype_confirmation"
        assert rule["resolution_status"] == "open_awaiting_external_confirmation"

    def test_same_field_path_wrong_class_falls_through_to_fallback(self):
        rules = load_rules()
        exc = FieldException(file="x.json", product_key="base_oil::Sup/P1", tier=1,
                             reason="undocumented_field", field_path="active_polymer", details="")
        rule, rule_id = classify_one(exc, "base_oil", rules)
        assert rule_id == "_fallback"

    def test_specific_gravity_missing_matches(self):
        rules = load_rules()
        exc = FieldException(file="x.json", product_key="base_oil::Sup/P1", tier=1,
                             reason="template_field_missing_from_json", field_path="specific_gravity", details="")
        rule, rule_id = classify_one(exc, "base_oil", rules)
        assert rule_id == "specific_gravity_predates_template_field"
        assert rule["category"] == "historical_schema_difference"

    def test_genuinely_unknown_pattern_falls_back(self):
        rules = load_rules()
        exc = FieldException(file="x.json", product_key="base_oil::Sup/P1", tier=1,
                             reason="undocumented_field", field_path="brand_new_mystery_field", details="")
        rule, rule_id = classify_one(exc, "base_oil", rules)
        assert rule_id == "_fallback"
        assert rule["category"] == "other_unresolved"
        assert rule["resolution_status"] == "needs_manual_review"


class TestSampleEvidence:
    def test_reads_populated_value(self, tmp_path):
        f = tmp_path / "x.json"
        f.write_text(json.dumps({"fields": {"density": {"resolution": "hello"}}}), encoding="utf-8")
        assert "hello" in _sample_evidence(str(f), "density.resolution")

    def test_absent_field_reported_as_absent(self, tmp_path):
        f = tmp_path / "x.json"
        f.write_text(json.dumps({"fields": {}}), encoding="utf-8")
        assert "absent" in _sample_evidence(str(f), "specific_gravity")

    def test_unreadable_file_reported_not_raised(self, tmp_path):
        result = _sample_evidence(str(tmp_path / "does_not_exist.json"), "kv40")
        assert "could not read" in result


class TestClassifyExceptions:
    def test_enriches_product_identity_from_product_key(self, tmp_path):
        f = tmp_path / "x.json"
        f.write_text(json.dumps({"fields": {"density": {"resolution": "note"}}}), encoding="utf-8")
        exc = FieldException(file=str(f), product_key="base_oil::ACME/PRODUCT_1", tier=1,
                             reason="undocumented_field", field_path="density.resolution", details="")
        classified = classify_exceptions([exc])
        assert len(classified) == 1
        c = classified[0]
        assert c.material_class == "base_oil"
        assert c.supplier == "ACME"
        assert c.product_id == "PRODUCT_1"
        assert c.property_name == "density"
        assert c.category == "legitimate_additional_property"

    def test_nothing_is_dropped(self):
        exceptions = [
            FieldException(file="x.json", product_key="base_oil::Sup/P1", tier=1,
                           reason="undocumented_field", field_path="totally_unknown", details=""),
        ]
        classified = classify_exceptions(exceptions)
        assert len(classified) == 1
        assert classified[0].category == "other_unresolved"


class TestGroupByRootCause:
    def test_groups_preserve_occurrence_and_product_counts(self, tmp_path):
        f = tmp_path / "x.json"
        f.write_text(json.dumps({"fields": {}}), encoding="utf-8")
        exceptions = [
            FieldException(file=str(f), product_key=f"base_oil::Sup/P{i}", tier=1,
                           reason="undocumented_field", field_path="density.resolution", details="")
            for i in range(3)
        ]
        classified = classify_exceptions(exceptions)
        groups = group_by_root_cause(classified)
        assert len(groups) == 1
        assert groups[0]["occurrence_count"] == 3
        assert groups[0]["unique_products"] == 3

    def test_distinguishes_occurrences_from_unique_products(self, tmp_path):
        """Same product, same field_path, twice (e.g. two tiers) -> 2 occurrences, 1 unique product."""
        f = tmp_path / "x.json"
        f.write_text(json.dumps({"fields": {}}), encoding="utf-8")
        exceptions = [
            FieldException(file=str(f), product_key="base_oil::Sup/P1", tier=t,
                           reason="undocumented_field", field_path="density.resolution", details="")
            for t in (1, 2)
        ]
        classified = classify_exceptions(exceptions)
        groups = group_by_root_cause(classified)
        assert groups[0]["occurrence_count"] == 2
        assert groups[0]["unique_products"] == 1
