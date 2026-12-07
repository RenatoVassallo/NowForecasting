# Peru Ensemble: non-finite members and the outlier rule (2026-12-07)

## What happened

The lab DFM (m/m) back-test held `+inf` at five 2020 origins. The EM of
`DynamicFactorMQ` does not impose stationarity: on samples that hold the
unmasked COVID collapse (the mask starts at 2021-07 origins) it fits an
explosive factor VAR (spectral radius 1.29 at 2020Q1 lead -1, 0.92 one quarter
earlier). The smoothed states reach 2e20, the m/m signal follows, and `exp()` of
the chained log level overflows. EM had converged (355 iterations): this is not
a convergence failure.

Production never published an infinite headline: the level challengers' guard
(`nowcast/state_space.py:_LevelChallenger._guard`) turns a non-finite or
out-of-bounds nowcast into NaN, and the combine masks non-finite members. The
gap was silence: the official artifact recorded `missing_members`, but nothing
reported it.

A sibling re-run of the members on 2008-2009 found FINITE absurd DFM forecasts
(-607, -102, -46, -34 against outcomes of +3 to +6). The guard's bounds
(`[min y - 10, max y + 10]` over the released target) caught all four in 2008
(about [-15, 20]), but they have widened to [-45.5, 45.4] since 2020Q2 and
2021Q2 entered the history: today the -34.4 of 2008Q4 (lead -1) would pass.

## Changes

1. Loud reporting: `pipeline/lib/nowcast_artifact.py:official_from` warns when a
   member is missing or dropped and stops on a non-finite headline; the nowcast
   stage adds a WARNING line to the run report (`missing_members_line`).
2. Outlier rule (`metadata.COMBINE["peru_gdp"]["outlier_pp"] = 9.0`,
   `nowcast.release_cycle.outlier_members`): with three finite members, a member
   more than 9 pp from their median is left out of the mean. Applied identically
   in the combine (`adaptive_combine`), the official artifact (realized weights,
   `dropped_members`), the news headline (`nowcast.news.headline_members`) and the
   site's weight reconstruction (`publish/site_export.quarter_path`).

## Evidence (pseudo real time, lab scripts git-ignored)

`notebooks/peru/nowcast/eval_combo_robust.py` and `eval_filter_insurance.py`,
both pre-registered in their docstrings. The members are the lab back-tests on
2008Q1-2026Q3 x 9 leads with the production guard emulated (it reproduces the
production NaN pattern exactly: 0 mismatches in 351 rows each for DFM and BVAR).

Threshold fixed from member forecasts only: 9 = ceil(2 x 4.08), the largest
normal-time deviation from the median (the bridge, 2022-2026).

| RMSE, pp, all leads        | mean (before) | median | rule 9 pp |
|----------------------------|---------------|--------|-----------|
| 2010-2026 ex-COVID         | 0.842         | 0.891  | 0.842     |
| last 10y ex-COVID          | 0.820         | 0.853  | 0.820     |
| GFC 2008-09, 2008 bounds   | 1.097         | 1.187  | 1.031     |
| GFC 2008-09, today's bounds| 1.886         | 1.185  | 1.031     |
| COVID ex 20Q2, 21Q2        | 6.557         | 6.105  | 6.251     |

- The rule fires in 0 of 531 normal-time rows; the median costs 6% there (DM
  p = 0.03) and was rejected.
- Injection (5% of normal rows, one member shocked by +-delta, 500 replications):
  mean RMSE 1.23 / 1.72 / 2.76 at delta 12 / 20 / 35 pp against 0.85 / 0.84 / 0.84
  with the rule; the rule is worse in at most 0.2% of replications.
- Crisis windows motivated the rule, so they describe it and cannot confirm it
  (8 quarters each, DM p 0.29 to 0.38). All 11 lab drops were correct (the dropped
  member was farther from the outcome than the mean of the other two).

On the production run 2026-12-04__231130 the rule changes 8 of 358 Ensemble rows,
all in 2020Q4 and 2021Q3 (outside the scored window and the band calibration);
2021Q3 improves at every lead, 2020Q4 is mixed. Live rows are unchanged.

## Limits

- It acts only with three finite members; if the guard already removed one, an
  absurd finite second member still reaches the mean.
- With three members it absorbs one outlier, not two on the same side.
- The threshold uses member dispersion through 2026 (no outcomes).
- The guard's widened bounds also rejected correct 2021Q2 forecasts (base
  effects): no published number depends on it; left as is.
