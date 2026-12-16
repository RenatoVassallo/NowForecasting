# AGENTS.md — NowForecasting

Guide for AI agents (and humans) working in this repo. Read this first to recap
and resume.

## What this is

Nowcasting, forecasting and trend-cycle analysis of macro aggregates, from raw
data to a published edition. The domestic product is Peru's real GDP; upstream
**satellite** models (China GDP today) feed it. The repository follows the flow
of a run, one package per stage:

```
NowForecasting/
├── data/         1. DATA: sources/ (one loader per provider behind ONE interface,
│                 driven by data/sources/catalog.csv), targets/ (one module per
│                 target: panel, transforms, delays, SUBPERIODS, Peru's VAR_FAN
│                 spec; usa is EXTERNAL: consensus ingested, never modelled, joined
│                 to any panel by data.targets.usa.us_block), panel.py, transforms.py.
│                 NO models here.
├── nowcast/      2. NOWCAST (h=0): release_cycle (the one horse race / live path /
│                 combination / bands), models + state_space (project-local
│                 members), news (exact decomposition).
├── forecast/     3. FORECAST (h=0..7): var_fan (Peru BVAR fan), conditional,
│                 scenario (browser engine), annual (calendar-year growth),
│                 fan_mc (two-piece normal), tilt (WEO), models, horizon workflow.
├── cycle/        4. CYCLE: uc_gap + ucsv (UC-SV trend-cycle: output gap, potential).
├── publish/      AFTER THE RUN: the website edition (site_export, edition check /
│                 archive / backup, publish_site, brand, pedagogy, accountability, web/).
├── core/         the engine all stages use: backtest, preprocess (panel build,
│                 real-time SA), scoring, evaluation. Imports no stage.
├── pipeline/     THE RUN: main.py; stages/ (data, nowcast, forecast, cycle,
│                 report: one module per stage); config/ (params = switches,
│                 metadata = model specs, data_registry.json); blocks/ (satellite
│                 path builders, one contract); lib/ (run identity and provenance,
│                 store, availability and preflight, models, nowcast artifact).
├── research/     the notebooks' toolbox (ladder, monthly_target, robustness,
│                 information, plots, boe_fan...). Production never imports it.
├── calibration/  frozen research assets production reads; MANIFEST.json tracked.
├── notebooks/    EXPERIMENTATION per country (git-ignored).
├── docs/ tests/ input/ output/ · pyproject.toml · README.md
```

Dependency rule: `data → core → nowcast → forecast → cycle`, `pipeline/`
orchestrates them into a run, `publish/` reads a promoted run, and nothing in
production imports `research/` or `notebooks/` (tests enforce both). Model
*classes* (RW, Bridge, DFM, MIDAS regressions) live in the `MIDAS` package and the
BVARs in `MacroPy`; production model *specs* live in `pipeline/config/metadata.py`;
the per-country `notebooks/<c>/models.py` are for experimentation.

**Extending.** A new target (inflation, investment) is `data/targets/<name>.py`
listed in `data/targets/__init__.py`, its specs in `pipeline/config/metadata.py`
and a switch in `pipeline/config/params.py:TARGETS`. A new satellite is a builder
in `pipeline/blocks/` writing the common path contract
(`pipeline/blocks/_common.py:CONTRACT`), registered in `BLOCKS`. A new variable in
the BVAR is a line in `data/targets/peru_gdp.py:VAR_FAN`. A new stage is
`pipeline/stages/<name>.py`, wired in `pipeline/main.py`, with its dependencies in
`pipeline/lib/run.py:DEPS`. Still Peru-specific, to generalise with a second
domestic target: `pipeline/lib/nowcast_artifact.py` and `publish/site_export.py`.

## The country pattern (notebook-first, replicable)

A country is `data/targets/<name>.py` (the data interface: loaders, transforms, delays,
groups, the common floor + SUBPERIODS) + a thin experimentation folder:

```
notebooks/<country>/
├── 01_data.ipynb        data + information environment (timeliness, correlations,
│                        candidate screening)
├── 02_backtesting.ipynb the horse race, scored on tgt.SUBPERIODS
├── 03_adaptive_and_reporting.ipynb  Adaptive-IC, bands, GDPNow-style report
├── 04_forecast.ipynb    the h=1..8 ladder, scoreboard vs RW, DM/CW, fan
│   (later: 05_forecast_product, 06_scenarios mirror the pattern)
├── models.py            the EDITABLE experimentation ladder (never read by runner)
└── output/ figures/     local artifacts (git-ignored)
```

