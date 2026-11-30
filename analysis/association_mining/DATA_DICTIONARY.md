# Pipeline B data dictionary

Covers the outputs of `run_extraction.py` (wide tables) and `run_long_table.py`
(long table), and the one cross-cutting decision Task 4 was told to ask about:
whether to prefer `value_final`/`unit_final` over the printed value.

## `value_final` / `unit_final` / `min_final` / `max_final` / `unit_conversion` / `integration_flags`

These six keys are written by `integrate_products.py` (repo root), **not** by
anything in `analysis/association_mining/`. Per its own docstring and
CLAUDE.md:

- `value_final`, `unit_final`, `min_final`, `max_final`: the value object's
  `value`/`unit`/`min`/`max` after a **unit change only** (never an estimated
  or averaged value) — e.g. density `kg/m³` → `g/cm³`, `ppm` → `wt.%`. If the
  value and its printed unit disagree (e.g. a density whose number is outside
  a plausible g/cm³ range), `value_final` is left `null` and the disagreement
  goes into `integration_flags` instead of being silently "fixed."
- `unit_conversion`: a text note of how `value_final` was derived from the
  printed unit (e.g. `"kg/m3 -> g/cm³ (x0.001)"`), or absent if no conversion
  was needed.
- `integration_flags`: anything the conversion could not settle (unit/value
  disagreement, unconvertible unit, etc.).
- These keys are **derived, informational data**: `integrate_products.py`
  drops and re-derives all of them on every run. CLAUDE.md: *"a value object
  whose original keys change must have its `*_final` keys removed or
  re-derived (the script re-derives them on every run)."*
- `integrate_products.py --write` has **never been run on the whole
  repository** (CLAUDE.md explicitly forbids it — it would rewrite 229 files
  "deliberately not re-derived"). So `value_final` is not guaranteed to be
  present, or fresh, on every one of the 264 products. 674 files in
  `Products_json/` currently contain `value_final` (checked in Task 0); the
  other files may never have been run through it, or may have been edited
  since.

## Which value Pipeline B uses: the printed `value`, not `value_final`

**Decision (2026-11-30, confirmed with the project owner):** both the wide
tables (`bo_features.csv`, `ap_features.csv`, the planned `ac_features.csv`)
and the long table (`property_long.csv`) use the **printed** `value`/`unit`
(as written in the source document), and any unit conversion needed for the
wide tables is done by `extractor.py` itself via `unit_registry.py` — not by
reading `value_final`/`unit_final`.

Reasoning: because `integrate_products.py --write` has never been run
whole-repo, relying on `value_final` would make wide-table coverage silently
depend on *when* (or whether) each individual file was last integrated,
rather than on what's actually printed in the source document. That's the
same "don't substitute a derived field for the validated one" principle
CLAUDE.md states for `status`/`status_final` in the coverage matrix, applied
here to `value`/`value_final`.

The long table (`property_long.csv`) still **carries `value_final`, `unit_final`,
`min_final`, `max_final`, `unit_conversion`, `integration_flags` as their own
columns** (per Task 4's required column list) so they remain inspectable and
comparable against the extractor's own conversion — just not consumed as the
authoritative value.

## `property_long.csv` (long table, `long_table.py` / `run_long_table.py`)

One row per `(product, tier, field_path[, list_index])`, discovered by
walking each tier JSON's `fields` dict directly (not a hand-picked property
list), compared field-path-by-field-path against the matching
`json_templates/*.json` file. See the module docstring in `long_table.py`
for the exact walking rules; summary:

- A dict with a `status` key is a "value-object-ish" leaf: one row from its
  standard keys, plus one row per non-standard sibling key (e.g.
  `performance_claims.designation`, `sae_grades_documented.sae_grade`),
  which inherit that leaf's `status`/`source`.
- A dict without `status` is a plain nested block: recurse, dotting the path
  (`api_group_chemistry.api_group`, `elements.Ca`, `function.primary`, ...).
