# Scalability assessment (Corrective Task 5, 2026-12-02)

What's config-driven, what's a legitimate constant, what's a dataset-specific
regression expectation, and what was unnecessary hardcoding that's now fixed
— reviewed against the Permanent Project Requirements (support the new
dataset, a 4th class, future classes, new suppliers/properties/units/test
methods, schema versions, continuously expanding datasets, with human
intervention only for genuinely new/ambiguous situations).

## Already config-driven (Task 3, unchanged here)

- **Class registry** (`config/class_registry.json`): folder name, tier
  scheme, template per class. A 4th class needs only an entry here plus its
  template file — proven again in this task (`TestFourthClassFinishedLubricants`).
- **Wide-table property selection** (`config/properties.json`): field,
  tier, column prefix, target unit, per class.
- **Element list** (`config/elements.json`).
- **Package-type keywords, SAE grade vocabulary** (`config/package_types.json`,
  `config/sae_grades.json`).
- **Field-exception and missing-status classification rules**
  (`config/exception_classification_rules.json`,
  `config/missing_status_classification_rules.json`, new this task).

## Found and fixed this task: a real "silently skipped" gap

`wide_tables.build_all()`'s class dispatch was an `if/elif/elif` with no
`else` — a 4th class would group correctly (generic, config-driven) but
produce no row in any wide table and no explanation. Fixed: the `else`
branch now appends an explicit `no_wide_table_adapter` exception naming the
class, so the gap is visible in `extraction_exceptions.csv` and the
`products_extracted: 0` count in the log is explained, not silently
mysterious. See `TestFourthClassFinishedLubricants::test_wide_tables_reports_the_gap_instead_of_silently_skipping`.

This distinguishes the two kinds of class-support Workstream B now has:
**generic long-table support** (works for any class in `class_registry.json`
with zero code changes — `long_table.py` never branches on `material_class`)
vs. **class-specific wide-table/ML support** (needs a `build_*_features()`
adapter — acceptable to require, per the task's own wording, as long as the
gap is reported, which it now is).

## Reviewed and left as-is: legitimate technical constants

- **Unit conversion factors** (`unit_registry.CONVERSION_RULES`: e.g. 1
  g/cm³ = 1000 kg/m³) are physical constants, not scientific parameters or
  dataset-specific choices — there's nothing to configure per-dataset here,
  any more than there would be for the value of π. Left hardcoded in Python,
  same as before.
- **TBN band thresholds (70/100, `association_miner.py`) and the SAE J300
  kv100 bands (`sae_grader.py`)** are Phase-2 methodology, off-limits this
  task per the standing restriction (Section 13); mirrored in config for
  drift-checking only (`sae_grades.json`'s `j300_ht_bands_reference_only`,
  `tbn_bands.json`), not wired — see `ml-prep-phase1` Task 3's commit for
  the full reasoning. Unchanged here.

## Reviewed and left as-is: dataset-specific regression expectations

- `config/dataset_manifests/old_audited_dataset.json`'s 181/78/5/264/706
  counts and content fingerprint are deliberately dataset-specific (Task 2)
  — they protect against Pipeline B regressing on the *known* dataset, and
  are explicitly opt-in (`--check-regression`) precisely so they never
  constrain a different or new dataset.

## Candidate for future config-isation (not changed, flagged for a decision)

- **Unit string aliases** (`unit_registry._ALIASES`: spelling variants like
  `"cSt"`/`"mm2/s"`/`"mm²/s"` all meaning the same unit) are currently a
  hardcoded Python dict, unlike the conversion *factors* above. A new
  dataset using a spelling variant not yet in this dict would show up as
  `needs_conversion()` raising `UnregisteredConversionError` (flagged, not
  silently mishandled — confirmed by
  `TestUnits::test_genuinely_unsupported_unit_is_flagged_not_silently_accepted`)
  rather than crashing or guessing. Moving this list to config would let a
  new spelling be added without a code change; not done in this task
  (scope: demonstrate the gap is *reported*, not eliminate every possible
  future gap) — flagged as a candidate, your call whether it's worth doing
  before the real new dataset arrives.
- **`run_validation_coverage_report.py`'s `WIDE_TABLE_FOR_CLASS` dict** and
  **`run_data_preparation.py`'s per-class `(class, filename)` tuples** (used
  for check 4a's row reconciliation and check 2's wide-vs-long validation)
  are still a short hardcoded list of the 3 known classes. A 4th class with
  its own `build_*_features()` adapter added later would also need one line
  added to each of these two places — small, explicit, not a silent gap
  (the class would just not get those two specific validations until its
  line is added), but worth noting rather than leaving undocumented.

## Synthetic scalability tests (`tests/test_scalability.py`, 14 tests)

All built from scratch under `tmp_path`; never touches the real dataset or
the teammate's incoming one.

| Fixture | What it proves |
|---|---|
| Different product counts (1, 7, 50) | No code or config assumes a specific count; `check_product_inventory_general` passes regardless |
| Previously unseen supplier name | No supplier allowlist anywhere in the code |
| A new property, not in any template | Preserved in the long table (not dropped) *and* flagged (`undocumented_field`) |
| An additional already-supported unit spelling | Works via the existing conversion rule |
| A genuinely unsupported unit | Raises `UnregisteredConversionError` — flagged in the wide table as `_conv_unresolved=True`, not silently treated as fine |
| A deeply nested property, never seen before | Discovered generically by `long_table.py`'s walker, no code change needed |
| Duplicate product-tier records | Reported as `duplicate_product_tier`; first file kept, not silently merged/overwritten |
| An invalid JSON file | Reported as `invalid_json`; the rest of the pipeline keeps running |
| An unexpected top-level key (a stand-in for a schema version bump) | Doesn't break processing of the fields that are recognised |
| A synthetic 4th class ("finished_lubricant") | Long table supports it generically with zero code changes; wide tables correctly report the adapter gap instead of silently producing nothing |

## What a real 4th class or new dataset will actually need (documented, not built)

1. A `class_registry.json` entry (folder, tier scheme, template path(s)) —
   no code change.
2. Its `json_templates/*.json` file(s) — governed by Workstream A, not this
   workstream.
3. A `build_<class>_features()` adapter in `wide_tables.py`, wired into
   `build_all()`'s dispatch (the `else` branch now tells you this is
   missing, rather than you having to notice the row count is oddly zero).
4. If it needs wide-table-cell validation: one line each in
   `run_validation_coverage_report.py`'s `WIDE_TABLE_FOR_CLASS` and
   `run_data_preparation.py`'s per-class tuples (see "candidate for future
   config-isation" above).
5. `properties.json` entries for whatever of its fields should appear in a
   wide table — the long table already captures everything regardless.

None of this requires touching `record_key.py`, `config_loader.py`,
`long_table.py`, or any of the validation checks in `validate_outputs.py` —
those are already generic across however many classes
`class_registry.json` declares.
