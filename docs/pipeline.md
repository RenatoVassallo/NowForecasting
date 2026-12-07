# The production pipeline

The single entry point:

```bash
python -m pipeline.main --as-of 2026-08-04 [--run-id 2026-08-04__120000]
```

Switches live in `pipeline/config/params.py` (stages, targets, persistence,
jobs); model specifications live in `pipeline/config/metadata.py`; the series
catalog is `pipeline/config/data_registry.json` (validated against
`data_registry.schema.json`, hashed into every run).

## One information set per run

`RunContext.create(as_of=...)` is built once in `pipeline.main` and threaded
through every stage and block. All release selection resolves against this one
date; the only wall-clock fallback lives in `pipeline/lib/context.py` for
ad-hoc interactive calls, and `tests/test_run_context.py` scans the blocks and
stages to keep it that way. The code version recorded per run is the short git
commit plus a sha256 digest of the uncommitted diff when dirty.

## Stages

| stage | what it does |
| --- | --- |
| data | refresh every source, snapshot the vintage into the run, report what's new; refresh outcomes are appended to an event log with content hashes |
| preflight | availability gate: required inputs must be fit for the as-of date or the run stops (documented waivers only, recorded in the manifest) |
| nowcast | China satellite (Adaptive-IC) and the Peru headline (equal-weight Ensemble of DFM, monthly BVAR and the sectoral INEI flash bridge); ONE official Peru nowcast artifact (anchored two-piece normal) + its sweep + the exact news decomposition |
| forecast | the China block (its path anchors China's unpublished quarter), then the Peru BVAR fan h=0..7 (`peru_gdp_var_fan.csv`) and the scenario payload |
| report | `report.md`: the published numbers (same rules as the site), the stage log, data news, timings |

## Run lifecycle (atomic)

1. artifacts are written under `output/runs/.staging/<run_id>/`
2. `manifest.json` records: as-of, code version (commit + dirty digest),
   Python and package versions, registry sha256, model seeds (read from the
   modules that use them), frozen-calibration hashes, per-file sha256 and
   size for every tracked artifact, stage timings and statuses
3. manifest writing validates that every tracked artifact exists and is
   non-empty (the success path fails closed)
4. `_SUCCESS` is written, the run is promoted by one atomic rename into
   `output/runs/<run_id>/`, and only then does `runs/latest` move
5. a failed run keeps its staging directory with a `_FAILED` marker; it is
   never promoted, never `latest`, and never read as a previous run

## Publication

A run is never copied anywhere by the pipeline. `products/publish_site.py` builds
the website edition from the promoted run, checks it whole
(`products/edition.py:check_local`), builds the site, commits the generated
paths on the website's `develop`, archives the edition in `output/editions/`
and copies the archive and the runs to `NF_BACKUP_DIR`. Any stop after the
export restores the previous edition.

## Frozen calibration assets

Research backtests that production consumes (the China combination weights
and horse race, the WEO tilt) are frozen into `calibration/` with sha256 pinned in the
tracked `MANIFEST.json`. Production reads them only through
`pipeline.lib.calibration_assets.asset_path`, which fails closed on absence or
hash mismatch; a notebook rerun cannot silently change published numbers.
`tests/test_no_notebook_deps.py` additionally scans production packages so no
string literal can reference the notebook tree at all.

## Evaluation honesty

Every evaluation artifact carries `pseudo_real_time_final_vintage`: origins
replay data availability, but the panels are today's revised data, so results
are pseudo real time, not claims about genuine real-time performance. The
nowcast bands come from the Ensemble's own pseudo-real-time errors over the last
ten years (COVID excluded from scoring), and the BVAR fan from the model's
draws, anchored at h=0 on the published nowcast.

## CI and the public/private boundary

`.github/workflows/ci.yml` builds the locked Python 3.11 environment with
`uv sync --frozen` and runs, as named steps: registry validation, transform
contracts, quarter-grid contracts, two-piece-normal invariants, run-lifecycle
and notebook-independence contracts, the synthetic pipeline smoke run, then
the full public suite. Tests that need the private data layer skip themselves
with an explicit reason, so CI is the executable definition of what a public
clone can reproduce.