Notebook bootstrap:
```python
HERE = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p / "models.py").exists())
REPO = HERE.parents[1]; sys.path[:0] = [str(REPO), str(HERE)]
from data.targets import china as tgt                  # the data interface
from research import information as info, plots         # prepare/analyze steps
from core import scoring                                # engine: subperiod scoring
import models                                           # the editable ladder
plots.set_style()
```

Backtest/adaptive/band mechanics come from ``nowcast.release_cycle``
(`run_horse_race`, `live_path`, `adaptive_combine`, `conditional_bands`) - ONE
implementation shared by the notebooks and the production runner. The forecast
stage mirrors this: ``forecast`` (`run_backtest`, `combine_by_horizon`,
`live_forecast`, `fan`) over `MIDAS.run_horizon_backtest`; production specs in
`pipeline/config/metadata.py:FORECAST` (models/members/benchmark per target).
EMPIRICAL RULES learned so far: China's benchmark at h=1-2 is RW (too smooth to
beat just after a release); D-ARX(leaders) wins h=4-8 among simple models; the
MacroPy BVAR (Minnesota prior -> RW shrinkage, Lenza-Primiceri COVID scaling,
wrapped as forecast/models.py:BVARNowcaster) is best at h=4 alone and lifts the
Combo at h=8; **AR(1) is OUT of China's Combo** (mean-reverts to the pre-2012
boom, real-time bias to -2.8pp - it made the fan lean far below the path); the
US block HURTS China at every horizon (notebooks/china/04); for the copper YoY
target AR beats RW everywhere and the CHINA block wins h>=3 (the dollar hurts).
Fan bands lean down for China even with good members: EVERY regression
over-predicts through a secular slowdown (bias persistent 2016-2026, so the
rolling band lookback is fair) - that lean is information, not a bug.
**h>0 band rule: COVID exclusion must apply to BOTH ends of a forecast** -
`forecast.fan` drops errors whose BASE quarter is in exclude_years in addition
to horizon_bands' ref-quarter filter; a forecast launched from a 2021 base-effect
print (+14% YoY) lands its ref in 2022 and would otherwise contaminate the pool
with -13pp errors (this was the "huge lower band" bug).

## Conventions (do not break)

- **One Peru forecast, the published one** (since 2026-12-07). The h>0 path is
  the BVAR fan (`peru_gdp_var_fan.csv`, h=0 anchored on the official nowcast);
  the old S1 conditional-BVAR chain, its TPN fan, the US/ToT forecast blocks
  that fed it, the Beamer report and its figures were retired so a run carries
  no number the site does not publish. `report.md` quotes the site's rules
  (`pipeline/stages/report.py`; a test pins it). The China satellite and the WEO
  tilt stay: the BVAR anchors China's unpublished quarter on that path.
- **The Peru fan is the BVAR with GDP in LOG LEVELS and a recalibrated spread**
  (since 2026-12-11; `docs/status/2026-12-11_forecast_phase0.md` to `phase2.md`
  and `..._forecast_production.md`). Same variables, prior, COVID scaling and
  conditions as before; GDP enters as 100 log of its SA level
  (`pipeline/stages/forecast.py:sa_log_level`, checked against the run's
  snapshot) and YoY comes back by identity, a linear time-invariant map, so the
  payload, the browser engine, the annual bands and the output gap stay in YoY
  (`forecast/var_fan.py:to_yoy`). The target's spread around the median is
  multiplied by a factor per horizon group (h1-3, h4-7), the CRPS-minimising one
  on the model's own past forecasts (`spread_factors`), read from the frozen
  record `calibration/peru_fan_level_backtest.parquet` and interpolated in the
  origin's lead; over the steps it is interpolated too (1 at h0, the group
  factors at h=2 and h=5.5: applied as a step the band narrowed at h=4, phase 3); the payload carries it (`spread`) and both engines apply it,
  scenarios included (untested there). Pseudo real time, 602 cells: CRPS 0.80
  against 0.97 for GDP in YoY, coverage 33/66/94. REJECTED with evidence, do not
  retry without a new idea: an ensemble (every pool worse than the model alone),
  block exogeneity in levels, a rolling window, sum-of-coefficients and
  initial-observation priors, and with MacroPy 0.3.4 (phase 4) dropping the
  stationarity filter (`stationary=False`, CRPS +3.9%) or SOC on GDP alone
  (+14.8%). Declared limitation: the posterior's largest root is about 0.985
  and the model's growth DECAYS with the horizon (2.6% at h=7, 1.9% at h=20
  from 2026Q1); it under-predicted 0.5 to 0.9 pp at h4-7 on bases from 2023.
  The filter is NOT the cause (it rejects under 1% of proposals since 2019; it
  binds, and helps, on samples ending before 2016). A steady-state prior on
  GDP growth (Villani 2009; `ss_mean` in MacroPy 0.3.4, pin still 0.3.3) with
  the WEO five-year anchor or its average with a discounted mean was 9 to 11%
  worse (phase 5): the long-run question is CLOSED for h <= 7. Refresh the record once a year
  (`notebooks/peru/forecast_var/run_backtest_p0.py`, then `freeze_record.py`).
