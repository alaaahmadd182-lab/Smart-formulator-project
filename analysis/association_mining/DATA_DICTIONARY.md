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

**Re-verified against the actual dataset (Corrective Task 3.4, 2026-12-02):**
this policy is unchanged. What's new since Task 4: `check_long_table_roundtrip()`
(`validate_outputs.py`) now checks **all six** of these integration keys
round-trip exactly from the source JSON into `property_long.csv` (previously
it only checked `value`/`status`/`unit`/`source`) — confirmed 0 mismatches on
the real 264 products. This closes the "missing or inconsistent integration
fields cannot silently introduce errors" requirement two ways: (1) they are
never read as the authoritative value in the first place (unchanged
decision above), and (2) they are now verified, not just carried, in the
long table, so a bug that corrupted them in transit would be caught. One
real defect was found and fixed in the process: `integration_flags` (a list)
was being written to CSV as Python's `str(list)` repr (`"['x']"`, single
quotes — not valid JSON) instead of `json.dumps(...)`; fixed in
`long_table.py` so a consumer parsing that column as JSON doesn't fail.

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

## Wide tables (`bo_features.csv`, `ap_features.csv`, `ac_features.csv`, `wide_tables.py`, Task 5)

`wide_tables.py` supersedes `extractor.py`'s `extract_base_oil()` /
`extract_additive_package()` as the source of `bo_features.csv` /
`ap_features.csv`, and adds `ac_features.csv` (additive_component) for the
first time. `extractor.py` itself is untouched and still tested — it's just
no longer wired into `run_extraction.py`.

Every property's `(prefix, tier, field_path, kind, target_unit)` comes from
`config/properties.json` (Task 3). For `"text"` and `"value_object"` kinds,
one generic function per kind produces the columns — this is what replaces
the old one-call-per-field code. A few fields (`"list"` and
`"restriction_block"` kinds: SAE grades, performance claims,
`treat_rate_matrix`, ccs/mrv, the two restriction blocks) still have their
own field-shape-specific summarisation code, because "how many Reported SAE
grades" isn't a generic value-object concept — but which field/tier each
one reads is still named in `properties.json`, not hardcoded.

**Column compatibility**: every column `extractor.py` produces keeps the
exact same name and value for the exact same input, verified by
`tests/test_wide_tables.py::TestMatchesExtractorOnRealData` running both
over the real 264 products and diffing every column — except
`specific_gravity*` for base oils (see the fix below, a deliberate value
change). New columns are additive only: for every `text`/`value_object`
property, `<prop>_status`, `<prop>_method`, `<prop>_temp_c`,
`<prop>_source_file`, `<prop>_source_page`. No existing column was renamed
or removed (checked by diffing the CSV header before/after this task).

