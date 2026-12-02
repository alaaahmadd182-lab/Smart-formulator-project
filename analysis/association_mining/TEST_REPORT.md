# Test and reproducibility report (Corrective Task 6, 2026-12-02)

## Environment

- Python: 3.12.4
- pytest: 9.2.0
- openpyxl: 3.1.5
- pymupdf: 1.28.2
- Git revision at the start of this corrective task: `44ebd9eb1924cdb7f084919c7f31aa580a5ea22f`
  (branch `fix/ml-prep-pipelineb-validation-foundation`)

## Command

```
python -m pytest analysis/association_mining -q
```

(`python -m unittest discover` is explicitly NOT the command to use for
this module — see `CLAUDE.md`'s note added in `ml-prep-phase1` Task 1: it
only discovers a subset of the test files.)

## Results (in this repository, with its real dataset and templates present)

| | Before this corrective task (Task 7 of `ml-prep-phase1`) | After this corrective task |
|---|---|---|
| Passed | 437 | 497 |
| Failed | 0 | 0 |
| Skipped | 0 | 0 |
| Subtests passed | 11 | 11 |

The previously-reviewed archive reported 412 passed / 18 failed / 7
skipped / 11 subtests. Re-run in the actual repository (where the real
`Products_json/` and `json_templates/` the review archive was missing are
present): **0 failures, 0 skips.** This confirms the review's own
attribution — the 18 failures and 7 skips were caused by the review
archive missing source datasets and templates, not by a programming
defect — and no code changes were needed to fix a "failure," because there
wasn't a real one to fix.

**60 new tests this corrective task** (437 → 497): `test_exception_classifier.py`
(18), `test_missing_status_classifier.py` (7), updates to
`test_validate_outputs.py` (+13 net: new 4a/4b tests, removed the 2 tests
for the deleted `check_product_counts`), `test_validation_coverage_report.py`
(1), `test_run_data_preparation.py` (7), `test_scalability.py` (14).

## Data-preparation pipeline run on the old (264-product) dataset

```
python analysis/association_mining/run_data_preparation.py --check-regression
```

Result: all 5 stages `OK`, validation gate clean (0 failing mismatches
across checks 1/2/3/4a/4b), dataset promoted to
`analysis/association_mining/outputs/`. See `outputs/validation_report.md`
for the full per-check breakdown.

## Reproducibility

Ran the same command twice, into two separate output directories, and
diffed every file:

```
diff -rq <run1> <run2>
```

**Every data file (every `.csv`, every `.md` report) was byte-identical
between the two runs.** The only two files that differed at all were
`extraction_log.txt` and `long_table_log.txt`, and only in two kinds of
line:
1. The elapsed-time line (e.g. `"Extraction completed in 0.8s"` vs.
   `"0.7s"`) — legitimate nondeterministic metadata (wall-clock timing),
   not data.
2. The staging directory's path, which includes a random suffix from
   Python's `tempfile.mkdtemp()` (e.g. `pipelineb_staging_9ed1gx2r` vs.
   `pipelineb_staging_bfku7y79`) — this is an artifact of where the run
   happened to stage its work before promotion, not a value derived from
   the data. **Noted as a minor, legitimate cosmetic nondeterminism**: a
   future improvement could rewrite these two log lines' path references
   after promotion so the log always shows the final `--output` path
   rather than the now-deleted staging path; not done in this task since
   it doesn't affect any data file's content or any check's result.

No other nondeterminism was found.