- **The Peru nowcast density is ANCHORED at the point** (since 2026-12-04):
  `pipeline/lib/nowcast_artifact.py` fits the two-piece normal to
  `value + pool` with `forecast.fan_mc.fit_tpn_anchored` (mode = value, closed-
  form scales), so a real-time bias shows as skew and every band holds the
  headline line. The free-location MLE did not score significantly better in pseudo real time
  (2018Q3-2026Q3: log score -1.07 vs -1.01, p=0.17; CRPS 0.397 vs 0.399) and
  left the line outside its own 30% band at 22% of origins. The older claim
  that it beat "the density centred on the nowcast" compared against the free
  fit merely SHIFTED onto the line (scales not re-estimated): a strawman.
  Caveat: anchored PITs average 0.44 (p=0.08), so the skew absorbs only part
  of the bias.
- **Common evaluation floor:** ONE full-sample backtest
  (`tgt.BACKTEST_START/END`, 2010-2026, expanding window), scored on several
  **subperiods** (`tgt.SUBPERIODS`, label -> (start, end, exclude_years)):
  2010-2019, 2010-2026 excluding 2020-2021, and 2022-2026 (research), plus a
  ROLLING "last 10y ex-COVID" window in production. Selected leads
  `-120,...,-15,-1,0`, RMSE in target units. **Production band calibration is
  DYNAMIC**: `pipeline/config/metadata.py:BANDS` uses the last `lookback_years=10`
  of real-time errors (see `nowcast.release_cycle.conditional_bands`), levels
  50/70/90. Post-2020 windows
  keep COVID in the *estimation* window (a real-time forecaster saw it) but drop
  2020-2021 from *scoring* in the ex-COVID window. Lead 0 is the publication
  instant and is auto-excluded by the backtest; never use a positive lead.
- **Correlation window** is separate and wider (`tgt.CORR_START/END`, default
  2000-2019) and customizable; the window shows in the plot title via
  `plots.plot_*(..., period=(start, end))`.
- **All plots** come from `research.plots` (one soft palette + `set_style()`),
  never MIDAS `use_aer_style` or ad-hoc colors. **All horse-race scoring** comes
  from `core.scoring` (`horse_race_summary`, `rmse_by_lead`,
  `subperiod_summary`, `subperiod_curves`).
- **Where code goes:** MIXED-FREQUENCY model classes → `MIDAS`; plain-quarterly
  forecast classes → `forecast/models.py` (project-local: DirectARXNowcaster lives
  there, implementing the MIDAS BaseNowcaster contract); stage-agnostic engine → `core`;
  the h=0 workflow → `nowcast` (h≥1 and scenarios → `forecast`, trend-cycle →
  `cycle`); ingestion → `data/sources`; per-country data → `data/targets/`;
  notebook-only helpers → `research`;
  experimentation → `notebooks/<country>/`.
  `core` must import nothing from a stage or an app.
- **Quarterly panels must use MIDAS's convention: a quarter is dated at the FIRST
  DAY OF ITS END MONTH** (Q1 -> March 1, months [3,6,9,12], day 1). Getting this
  wrong (e.g. quarter-start Jan 1) makes `BridgeNowcaster` silently fall back to
  the last value and mis-times the release cycle by two months. China's loader
  fixes this in `data/targets/china.py:load_raw`.
- **`summary.fits == False`** means a model returned values identical to the
  baseline on every row (a silent fallback). Its numbers are invalid; ignore it.
