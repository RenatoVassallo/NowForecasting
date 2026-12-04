# Peru data context brief (for the model literature review), 2026-12-04

Purpose: give a literature reviewer the facts needed to judge which frontier
nowcasting/forecasting models could add value for Peru GDP, and which are
already implementable. Tags: **[V]** verified in code or data on 2026-12-04
(with the path); **[A]** assumption or project convention, not an observed
fact; **[O]** my interpretation. Every number comes from the production run
`output/runs/2026-12-04__150712` (as_of 2026-12-04) unless stated otherwise.

## 1. Target

- **Definition [V].** `g_pbiq` = 100 x (log SA real GDP level at t minus at
  t-4), i.e. quarterly real GDP growth, year on year, log %
  (`targets/peru_gdp.py:load_panel`, `core/backtest.py:yoy_from_levels`). The
  level is BCRP series `PN02538AQ` (GDP by expenditure, millions of 2007 soles)
  (`input/peru/raw/metadata.xlsx`, Quarterly sheet). Seasonal adjustment is a
  project X13 run on the FULL cached sample, re-estimated every time the panel
  is rebuilt (`core/preprocess.py`; registry `g_pbiq.seasonal_adjustment_status`).
  Note that the target is YoY of an SA series, so SA matters only through
  re-estimation noise. Quarters are dated at the first day of the end month
  (MIDAS convention).
- **Sample [V].** 1995Q1 to 2026Q3, 127 quarters (`data/peru_gdp/quarterly.parquet`).
  Means: 4.41 (1995-2009), 4.38 (2010-2019), 2.45 (2022-2026Q3). Std dev 2.12
  (2010-19) vs 1.66 (2022-26). Latest prints: 2025Q4 3.33, 2026Q1 3.49,
  2026Q2 2.86, 2026Q3 3.04.
- **Publication lag [A].** A scalar 51 days after quarter end
  (`TARGET_DELAY_DAYS`). The registry labels the calendar
  "assumed scalar lag", and no observed INEI/BCRP calendar is stored. 2026Q4
  is expected 2027-02-20 under that rule. Verified point check [V]: on
  2026-12-04 the BCRP API already serves T3.26 (2026Q3), consistent with the
  rule's 2026-11-20.
- **Revisions [V].** National accounts are revisable. Production stores only
  the latest snapshot (registry `revision_policy`), and every backtest uses
  the final vintage plus full-sample X13
  (`core/evaluation.py: EVALUATION_REGIME = "pseudo_real_time_final_vintage"`).
  Measured between the 2026-09-21 and 2026-12-04 vintages: 2026Q2 went from
  2.62 to 2.86 (+0.24), 2025Q3 moved -0.10, and the mean absolute revision over
  the last 8 quarters is 0.065 (since 2010: 0.01). Monthly proxy revisions in
  2026 reach +0.35 (June). These mix source revisions with SA re-estimation;
  they are not separable from stored data. Run snapshots (`output/runs/*/data/`)
  exist only from 2026-08.

## 2. The monthly GDP proxy

- **Series [V].** BCRP `PN01770AM`, the monthly GDP index (2007=100), which is
  INEI's monthly production indicator. `g_pbim_yoy` = 12-month log difference of
  the X13-SA monthly level (`targets/peru_gdp.py:load_panel`). The panel also
  has `g_pbim` (mom annualized) and 12 sectoral sub-indices (manufacturing,
  construction, primary, non-primary, domestic demand, mining/copper, gas, oil,
  fishing/anchoveta, potato, rice, poultry).
- **Lag [A].** 51 days, the same as GDP (spec3 metadata and registry, labelled
  "INEI monthly GDP calendar, ~51 days"). Under this rule, month 3 of a
  quarter is released on the SAME day as quarterly GDP. Whether INEI actually
  releases December's monthly figure and Q4 GDP together is not verified in
  the repo.
