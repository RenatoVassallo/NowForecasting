# Pipeline status, 2026-12-04

Steward: automated agent run. Regime of every score below:
`pseudo_real_time_final_vintage` (final-vintage data under scalar release
lags; see `core/evaluation.py`). Nothing was committed or pushed.

## 1. Run outcome

| item | value |
|-|-|
| run id | `2026-12-04__150712` (promoted, `output/runs/latest`) |
| as_of | 2026-12-04 |
| code stamp | `a2bd3f8+dirty.acbc1698` (the uncommitted fix below) |
| status | success; all six stages `ok`; strict manifest written |
| preflight | blocking none, waived none, tolerated-late none, probe errors none; 18 input files pinned |
| publish | 22 artifacts to `products/published/2026-12-04__150712`; `products/latest` points there |

Stage timings (seconds, from `manifest.json`): data 175.9, preflight 5.8,
nowcast 18.3, forecast 268.7 (chain: usa 4, china 10, commodities 68; the Peru
conditional BVAR fan takes the remainder, about 187), fanchart 1.6, report 1.7.
Wall clock 15:07:12 to 15:15:05, about 8 minutes.

A first attempt, `2026-12-04__145940`, failed at the preflight (problem 1). Its
staging directory is quarantined under `output/runs/.staging/` as designed.
Its data stage did the heavy refresh (371 s): 3 new INEI Avance Coyuntural
bulletins (October, November and December 2026 editions), BCRP private
investment 2026Q3 (13.55% YoY), and the spec3 panel REBUILT through X13
(monthly GDP proxy now through 2026-09, so 2026Q3 GDP is in the target). It
also brought China GDP 2026Q3 (4.5% YoY), the NBS monthly panel through
2026-11, US data through 2026-11 and the 2026Q4 SPF. The September fix (the
private-investment refresher and the quarterly release probe) worked as
intended.

## 2. Problems found and fixed

### P1. Preflight blocked on `us_cpi_yoy` (a project defect, not a late release)

- **Symptom.** `PreflightError: us_cpi_yoy [stale_observation] latest due
  period is 2026-10, cache ends at 2026-09 (22d past expected)`.
- **Verification against the provider.** FRED `CPIAUCSL`
  (fredgraph.csv, fetched 2026-12-04) HAS 2026-10 = 337.476, and the local
  cache `input/us/us_monthly.parquet` holds it too. FRED is blank at
  **2025-10**: BLS never published the October 2025 CPI (2025 federal
  shutdown).
- **Root cause.** `targets/usa.py` derived `us_cpi_yoy = index / index.shift(12) - 1`.
  The permanent hole at 2025-10 makes the YoY missing at 2025-10 and, one year
  later, at 2026-10. The derived series therefore looked stale although the
  source was current, and it will do so again whenever the 12-month base is a
  skipped month.
- **Fix.** `targets/usa.py:63` adds `bridge_skipped_months()`, which fills
  interior runs of at most one missing month by geometric (log-linear)
  interpolation and leaves edges and longer runs missing. It is applied only to
  the CPI index before the YoY, at `targets/usa.py:109`. The raw
  `us_cpi_index` column is untouched. Effect: `us_cpi_yoy` 2026-10 = 3.95%;
  the bridged 2025-10 YoY is 2.86% (a disclosed project assumption, not a BLS
  figure). Downstream consumers per the registry: the China Cond-BVAR fixed
  condition and its steady-state anchor. The Peru panel does not use this
  series.
- **Test.** `tests/test_us_cpi_gap.py` (4 tests): geometric midpoint, YoY
  defined a year after the gap, unreleased trailing month NOT invented,
  longer runs and edges untouched, identity when there is no gap.
- No override was added and the preflight was not changed. `us_unrate` is
  also blank at 2025-10 (same cause). It is a level, not derived, and not
  required, so it is left as is.

### P2. Stale documentation (fixed)

- `AGENTS.md`, "Environment": the MIDAS pin was 0.2.2 (now 0.2.3, plus
  MacroPy 0.1.11); it recommended `uv sync` and a local-checkout PYTHONPATH,
  while the working env is `.venv-macos/` (and `.venv/` is Linux aarch64).
  The publish policy still said `sources/` was git-ignored; it has been
  versioned since 666b34b. The section now matches `.gitignore`. A note on the
  CPI gap and the "verify at the provider first" lesson is under "Data
  ingestion", and "Status" points to `docs/status/`.
- `README.md` carried the same `sources/` "[private] / not distributed" claims;
  corrected in three places.