- A list: one row-group per entry, `list_index` = the entry's position.
  The field_path itself never embeds the index.
- A list found *inside* another list's entry (so far only
  `published_formulations.ingredients`/`.results` in the templates — no real
  product populates them, per Task 0/4) can't get a second `list_index`
  column, so it's kept as a JSON blob in `printed_text` instead of being
  flattened further. Nothing is dropped; it's just not atomised past one
  level of list nesting.
- A bare scalar with no `status` context of its own gets a row with only
  `field_path`/`list_index`/`value` set.

### Columns

| Column | Meaning |
|---|---|
| `product_key`, `material_class`, `supplier`, `product_id`, `record_id` | Identity (see `record_key.py`) |
| `tier`, `tier_label` | From the tier file's own `tier`/`tier_label` keys |
| `field_path` | Dotted path under `fields`, e.g. `elements.Ca`, `api_group_chemistry.api_group` |
| `list_index` | Position within a list field; `None`/blank if the field isn't inside a list |
| `status` | `Reported` / `Calculated` / `Missing` / `Not Applicable` / `Not Required` / etc., as printed |
| `value`, `qualifier`, `min`, `max` | Printed as-is |
| `value_kind`, `value_kind_canonical` | Printed string, and `value_kind.normalize_value_kind()`'s canonical form |
| `printed_text` | Exact printed text (or a JSON blob for a blobbed nested list — see above) |
| `unit`, `unit_canonical` | Printed string, and `unit_registry.normalize_unit()`'s canonical form |
| `value_final`, `unit_final`, `min_final`, `max_final`, `unit_conversion`, `integration_flags` | As written by `integrate_products.py`; see above — not used as the authoritative value |
| `test_temperature_c`, `method`, `basis`, `calculation_note`, `notes` | As printed |
| `source_file`, `source_page`, `source_revision_date` | From the value object's `source{}` |
| `conflict_flag`, `conflict_details` | Whether a `conflicts[]` entry matches this field (same matching rule as `extractor.py`'s `_field_conflicts`), and the matched entries as JSON |

### Field exceptions (`long_table_field_exceptions.csv`)

Per `(product, tier)` file, compares the field paths actually found in the
JSON against the field paths found in the matching `json_templates/*.json`
file (additive_component's template depends on `component_subtype`: Tier 1
→ `additive_component_all_general.json`; Tier 2 → `additive_component_vm.json`
(VM); Tier 3 → `additive_component_ppd.json` (PPD) — **not** both subtypes at
Tier 2, which Task 3's first draft of `class_registry.json` wrongly assumed;
corrected in Task 4 after reading both template files directly). Reasons:

- `undocumented_field`: present in the JSON, not in the template.
- `template_field_missing_from_json`: present in the template, not in the
  JSON (the *key itself* is absent — not merely `status: "Missing"`).
- `template_not_found`: no template resolves for this
  `(material_class, tier, component_subtype)` combination.

Running against the real 264 products (Task 4, 2026-11-30) found 613 of
these, none fixed by this task (reporting only, per the task's own rule):

- **143 base oils × Tier 1 `specific_gravity`** and **49 additive packages ×
  Tier 2 `specific_gravity`** structurally lack that key entirely (not merely
  `Missing`) — these product files predate the template adding the field.
- **21 base-oil files** carry a stray `flash_method` key on otherwise
  standard value objects (`kv40`, `density`, `api_group_chemistry.*`, ...) —
  not a template field; likely a data-entry artefact, not `method`.
- **3 Afton/Lubrizol general.json files** (additive_component, Tier 1) embed
  VM-subtype fields (`active_polymer`, `shear_stability`,
  `thickening_response`, `polymer_chemistry`,
  `dissolution_blend_temperature`, `post_shear_blend_behaviour`,
  `treat_range_by_sae_grade`) directly in the general block, even though
  their own `component_subtype` is `null` (not VM) — i.e. the general-block
  template doesn't define these fields, but the data has them anyway.

None of this is fixed here — it's surfaced for you/the teammate to review.
