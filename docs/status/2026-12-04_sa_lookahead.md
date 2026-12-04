# Seasonal-adjustment look-ahead in the production YoY nowcast models (Peru GDP), 2026-12-04

**Bottom line.**

- **The production YoY models barely depend on the full-sample seasonal adjustment.** With every SA-derived input rebuilt from real-time X13 at each origin, their RMSE rises by 0.00 to 0.06pp. Adaptive-IC rises by at most 0.046pp (last 10y ex-COVID).
- **The level models depend on it heavily.** That is why the comparison needed a common footing.
- **On that footing** (last 10y ex-COVID, real-time SA for every model, common sample of 31 quarters x 9 leads), the DFM in m/m and the BVAR beat Adaptive-IC at every lead in point RMSE:
  - Late leads (-30..-1): the BVAR is significant at p 0.040 and the DFM at p 0.063 (h = 2).
  - Early leads (-120..-75): neither is significant (p 0.19 and 0.55).
  - The sectoral flash bridge is as good as the BVAR late in the cycle.

Research only. Nothing outside the lab files and this note was edited, no pipeline run, no commit.

## 1. Pinning and the replication check

Another agent is changing `targets/peru_gdp.py` and running the pipeline concurrently, so everything is pinned.

- **Code.** `git archive` of commit 96520e3 (core, nowcast, pipeline, targets, sources, analysis, forecast, scenario, products) into `notebooks/peru/nowcast/output/sa_lookahead_2026-12-04/_pinned/`. It goes first on `sys.path`, and the script asserts that the imported modules come from there.
- **Data.**
  - Panel: the snapshot saved by run `2026-12-04__171348` itself (`data/peru_gdp/monthly.parquet`, 61 columns, all kept, none added; `quarterly.parquet`).
  - Raw NSA and SA caches: a copy of `input/peru` taken at 17:53 (files stamped 15:05, before the run).
  - Metas: rebuilt as `load_panel` does (spec3 delays, `g_pbim_yoy` 51 days, INEI flash 32 days, sector levels 51 days, target 51 days).
- **Harness.** The MIDAS release-cycle loop (RealtimeEngine information set, then fit/nowcast; models deep-copied per quarter; origins in increasing order), evaluated directly at the 9 selected leads so the panel can change by origin. Adaptive-IC is recombined with the pinned `nowcast.release_cycle.adaptive_combine` and the production settings: members RW, Bridge(leaders), P-MIDAS(leaders); 4 bins, min_train 6, inv_mse, window 6 months, `index_exclude = SPEC.index_exclude`; training from 2016-12-04 as in production.

