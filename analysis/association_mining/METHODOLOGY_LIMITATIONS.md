# Scientific methodology limitations (Section 9, 2026-12-02)

This document records, without resolving, the scientific concerns the
independent review raised about six experimental modules. **None of these
modules were changed by this corrective task.** They remain exactly as
they were (confirmed: `git diff` shows zero changes to any of the six files
below, except one docstring sentence in `sae_grader.py` fixed in
`ml-prep-phase1` Task 7, before this corrective task began). They are
preserved, not deleted, and are explicitly **not** run automatically by
`run_data_preparation.py` (Corrective Task 4) — only by direct, manual
invocation (`run_pipeline.py --from-step 6`, or the individual `run_*.py`
scripts).

## The six modules

`run_compatibility.py`, `sae_grader.py`, `association_miner.py`,
`run_association.py`, `scorer.py`, `run_ranking.py`.

## The concerns, as raised

**SAE compatibility** (`sae_grader.py`, `run_compatibility.py`): a base
oil's kinematic viscosity at 100°C alone does not establish the SAE
viscosity grade of a *finished* lubricant, nor verify that a base oil and
an additive package are compatible. `sae_grader.py` maps only the
high-temperature grade from `kv100`; it does not and cannot determine the
winter (W) grade from this alone, and does not model base-oil/additive
compatibility beyond grade overlap.

**Association mining** (`association_miner.py`, `run_association.py`):
association rules are mined from `formulation_candidates.csv`, which is
itself a **hypothetical** pairing of every base oil against every additive
package that shares an SAE grade (`run_compatibility.py`'s cross-join,
`N_base_oils x N_packages` pairs, not observed formulations). Rules mined
from this candidate space can reproduce structure that the pairing
algorithm itself introduced (e.g. an SAE-grade-driven rule is close to
guaranteed to appear, since grade-sharing is the pairing criterion) rather
than revealing a pattern actually observed in real formulations. No rule
from this module should be described as an "observed" or "discovered"
relationship between base oils and additive packages; it is a relationship
within the *candidate-generation* space.

**Formulation ranking** (`scorer.py`, `run_ranking.py`): the composite
score is a weighted sum of five heuristic components (treat-rate
availability 0.30, API-group quality 0.25, base-oil-record completeness
0.20, additive-package-record completeness 0.15, package-type specificity
0.10 — see `scorer.py`'s own docstring, which states these weights plainly
rather than implying they were fitted or validated). This is a
documentation-completeness-weighted heuristic, not a validated prediction
of lubricant performance. Two of its five components measure how complete
the *data record* is, not any property of the formulation itself — a
well-documented but chemically poor pairing can outscore a
poorly-documented but sound one.

**Hidden-component prediction** (not yet implemented as a trained model in
this codebase, but named as a future direction in the review): the old
dataset has only 5 `additive_component` products with meaningfully
populated fields (Task 0/4's findings — e.g. `active_content`, element
contents are `Missing` for most of them). Supervised prediction of hidden
additive components would need substantially more verified
component-to-formulation ingredient labels than exist in the old dataset
today.

## What this corrective task did and did not do about them

**Did**: confirmed (via `git diff` against the pre-corrective-task
commit) that none of the six modules' code changed; confirmed
`run_data_preparation.py` (the new automatic entry point) never imports or
calls any of them; wrote this document so the concerns are tracked
somewhere durable instead of only in the review's own text.

**Did not**: change any scoring weight, grade-mapping band, or
association-mining parameter; attempt to validate or invalidate any of the
five concerns above with new analysis; implement hidden-component
prediction. Per Section 13's restriction and this document's own purpose,
these are deferred to a separate scientific-methodology phase, to proceed
only after the teammate agrees and the data-preparation foundation (this
corrective package) is reviewed and approved.

## For whoever picks this up next

Each concern above names a concrete next step, not just a problem:
- SAE compatibility: either source CCS/MRV-based winter grades (now
  extracted — see `outputs/bo_low_temp.csv`) into a real W-grade mapping,
  or explicitly document that only the high-temp grade is modelled and
  why that's an acceptable scope for now.
- Association mining: either mine from a non-hypothetical formulation
  dataset (if one becomes available) or reframe every finding from this
  module as "structure within the candidate-generation space," never
  "an observed relationship."
- Ranking: either validate the heuristic weights against some ground
  truth (expert-ranked formulations? real-world performance data?) or
  keep presenting the score as what it is — a documentation-weighted
  heuristic — never as a performance prediction.
- Hidden-component prediction: wait for (or specifically pursue) better
  additive_component ground truth before attempting it.

None of these four steps are started here.