- **Why the proxy bridge is an accounting identity [V].** Quarterly GDP is the
  aggregate of the monthly production index, so the quarterly mean of the
  three monthly YoY rates reproduces the quarterly YoY up to SA, chain-linking
  and log-vs-arithmetic approximation. Measured on the current vintage (quarter
  mean of `g_pbim_yoy` vs `g_pbiq`):

  | sample | n | RMSE (pp) | max abs | corr |
  |-|-|-|-|-|
  | 1995Q1-2026Q3 | 127 | 0.152 | 0.79 | 0.9997 |
  | 2010+ ex-COVID | 59 | 0.078 | 0.185 | 0.9993 |
  | 2022+ | 19 | 0.054 | 0.10 | 0.9994 |

  With only the first month of the quarter the RMSE is **1.13**, and with the
  first two months **0.65** (2010+ ex-COVID). 2026Q3 illustrates this: Jul 3.40,
  Aug 3.30, Sep 2.38, mean 3.03, outcome 3.04. **[O]** For Peru the nowcasting
  problem is therefore almost entirely the problem of forecasting the missing
  months of the monthly GDP index. AGENTS.md records the same point: the
  Bell-2014 proxy bridge (`PooledBridgeNowcaster`, `MonthlyARNowcaster`) is
  valid for Peru and invalid for China.

## 3. The monthly panel the models see

Built by `core/preprocess.py` (spec3) from BCRP (and FRED for the US block),
exported to `input/peru/monthly_panel_spec3.parquet` with metadata in
`input/peru/metadata_map_spec3.csv`; `targets/peru_gdp.py` adds `g_pbim_yoy`.
Today: 57 monthly columns, index 1994-01 to 2026-11. Transforms: `yoy`
(12-month), `mom_ann` (annualized month-on-month), or `none` (levels,
diffusion indices, rates). `need_sa=1` means X13 before the transform. Delays
are scalar days after month end [A].

| group (spec3) | columns (transform, delay) | starts |
|-|-|-|
| Sectoral activity (monthly GDP) | g_pbim, manuf, const, prim, noprim, dem, cobre, gas, aceite (mom_ann, SA, 51d); papa, arroz, ave, anchoveta (yoy, SA, 51d); **g_pbim_yoy** (yoy, 51d) | 1994; dem 2003; ave/anchoveta 2004; papa/arroz 2008 |
| High-frequency activity | **cem** cement consumption (none: source publishes YoY, 51d); g_elec electricity (mom_ann, SA, 51d) | 1994 / 1997 |
| Business surveys (BCRP expectations) | exp_ven, exp_ord, exp_act, **exp_sec3m**, exp_sec12m, **exp_eco3m**, exp_eco12m, exp_pbi12m (none, 7d) | 2002-2009 |
| Credit and liquidity | g_credmn, g_credme, g_liqmn, g_liqme (yoy, 25d); g_emiprim (mom_ann, 10d); g_circ (mom_ann, 40d) | 1994-1995 |
| Fiscal | g_fis_rp, g_fis_fbk, g_fis_transf (yoy, SA, 17d) | 2007 |
| External trade | g_exp_t, g_exp_nt, g_imp_bk, g_imp_bc, g_imp_ins (mom_ann, SA, 40d) | **2012** |
| International prices | g_tdi terms of trade (yoy, 40d); g_ipx, g_ipm (mom_ann, 40d); g_p_cu, g_p_au, g_p_wti (mom_ann, 3d) | 1996-2000 |
| Prices and financial | g_ipc Lima CPI (mom_ann, 3d); g_tc FX (mom_ann, 10d); tpm policy rate (0d); int interbank (10d); embig_per, embig_lac (3d) | 1994-2006 |
| Labor | g_pea, g_pea_sub, g_salario (yoy, 40d); unem (40d) | 2001-2002 |
| Foreign | vix, fed (1d); g_us_indpro (mom_ann, 15d) | 1994 |
| Quarterly | g_pbiq (target), g_invq, g_consq | 1994 |

Production leaders (`pipeline/config/metadata.py:PERU_LEADERS`):
`g_pbim_yoy, exp_sec3m, exp_eco3m, cem`. Every production nowcaster uses only
these four. The other ~53 columns enter only the information index (below) and
research notebooks.

**Medium-term (h >= 2) system [V]** (`pipeline/blocks/peru.py`,
`_peru_panel.py`): a quarterly conditional BVAR "S1" on `us_gdp_yoy_m`
(US GDP YoY; conditioned on SPF/GDPNow paths), `ip_cum_yoy` (China IP,
conditioned on the China satellite), `g_tdi` (Peru terms of trade, conditioned
on the commodities block), `exp_eco3m` (held FLAT at the last released print),
`g_invq_m` (BCRP private investment YoY, `PN02533AQ`), plus `g_pbiq`. Fixed
conditions: us_fedfunds, us_vix. Minnesota prior (lambda1 0.2, lambda2 0.5,
lambda3 1), 2 lags, sample from 2003, Lenza-Primiceri COVID scaling
2020Q1-2021Q4 (`forecast/models.py` defaults). For this block the business
expectations use a 15-day release rule, while the nowcast panel uses 7 days.

