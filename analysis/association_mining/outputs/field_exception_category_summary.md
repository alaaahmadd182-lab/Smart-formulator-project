# Field exception category summary (Corrective Task 1)

Total occurrences: 613  |  Unique root causes: 29

## By category
- `historical_schema_difference`: 291
- `incorrect_property_placement`: 289
- `legitimate_additional_property`: 33

## By severity
- `low`: 582
- `medium`: 31

## By resolution status
- `proposed_correction_pending`: 592
- `open_awaiting_external_confirmation`: 21

## By material class and tier
- `additive_component` tier 1: 21
- `additive_package` tier 2: 102
- `base_oil` tier 1: 340
- `base_oil` tier 2: 43
- `base_oil` tier 3: 107

## Root causes (unique issues, most occurrences first)
- **specific_gravity.reference_condition** (template_field_missing_from_json): 148 occurrence(s) across 148 product(s) -- `historical_schema_difference` / `low` / `proposed_correction_pending`
  - specific_gravity (and its reference_condition sub-key) is a template field that postdates this file's creation; the key is structurally absent, not merely Missing.
  - Action: Propose backfilling the missing key (status: Missing, value: null) into these older files for structural consistency with the current template; no value changes either way. Not required for correctness -- the pipeline already treats 'key absent' the same as 'status: Missing' -- but it would make the dataset shape uniform across authoring eras.
- **specific_gravity** (template_field_missing_from_json): 143 occurrence(s) across 143 product(s) -- `historical_schema_difference` / `low` / `proposed_correction_pending`
  - specific_gravity (and its reference_condition sub-key) is a template field that postdates this file's creation; the key is structurally absent, not merely Missing.
  - Action: Propose backfilling the missing key (status: Missing, value: null) into these older files for structural consistency with the current template; no value changes either way. Not required for correctness -- the pipeline already treats 'key absent' the same as 'status: Missing' -- but it would make the dataset shape uniform across authoring eras.
- **api_group_chemistry.api_group.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **api_group_chemistry.chemistry.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **density.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **viscosity_index.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **noack_volatility.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **pour_point.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **aromatics.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **cloud_point.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **saturates.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **sulfur.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **wax_content.flash_method** (undocumented_field): 21 occurrence(s) across 21 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **kv100.flash_method** (undocumented_field): 20 occurrence(s) across 20 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **kv40.flash_method** (undocumented_field): 20 occurrence(s) across 20 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **ccs.flash_method** (undocumented_field): 18 occurrence(s) across 18 product(s) -- `incorrect_property_placement` / `low` / `proposed_correction_pending`
  - A null 'flash_method' key is present on this value object even though it is not flash_point. Confirmed to always be null here and non-null only on flash_point in the same 21 SHELL/S_OIL/YUBASE base-oil files -- almost certainly carried over from flash_point's authoring template/snippet rather than intended for this field.
  - Action: Propose removing the stray null 'flash_method' key from these 21 files' non-flash_point fields (source-data cleanup); coordinate with the teammate before editing Products_json. No value is lost either way since it is always null.
- **density.resolution** (undocumented_field): 4 occurrence(s) across 4 product(s) -- `legitimate_additional_property` / `medium` / `proposed_correction_pending`
  - Populated free-text documenting a source-selection decision or an unresolved TDS/SDS disagreement for this field -- genuine provenance information with no corresponding template field.
  - Action: Propose adding an optional 'resolution' key to the standard value-object template schema so this provenance is formally supported, not just tolerated as an extra key. Already preserved as its own property_long.csv row today -- nothing is lost in the meantime.
- **active_polymer** (undocumented_field): 3 occurrence(s) across 3 product(s) -- `legitimate_additional_property` / `medium` / `open_awaiting_external_confirmation`
  - VM-subtype marker field added to a general block whose component_subtype is null, because the source document doesn't rule out a viscosity-modifying function for this product -- documented as an open question in the record itself (status is Missing; no value was fabricated).
  - Action: No fix needed in the data (status correctly stays Missing). Consider whether class_registry.json / the component template should support an 'unconfirmed subtype' state so this pattern has a defined home instead of living only in the general block. The underlying question ('does this product have a VM function?') needs the supplier's confirmation, not a schema change.
- **dissolution_blend_temperature** (undocumented_field): 3 occurrence(s) across 3 product(s) -- `legitimate_additional_property` / `medium` / `open_awaiting_external_confirmation`
  - VM-subtype marker field added to a general block whose component_subtype is null, because the source document doesn't rule out a viscosity-modifying function for this product -- documented as an open question in the record itself (status is Missing; no value was fabricated).
  - Action: No fix needed in the data (status correctly stays Missing). Consider whether class_registry.json / the component template should support an 'unconfirmed subtype' state so this pattern has a defined home instead of living only in the general block. The underlying question ('does this product have a VM function?') needs the supplier's confirmation, not a schema change.
- **polymer_chemistry** (undocumented_field): 3 occurrence(s) across 3 product(s) -- `legitimate_additional_property` / `medium` / `open_awaiting_external_confirmation`
  - VM-subtype marker field added to a general block whose component_subtype is null, because the source document doesn't rule out a viscosity-modifying function for this product -- documented as an open question in the record itself (status is Missing; no value was fabricated).
  - Action: No fix needed in the data (status correctly stays Missing). Consider whether class_registry.json / the component template should support an 'unconfirmed subtype' state so this pattern has a defined home instead of living only in the general block. The underlying question ('does this product have a VM function?') needs the supplier's confirmation, not a schema change.
