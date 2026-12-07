# pipeline — the production run

One entry point runs the whole monthly update and saves a full, reproducible
**vintage** of everything it touched.

```bash
python -m pipeline.main
```

Stages run in order:

1. **data**: refresh every source and snapshot the data vintage; report what's new.
2. **nowcast**: the satellites (China) and the domestic target (Peru GDP, the
   Ensemble headline), the official Peru artifact and its news decomposition.
3. **forecast**: the China block (`blocks/`), then the Peru BVAR fan h=0..7 and
   the browser scenario payload.
4. **report**: `report.md`, quoting the numbers the website publishes.

The website edition is built afterwards by `products/publish_site.py`.

## Configure — the two knobs

- **`config/params.py`** — the on/off buttons: which stages, which targets,
  `REFRESH_DATA` (pull fresh NBS/INEI data, with explicit "no new releases"
  messages), `RUN_BACKTEST` (True = re-run the last-10-years horse race; False =
  fast monthly update reusing the previous run's backtest, live nowcast only),
  what to persist (`SAVE_MODELS`, ...), `N_JOBS`.
- **`config/metadata.py`** — the model specs: each target's ladder as
  `name → (MIDAS class, kwargs)`, the Adaptive-IC members, the band levels. This is
  the single source of truth for *what* runs in production (the app `models.py`
  files are for experimentation only and are never read here).

## What every run saves

```
output/runs/<run_id>/
  manifest.json                 params, timings, and a typed index of every file
  report.md                     the run log, quoting the published numbers
  peru_nowcast_official.csv     the official nowcast (anchored two-piece normal)
  blocks/china_path_uncertainty.csv  the China satellite path
  peru_gdp_var_fan.csv          Peru h = 0..7 BVAR fan quantiles (forecast/var_fan.py; site forecast chart)
  peru_gdp_scenario.json        the same draws for the browser scenario tool (scenario/browser.py)
  data/<target>/                monthly.parquet, quarterly.parquet, whats_new.md   (the vintage)
  satellites/<target>/          domestic/<target>/
    nowcasts.parquet              all models + the combination, full release cycle + info index
    weights.parquet  bands.parquet  latest.parquet
    news.parquet  news_checks.parquet   (domestic: every live move split by release, nowcast/news.py)
    metrics/summary_<subperiod>.csv
    models/ladder.pkl             the configured ladder
    report.md
  output/runs/latest -> <run_id>
```

## Extending

- **New target** (inflation, investment, a commodity): add `targets/<name>.py` (a `Target` with
  `load_panel`), list it in `targets/__init__.py`, add its model block to
  `config/metadata.py`, and switch it on in `config/params.py`.
- **New model / spec**: add a row to `config/metadata.py`; nothing else changes.
- **New satellite**: add a builder in `blocks/` writing the path contract
  (`blocks/_common.py:CONTRACT`) and register it in `blocks/__init__.py:BLOCKS`.
- **New stage**: add `stages/<name>.py`, wire it in `main.py` and declare its
  dependencies in `lib/stagegraph.py:DEPS`.

The reusable engine lives in `core/`, `pipeline/`, `nowcast/` (and the coming
`forecast/`); `targets/` is the per-country data interface; `notebooks/<country>/`
is for experimentation and visualization only.

## The block chain (stage 5)

`pipeline/stages/chain.py` runs the notebook blocks in dependency order:

```
usa ----------\
china ---------> peru/forecast
commodities --/
```

Each upstream block publishes one CSV per horizon quarter holding a central path
and the two-piece-normal parameters fitted to its own real-time errors; Peru
imports them rather than re-deriving anything. The stage executes each notebook
in place (the notebook is the source of truth, so a run also refreshes the
analysis a human reads), validates the contract at every hand-off, and copies the
artifacts into `runs/<id>/chain/`.

A failing block does not abort the run: the chain reports it and says explicitly
that downstream will use the previous vintage, which is safer than a
half-updated forecast that looks current.

Configure with `CHAIN_BLOCKS` in `pipeline/config/params.py` - a subset while
iterating on one block, empty to run everything (~4 minutes, of which Peru's
Monte-Carlo fan is ~3).