**External satellites [V]:** US (FRED monthly, SPF h0..h4, GDPNow, IMF WEO;
`targets/usa.py`, external, not modelled); China (NBS/OECD monthly, 27 catalog
series, own nowcast and BVAR; `targets/china.py`); commodities (copper, gold,
WTI, Peru ToT; `targets/commodities.py`).

**INEI flash indicators [V], NOT in production.** `sources/inei.py` keeps a
vintage lake of INEI "Avance Coyuntural de la Actividad Economica" bulletins
(`input/inei/inei_vintages.parquet`: 66 reports since 2003, 71k rows; newest
the December 2026 edition, published 2026-12-01). About 31 indicators:
cement, electricity, vehicle sales, IGV/ISC tax receipts, imports by type,
public consumption/investment, agro/fishing/mining/manufacturing production,
credit, card and digital payments, tourism arrivals. The catalog gives a
31-day lag for nine of them [A]. Bulletin `n-9 setiembre 2026` (published
2026-09-01) already covered reference months up to 2026-08, i.e. some
indicators come out about 1 day after month end. Registry role: "catalog only".
**[O]** These are true first-release vintages and roughly 3 to 7 weeks
earlier than the monthly GDP index. They are the obvious raw material for
forecasting months 2 and 3.

**Weekly activity MVP [V]** (`weekly_activity/`, `docs/weekly_activity_mvp.md`):
COES daily electricity demand (from 2015) and BCRP LBTR daily payments (from
2019), targeting monthly SA GDP growth. Separate from production. Google
Trends is disabled (no authorized access).

## 4. The jagged edge

Rule [A]: a monthly cell for month m is released at end-of-m + delay; the
quarter's GDP at quarter end + 51 days (`MIDAS.backtest.publication_date`,
`MIDAS.realtime`). Lead = origin minus expected GDP publication. Example
quarter 2026Q4 (publication 2027-02-20); last released month per series:

| origin | lead | g_pbim_yoy, cem (51d) | exp_* (7d) | g_tdi, trade (40d) | credit (25d) | prev. quarter GDP |
|-|-|-|-|-|-|-|
| Oct 1 (day 1) | -142 | Jul | Aug | Jul | Aug | not yet (Q3 due Nov 20) |
| Oct 23 | -120 | Aug | Sep | Aug | Aug | no |
| Oct 30 (day 30) | -113 | Aug | Sep | Aug | Sep | no |
| Nov 22 | -90 | Sep | **Oct** | Sep | Sep | **yes** |
| Nov 29 (day 60) | -83 | Sep | Oct | Sep | Oct | yes |
| **Dec 4 (today)** | -78 | Sep | Oct | Sep | Oct | yes |
| Dec 22 | -60 | **Oct** (month 1) | Nov | Oct | Oct | yes |
| Dec 29 (day 90) | -53 | Oct | Nov | Oct | Nov | yes |
| Jan 21 | -30 | **Nov** (month 2) | Dec | Nov | Nov | yes |
| Feb 19 | -1 | Nov | Jan (next Q) | Dec | Dec | yes |
| Feb 20 | 0 | **Dec** (month 3), with GDP | Jan | Dec | Dec | yes |

Consequences, verified in the backtest (`domestic/peru_gdp/nowcasts.parquet`):

- Before about -61 no proxy month of the target quarter exists, so
  Bridge(leaders) returns NaN (finite share 0 at -120..-75, 0.77 at -60, 1.0
  from -45). Only surveys, prices and the previous quarter carry information.
- Before about -92 the previous quarter is unpublished, so RW is two quarters
  stale (RW RMSE 2.02 at -120/-105 vs 1.25 from -90).
- Nothing in the leader set changes between month-2 release (-31) and
  publication: every model's RMSE is identical at -30, -15 and -1. The third
  proxy month is never usable before GDP.
- The backtest grid is leads -120..0 every 15 days (`metadata.BACKTEST`,
  `SELECTED_LEADS = -120,-105,...,-15,-1,0`; lead 0 excluded from scoring), so
  the first ~3 weeks of each quarter (-142 to -121) are not evaluated. The live
  sweep is weekly (`LIVE.step_days = 7`) plus the exact as-of origin.
