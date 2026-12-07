# NowForecasting

Nowcasting, forecasting and scenario analysis of macroeconomic aggregates, from
raw data to a published edition. The domestic product is Peru's real GDP: a
nowcast of the quarter not yet published, an h=0..7 forecast fan and conditional
scenarios. Upstream **satellite** models (today China's GDP) feed it.

The editions are published at
[renatovassallo.github.io/nowcast](https://renatovassallo.github.io/nowcast/),
with their data. This repository is the open **framework, pipeline and
data-retrieval code**; the data and generated artifacts are not versioned here.

## What's inside

The packages follow the flow of a run:

```
data/        1. sources/ (one loader per provider, driven by sources/catalog.csv)
                and targets/ (one data interface per target: peru_gdp, china, usa...)
nowcast/     2. h=0: release-cycle horse race, combinations, news decomposition
forecast/    3. h=0..7: the BVAR fan, scenarios, calendar-year growth
cycle/       4. trend and cycle: UC-SV output gap and potential growth
publish/     after the run: the website edition, its checks, archive and copy
core/        the engine the stages share: backtest, scoring, evaluation
pipeline/    the production run: python -m pipeline.main -> promoted, hashed runs
research/    the notebooks' toolbox; production never imports it
calibration/ frozen research artifacts production reads; MANIFEST.json tracked
```

Dependency rule: `data -> core -> nowcast -> forecast -> cycle`; `pipeline/`
orchestrates them into a run and `publish/` reads a promoted run. A new target
(inflation, investment) is a `data/targets/<name>.py` plus its model specs in
`pipeline/config/metadata.py`; a new satellite is a builder in `pipeline/blocks/`
that writes the common path contract; a new BVAR variable is a line in
`data/targets/peru_gdp.py:VAR_FAN`.

## Production

```bash
python -m pipeline.main --as-of 2026-12-08
```

One `as_of` date is fixed at the start and every stage selects releases against
it. Five stages, one module each in `pipeline/stages/`, run behind an availability
preflight that fails closed on stale required series:

1. **data**: refresh every source and snapshot the vintage;
2. **nowcast**: the China satellite and the Peru headline, the equal-weight
   Ensemble of a DFM, a monthly BVAR and the sectoral INEI flash bridge, written
   as one official artifact (anchored two-piece-normal density) with its exact
   news decomposition;
3. **forecast**: the China block, then the quarterly BVAR fan h=0..7 (h=0
   anchored on the official nowcast) and the scenario payload;
4. **cycle**: the UC-SV trend and cycle of GDP extended with the nowcast and the
   fan, giving the output gap and potential growth;
5. **report**: `report.md`, quoting the numbers the edition publishes.

Each run is staged, hashed into `manifest.json` (commit and dirty digest,
package versions, registry and calibration hashes, seeds, input pins), marked
`_SUCCESS` and atomically promoted to `output/runs/<run_id>/`; a failed run is
quarantined and never read.

`publish/publish_site.py` then builds the edition (`site_export.py`), checks it
whole (`edition.py`: one as-of and run id everywhere, English equals Spanish,
downloads equal the page), builds the site, commits it, archives it in
`output/editions/` with the first GDP releases, and copies the archive and the
runs off the machine. An edition ships whole or not at all.

Errors, bands and combination tests are **pseudo real time**: the back-tests
replay data availability on today's revised data, without vintages. The live
track record starts with the archived editions.

## Reproducibility boundary

Public: the framework, the pipeline, the data-retrieval code, the series
registry (`pipeline/config/data_registry.json`), the calibration manifest and
the test suite. Local only: data caches and panels, notebooks, calibration
binaries and run outputs. Production never imports notebook code; research
outputs enter it only as frozen, hash-verified calibration assets. On a public
clone the suite runs the contract surface and a synthetic pipeline run, and
data-dependent tests skip with a reason; CI runs exactly that.

Mixed-frequency model classes live in
[`MIDAS`](https://github.com/RenatoVassallo/MIDAS) and the Bayesian VARs in
`MacroPy`, both pinned to published wheels in `pyproject.toml`. See `AGENTS.md`
for the conventions in full and `docs/methodology/` for the method.

## Setup

```bash
uv sync
uv run pytest -q
```

Secrets (a FRED key) load from a git-ignored `.env`; the loaders are versioned
in `data/sources/`, the data they pull is not. `docs/pipeline.md` documents the
production path and run lifecycle; `docs/status/` holds the current state of the
models.