### Test suite

`.venv-macos/bin/python -m pytest tests/ -q`: **298 passed in 73.8 s**
(294 existing + 4 new), run after the code fix. The later AGENTS.md edits are
documentation only.

## 3. The new numbers

### Current-quarter nowcast: 2026Q4

From `peru_nowcast_official.csv` and `domestic/peru_gdp/latest.parquet`:

| item | value |
|-|-|
| nowcast (Adaptive-IC) | **2.96% YoY** |
| origin / days to publication | 2026-12-04 / **-78** (expected publication 2027-02-20 under the 51-day rule) |
| information index | 0.649 (bin 2 of 4); residual pool n = 31 |
| members | RW 3.041 (the 2026Q3 print), P-MIDAS(leaders) 2.874, Bridge(leaders) **NaN** (missing) |
| weights learned / realized | 1/3 each / RW 0.50, P-MIDAS 0.50, Bridge 0 |
| non-member reference | Q-AR 3.414 |
| empirical bands (latest.parquet) | 50% [2.12, 3.64], 70% [1.79, 4.22], 90% [1.21, 4.90] |
| fan node 1 (two-piece normal) | s 1.181, gamma 0.386, sigma_l 0.925, sigma_r 1.390; 60% [2.18, 4.13], 90% [1.44, 5.24] |

Live path of the 2026Q4 nowcast (`peru_nowcast_sweep.csv`): 3.39 (Oct 23 to
Nov 6), 2.85 (Nov 13, after the October expectations), 2.96 (from Nov 20, when
the 2026Q3 GDP print enters the RW member).

Two caveats:

- **Bridge(leaders) is silent until about lead -60.** It needs at least one
  released month of the proxy in the target quarter, and October's monthly GDP
  is only due on 2026-12-21. Today's headline is therefore a 50/50 average of
  RW and P-MIDAS.
- **The 1/3 "learned" weights are a fallback, not estimates.**
  `MIDAS/adaptive.py:159` keeps only past rows in which ALL members are finite.
  Bridge is never finite in bins 1-2, so those bins never accumulate training
  quarters and stay at equal weights forever. A counterfactual that learns
  inverse-MSE weights over the members actually available changes the
  last-10y RMSE from 1.050 to 1.043 (at most 0.04 at any lead). The defect is
  real but cheap.
- The two band conventions differ: the empirical-quantile band (`latest.parquet`)
  and the fan's two-piece-normal shortest interval are not the same object. At
  90% they are [1.21, 4.90] vs [1.44, 5.24]. The published fan uses the latter.

### Fan, h = 1..8 (`peru_gdp_fan.csv`)

| quarter | h | source | centre | 60% | 90% |
|-|-|-|-|-|-|
| 2026Q4 | 1 | nowcast | 2.957 | [2.178, 4.127] | [1.435, 5.243] |
| 2027Q1 | 2 | conditional BVAR (S1) | 3.094 | [1.908, 4.279] | [0.776, 5.411] |
| 2027Q2 | 3 | conditional BVAR (S1) | 2.892 | [1.706, 4.078] | [0.575, 5.209] |
| 2027Q3 | 4 | conditional BVAR (S1) | 2.615 | [1.321, 3.909] | [0.086, 5.144] |
| 2027Q4 | 5 | conditional BVAR (S1) | 2.407 | [1.113, 3.701] | [-0.122, 4.936] |
| 2028Q1 | 6 | conditional BVAR (S1) | 2.288 | [0.994, 3.582] | [-0.241, 4.817] |
| 2028Q2 | 7 | conditional BVAR (S1) | 2.219 | [0.925, 3.513] | [-0.310, 4.748] |
| 2028Q3 | 8 | conditional BVAR (S1) | 2.232 | [0.938, 3.526] | [-0.297, 4.761] |

The shadow challenger S2 (recursive AR(1) expectations, `peru_gdp_model_paths.csv`)
gives 2.98, 2.78, 2.61, 2.52, 2.53, 2.58, 2.68 at nodes 2 to 8.

### What changed vs the 2026-09-21 run

- The nowcast quarter moved from 2026Q3 to 2026Q4, and the information state is
  earlier in the cycle: -78 days with index 0.649 vs -60 days with index 0.774.
  Bridge does not fire yet, so the 90% width at node 1 is 3.81 vs 2.08.
