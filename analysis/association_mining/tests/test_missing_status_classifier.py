import json

import pytest

from analysis.association_mining.missing_status_classifier import (
    load_rules, classify_field_path, classify_rows, RulesError,
)


class TestLoadRules:
    def test_real_rules_load(self):
        rules = load_rules()
        assert "rules" in rules and "_fallback" in rules

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(RulesError, match="Missing"):
            load_rules(tmp_path / "nope.json")

    def test_malformed_json_raises(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text("{not json", encoding="utf-8")
        with pytest.raises(RulesError, match="Malformed"):
            load_rules(p)


class TestClassifyFieldPath:
    def test_sibling_scalar_matches(self):
        rules = load_rules()
        category, explanation, rule_id = classify_field_path("treat_rate_matrix.claim", rules)
        assert rule_id == "sibling_identity_or_condition_field"
        assert category == "legitimate_metadata_no_status_required"

    def test_nested_blob_matches(self):
        rules = load_rules()
        category, explanation, rule_id = classify_field_path("published_formulations.ingredients", rules)
        assert rule_id == "nested_list_preserved_as_blob"
        assert category == "nested_list_blob_structural_no_single_status"

    def test_unknown_pattern_falls_back(self):
        rules = load_rules()
        category, explanation, rule_id = classify_field_path("totally_new_field", rules)
        assert rule_id == "_fallback"
        assert category == "actual_missing_status_issue_candidate"


class TestClassifyRows:
    def test_only_status_less_rows_are_enriched(self):
        rows = [
            {"field_path": "kv40", "status": "Reported"},
            {"field_path": "treat_rate_matrix.claim", "status": ""},
        ]
        out = classify_rows(rows)
        assert len(out) == 1
        assert out[0]["field_path"] == "treat_rate_matrix.claim"
        assert out[0]["missing_status_category"] == "legitimate_metadata_no_status_required"

    def test_nothing_dropped_everything_classified(self):
        rows = [{"field_path": "mystery_field_1", "status": ""},
                {"field_path": "mystery_field_2", "status": None}]
        out = classify_rows(rows)
        assert len(out) == 2
        assert all(r["missing_status_category"] == "actual_missing_status_issue_candidate" for r in out)