- **Information index [V]** (`MIDAS.adaptive.add_information_index`): the share
  of expected monthly cells (ALL 57 panel columns, window = the target quarter
  plus the 6 preceding months) already released at the origin, binned into 4
  equal bins. Observed: lead -120 lands in bin 1; -105..-75 in bin 2; -60 in
  bin 2 or 3; -45..-1 in bin 3. Bin 0 never occurs. Today: 0.649.
- **Today's actual frontier [V]** (`data/peru_gdp/monthly.parquet`): through
  2026-09 for monthly GDP and sectors, cement, electricity, trade, ToT, EMBIG;
  through 2026-10 for surveys, credit, fiscal, labor, CPI, US IP; through
  2026-11 for metals/oil prices, FX, interbank rate, VIX, fed funds.
- **Scalar lags are approximations [V].** On 2026-12-04 the BCRP API served
  EMBIG only through 2026-09 (declared lag 3 days) and Lima CPI through 2026-10
  (declared 3 days; November not yet posted). The backtest masks with the
  declared lags, so for those series it assumes earlier availability than
  reality. Registry and spec3 delays also disagree for some series (credit:
  22 vs 25 days). There is no stored historical release calendar; the
  observed-release store (`pipeline/lib/release_calendar.py`) only started
  accumulating in 2026.

## 5. Sample, windows and breaks

- Panel 1994-01 onward. Monthly coverage starts differ (section 3); trade
  starts in 2012, which limits any full-panel model.
- `tgt.BACKTEST_START/END = 2010-01-01 / 2026-12-31` [V], **but production
  evaluates only the rolling last 10 years** (`pipeline/lib/nowcast_job.py`:
  `eval_start = max(BACKTEST_START, as_of - 10y)`): ref quarters 2017Q1 to
  2026Q3, 39 quarters, 31 ex-COVID. The research notebooks
  (`notebooks/peru/nowcast/`) run the full 2010-2026 floor (July 2026
  artifacts).
- Estimation: expanding window from the start of each series' history, refit
  whenever the information set changes. COVID stays IN estimation for the
  nowcast ladder (no dummies); the BVARs use Lenza-Primiceri variance scaling
  over 2020Q1-2021Q4.
- Scoring subperiods (`targets/peru_gdp.py:SUBPERIODS`): 2010-2019; 2010-2026
  excluding 2020-2021; 2022-2026. Production adds "last 10y ex-COVID".
  Evaluation-sample labels (`core/evaluation.py`): selection <= 2022Q4;
  inspected_post_selection 2023Q1 to 2026Q1 (looked at during the August 2026
  audits, so NOT a clean holdout); prospective >= 2026Q2. Only 2026Q2 and
  2026Q3 have realized prospective outcomes.
- Visible breaks in the target, none modelled explicitly [V for the data, O
  for the labels]: COVID (2020Q2 -35.5, 2021Q2 +35.4); a 2023 contraction
  (2023Q2 to Q4 between -0.3 and -0.7; contemporaneously associated with the
  coastal El Nino and social unrest, not established in the repo); 2017Q1
  softness (2.47, coastal El Nino 2017); a lower post-2022 mean (2.45 vs 4.38
  in 2010-19); commodity cycles (ToT YoY swung to +37% in 2026Q2 and is
  projected negative in 2027). No regime, break or El Nino variable exists in
  any production model.

## 6. Models: production and what is already implementable

**Production nowcast ladder** (`pipeline/config/metadata.py:MODELS["peru_gdp"]`):

| name | class (MIDAS 0.2.3) | spec |
|-|-|-|
| RW | RandomWalkNowcaster | last released g_pbiq |
| Q-AR | ARNowcaster | AR(1) on the quarterly target (scoreboard only) |
| Bridge(leaders) | BridgeNowcaster | OLS of g_pbiq on its lag + quarter means of the 4 leaders; trained on full quarters, applied to the partial-quarter means of released months; NaN if any leader has no released month |
| P-MIDAS(leaders) | PooledMIDASNowcaster | pooled single-indicator MIDAS (Anesti et al. 2017), 12 lags, target lag |
| (DFM-F, commented out) | DFMNowcaster | 3 factors, full panel; research rel_RW 0.94-1.09 (`notebooks/peru/nowcast/output/backtests/summary_*.csv`, July 2026) |