- **post_shear_blend_behaviour** (undocumented_field): 3 occurrence(s) across 3 product(s) -- `legitimate_additional_property` / `medium` / `open_awaiting_external_confirmation`
  - VM-subtype marker field added to a general block whose component_subtype is null, because the source document doesn't rule out a viscosity-modifying function for this product -- documented as an open question in the record itself (status is Missing; no value was fabricated).
  - Action: No fix needed in the data (status correctly stays Missing). Consider whether class_registry.json / the component template should support an 'unconfirmed subtype' state so this pattern has a defined home instead of living only in the general block. The underlying question ('does this product have a VM function?') needs the supplier's confirmation, not a schema change.
- **shear_stability** (undocumented_field): 3 occurrence(s) across 3 product(s) -- `legitimate_additional_property` / `medium` / `open_awaiting_external_confirmation`
  - VM-subtype marker field added to a general block whose component_subtype is null, because the source document doesn't rule out a viscosity-modifying function for this product -- documented as an open question in the record itself (status is Missing; no value was fabricated).
  - Action: No fix needed in the data (status correctly stays Missing). Consider whether class_registry.json / the component template should support an 'unconfirmed subtype' state so this pattern has a defined home instead of living only in the general block. The underlying question ('does this product have a VM function?') needs the supplier's confirmation, not a schema change.
- **thickening_response** (undocumented_field): 3 occurrence(s) across 3 product(s) -- `legitimate_additional_property` / `medium` / `open_awaiting_external_confirmation`
  - VM-subtype marker field added to a general block whose component_subtype is null, because the source document doesn't rule out a viscosity-modifying function for this product -- documented as an open question in the record itself (status is Missing; no value was fabricated).
  - Action: No fix needed in the data (status correctly stays Missing). Consider whether class_registry.json / the component template should support an 'unconfirmed subtype' state so this pattern has a defined home instead of living only in the general block. The underlying question ('does this product have a VM function?') needs the supplier's confirmation, not a schema change.
- **treat_range_by_sae_grade** (undocumented_field): 3 occurrence(s) across 3 product(s) -- `legitimate_additional_property` / `medium` / `open_awaiting_external_confirmation`
  - VM-subtype marker field added to a general block whose component_subtype is null, because the source document doesn't rule out a viscosity-modifying function for this product -- documented as an open question in the record itself (status is Missing; no value was fabricated).
  - Action: No fix needed in the data (status correctly stays Missing). Consider whether class_registry.json / the component template should support an 'unconfirmed subtype' state so this pattern has a defined home instead of living only in the general block. The underlying question ('does this product have a VM function?') needs the supplier's confirmation, not a schema change.
- **kv100.resolution** (undocumented_field): 2 occurrence(s) across 2 product(s) -- `legitimate_additional_property` / `medium` / `proposed_correction_pending`
  - Populated free-text documenting a source-selection decision or an unresolved TDS/SDS disagreement for this field -- genuine provenance information with no corresponding template field.
  - Action: Propose adding an optional 'resolution' key to the standard value-object template schema so this provenance is formally supported, not just tolerated as an extra key. Already preserved as its own property_long.csv row today -- nothing is lost in the meantime.
- **sulfur.resolution** (undocumented_field): 2 occurrence(s) across 2 product(s) -- `legitimate_additional_property` / `medium` / `proposed_correction_pending`
  - Populated free-text documenting a source-selection decision or an unresolved TDS/SDS disagreement for this field -- genuine provenance information with no corresponding template field.
  - Action: Propose adding an optional 'resolution' key to the standard value-object template schema so this provenance is formally supported, not just tolerated as an extra key. Already preserved as its own property_long.csv row today -- nothing is lost in the meantime.
- **viscosity_index.qualifier_previous** (undocumented_field): 2 occurrence(s) across 2 product(s) -- `legitimate_additional_property` / `low` / `proposed_correction_pending`
  - Holds the field's qualifier value before a later correction -- an audit trail, not noise.
  - Action: Propose a general 'prior value' audit mechanism in the template (or formalise qualifier_previous itself) so this history has a defined home.
- **kv40.resolution** (undocumented_field): 1 occurrence(s) across 1 product(s) -- `legitimate_additional_property` / `medium` / `proposed_correction_pending`
  - Populated free-text documenting a source-selection decision or an unresolved TDS/SDS disagreement for this field -- genuine provenance information with no corresponding template field.
  - Action: Propose adding an optional 'resolution' key to the standard value-object template schema so this provenance is formally supported, not just tolerated as an extra key. Already preserved as its own property_long.csv row today -- nothing is lost in the meantime.
- **flash_point.resolution** (undocumented_field): 1 occurrence(s) across 1 product(s) -- `legitimate_additional_property` / `medium` / `proposed_correction_pending`
  - Populated free-text documenting a source-selection decision or an unresolved TDS/SDS disagreement for this field -- genuine provenance information with no corresponding template field.
  - Action: Propose adding an optional 'resolution' key to the standard value-object template schema so this provenance is formally supported, not just tolerated as an extra key. Already preserved as its own property_long.csv row today -- nothing is lost in the meantime.