| replication check (final-vintage SA) | rows | max abs diff |
|-|-|-|
| run 171348 `nowcasts.parquet`, 2017Q1-2026Q3, all 6 members + Adaptive-IC (with the run's live rows in the combination) | 2506 | **0.0** for every model; NaN pattern identical; info_index 0.0 |
| same, Adaptive-IC recombined without the live rows | 2457 | 0.0 (live rows do not affect back-test weights) |
| research back-tests `bt_sectoral` / `bt_main`, 2010-2026 | 4824 | 0.0 |
| my X13 on the NSA level vs the project SA cache (pbim, pbim_prim, pbim_noprim, quarterly pbiq) | full sample | 0.0 (100*log) |
| rebuilt `g_pbim_yoy`, `pbim_prim_sa`, `pbim_noprim_sa`, `g_pbiq` vs the run panel | full sample | 0.0 |

## 2. Which inputs are SA-derived

| production model | SA-derived inputs it reads |
|-|-|
| RW, Q-AR | `g_pbiq` history (YoY of SA quarterly GDP) |
| Bridge(leaders), P-MIDAS(leaders) | `g_pbim_yoy` (leader) + `g_pbiq` history (left-hand side) |
| M-AR | `g_pbim_yoy` |
| Bridge (INEI flash, sectoral) | `g_pbim_yoy`, `pbim_prim_sa`, `pbim_noprim_sa` (SA levels, for the shares and the sector YoY) |

The other leaders and inputs are not SA-derived:
- `exp_sec3m` and `exp_eco3m` are survey levels.
- `cem` is a YoY rate as published.
- The INEI flash enters as the log YoY of NSA chained levels.

The other 22 `need_sa = 1` panel columns (g_pbim m/m, the sectoral m/m and YoY, trade, g_elec, fiscal) enter only the information index, through their release availability, which real-time SA does not change. Empirically, M-AR and the sectoral bridge give identical forecasts under rt-m and rt-all, so they do not use the `g_pbiq` values (`sa_inputs.json`).

## 3. The treatments

At every origin, X13 (the project's settings, MacroPy-bundled x13as) is re-run on the NSA levels released by then (period end + 51 days). The scored target `y_true` stays the final-vintage `g_pbiq` in every case.

- **rt-m:** `g_pbim_yoy`, `pbim_prim_sa` and `pbim_noprim_sa` are rebuilt from the real-time SA monthly levels.
- **rt-all:** rt-m, plus the quarterly target history `g_pbiq` from real-time SA quarterly GDP. This is what RW and Q-AR read and what every bridge regresses on. **rt-all is "real-time SA for everyone".**

## 4. RMSE by lead, final-vintage vs real-time SA (pp)

The change is rt-all minus final; DM p is two-sided, h = 1, rt-all vs final, per lead (`dm_final_vs_rt.csv`; positive stat means real-time is worse).

**Last 10y ex-COVID (31 quarters)**

| model | | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|-|
| Adaptive-IC | final | 1.474 | 1.499 | 1.210 | 1.216 | 0.887 | 0.800 | 0.613 | 0.613 | 0.613 |
| | rt-all | 1.490 | 1.519 | 1.256 | 1.262 | 0.910 | 0.812 | 0.607 | 0.607 | 0.607 |
| | change (p) | +0.016 (0.51) | +0.020 (0.40) | +0.046 (0.054) | +0.045 (0.057) | +0.023 (0.37) | +0.012 (0.52) | -0.006 (0.71) | -0.006 | -0.006 |
| Bridge (INEI flash, sectoral) | final | 1.771 | 1.510 | 1.395 | 1.244 | 0.928 | 0.734 | 0.508 | 0.363 | 0.363 |
| | rt-all | 1.779 | 1.516 | 1.419 | 1.265 | 0.948 | 0.749 | 0.519 | 0.372 | 0.372 |
| | change | +0.007 | +0.006 | +0.025 | +0.021 | +0.019 | +0.015 | +0.011 | +0.009 | +0.009 (all p > 0.37) |
| M-AR | final / rt-all | 1.889 / 1.894 | 1.889 / 1.894 | 1.557 / 1.568 | 1.557 / 1.568 | 1.208 / 1.226 | 0.963 / 0.976 | 0.585 / 0.599 | 0.585 / 0.599 | 0.585 / 0.599 (all p > 0.45) |
| RW | final / rt-all | 2.015 / 2.040 | 2.015 / 2.040 | 1.254 / 1.316 | same | same | same | same | same | 1.254 / 1.316 (p 0.028 from -90) |
| Q-AR | final / rt-all | 1.727 / 1.740 | 1.727 / 1.740 | 1.383 / 1.426 | same | same | same | same | same | 1.383 / 1.426 (p 0.018) |
| Bridge(leaders) | final / rt-all | n/a | n/a | n/a | n/a | 0.981 / 0.992 | 1.001 / 1.003 | 0.612 / 0.622 | 0.612 / 0.622 | 0.612 / 0.622 (p > 0.6) |
| P-MIDAS(leaders) | final / rt-all | 1.504 / 1.510 | 1.608 / 1.625 | 1.318 / 1.349 | 1.324 / 1.354 | 1.070 / 1.096 | 1.016 / 1.038 | 0.932 / 0.943 | 0.932 / 0.943 | 0.932 / 0.943 (p 0.10 to 0.75) |

**2010-2026 ex-COVID (59 quarters).** Adaptive-IC recombined with training from 2010 (research convention).

| model | change rt-all minus final, -120 ... -1 | DM p range |
|-|-|-|
| Adaptive-IC | +0.031 +0.031 +0.044 +0.043 +0.028 +0.012 +0.015 +0.015 +0.015 (final 1.736 ... 0.750) | 0.008 at -90/-75; 0.07 to 0.22 elsewhere |
| Bridge (INEI flash, sectoral) | +0.012 +0.008 +0.028 +0.026 +0.021 +0.014 +0.012 +0.013 +0.013 (final 1.567 ... 0.407; rt-all 1.579 ... 0.419) | 0.18 to 0.66 |
| M-AR | +0.009 +0.009 +0.004 +0.004 +0.001 -0.001 +0.012 +0.012 +0.012 | 0.44 to 0.97 |
| RW | +0.029 +0.029 then +0.050 at every later lead (1.337 to 1.387) | 0.006 from -90 |
| Q-AR | +0.015 +0.015 then +0.038 | 0.003 from -90 |
| P-MIDAS(leaders) | +0.026 to +0.037 early, +0.018 late | 0.007 to 0.16 |
| Bridge(leaders) | +0.008 -0.006 +0.016 +0.016 +0.016 (from -60) | 0.38 to 0.81 |

Most of the damage comes from the quarterly target history, not the monthly inputs. Under rt-m alone, Adaptive-IC changes by -0.003 to +0.009 in W2, and RW and Q-AR are unchanged. The RW and Q-AR losses are real: their only input is the last published `g_pbiq`, which a real-time user sees with first-release seasonal factors. The changes are statistically detectable only for the models that read the quarterly target directly (RW, Q-AR, P-MIDAS, and so Adaptive-IC), and they are economically small: 0.02 to 0.06pp, i.e. 1 to 5% of RMSE.

## 5. Mechanism: how much seasonal-factor revisions move a 12-month difference

First-release (concurrent) X13 against final X13, monthly 2010 to 2026 ex-COVID, 177 months (`mechanism_summary.csv`):

| series | revision of m/m (RMSE) | sd of final m/m | revision of YoY (RMSE) | sd of final YoY | NSA YoY vs final SA YoY (RMSE) |
|-|-|-|-|-|-|
| monthly GDP (pbim) | **0.578** | 1.164 | **0.187** | 2.425 | 0.198 |
| non-primary | 0.574 | 1.053 | 0.212 | 2.931 | 0.190 |
| primary | 1.564 | 3.685 | 0.455 | 5.405 | 0.493 |

Quarterly: the quarter-mean YoY of the monthly SA levels is revised by 0.133 RMSE, and `g_pbiq` (YoY of SA quarterly GDP) by 0.135.

The YoY of an SA level moves only by the revision of the **12-month change of the seasonal factor**: sf(t) minus sf(t-12), RMSE 0.187 for pbim. The level of the factor itself is revised by 0.486, but the revisions of sf(t) and sf(t-12) are highly correlated and cancel in the difference. For an m/m change, sf(t) minus sf(t-1) does not cancel: different calendar months, different filters.

So relative to the signal, the revision is:
- about **8%** of the YoY standard deviation;
- about **50%** of the m/m standard deviation.

In addition, the YoY models' own forecast errors (0.4 to 1.5pp) dominate, so a 0.13 to 0.19 revision added roughly in quadrature moves their RMSE by 0.01 to 0.06. A model that conditions on end-of-sample m/m levels (BVAR, DFM in m/m, level carry) faces a revision of half its signal. That is the asymmetry that made the final-vintage comparison unfair to the YoY models.

## 6. The decision table: last 10y ex-COVID, real-time SA for everyone, common sample

The common sample is 31 quarters x 9 leads, every model finite on every row, and `y_true` identical across sources (max diff 0.0). The production rows are rt-all. The new models are their own real-time-SA runs:
- `bt_dfm_mm_rtsa.parquet` (DFM-MM (b) [real-time SA]);
- `bt_bvar_posthoc.parquet` (BVAR rt-SA all);
- `bt_carry.parquet` "Level carry [real-time SA]".

RMSE (pp):

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| Adaptive-IC [rt-SA] | 1.490 | 1.519 | 1.256 | 1.262 | 0.910 | 0.812 | 0.607 | 0.607 | 0.607 |
| Bridge (INEI flash, sectoral) [rt-SA] | 1.779 | 1.516 | 1.419 | 1.265 | 0.948 | 0.749 | 0.519 | 0.372 | 0.372 |
| M-AR [rt-SA] | 1.894 | 1.894 | 1.568 | 1.568 | 1.226 | 0.976 | 0.599 | 0.599 | 0.599 |
| RW [rt-SA] | 2.040 | 2.040 | 1.316 | 1.316 | 1.316 | 1.316 | 1.316 | 1.316 | 1.316 |
| DFM-MM (b) [real-time SA] | **1.160** | **1.160** | **1.135** | 1.103 | **0.869** | 0.677 | **0.436** | 0.412 | 0.413 |
| BVAR [real-time SA] | 1.430 | 1.271 | 1.238 | **1.063** | 0.898 | **0.636** | 0.502 | **0.363** | **0.365** |
| Level carry [real-time SA] | 1.291 | 1.291 | 1.391 | 1.391 | 1.047 | 0.712 | 0.497 | 0.497 | 0.497 |

Ratio to Adaptive-IC [rt-SA]:

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| sectoral bridge | 1.19 | 1.00 | 1.13 | 1.00 | 1.04 | 0.92 | 0.85 | 0.61 | 0.61 |
| M-AR | 1.27 | 1.25 | 1.25 | 1.24 | 1.35 | 1.20 | 0.99 | 0.99 | 0.99 |
| RW | 1.37 | 1.34 | 1.05 | 1.04 | 1.45 | 1.62 | 2.17 | 2.17 | 2.17 |
| DFM-MM (b) | 0.78 | 0.76 | 0.90 | 0.87 | 0.95 | 0.83 | 0.72 | 0.68 | 0.68 |
| BVAR | 0.96 | 0.84 | 0.99 | 0.84 | 0.99 | 0.78 | 0.83 | 0.60 | 0.60 |
| Level carry | 0.87 | 0.85 | 1.11 | 1.10 | 1.15 | 0.88 | 0.82 | 0.82 | 0.82 |

Diebold-Mariano vs Adaptive-IC [rt-SA]:
- Implementation: `core.evaluation.dm` on the per-quarter root-mean losses over the block's leads, so the loss differential is the per-quarter MSE difference; one observation per quarter, 31 quarters, two-sided, HLN, t(30).
- h = 2 (Newey-West with one autocovariance) is the convention of the BVAR rule; h = 1 is in brackets.

| model | early (-120, -105, -90, -75): RMSE model vs IC | p h=2 (h=1) | late (-30, -15, -1): RMSE model vs IC | p h=2 (h=1) |
|-|-|-|-|-|
| DFM-MM (b) [real-time SA] | 1.140 vs 1.387 | 0.193 (0.140) | 0.420 vs 0.607 | **0.063** (0.093) |
| BVAR [real-time SA] | 1.257 vs 1.387 | 0.545 (0.435) | 0.415 vs 0.607 | **0.040** (0.080) |
| Level carry [real-time SA] | 1.342 vs 1.387 | 0.799 (0.774) | 0.497 vs 0.607 | 0.176 (0.312) |
| sectoral bridge [rt-SA] (reference) | 1.506 vs 1.387 | 0.577 (0.490) | 0.427 vs 0.607 | **0.097** (0.092) |
| M-AR [rt-SA] (reference) | 1.739 vs 1.387 | 0.201 (0.134) | 0.599 vs 0.607 | 0.886 (0.931) |

Reading (no ensemble designed here):

1. Late in the cycle, three models (DFM-MM, BVAR, sectoral bridge) beat Adaptive-IC at p < 0.10, with RMSE about 0.37 to 0.44 against 0.61. Adaptive-IC's late weakness is a member problem: it has no flash-aware member.
2. Early in the cycle, no new model is significantly better than Adaptive-IC on 31 quarters. The DFM-MM has the largest point gain (0.78 of IC at -120/-105).
3. The level models' edges overlap in timing with the sectoral bridge late in the cycle; the early-cycle edge is the DFM-MM's.
4. Whether a redesigned ensemble is worth pre-registering is the owner's call. This table says the late-cycle gain is real under fair SA, and the early-cycle gain is not yet established.

## 7. Runtimes (5 to 6 workers, shared machine)

| task | time |
|-|-|
| final-vintage back-test, 6 models x 603 origins (2010Q1-2026Q3) | 21 s |
| rt-m (3 monthly X13 per new release frontier, cached) | 60 s |
| rt-all (+ quarterly X13) | 75 s |
| mechanism (about 700 concurrent X13 runs) | a few minutes, not timed |
| scoring with 6 Adaptive-IC recombinations | about 1 minute |

## 8. Caveats

- **Concurrent X13 only.** "Real time" here means concurrent X13 on the final-vintage NSA data. Data revisions to the NSA levels (national-accounts revisions, up to 0.35pp in monthly GDP in 2026) are not modelled: there is no vintage archive. Both effects would hit the level models harder than the YoY models.
- **X13 specification held fixed.** It runs with the project's settings: automatic transform, outlier detection on, no trading-day regressors. A statistical office re-selects its ARIMA and outliers over time; that is not replicated.
- **Final target.** `y_true` is final-vintage `g_pbiq` throughout, so real-time models are scored against a target that itself carries about 0.13pp of SA revision. This penalises every real-time row equally in expectation. The level models also carry a 0.14pp identity floor under real-time SA (BVAR note, section 5).
- **Adaptive-IC under rt-all** is recombined on real-time member rows with production settings. The information index is unchanged by construction (availability only).
- **Post hoc rows.** The BVAR and DFM-MM real-time-SA rows are post hoc variants of models whose primary (pre-registered) specs used full-sample SA. The level carry is a benchmark. None of them was tuned on these scores, but this table is a post hoc comparison, not a pre-registered test.
- **Sample and multiple testing.** 31 quarters. The early-lead DM tests have low power: a DM t of 2 needs a mean loss differential of about 0.36 of its sd. Several comparisons are run, so p-values around 0.05 to 0.10 should not be read in isolation.
- **Bridge(leaders)** has no value at -120..-75 by design. It is a member, not a column of the decision table.

## 9. Files

- `notebooks/peru/nowcast/eval_sa_lookahead.py` (subcommands: check, backtest, mechanism, score)
- `notebooks/peru/nowcast/output/sa_lookahead_2026-12-04/`:
  - back-tests: `bt_final.parquet`, `bt_rt-m.parquet`, `bt_rt-all.parquet`;
  - checks: `replication.json`, `x13_replication.csv`, `sa_inputs.json`;
  - final vs real-time: `rmse_final_vs_rt.csv`, `dm_final_vs_rt.csv`;
  - mechanism: `mechanism_monthly.csv`, `mechanism_quarterly.csv`, `mechanism_summary.csv`, `mechanism_quarterly_summary.csv`;
  - decision table: `rt_everyone_last10y.csv`, `rt_everyone_dm_vs_ic.csv`;
  - `runtimes.json`;
  - `_pinned/`: code at 96520e3 plus the input snapshot.