- **The medium-term path is about 1pp lower.** S1 centres in September vs
  today: 2027Q1 3.68 to 3.09, 2027Q2 3.68 to 2.89, 2027Q3 3.58 to 2.62,
  2027Q4 3.48 to 2.41, 2028Q1 3.39 to 2.29, 2028Q2 3.34 to 2.22. Two visible
  drivers (`figures/conditioning.png`):
  - the business-expectations condition is ONE October print (49.5, down from
    56.8 in September and 62.3 in July), held flat for eight quarters by
    construction;
  - the terms-of-trade path now falls from about +11% YoY to about -2% in 2027.

  I did not decompose the two. The S1-to-S2 gap at nodes 6 to 8 (0.25 to
  0.45pp) is a rough gauge of how much the flat-expectations rule alone
  contributes.
- Medium-term 90% widths are unchanged (4.63 to 5.06 at nodes 2 to 8): same
  calibration rule, and no new exact-chain errors yet.

### 2026Q3: outcome vs the September nowcast

- BCRP `PN02538AQ` (fetched 2026-12-04): T3.26 = 158,860 vs T3.25 = 154,039
  (millions of 2007 soles), i.e. 3.08% NSA log YoY. The production target
  (X13-SA, log YoY, current vintage) is **3.041%**.
- September nowcast 3.28, so the **error (outcome minus nowcast) is -0.24pp**,
  inside the published 50% band [2.73, 3.67] and the 90% band [2.03, 4.11].
- Replaying on today's vintage: Adaptive-IC is 3.37 at lead -60 and 3.32 from
  -30 to -1, an error of -0.28 at the last pre-release origin. The miss comes
  from September's proxy (2.38% YoY, after 3.40 in July and 3.30 in August),
  which under the 51-day rule arrives on publication day and is never seen by
  the nowcast. The quarterly mean of the three proxy months is 3.03 vs the
  3.04 outcome.
- **Revisions are the same order of magnitude.** Between the Sep-21 and Dec-04
  vintages, 2026Q2 was revised from 2.62 to 2.86 (+0.24) and 2025Q3 by -0.10;
  the monthly proxy for June 2026 moved +0.35. The mean absolute revision since
  2010 is small (0.01), but the last 8 quarters average 0.065. These revisions
  combine source revisions and the full-sample X13 re-estimation, and the
  evaluation regime ignores both.

## 4. Backtest performance (`domestic/peru_gdp/metrics/`, `nowcasts.parquet`)

The production backtest covers the rolling last 10 years: origins from
2016-12-04, ref quarters 2017Q1 to 2026Q3 (39 quarters; 31 ex-COVID).

`summary_last_10y_ex-COVID.csv`:

| model | rmse | rmse_common | rel_RW | finite |
|-|-|-|-|-|
| Adaptive-IC | 1.050 | 0.695 | 0.551 | 1.00 |
| Bridge(leaders) | 0.775 | 0.775 | 0.615 | 0.52 |
| P-MIDAS(leaders) | 1.207 | 0.969 | 0.768 | 1.00 |
| RW | 1.458 | 1.262 | 1.000 | 1.00 |
| Q-AR | 1.467 | 1.386 | 1.098 | 1.00 |

RMSE by lead (last 10y ex-COVID, 31 quarters; relative to RW in brackets;
Bridge only fires from -60, where it is finite for 77% of quarters):

| lead | Adaptive-IC | Bridge | P-MIDAS | Q-AR | RW |
|-|-|-|-|-|-|
| -120 | 1.474 (0.73) | n/a | 1.504 (0.75) | 1.727 (0.86) | 2.015 |
| -105 | 1.499 (0.74) | n/a | 1.608 (0.80) | 1.727 (0.86) | 2.015 |
| -90 | 1.210 (0.96) | n/a | 1.318 (1.05) | 1.383 (1.10) | 1.254 |
| -75 | 1.216 (0.97) | n/a | 1.324 (1.06) | 1.383 (1.10) | 1.254 |
| -60 | 0.887 (0.71) | 0.981 (0.78) | 1.070 (0.85) | 1.383 (1.10) | 1.254 |
| -45 | 0.800 (0.64) | 1.001 (0.80) | 1.016 (0.81) | 1.383 (1.10) | 1.254 |
| -30, -15, -1 | 0.613 (0.49) | 0.612 (0.49) | 0.932 (0.74) | 1.383 (1.10) | 1.254 |

Who wins where:

- **-120 to -105** (previous quarter not yet published, so RW is two quarters
  stale): P-MIDAS and the combination win at about 0.73 to 0.80 of RW.
