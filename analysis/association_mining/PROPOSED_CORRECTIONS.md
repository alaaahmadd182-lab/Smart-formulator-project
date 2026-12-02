# Proposed source JSON / template corrections (for coordination with the teammate)

Written by Workstream B (association mining) for the Workstream A teammate who
owns `Products_json/` and `json_templates/`. **Nothing in this document has
been applied** — these are proposals only; Workstream B does not edit
`Products_json/` or `json_templates/` directly. Evidence and reasoning behind
each item is in `outputs/field_exception_register.csv` (613 rows, one per
occurrence) and `outputs/field_exception_rootcause_summary.csv` (29 unique
root causes). Nothing listed here has blocked Workstream B's own pipeline —
every one of these fields is already preserved in `outputs/property_long.csv`
today; these are proposals to make the *source* shape and the *template*
match, not fixes for data loss.

## 1. Stray null `flash_method` key on unrelated fields (21 base-oil products)

**Affected products:** `SHELL_RISELLA_X_415/420/430`, `S_OIL_ARAMCO_ULTRA_8`,
`S_OIL_PREMIUM_P_20/31/480/8/96`, `S_OIL_SUPER_S_31/8/96`,
`S_OIL_ULTRA_S_2/3/4/6/8`, `YUBASE_3/4/5/6`.