- **Bridge validity:** the Bell-2014 *proxy* bridge (`PooledBridgeNowcaster`,
  `MonthlyARNowcaster`) assumes the monthly proxy time-aggregates to the target as
  an accounting identity. TRUE for Peru (monthly GDP averages to quarterly GDP),
  FALSE for China (IP grows faster than GDP). For targets without a coherent
  monthly proxy, use bridge/MIDAS *regressions* (`BridgeNowcaster`,
  `PooledMIDASNowcaster`, `ADLMIDASNowcaster`) with the target on the left.

## Data ingestion

`data/sources/catalog.csv` is the single control point (series_id, provider,
provider_code, country, frequency, group, publication_delay_days, transform,
active). `data.sources.available(p)` / `data.sources.fetch(p, series)` are uniform across
providers; `data.sources.registry.ingest(cat)` is the monthly-automation entry point.
Open metadata gap: publication delays are missing for the INEI/NBS blocks.
**Monthly GDP comes from INEI first** (since 2026-12-15): `data/sources/inei_gdp.py`
reads the bulletin of the 15th and fills, in BCRP concept (fixed 2007 weights), the
months BCRPData lacks (it loads them about five days later and then wins). Lag 44
days for MONTHLY GDP and 30 for the flash (the largest with which the editions of the
2nd and 16th read every month, January included: `tests/test_release_lags.py`), 51
still for the quarterly target. First releases are kept in
`input/inei/gdp/rates.csv`; growth is mostly revised UP later (eight of nine months
of 2026). A bulletin that fails its checks is not used
(`docs/status/2026-12-15_inei_monthly_gdp.md`).
Known permanent source gap: BLS never published the October 2025 CPI (2025
shutdown; FRED CPIAUCSL is blank there). `data/targets/usa.py:bridge_skipped_months`
fills that single interior month geometrically before the 12-month YoY, else
`us_cpi_yoy` reads as stale every October (it blocked the 2026-12-04 run).
The INEI flash printed "mining and hydrocarbons" until its September 2025
bulletin and hydrocarbons alone since (`prod_mineria_hidrocarburos`,
`prod_hidrocarburos`: two series, never spliced); fishing is on time in about
70% of the bulletins, agriculture never. A sectoral bridge with primary GDP on
fishing (`primary_flash`, off in production) cut the bridge's RMSE 2.8% and the
ensemble's 1.4% (`docs/status/2026-12-12_nowcast_primary_flash.md`, proposed,
not adopted). A mining indicator would add under 1% more, and MINEM's own
release is at 37 to 57 days, rarely ahead of monthly GDP: a MINEM loader is not
worth building (`docs/status/2026-12-12_nowcast_primary_mining.md`). Neither
is a daily anchoveta-landings loader (0.6%) nor a COES electricity one
(electricity early WITHOUT cement makes the bridge worse):
`..._nowcast_fast_indicators.md`. Cement alone early gives 1 to 1.6%; cement
AND electricity at 15 days about 2%, an upper bound on the edge of the rule,
with only the bridge re-run (`..._nowcast_fast_cement.md`: open, the missing
test is the DFM and BVAR reading them too). SUNAT's imports at 7 or 17
days instead of the BCRP's 40 do not lower the error either
(`docs/status/2026-12-15_nowcast_fast_imports.md`). El Niño is not modelled (two warm episodes
in the sample).
When the preflight blocks, check the provider before concluding a release is
late: both preflight stops so far (g_invq_m, us_cpi_yoy) were project defects.

## Environment

- The published wheels are pinned in `pyproject.toml` (`MIDAS 0.2.3`,
  `MacroPy 0.3.3`, GitHub release wheels; 0.3.3 since 2026-12-04, it carries
  `UCTrendCycle`, `TimeVaryingVAR` and the Waggoner-Zha `conditional_forecast`). On a machine with `uv`, `uv sync` builds `.venv/`; to
  develop against a local MIDAS checkout, uncomment `[tool.uv.sources]`.