- **-90 to -75** (previous quarter just published): nothing beats RW
  materially. The combination is 0.96 to 0.97 of RW, and P-MIDAS and Q-AR are
  worse than RW.
- **-60 onward**: Bridge(leaders) arrives and dominates. Adaptive-IC is
  0.64 to 0.71 of RW at -60/-45 and 0.49 from -30.
- **-30 = -15 = -1**: identical numbers. Under the scalar calendar, nothing in
  the leader set arrives between month 2 of the proxy (about lead -31) and
  publication (month 3 arrives at lead 0).

By subperiod (same window, so "2010-2019" is really 2017-2019, 12 quarters):
Adaptive-IC at -1 is 0.48 of RW in 2017-2019 and 0.51 in 2022-2026
(19 quarters). At -90/-75 it is 0.96 in both. Bridge at -1 is 0.42 of RW in
2017-2019 and 0.59 in 2022-2026.

Band calibration (`bands.parquet`, Adaptive-IC, last 10y ex-COVID, 225
origin rows over 25 quarters): empirical coverage 0.46 / 0.65 / **0.82** at
nominal 50 / 70 / 90, mean widths 1.27 / 1.82 / 2.96. The bands under-cover
at 90%. Rows within a quarter share an outcome, so the effective n is closer
to 25.

## 5. Recommendations and owner decisions (ranked)

1. **Decide whether a single partial-quarter survey print may drive the
   two-year path.** S1 holds the last released `exp_eco3m` flat for eight
   quarters, and this run's ~1pp downgrade of 2027-28 rests largely on one
   October reading (49.5). Options: keep S1; condition on a recursive
   expectations path (S2, already shadowed prospectively); or cap the
   influence of an incomplete quarter. Do not decide on the inspected sample;
   the first prospective medium-term outcomes land from 2027.
2. **Invest in the early cycle, not in more late-cycle models.** From -45
   onward the ladder already sits at ~0.5 of RW. Before -60 the headline is an
   unlearned RW/P-MIDAS average at ~0.96 of RW. The proxy's full-quarter mean
   matches GDP with RMSE 0.08pp, but the first one or two months alone give
   1.13 / 0.65 (2010+ ex-COVID). The value lies in forecasting the missing
   proxy months: MIDAS already ships `MonthlyARNowcaster` and
   `PooledBridgeNowcaster` (valid for Peru per AGENTS.md), and the INEI flash
   indicators and the `weekly_activity` COES/LBTR signals exist locally but
   are not wired in. This is a model-spec change in `metadata.py`, so it is
   the owner's decision.
3. **Band under-coverage.** 0.82 empirical at nominal 90 on the production
   window. Decide between widening (a longer pool, or a coverage-targeted
   scale) and accepting the gap with disclosure.
4. **Commit the CPI fix, its test and the doc fixes, then rerun.** Today's
   published run carries a dirty code stamp (`a2bd3f8+dirty.acbc1698`).
5. **Start a first-release evaluation.** The Q2 revision (+0.24) equals the
   Q3 nowcast error, so final-vintage scoring overstates or misstates
   real-time accuracy. Run snapshots exist from August 2026, and the INEI lake
   holds bulletin vintages back to 2003.
6. **Registry hygiene, done deliberately because the registry hash is stamped
   into every run and bundle.** `pipeline/config/data_registry.json` still
   says the refresh "does not rebuild" the spec3 panel (g_pbiq, g_pbim_yoy,
   exp_eco3m, cem) and that g_invq_m is a "manual cache" with no refresher;
   both are no longer true. Scalar lags look optimistic for EMBIG (declared
   3 days; on 2026-12-04 the BCRP API had only through 2026-09) and Lima CPI
   (declared 3 days; November not yet on the API on Dec 4). Add the CPI gap to
   `us_cpi_yoy.known_issues`.
7. **Low priority.** Make Adaptive-IC learn over available members (worth
   0.007 RMSE). Correct the `BridgeNowcaster` docstring upstream in MIDAS: it
   says indicators with no released month are dropped, but the code returns
   NaN. Note that the IMF October 2026 WEO is not on DBnomics; the chain runs
   on the `2026-12-live` round.

## Files changed (uncommitted)

- `targets/usa.py` (CPI gap bridge)
- `tests/test_us_cpi_gap.py` (new)
- `AGENTS.md`, `README.md` (stale docs)
- `docs/status/2026-12-04_pipeline_status.md`, `docs/status/2026-12-04_peru_data_context.md` (new)