**Combination [V]**: Adaptive-IC (`metadata.ADAPTIVE`): per information-index
bin, inverse-MSE weights over members, estimated on earlier quarters (min 6),
weights renormalized over the members available at the origin. Members are
RW, Bridge(leaders) and P-MIDAS(leaders). Known defect: training rows require
ALL members finite (`MIDAS/adaptive.py:159`), so bins 1-2 never learn and stay
at equal weights. Bin 3 weights are currently RW 0.058, Bridge 0.939,
P-MIDAS 0.002.

**Bands [V]**: empirical quantiles of past same-bin residuals, rolling 10-year
lookback, COVID years excluded, min 6 quarters, levels 50/70/90
(`metadata.BANDS`, `nowcast/release_cycle.py:conditional_bands`). The
published fan instead fits a two-piece normal (shortest intervals) at node 1,
and at nodes 2-8 uses sequentially calibrated symmetric scales from legacy
day-1/day-30 S1 errors plus exact-chain errors
(`pipeline/lib/fan_calibration.py`, `forecast/boe_fan.py`, `forecast/fan_mc.py`).

**Forecast stage**: `metadata.FORECAST` has entries for china and copper only.
Peru h >= 2 is the S1 conditional BVAR above, with S2 (recursive AR(1)
expectations) stored as a prospective shadow in `peru_gdp_model_paths.csv`.
Decision on record: `RETAIN_S1_PRODUCTION_SHADOW_S2`
(`docs/audit/peru_forecast_horse_race_2026-08-04.md`).

**All nowcaster classes in the installed MIDAS 0.2.3 wheel** (`.venv-macos`):

| class | what it is |
|-|-|
| RandomWalkNowcaster, HistoricalMeanNowcaster, ARNowcaster | benchmarks (AR with BIC order, optional excluded window) |
| BridgeNowcaster | OLS bridge; `n_components` gives a PCA factor bridge |
| PooledBridgeNowcaster | Bell et al. (2014) pooled single-indicator monthly bridge on monthly GDP, with AR forecasts of missing indicator months |
| PooledLevelBridgeNowcaster | same, on SA GDP levels, reported on the target scale |
| MonthlyARNowcaster, MonthlyLevelARNowcaster | AR on monthly GDP (growth or level), time-aggregated to the quarter (BoE "M-AR") |
| ADLMIDASNowcaster | restricted Beta-MIDAS with target lag; `n_components` gives Factor-MIDAS (Marcellino-Schumacher 2010) |
| PooledMIDASNowcaster | pooled single-indicator MIDAS (BoE P-MIDAS, Anesti et al. 2017) |
| SCMIDASNowcaster | staggered-combination hard+soft MIDAS (Moreira 2025, simplified) |
| SparseMIDASNowcaster | sparse-group LASSO MIDAS on a Legendre dictionary (Babii, Ghysels, Striaukas 2022), Huber loss, COVID quarters option |
| BoostedMIDASNowcaster | histogram gradient boosting on a Legendre MIDAS design, quantile option |
| GBTreesNowcaster | gradient boosting on quarterly-aggregated features, quantile option |
| DFMNowcaster | mixed-frequency DFM (statsmodels DynamicFactorMQ), factor blocks, idiosyncratic AR(1) |
| CombinationNowcaster | fixed-weight combination |

Also in MIDAS: `run_release_cycle_backtest`, `run_horizon_backtest`,
`combine_release_cycle`, `release_cycle_bands`, `horizon_bands`, `dm_test`,
`cw_test`, `pinball_loss`, XGBoost/SHAP helpers, EPU and conflict-topic
loaders, recession-target builders.

**Project-local (`forecast/models.py`)**: DirectARXNowcaster (direct h-step
ARX), BVARNowcaster (quarterly MacroPy BVAR, Minnesota, Lenza-Primiceri),
ConditionalBVARNowcaster (forecast given observable paths; hard conditioning).