**Fixes/additions made** (per the task's own list):
- **base-oil `specific_gravity` fix**: `extractor.py` read it from Tier 2,
  where the template never puts it (confirmed in Task 0) — 0/181 covered.
  `wide_tables.py` reads it from Tier 1 per `json_templates/`: now 87/181
  `Reported`.
- **`ccs`/`mrv`** (base oil): full detail is a new long-format table,
  `bo_low_temp.csv` (one row per measurement, with its own
  `test_temperature_c`; 392 rows for the real data: 49 products have CCS
  data, 7 have MRV). The wide table only gets `ccs_count`/`mrv_count` —
  a count of `Reported`/`Calculated` entries, which is lossless (no
  measurement is collapsed into a possibly-misleading single number) and
  is what's documented here.
- **`cloud_point`, `wax_content`** (base oil, Tier 3): now have columns
  (all `Missing` on the real data today, matching Task 0's finding — the
  columns exist regardless of current coverage, per the task's permanent
  rule to keep every property even at 0%).
- **`kv40`, `specific_gravity`** (additive package, Tier 2): now extracted
  (45/78 and 29/78 `Reported` respectively).
- **`permitted_base_oils_restrictions`, `route_selector_restrictions`**
  (additive package, Tier 1): added **as text** — a semicolon-joined
  `key=v1,v2,...` string of each non-empty list sub-field (e.g.
  `permitted_api_groups=Group II,Group III`), plus a `_status` column. Not
  parsed into structured columns, per the task's "as text" instruction.

**Known gap, not fixed in Task 5**: `required_co_components` and
`published_formulations` (additive package, Tier 1) are still not in any
wide table — only the restriction fields were in Task 5's explicit list.
Both are genuinely long-format data (each entry nests its own value object
or, for `published_formulations`, further lists), available today only via
`property_long.csv`.

**Properties.json correction found while building this** (Task 5): Task 3's
first draft listed `additive_component` Tier 2/VM's `active_polymer`,
`shear_stability` and `thickening_response` as flat `"value_object"`
fields. Reading the VM template and the 2 real VM component files shows
`active_polymer` is actually a nested object
(`wt_pct`/`carrier_identity`/`carrier_share_wt_pct`), and
`shear_stability`/`thickening_response` are each a **list** of entries with
their own nested value object — none of which fit the generic
text/value_object extractors. Rather than extract them wrong, they were
removed from `properties.json` (`ac_features.csv` currently covers Tier 1
general-block fields only); they need their own nested/list-aware config
entries in a future task. `chemical_family` was also corrected from
`"value_object"` to `"text"` (it's a classification string, e.g. a polymer
family name, not a number).

**Downstream pipeline**: `run_pipeline.py` (steps 4→6→7→8→9→10) was re-run
against the rebuilt tables end to end and completes successfully (all 6
steps `OK`, `run_pipeline.py --check` confirms every expected output file
exists). Its outputs were not inspected for correctness or changed — per
the task's instruction, only that the pipeline still runs was checked.

**Before/after column counts** (real data, Task 5):

| Table | Columns before | Columns after |
|---|---|---|
| `bo_features.csv` | 96 | 194 |
| `ap_features.csv` | 116 | 229 |
| `ac_features.csv` | (did not exist) | 126 |
| `treat_rate.csv` | 11 | 13 |
| `bo_low_temp.csv` | (did not exist) | 11 |

## Validation (`validate_outputs.py` / `run_validate.py`, Task 6)

`run_validate.py` writes `outputs/validation_report.md` from four checks,
each written independently of the extraction code it's checking (so a
shared bug can't hide a mismatch from itself):

1. **Long-table round trip**: every row in `property_long.csv` is
   re-resolved directly against its originating JSON file, using a
   separate, simpler path-walker (`validate_outputs._resolve_json_node`),
   not `long_table.py`'s own `_walk_rows`/`_walk_paths`. value/status/unit/
   source must match exactly.
2. **Wide table vs. long table**: every text/value_object cell in the wide
   tables is checked against the matching long-table row, applying the
   same `value_kind` encoding the wide table itself uses (so a bound
   value's null point is the *expected* outcome there, not a mismatch).
   `"list"`/`"restriction_block"` kind properties aren't covered by this
   automated check (their wide-table columns are summaries, not a 1:1 value
   mapping) — a documented scope limit, not a gap that was silently
   ignored.
3. **Status counts**: per `(material_class, tier, top-level field)`, the
   long table's status tally is compared against a direct, independently
   written count straight from `Products_json` (deliberately scoped to
   top-level fields only, to keep that second count simple and genuinely
   separate from `long_table.py`'s walker).
4. **Product counts** — split into two deliberately separate mechanisms
   (Corrective Task 2, 2026-12-02; see below): a dataset-size-agnostic
   general check, and a dataset-specific regression check against the known
   264-product dataset.

### General vs. regression product-count validation (Corrective Task 2)

The original Task 6 `check_product_counts()` hardcoded `KNOWN_TOTAL = 264`
and `{base_oil: 181, additive_package: 78, additive_component: 5}` directly
in the check — so it would fail on any future dataset with a different
product count, even a perfectly valid one. That's now two separate
functions:

- **`check_product_inventory_general(products_root, class_row_counts=None)`**
  — assumes nothing about product count. It:
  - accounts for every `*.json` file under `products_root` exactly once
    (grouped into a product, or named in a `group_by_product()` exception
    — never neither, which would be silent data loss, and never both);
  - reports every grouping exception by reason (unknown class folder, bad
    path depth, invalid JSON, missing/non-integer tier, duplicate
    product-tier) as an **informational** finding — present, not hidden,
    but not itself a failure, since a dataset can legitimately contain a
    handful of such files;
  - flags any *grouped* class that isn't in `class_registry.json` (should
    be impossible, since ungrouped unknown classes are already caught as
    an exception — this is a second, defensive check);
  - cross-checks `group_by_product()`'s per-class and total counts against
    `build_coverage_matrix.py`'s own, separately-written traversal of the
    *same* folder — this is the independent check the task asked for:
    neither tool's count is used as the other's "expected" value, so a bug
    in `record_key.py` that incorrectly skips a product would show up as a
    disagreement with `build_coverage_matrix.py`, not get rubber-stamped by
    comparing the extractor to itself;
  - optionally (pass `class_row_counts`, e.g. `{"base_oil": len(bo_rows)}`)
    reconciles the wide-table row counts against the number of grouped
    products that actually have a Tier 1 file (the one tier every class
    needs before it produces a row) — a product correctly excluded for
    lacking Tier 1 is not a mismatch; an unexplained row-count difference
    is.
  - This check passes on a 3-product synthetic tree exactly as it does on
    the real 264-product one (`tests/test_validate_outputs.py::TestProductInventoryGeneral`)
    — size-independence is asserted, not just assumed.

- **`check_old_dataset_regression(products_root, manifest_path=None)`** —
  dataset-*specific*. Loads
  `config/dataset_manifests/old_audited_dataset.json`: the known dataset's
  expected per-class counts, total, source-file count, the git commit it
  was recorded at, and a content fingerprint
  (`dataset_fingerprint()` — sha256 over every file's relative path +
  content hash, sha256'd again; a Workstream-B-specific fingerprint,
  independent of `tools/mandatory_properties/build_eligibility.py`'s own
  `snapshot_sha256()`, which exists for a different purpose — CRLF-checkout
  -exact eligibility tracking). If the fingerprint no longer matches, that's
  reported as **informational** (`Products_json` itself changed since the
  manifest was recorded — a fact to investigate, e.g. "did the teammate's
  ingestion workstream touch this old dataset, or did Pipeline B code
  change something it shouldn't"), kept separate from any count mismatch,
  which is reported as a **failure** (Pipeline B regressed on data that, as
  far as the fingerprint shows, hasn't changed).

Both checks run in `run_validate.py` as 4a/4b; the overall report's
PASS/FAIL only responds to `severity: "fail"` entries — an `"info"` entry
(an expected exception, a changed fingerprint) is visible in the report but
doesn't flip the result.

**Adding a new dataset manifest**: for a *different* known dataset you want
regression-protected (not the one at `config/dataset_manifests/old_audited_dataset.json`),
add a new file in that directory with the same shape (`dataset_id`,
`expected_counts`, `expected_total_products`, `expected_source_file_count`,
`fingerprint` from `validate_outputs.dataset_fingerprint()`, and the commit/date
it was recorded at) and pass its path to `check_old_dataset_regression(root, manifest_path=...)`.
The general check needs no changes for this — it was never coupled to any
specific dataset's size.

All four were sanity-checked by deliberately injecting a wrong value/status
into a copy of `property_long.csv` and confirming the relevant check
reports it — so a clean run isn't just the checks vacuously passing.

**Result on the real 264 products (2026-11-30): all four PASS, zero
mismatches.** See `outputs/validation_report.md` for the full report.
Nothing was changed in `Products_json` or any generated CSV to make this
pass — per the task's rule, a mismatch would have been reported, not
fixed.

## Code step numbers vs. the master roadmap (Task 7)

The code labels its own stages `Step N` in each module's docstring
(`"Step 8 — SAE J300 grade mapping..."`, etc.). No master-roadmap document
(the "steps 0 to 12" the task asked to map these onto) exists anywhere in
this repository — I searched `README.md`, every `*.md` file, and the
memory notes from earlier Part B sessions, and found only this
module-internal numbering and Part A's separate `Task N` numbering (data
policy tasks in `CLAUDE.md`/`docs/data_policy_mandatory_review/`, unrelated
to these `Step N` labels). Rather than guess which master-roadmap step each
code step corresponds to, the right-hand column below is a **TODO for the
teammate** — only they (or whoever holds the roadmap) can fill it in.

| Code step | Module(s) | What it does | Master roadmap step |
|---|---|---|---|
| 4 | `extractor.py` (superseded), `wide_tables.py`, `long_table.py`, `run_extraction.py`, `run_long_table.py`, `validate_outputs.py`, `run_validate.py` | Extract `Products_json` into structured CSV tables (wide + long format) and validate them | **TODO** |
| 5 | `eda.py` | Exploratory data analysis | **TODO** |
| 6 | `feature_engineer.py`, `run_feature_engineering.py` | Feature engineering transforms (unit normalisation, package-type canonicalisation, derived ratios) | **TODO** |
| 7 | `similarity.py`, `run_similarity.py` | Pairwise cosine similarity + k-means clustering | **TODO** |
| 8 | `sae_grader.py`, `run_compatibility.py` | SAE J300 grade mapping + base-oil/package compatibility pairing | **TODO** |
| 9 | `scorer.py`, `run_ranking.py` | Formulation candidate scoring and ranking | **TODO** |
| 10 | `association_miner.py`, `run_association.py` | Directed association rule mining | **TODO** |
| 11 | `run_pipeline.py` | End-to-end runner for steps 4→6→7→8→9→10 | **TODO** |

There is no code step 3 in `analysis/association_mining/` — `record_key.py`,
`value_kind.py`, `unit_registry.py`, `sae_normalizer.py` and
`config_loader.py` are utility modules supporting step 4, not steps of
their own. If the master roadmap's step 3 is something upstream of this
module (e.g. Part A's JSON database itself), that's also a question for
whoever holds the roadmap, not something inferable from this code.

## Corrective Task 3 outputs (2026-12-02): strengthened source-to-table validation

- **3.1 Long-table round trip, strengthened**: `check_long_table_roundtrip()`
  now checks every standard value-object key (previously only
  `value`/`status`/`unit`/`source`), plus the derived `value_kind_canonical`/
  `unit_canonical` columns against their canonicalisation functions. Found
  and fixed one real defect: `integration_flags` was written as Python's
  `str(list)` repr, not JSON (see above). 0 mismatches on the real data
  after the fix.
- **3.2 Field-level validation coverage report**
  (`run_validation_coverage_report.py` → `outputs/validation_coverage_report.{csv,md}`):
  for every property in `config/properties.json`, reports whether its
  wide-table column(s) actually exist (a missing expected column is
  reported, never silently skipped) and whether `check_wide_matches_long()`
  can validate it at all. Real result: 37/46 properties `validated`; 9
  `present_but_unverified` (the `list`/`restriction_block` kind properties —
  SAE grades, performance claims, treat_rate_matrix, ccs/mrv, the two
  restriction blocks, required_co_components, published_formulations —
  already documented as out of that check's scope in the Task 6 section
  above); 0 `missing_expected_column`.
- **3.3 Missing-status assessment** (`missing_status_classifier.py`,
  `run_assess_missing_status.py` → `outputs/missing_status_register.csv`,
  `outputs/missing_status_assessment.md`): classified all 1,308 status-less
  `property_long.csv` rows via `config/missing_status_classification_rules.json`.
  Result: 1,152 `legitimate_metadata_no_status_required` (identity/condition
  scalars — e.g. `treat_rate_matrix.claim`, `mrv.test_temperature_c`,
  `required_co_components.role` — that sit alongside a nested value object
  whose own status already covers the measurement; verified against
  `json_templates/` for every one of the 44 distinct field_paths involved)
  and 156 `nested_list_blob_structural_no_single_status` (`published_formulations.ingredients`/`.results`,
  the documented list-in-list blob case). **0 fell to `actual_missing_status_issue_candidate`**
  — every status-less row on the real data was investigated and explained,
  none left as an unresolved "maybe a bug."
- **3.4 Original vs. final values**: re-verified, see above — policy
  unchanged, validation strengthened.

None of this required touching `Products_json/` or `json_templates/`.

## Corrective Task 4 (2026-12-02): `run_data_preparation.py`, the approved automatic entry point

`run_pipeline.py` chains steps 4→6→7→8→9→10 with no validation gate in
between — the review correctly flagged this as unsafe to run
automatically. **New, separate** script: `run_data_preparation.py`. It
runs exactly: input discovery/schema checks → long-table generation → wide
tables + supporting tables → **source-to-output validation (the critical
gate)** → quality/exception reports — and nothing past that. It does not
import or call `run_feature_engineering.py`, `run_similarity.py`,
`run_compatibility.py`, `run_ranking.py`, or `run_association.py` at all;
`run_pipeline.py` is untouched and still available (unmodified, its own
tests still pass) for the full experimental chain, run manually.

**Staging and promotion**: every stage writes to a temporary directory,
never directly to `--output`. All validation runs against the staging
outputs. Only if every check's `"fail"`-severity findings are empty does
the script copy staging over `--output` ("promotion"); a failed run leaves
`--output` byte-for-byte untouched (verified by a test that pre-seeds
`--output` with a sentinel file, forces a validation failure, and asserts
the sentinel survives unchanged) and prints the staging directory's path
for inspection, exiting 1.

**Check 4b (dataset regression) is opt-in, not automatic**: it's gated
behind `--check-regression`, off by default. Running it unconditionally
would have wrongly blocked promoting any dataset that isn't the specific
264-product one the default manifest describes — exactly the kind of
"hardcoded assumption" the Permanent Requirements section asks to avoid.
Pass `--check-regression` when specifically re-running the known old
dataset for Pipeline-B-regression protection (see Corrective Task 2
above); a brand-new or differently-sized dataset runs through checks
1/2/3/4a only.

Reproducible commands:
```
python analysis/association_mining/run_data_preparation.py
python analysis/association_mining/run_data_preparation.py --check-regression   # re-running the known old dataset
python analysis/association_mining/run_data_preparation.py --json-input <new> --output <dir>  # a different dataset
```
Exit codes: `0` validated and promoted, `1` a critical check failed
(nothing promoted), `2` a stage crashed before validation could run (e.g.
input directory not found).