- **The working local environment on the owner's Mac is `.venv-macos/`**
  (homebrew python3.11 with system site-packages enabled, plus the MIDAS 0.2.3 and
  MacroPy 0.3.3 wheels; MacroPy ships the darwin-arm64 `x13as` binary the
  spec3 rebuild needs). `uv` is not installed there, and the repo `.venv/`
  holds Linux aarch64 binaries: do NOT use it on the Mac. From the repo root:
  - pipeline: `.venv-macos/bin/python -m pipeline.main` (10-15 min, network)
  - tests: `.venv-macos/bin/python -m pytest tests/ -q` (one INEI test hits
    the network)
  - website: `publish/site_export.py` (data, downloads, bulletin), reading the
    run's UC output gap (pipeline stage 4, `cycle/peru_output_gap.json`).
    `publish/publish_site.py run` chains
    pipeline, export, Hugo build and a commit of the generated paths on
    the website's `develop` (fail closed, never touches `main`); `install`
    registers a macOS LaunchAgent for the 2nd and 16th at 08:00 Lima time
    (since 2027; before, the 8th and 22nd; local slots by time zone, `--zone` for a
    machine that travels, `--not-before-lima`). The calendar is dated
    (`metadata.LIVE["calendar_days"]`): add an entry, never edit a past one, so the
    readings already published stay in the path. The agent runs whatever branch is
    checked out: leave the repo on `main`. Logs in output/logs/.
  Verify notebooks by executing their code cells as a script; **do not run the
  .ipynb files** (edit and let the user run them).
- Never commit `.env` (FRED key). **Publish policy (the repo is a public
  framework showcase):** the committed surface is the modeling framework, the
  pipeline stages and the DATA-RETRIEVAL code (`data/`, `core/`, `nowcast/`,
  `forecast/`, `cycle/`, `pipeline/`, `publish/*.py`, `research/`, `tests/`); the
  loaders (`data/sources/`, before 2026-12-07 `sources/`) are versioned since 666b34b (see
  the `.gitignore` header). The data itself (`input/`, `output/`, caches,
  `*.parquet`/`*.xlsx`, database files), the development `notebooks/` and every
  generated artifact (`publish/**/*.csv`, figures, the weekly report) are
  git-ignored. A fresh clone therefore does NOT run end-to-end (no data);
  results live on the website. **The website DOES publish data** (owner decision
  2026-12-05), all named `nowforecasting_peru_*` in `static/data/nowcast/`:
  the forecast path (column `central`: the nowcast's mode at h=0, BVAR medians
  after), the monthly and quarterly panels the models read and their dictionary
  (`publish/site_export.py:OPEN`, `open_data`). Licensed series are left out
  (`OPEN_EXCLUDED`: Cboe VIX, J.P. Morgan EMBIG). Brand assets (website
  `static/images/brand/`) and the bulletin's share card (`static/images/nowcast/cards/`,
  generated and committed by `publish_site.py`) come from `publish/brand.py`; each
  bulletin's social folder (LinkedIn post, X thread from `publish/x_thread.py`, card copies, run id) goes to the git-ignored
  `output/social/<as_of>/` (`docs/comms/linkedin.md`). Card and post carry the nowcast
  and what moved it, never the forecast. Share images are drawn as
  working-paper figures (Times-like STIX serif, booktabs table), not dashboards.