**MacroPy 0.1.11 [V]**: `BayesianVAR` (Minnesota / Normal-Wishart /
Normal-diffuse priors; sum-of-coefficients and dummy-initial-observation
priors; Villani steady-state prior; GLP marginal-likelihood hyperparameter
selection; Lenza-Primiceri or dummy COVID treatment; conditional forecasts;
IRF/FEVD), `BayesianPanelVAR` (hierarchical prior), `ClassicVAR`,
`ThresholdVARSV` (Alessandri-Mumtaz 2019 threshold VAR with stochastic
volatility), `StateSpaceModel` / `BayesianStateSpace` / `MLEEstimator`,
unobserved-components trend-cycle models (`ClarkModel`, `WatsonUC`,
`LocalLinearTrend`), `SmoothLocalProjections`, `PanelLocalProjections`,
`seasonal_adjust`/x13 (with the darwin-arm64 x13as binary).

**Not available in the stack [V by absence]:** mixed-frequency BVAR/VAR
(Schorfheide-Song type), MF-DFM with stochastic volatility or t errors,
quantile/density MIDAS beyond the boosted and GB quantile options, density
(not centre) combination, a real-time vintage engine (revision-aware).

## 7. Evaluation design and gaps

In place [V]:

- A release-cycle horse race from one harness (`nowcast/release_cycle.py`
  over `MIDAS.run_release_cycle_backtest`): identical origins and information
  masks for all models, expanding refits, scored by lead and subperiod
  (`core/scoring.py`). Reported: RMSE, RMSE on the common sample, rel_RW,
  finite share, and a `fits` flag for silent fallbacks.
- `core/evaluation.py` provides MAE, bias, directional accuracy, revision
  size, TPN log score and PIT, coverage with Wilson CIs, interval score,
  WIS, Diebold-Mariano (Harvey-corrected) and Clark-West, all regime-labelled.
  The production nowcast scoreboard
  (`metrics/summary_last_10y_ex-COVID.csv`) still reports only
  RMSE/rel_RW/finite. Density scores and DM/CW appear in the audit documents
  (`docs/audit/phase3_evaluation.md`, `phase4_calibration.md`) for the
  medium-term chain, not in the run.
- Current production results (last 10y ex-COVID): Adaptive-IC rel_RW 0.551
  (common sample); by lead 0.73 (-120), 0.96 (-90), 0.71 (-60), 0.49 (-30..-1).
  Band coverage 0.46/0.65/0.82 at nominal 50/70/90 (225 rows, 25 quarters).
  On the medium-term fan, the audits report the PIT KS test rejecting
  (p <= 0.001) for every variant.

Gaps [V]:

1. **No real-time vintages.** Final-vintage data plus full-sample X13 plus
   scalar lags (`EVALUATION_REGIME`). Revisions of +0.24pp are observed
   between vintages, the same size as the latest nowcast error.
2. **No observed release calendar.** Scalar lags, some demonstrably optimistic
   (EMBIG, CPI).
3. **Small effective samples.** 31 ex-COVID quarters in production scoring,
   with origin rows within a quarter highly dependent. The post-selection
   window has been inspected; the clean prospective sample has 2 outcomes.
4. **No formal tests or density scores in the nowcast scoreboard**, even
   though the functions exist.
5. **Early-cycle gap.** The first ~3 weeks of each quarter are not evaluated,
   and in bins 1-2 the combination is unlearned.
6. **No break or regime handling** beyond COVID.

## 8. Pointers for the literature agent [O]

These are my reading of the facts above, not verified results:

- The binding constraint is the missing 1-2 months of the monthly GDP index
  (RMSE 1.13 / 0.65 / 0.08 with 1 / 2 / 3 proxy months). Models that forecast
  monthly GDP from timelier data (INEI flash indicators, electricity, payments,
  surveys, metal prices) and aggregate within the quarter target this
  directly. MIDAS's `PooledBridgeNowcaster` / `MonthlyARNowcaster` already
  implement the Bell et al. structure. Caveat [V]: their default
  `monthly_gdp="g_pbim"` is annualized month-on-month growth while the target
  is YoY, so the transform alignment (or the `*Level*` variants with
  `target_transform`) must be checked before any production use. None of them
  is in today's production ladder.
- From lead -45 onward, the existing bridge is already at about 0.5 of RW. In
  2022-2026 the remaining error at -1 (0.50 RMSE) is mostly month-3
  uncertainty, so gains from richer late-cycle regressions should be expected
  to be small.
- A credible evaluation of any frontier model needs at least first-release
  targets, an honest release calendar and density scoring. The INEI vintage
  lake (2003 onward) and the run snapshots (2026-08 onward) are the only
  vintage sources in the repo.
- Data limits: 2012 start for trade and 2007 for fiscal; no daily data in
  production; Google Trends unavailable.