**Finding:** `flash_method` is a legitimate, templated field on `flash_point`
(cup type — e.g. `"COC"` — confirmed printed in the source document, e.g.
`SHELL_RISELLA_X_415`'s `flash_point.printed_text`: `"200 °C, COC"`). In
these 21 files only, the same key (always `null`) also appears on every
other value object in the same tier file: `kv40`, `kv100`, `density`,
`viscosity_index`, `api_group_chemistry.api_group`,
`api_group_chemistry.chemistry`, `noack_volatility`, `pour_point`,
`aromatics`, `cloud_point`, `saturates`, `sulfur`, `wax_content`, `ccs`.

**Why this looks like an artifact, not data:** the key is non-null *only* on
`flash_point` in every one of these files, and always `null` everywhere
else — consistent with `flash_method` having been added via a per-file (not
per-field) template or snippet during authoring, rather than being specific
to each field.

**Proposed correction:** remove the stray `"flash_method": null` key from
every non-`flash_point` field in these 21 files. No value changes — the key
is always `null` where it doesn't belong, so nothing is lost either way.

**Severity:** low (289 occurrences, zero information content).

## 2. `resolution` and `qualifier_previous` have no template field (10 + 2 occurrences)

**Affected products:** `RICHFUL_RF6077`, `RICHFUL_RF6088F`,
`ARAMCO_LUBEREF_DURA_BS150_YANBU`, `ERGON_HYGOLD_L750`, `NYNAS_NS_3`,
`ERGON_HYGOLD_5000BS`, `ERGON_HYGOLD_P70N`.

**Finding:** `resolution` holds real, populated free text documenting a
source-selection decision (per the project's Rule 2) or — in one case
(`ARAMCO_LUBEREF_DURA_BS150_YANBU.sulfur`) — an explicitly **unresolved**
TDS/SDS disagreement that "the rules cannot pick between" and that needs
confirming with the supplier. `qualifier_previous` (on
`ERGON_HYGOLD_5000BS`/`ERGON_HYGOLD_P70N`'s `viscosity_index`) holds a prior
qualifier value (`"minimum"`) from before a later correction.

**Why this matters:** this is genuine audit-trail/provenance information
with real content, not noise — and it currently has no defined home in the
template, so any tool that isn't aware of it (unlike this pipeline, which
preserves it as its own row) could silently drop it.

**Proposed correction:** add `resolution` (free text, optional) as an
approved key on the standard value-object schema, and consider a general
mechanism for `qualifier_previous`-style prior-value audit trails rather
than a one-off key.

**Flag for your attention specifically:** `ARAMCO_LUBEREF_DURA_BS150_YANBU`'s
`sulfur.resolution` documents a live, unresolved 10,000x unit disagreement
between two source documents (`DL2-13944.pdf` prints `1.3 ppm`,
`DL2-12173.pdf` prints `Max WT% 1.3`) that your source-selection rules
couldn't resolve. This needs your/Aramco's attention independent of any
schema change.

**Severity:** medium (real content; the unresolved sulfur case specifically
warrants a data-quality follow-up, not just a schema change).

## 3. Additive-component general-block fields pending subtype confirmation (21 occurrences, 3 products)

**Affected products:** `AFTON_HITEC_12250`, `AFTON_HITEC_8767B`,
`LUBRIZOL_CV6320` — all `component_subtype: null` ("booster" products, not
tagged VM or PPD).

**Finding:** each of these records' general block includes
`active_polymer`, `dissolution_blend_temperature`, `polymer_chemistry`,
`post_shear_blend_behaviour`, `shear_stability`, `thickening_response` and
`treat_range_by_sae_grade` — all VM-subtype fields, all `status: "Missing"`,
`value: null`. The records' own `open_questions`/notes explain why: the
source document describes the product as a "booster package" but doesn't
state it has *no* viscosity-modifying function, so the preparer didn't rule
out VM behaviour and left these fields for future confirmation (verbatim,
e.g. `AFTON_HITEC_12250`: *"Missing pending confirmation of the product's
specific function... Confirm with Afton."*).

**This is exactly what the corrective review asked us to flag rather than
discard** — no value was fabricated (every field is correctly `Missing`),
but the fields themselves carry a real, open classification question.

**Proposed correction:** none to the data itself — the `Missing` status is
correct. Worth considering whether `class_registry.json` /
`additive_component_all_general.json` should support an explicit
"unconfirmed subtype" state, so this pattern has a defined home instead of
living only as extra keys in the general block. The underlying question
("does this product have a VM function?") needs your/the supplier's
confirmation, not a schema change — flagging here only so the open question
doesn't get lost.

**Severity:** medium (an open classification question, not a data defect).

## 4. `specific_gravity` / `specific_gravity.reference_condition` predate some files (291 occurrences)

**Affected:** 143 base oils (Tier 1) + 49 additive packages are missing the
literal `specific_gravity` key; 148 base oils are additionally missing its
`reference_condition` sub-key (a handful have the key but not the
sub-key).

**Finding:** `specific_gravity` is a template field — the key is
*structurally absent* in these files, not merely `status: "Missing"`,
consistent with the template having added this field after these files were
created (already reported as a finding in Workstream B's Task 0/4).

**Proposed correction:** for structural consistency, consider backfilling
the missing key (`status: "Missing"`, `value: null`) into these older
files, matching the current template shape. Not required for correctness —
Workstream B's pipeline already treats "key absent" the same as
`status: "Missing"` — but it would make the dataset shape uniform across
authoring eras, which may matter for other tools.

**Severity:** low (291 occurrences, no information lost either way).

---

## Summary table

| # | Issue | Occurrences | Products | Category | Severity | Status |
|---|---|---|---|---|---|---|
| 1 | Stray `flash_method` null key | 289 | 21 | incorrect_property_placement | low | proposed_correction_pending |
| 2 | `resolution` / `qualifier_previous` undocumented | 12 | 7 | legitimate_additional_property | medium | proposed_correction_pending (1 item needs a data-quality follow-up) |
| 3 | additive_component VM markers pending confirmation | 21 | 3 | legitimate_additional_property | medium | open_awaiting_external_confirmation |
| 4 | `specific_gravity`/`.reference_condition` predates template | 291 | ~148 | historical_schema_difference | low | proposed_correction_pending |

Full per-occurrence detail: `outputs/field_exception_register.csv`.
Per-root-cause detail: `outputs/field_exception_rootcause_summary.csv`.
Generated by: `python analysis/association_mining/run_classify_exceptions.py`.