- **Forecast vs projection (owner's teaching convention, 2026-12-08).** A
  *forecast* (pronóstico) extrapolates the history known at t; a *projection*
  (proyección) conditions on paths of other variables, observed exogenous values or
  assumptions. The published h>0 path is a forecast (it conditions only on data and
  nowcasts at t); scenario outputs and the BCRP/MEF/IMF numbers are projections. Keep
  this in site copy, bulletins, cards and the methodology note; "conditional forecast"
  survives only as the name of Waggoner and Zha's method.
- **Key messages, references, track record (2026-12-08).** Bulletins carry up to three
  `messages` (`publish/messages.py`: thresholds, never filler). The page carries
  `references` (`publish/references.py`): BCRP Inflation Report, MEF and the BCRP
  expectations survey (EEM) consensus typed into
  `input/references/peru_annual.csv` when a document comes out (each row with URL and
  `next_due`; a passed `next_due` marks the row stale, never blocks), the IMF row from
  the WEO cache mapped to a VERIFIED edition date (`WEO_EDITIONS`: add each new
  edition, else the IMF row drops). The EEM rows are typed by hand because
  BCRPData has no fixed-year series (only the rolling 12-month PD38048AM) and the
  XLSX is bot-protected. The
  `record` is every LIVE edition against its quarter's first release
  (`record_basis = "first_release"`): run `--live` after every promotion.
- **Pseudo real time, not real time, for errors, bands and tests.** Back-tests replay
  data availability on today's REVISED data (no vintages), so their errors, the bands
  calibrated on them and the combination tests are "pseudo real time" ("evaluación
  retrospectiva con cifras revisadas"). "Real time" is kept for the product (it
  updates as data arrive) and for the live track record. The news decomposition is
  exact: call it the contribution to the nowcast's change, never "estimated".
- **An edition ships whole or not at all.** `publish/edition.py:check_local` runs in
  `publish_site` after the export (same as-of and run id everywhere, EN = ES numbers,
  the forecast CSV starting at the page's nowcast, scenario, bulletins, cards); a
  stop restores the generated paths, so the previous edition stays with its date.
  The export deletes a download it cannot write rather than leave a stale one. After
  promotion to `main`: `python -m publish.edition --site <repo> --live` (logs the
  edition as live). Every committed edition is archived in `output/editions/`
  (copies, manifest with hashes and commits, `ledger.csv`, first GDP releases in
  `outcomes.csv`): the long-run real-time track record starts there, so never skip it.
  The RECORD is versioned in git (`.gitignore` exceptions: `ledger.csv`,
  `outcomes.csv`, `last_published_quarter.txt`, `<as_of>/manifest.json`; the edition
  copies stay local and in the backup), kept out of the code identity (`+dirty`)
  and committed by `--live` (`edition.commit_records`, pushed only when it is the
  branch's single unpushed commit).
  `publish_site` then copies `output/editions/` and `output/runs/` off the machine to
  `NF_BACKUP_DIR` (repo `.env`; a Dropbox folder on the owner's Mac) with
  `publish.edition.backup`: additive, never deletes there; `--live` and `--backup`
  refresh it by hand.
- **Site text must not go stale between runs** (pages are static for ~2 weeks): no
  "today"/"hoy"/"in N days"; chart markers carry the as-of date, counts are stated
  relative to "this update" (enforced in `tests/test_site_i18n.py`). The landing,
  the monitor and every bulletin show the SAME four numbers through the website's
  `layouts/partials/nc-grid.html`: nowcast (with its band), GDP growth this year |
  next, output gap and potential growth y/y of the nowcast quarter. Bulletins are
  sections in front matter (`sections`: moved, outlook, gap, next), rendered in
  that order with the contribution table after "moved" and chart + table after
  "outlook"; the body is the lead only.

## Status (2026-12-07)

The repository was reorganised by stage on 2026-12-07 (data, nowcast, forecast,
cycle, publish; the UC output gap became pipeline stage 4). The dated notes in
`docs/status/` (lab results, the Peru data brief) are records: their file paths
are those of their date (`sources/` is now `data/sources/`, `targets/` is
`data/targets/`, `products/` is `publish/` and `cycle/`, `scenario/browser.py` is
`forecast/scenario.py`, the pipeline/lib modules were merged into `run`,
`availability` and `models`).

- **China satellite:** no timely monthly-GDP proxy (PMIs 0d, GDP 18d), so
  indicator-driven. The winner **flips by regime**: RW ties in the calm 2010-2019,
  the activity/leaders bridges crush it post-COVID. Adaptive-IC is the robust
  product (near-best every subperiod, fires the whole cycle, calibrated bands).
- **Peru domestic:** HAS a timely monthly-GDP proxy (`g_pbim_yoy`; proxy
  44d, quarterly GDP 51d), so the proxy bridge beats RW by ~34% in *every* regime, but only
  fires the second half of the cycle (`finite ~0.47`). **Since 2026-12-04 the
  headline is `Ensemble`, the equal-weight mean of DFM (m/m), BVAR (monthly) and
  the sectoral INEI flash bridge**; RW and M-AR are benchmarks only
  (`metadata.COMBINE`, `docs/status/2026-12-04_ensemble.md`). Since 2026-12-07
  a member more than 9 pp from the three members' median is left out of the mean
  (`outlier_pp`, one rule in combine, official artifact, news and site; it never
  fires in normal times), and a missing or dropped member is a WARNING in the run
  report (`docs/status/2026-12-07_ensemble_outlier_rule.md`). Estimated weights
  did not beat equal ones in real time; the level models seasonally adjust in
  real time at every origin (`nowcast/state_space.py`). China keeps Adaptive-IC.
- Longer memory of the whole project history lives in the agent's own notes.
