# Research: Peru GDP forecast h = 0..7 from a quarterly VAR with draw-based fans, 2026-12-04

**Status: CLOSED 2026-12-04. Outcome: BVAR v1 with the recentred h0 anchor is the
documented model of this lab; production's h > 0 forecast is unchanged.** See
"Decision" at the end.

Research only. Production pipeline not run by this lab, MIDAS and MacroPy
repositories untouched. Lab driver and outputs: `notebooks/peru/forecast_var/`
(git-ignored). Reusable machinery: `forecast/conditional.py`, tests in
`tests/test_forecast_conditional.py`.

## Pre-registration

Written at 2026-12-04 19:00 CET, after building the data snapshot, the
conditional-forecast module and its synthetic tests, and after timing one
estimation of each family (BVAR p=5: 1.6 s for 2000 draws; TVP-SV p=5: 6.3 ms
per Gibbs sweep at the full sample). No out-of-sample forecast had been
computed for any model when this section was written.

### Data and information sets

- Variables, quarterly, dated at the first day of the end month, recursive
  order `[china, tot, conf, gdp]`:
  - `gdp`: Peru real GDP growth YoY % (`g_pbiq`, 100 log difference of the
    BCRP SA quarterly level), published 51 days after quarter end;
  - `china`: China real GDP growth YoY % (`gdp_yoy`, the China satellite's
    target), 18 days;
  - `tot`: terms of trade YoY % (`g_tdi`, 100 log difference of the monthly
    index), quarterly mean of the released months, 40 days per month;
  - `conf`: BCRP `exp_eco3m` (economy outlook, 3 months), quarterly mean of
    the released monthly levels, 7 days per month.
- Source: the immutable run `output/runs/2026-12-04__183126/data`, final
  vintage. A cell is known at origin t when period end + delay <= t.
- Sample: 2002Q2 (first complete quarter of `exp_eco3m`) to the quarter
  before h0. Expanding window, re-estimated at every origin.

### Origins

- h0 quarter Q runs from 2011Q2 to 2026Q2, skipping Q in 2020-2021 (never
  scored, so never run): 53 quarters.
- Two origin sets matching the site's information states, relative to the
  publication of Q (quarter end + 51 days): lead -90 (two days after the
  previous quarter's GDP release) and lead -45. 106 origins per family.
- At both leads every VAR row through Q-1 is complete (checked in code). At
  h0: lead -90 has one released month of `conf` and none of `tot`; lead -45
  has two months of `conf` and one of `tot`; China's h0 quarter is never out.
  Released h0 months enter as HARD conditions on the h0 quarterly value (the
  mean of the released months). This treats a partial-quarter mean as the
  quarterly value; the error is small relative to the h >= 1 uncertainty for
  these persistent series, and it is declared, not modelled.

### h0 anchor

- EW3 = mean of `DFM (m/m)`, `BVAR (monthly)`, `Sectoral bridge` at lead L
  for quarter Q, from
  `notebooks/peru/nowcast/output/combo_2026-12-04/combos.parquet`.
- Residual pool for origin (Q, L): EW3 residuals `y_true - EW3` at the same
  lead L for quarters Q' published on or before the origin, Q' >= Q minus 10
  years (production lookback), Q' not in 2020-2021. No minimum size: the pool
  is what was knowable (5 quarters at the first origin, about 32 to 40
  later). Declared caveat: early pools are small.
- Per draw d: GDP at h0 is the hard condition `EW3 + u_d`, u_d drawn
  uniformly with replacement from the pool. The same u_d (common random
  numbers) feed every model and benchmark at that origin.

### Models (two families, nothing else selected on)

1. **BVAR**: MacroPy `BayesianVAR`, p = 5, constant, `prior_type=2`
   (Normal-inverse-Wishart with Minnesota moments, MacroPy defaults
   lambda1 0.2, lambda2 0.5, lambda3 1, lambda4 1e5, own first lag mean 1).
   Reason for type 2 over type 1: type 1 fixes Sigma at its OLS value, so
   the fan would omit covariance uncertainty; type 2 is also the project's
   `BVARNowcaster` convention. Lenza-Primiceri scaling on 2020Q1-2021Q4 with
   all 8 scales free (`covid_n_free=8`, because the YoY base effects put the
   largest outliers in 2021Q2, which the geometric decay after 3 free scales
   cannot reach), active once the sample reaches 2020Q1. 4000 sweeps, half
   burn-in: 2000 draws.
2. **TVP-SV**: MacroPy `TimeVaryingVAR(model="TVP-SV")`, p = 5,
   presample 5, the paper's default priors, data in their natural units,
   6000 sweeps, half burn-in, state paths stored every 3rd retained sweep
   (1000), 2 forward parameter paths per stored draw with drift (coefficients
   and log-volatilities follow their random walks over the horizon): 2000
   draws. No COVID treatment (stochastic volatility absorbs it). p = 5 is
   feasible (about 40 s per estimation), so no fallback to p = 2 and no
   reduced re-estimation frequency.

Forecast for both: H = 8 steps (h = 0..7), one Waggoner-Zha draw per
parameter draw, computed with `forecast.conditional` (affine map). The
UNCONDITIONAL product conditions only GDP at h0 (anchor draw) and the released
h0 months of `tot` and `conf`.

### Benchmarks (same anchor draws)

- **RW**: `y(Q+h) = anchor_d + delta_{d,h}`, delta drawn from the empirical
  h-step changes `y(t+h) - y(t)` of GDP over the estimation sample, pairs with
  t or t+h in 2020-2021 dropped.
- **AR**: AR(5) with constant on GDP alone, OLS on the estimation sample,
  rows whose dependent variable or any lag falls in 2020-2021 dropped;
  iterated from the anchor draw with i.i.d. bootstrap of the in-sample
  residuals (2000 paths).
- **Current production** (where a comparable back-test exists): the S1
  day-1 back-test (`calibration/peru_s1_day1.parquet`, origin = day 1 after
  the h0 quarter's end, about lead -50; harness horizon k is our h) with the
  production fan rule (`pipeline.lib.fan_calibration._fit_variant`, symmetric,
  no shift, COVID excluded at both ends, pool = day-1 errors knowable before
  the origin, MIN_POOL 30): a normal predictive, scored by closed-form CRPS.
  Compared with our lead -45 set on the common (base, target) sample.
  Secondary: the exact chain (`calibration/exact_chain.parquet`, S1-chain,
  origin day 30 after the h0 quarter's end, raw h = our h + 1) with the
  production day-30 fit; this has about 24 more days of information than our
  lead -45 origin, so it favours production. Lead -90 has no production
  analogue.

### Scoring and selection rule

- Cells: targets 2013Q1-2026Q3, h = 1..7, both lead sets; a cell is dropped if
  its base (h0 quarter) or its target is in 2020-2021.
- **Primary metric**: sample CRPS from the draws, averaged over all scored
  cells (h = 1..7, both lead sets, equal weight per cell).
- **Rule**: winner = family with the lower primary CRPS. If the HLN-corrected
  Diebold-Mariano test of the per-target-quarter loss differential (CRPS of
  each family averaged over every scored cell with that target quarter) has
  p > 0.10, keep the simpler family (BVAR). DM details: Newey-West Bartlett
  long-run variance with 6 lags, HLN factor with h = 7, Student t with n-1
  degrees of freedom, two-sided. The series skips the excluded quarters and
  is treated as consecutive.
- Reported, not selected on: per horizon CRPS of the winner versus RW and AR
  (ratio and DM p with per-target losses, NW lag h-1, HLN factor h);
  coverage of central 30/60/90 intervals (draw quantiles) with Wilson
  intervals; PIT histograms (10 bins); RMSE of the median; log score from a
  Gaussian KDE of the draws.
- **Ex-post conditional** (not a selection criterion): both families
  conditioned additionally on the realized `china`, `tot`, `conf` at
  h = 1..7 wherever realized (through 2026Q3), h0 edge as in real time.

### Validation of the machinery (thresholds fixed now)

1. BVAR unconditional: my simulator vs MacroPy `forecast` on the same
   posterior draws: mean, sd and 5/50/95 quantiles per variable and step,
   max |difference| / bootstrap MC standard error below 4.
2. BVAR conditional vs MacroPy `conditional_forecast(shock_uncertainty=True)`
   on the same draws and conditions: same statistic, same threshold.
3. Affinity: for 20 random condition paths, max |a + B c + e minus a direct
   per-draw SVD solve| below 1e-10.
4. TVP-SV unconditional: my `tvp_system` simulator vs MacroPy
   `TimeVaryingVAR.forecast(drift=True)`: same statistic, threshold 4.

### Today's forecast and scenarios

- Origin 2026-12-04 (lead -78), h0 = 2026Q4, data through 2026Q3, `conf`
  October released (one month), `tot` none. Anchor 3.1878 (run
  `2026-12-04__183126`) plus residuals resampled from that run's own pool
  (`domestic/peru_gdp/bands.parquet`, Ensemble, information bin 2, one
  residual per past quarter, last 10 years, 2020-2021 excluded: the 31
  residuals behind `pool_n = 31`).
- Unconditional fan 30/60/90 from the winner.
- Scenarios (hard conditions on `china`, `tot`, `conf` at h = 1..7):
  base = China satellite path of the same run
  (`blocks/china_path_uncertainty.csv`, centre) for `china`, the winner's own
  unconditional median path for `tot` and `conf`; optimistic / pessimistic =
  base +/- 1 sd of the h-step forecast error, all three variables in the same
  direction: for `china` the satellite's published scale `s` at that node,
  for `tot` and `conf` the sd of the winner's back-test errors of its
  unconditional median at that h (both lead sets, COVID excluded at both
  ends).
- Browser size check: MC standard error of the GDP 5% and 95% quantiles for
  D in {250, 500, 1000, 2000} (bootstrap), and the JSON size of
  `{a_d, B_d, e_d}` for the GDP rows at 3 decimals.

## Results (computed after the pre-registration above; nothing in it was changed)

Engine: MacroPy 0.3.3 wheel in `.venv-macos` (installed by the owner during
this work; it carries `TimeVaryingVAR`). The production pin must be MacroPy
>= 0.3.3 for the TVP-SV path; the BVAR path only needs `BayesianVAR`.
`forecast.tvp_system` reads TimeVaryingVAR internals (`draws`, `state_idx`,
`const_idx`, `_a_rows`, `_a_cols`, `kb`, `kf`): pin the version if it is used.

### 1. Validation of the machinery (all pass)

| check | statistic | value | threshold |
|:-|:-|:-|:-|
| (i) BVAR unconditional vs `BayesianVAR.forecast` | max abs diff / MC se over 32 cells x {mean, sd, q05, q50, q95} | 2.91 (sd), 2.39 (q50) | 4 |
| (ii) BVAR conditional vs `conditional_forecast(shock_uncertainty=True)` | same, free cells | 2.31 (q50), 2.29 (mean) | 4 |
| (ii) hard conditions hold | max abs violation | 3.3e-13 (own), 1.3e-13 (MacroPy) | |
| (iii) affinity, a + B c + e vs direct SVD solve, 20 random paths | max abs diff | 2.5e-13 (BVAR), 3.6e-13 (TVP-SV) | 1e-10 |
| (iv) TVP-SV unconditional vs `TimeVaryingVAR.forecast(drift=True)` | max abs diff / MC se | 2.06 (q95), 1.94 (q50) | 4 |

With 2000 draws per side the expected maximum of 160 roughly normal z
statistics is about 3, so these are consistent with identical distributions.
Today's scenario system: affine vs direct solve differ by 3.1e-13. Synthetic
unit tests: `tests/test_forecast_conditional.py`, 10 tests, about 2 s.

### 2. Scoreboard (602 cells per model: h = 1..7 x 2 lead sets, targets 2013Q1-2026Q3, COVID excluded at both ends)

| model | CRPS | RMSE of median | log score (KDE) | cov30 | cov60 | cov90 | width90 |
|:-|:-|:-|:-|:-|:-|:-|:-|
| **BVAR** | **0.978** | **1.74** | **-1.98** | 0.32 [0.29, 0.35] | 0.64 [0.61, 0.67] | 0.96 [0.94, 0.97] | 6.56 |
| RW (anchor held flat) | 1.279 | 2.24 | -2.30 | 0.35 | 0.69 | 0.98 | 11.31 |
| AR(5) on GDP | 1.699 | 3.67 | -10.50 | 0.30 | 0.57 | 0.85 | 7.13 |
| TVP-SV | 2.551 | 4.16 | -2.97 | 0.70 | 0.94 | 1.00 | 33.02 |

Coverage brackets: 90% Wilson intervals, which treat cells as independent;
overlapping horizons make them too narrow, and the same caveat applies to the
PIT KS p-values (0.000 for every model).

CRPS by horizon:

| h | BVAR | RW | AR | TVP-SV | BVAR/RW (DM p) | BVAR/AR (DM p) |
|:-|:-|:-|:-|:-|:-|:-|
| 1 | 0.807 | 0.837 | 1.547 | 2.528 | 0.96 (0.68) | 0.52 (0.12) |
| 2 | 0.780 | 1.013 | 1.542 | 1.864 | 0.77 (0.005) | 0.51 (0.12) |
| 3 | 0.846 | 1.272 | 1.781 | 2.216 | 0.67 (0.002) | 0.48 (0.10) |
| 4 | 0.880 | 1.419 | 1.905 | 2.396 | 0.62 (0.001) | 0.46 (0.09) |
| 5 | 1.066 | 1.466 | 1.950 | 2.971 | 0.73 (0.04) | 0.55 (0.12) |
| 6 | 1.196 | 1.533 | 1.673 | 2.834 | 0.78 (0.06) | 0.72 (0.08) |
| 7 | 1.334 | 1.489 | 1.501 | 3.154 | 0.90 (0.46) | 0.89 (0.25) |

BVAR coverage by horizon (30/60/90): h1 0.28/0.59/0.89, h2 0.24/0.66/0.96,
h3 0.33/0.67/0.98, h4 0.41/0.74/0.98, h5 0.37/0.67/0.98, h6 0.31/0.63/0.98,
h7 0.30/0.51/0.98. Lead -90: CRPS 1.005; lead -45: 0.951.

**Rule outcome.** BVAR 0.978 vs TVP-SV 2.551; HLN-DM on 46 target quarters:
statistic 2.62 (TVP-SV minus BVAR), p = 0.012. **Winner: BVAR** (it would be
kept even at a larger p, being the simpler family).

**Does the winner beat the benchmarks?** RW: yes at every horizon, with DM
p < 0.10 at h = 2..6, not significant at h = 1 (both share the anchor) or
h = 7. AR: lower CRPS at every horizon (ratio 0.46 to 0.89) with p < 0.10 only
at h = 4 and 6; the AR's poor overall score is concentrated in the bases
2022Q1-2022Q4, whose lags hold the 2021 base-effect prints (the AR excluded
COVID rows from estimation, never learned the 4-quarter echo, and forecast
+20 to -18). Pre-2020 bases only: BVAR 1.07, RW 1.25, AR 1.32, TVP-SV 1.89.

**TVP-SV.** Its fans explode: 90% width 9 at h1 rising to 47 at h7 before
2020, 40 to 64 after (the random-walk log-volatilities end high after COVID
and drift up over the horizon; 90 drifting states at T of 32 to 97). Its PIT
piles in the middle. With p = 5 the paper's priors are not usable for this
system and sample length.

**Bias.** The BVAR median over-predicts at long horizons before 2020 (mean
error -0.45 at h3, -1.04 at h5, -1.49 at h7; -1.13 over all pre-2020 cells,
+0.05 after 2022): the Minnesota-constant VAR reverts to the 2000s growth
mean, the secular-slowdown pattern seen for China. The PIT counts (10 bins,
low to high) are 70 102 88 75 64 60 50 48 31 14: outcomes sit in the lower
part of the fan and the right tail is too wide.

### 3. Against the current production h > 0 forecast (common sample, our lead -45 set)

| comparison | n cells | production CRPS | BVAR CRPS | RW | DM p (BVAR vs prod.) | prod. cov 30/60/90 | BVAR cov 30/60/90 |
|:-|:-|:-|:-|:-|:-|:-|:-|
| S1 day-1 + production fan rule (bases 2016Q4-2025Q4) | 154 | **0.809** | 0.884 | 1.254 | 0.36 | 0.34/0.61/0.97 | 0.33/0.67/0.98 |
| S1-chain day-30 + production day-30 fit (bases 2019Q2-2025Q4) | 105 | **0.764** | 0.798 | 1.313 | 0.82 | 0.43/0.72/0.89 | 0.43/0.77/0.99 |

By horizon (S1 day-1 sample): production 0.767 0.695 0.819 0.827 0.882 0.894
0.843; BVAR 0.824 0.688 0.798 0.784 0.956 1.088 1.255 (h = 1..7). The BVAR
is level with or better than production at h = 2..4 and clearly worse at
h = 5..7, where its upward bias bites. The chain comparison favours production
by construction (24 more days of information) and is shown for completeness.
**The BVAR does not improve on the current production forecast**; the
difference is not significant either way.

### 4. Ex-post conditional (scenario channel, not a selection criterion)

Conditioning additionally on the realized China, ToT and confidence at
h = 1..7: BVAR CRPS 0.978 to 0.893 overall, but by horizon 0.807 to 0.849,
0.780 to 0.929, 0.846 to 0.968, 0.880 to 0.911, then 1.066 to 0.887, 1.196 to
0.878, 1.334 to 0.824. Knowing the future path of the three variables HURTS at
h = 1..4 and helps a lot at h = 5..7 (mostly by correcting the long-horizon
mean reversion). The short-horizon loss says the VAR's contemporaneous
covariance between GDP and the scenario variables is not a reliable channel at
quarterly YoY frequency; scenario fans at h = 1..4 should be read as
"model-consistent", not as better forecasts. TVP-SV: 2.551 to 1.767.

### 5. Runtime

Per estimation, 7 parallel workers on 10 cores: BVAR (p = 5, LP, 4000
sweeps, plus all forecasts) mean 7.5 s, max 9.3 s (1.6 s for 2000 sweeps
alone on an idle core); TVP-SV (p = 5, 6000 sweeps) mean 68.7 s, max 106 s.
Whole back-test (106 origins x 2 families + benchmarks): 19.9 min wall.
Conditional-forecast algebra for 2000 draws x 32 path cells: well under 1 s.

### 6. Today's forecast (BVAR, origin 2026-12-04, h0 = 2026Q4)

Anchor 3.1878 plus the run's 31-residual pool (median -0.30, so the h0 median
is 2.89, not the published 3.19: resampling the pool carries its bias into the
centre; production's TPN keeps the mode at the nowcast). `conf` October
(49.5) conditioned at h0; `tot` not yet released for 2026Q4.

Unconditional fan (GDP YoY %, quantiles 5/20/35/50/65/80/95):

| h | quarter | lo90 | lo60 | lo30 | median | hi30 | hi60 | hi90 |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| 0 | 2026Q4 | 1.20 | 2.22 | 2.59 | 2.89 | 3.41 | 3.55 | 4.58 |
| 1 | 2027Q1 | 0.46 | 1.57 | 2.18 | 2.74 | 3.24 | 3.87 | 5.02 |
| 2 | 2027Q2 | -0.29 | 1.05 | 1.75 | 2.40 | 2.98 | 3.71 | 4.88 |
| 3 | 2027Q3 | -0.98 | 0.59 | 1.44 | 2.09 | 2.77 | 3.53 | 4.90 |
| 4 | 2027Q4 | -1.22 | 0.41 | 1.23 | 2.00 | 2.71 | 3.57 | 5.08 |
| 5 | 2028Q1 | -1.38 | 0.24 | 1.25 | 2.07 | 2.84 | 3.78 | 5.23 |
| 6 | 2028Q2 | -1.64 | 0.28 | 1.30 | 2.15 | 2.98 | 4.04 | 5.69 |
| 7 | 2028Q3 | -1.57 | 0.39 | 1.44 | 2.36 | 3.23 | 4.24 | 6.10 |

The h0 band is lumpy (31 residuals: hi30 3.41 next to hi60 3.55). For
reference, the published production path is 3.25, 2.98, 2.67, 2.44, 2.31,
2.23, 2.24 at h = 1..7 with a 90% width of 4.6 to 5.1; the BVAR median is
0.1 to 0.6 pp lower over h = 1..5 and its 90% width runs 4.6 to 7.7.

Scenarios (hard conditions on all three variables at h = 1..7; labelled
assumptions, not forecasts). Base: China = satellite path (4.39 to 4.65), ToT
and confidence = the BVAR's own unconditional medians (ToT 2.2 rising to 9.2,
confidence 47.6 rising to 51.5). Optimistic / pessimistic: all three shifted
together by +/- 1 sd (China: satellite scale s, 0.9 to 1.4; ToT: BVAR error sd
7.2 to 11.5; confidence: 5.2 to 6.1). GDP medians and 90% bands:

| h | quarter | base | base 90% | optimistic | opt. 90% | pessimistic | pess. 90% |
|:-|:-|:-|:-|:-|:-|:-|:-|
| 1 | 2027Q1 | 2.70 | [0.52, 4.88] | 2.69 | [0.53, 4.93] | 2.70 | [0.52, 4.91] |
| 2 | 2027Q2 | 2.42 | [0.17, 4.72] | 2.73 | [0.47, 5.03] | 2.10 | [-0.12, 4.46] |
| 3 | 2027Q3 | 2.23 | [-0.10, 4.39] | 3.11 | [0.73, 5.26] | 1.32 | [-1.03, 3.54] |
| 4 | 2027Q4 | 2.12 | [-0.14, 4.42] | 3.19 | [0.84, 5.47] | 1.02 | [-1.23, 3.42] |
| 5 | 2028Q1 | 2.17 | [-0.09, 4.52] | 3.33 | [1.00, 5.72] | 0.99 | [-1.41, 3.45] |
| 6 | 2028Q2 | 2.30 | [-0.01, 4.57] | 3.60 | [1.22, 5.91] | 0.99 | [-1.41, 3.37] |
| 7 | 2028Q3 | 2.45 | [0.18, 4.84] | 3.76 | [1.41, 6.23] | 1.12 | [-1.20, 3.51] |

Full tables: `notebooks/peru/forecast_var/output/today_fan_BVAR.csv`,
`today_scenario_paths_BVAR.csv`, figure `output/figures/today_fan_BVAR.png`.

### 7. Browser export

Per draw the browser needs `a_d + e_d` (7 GDP outputs; the noise does not
depend on the inputs, so it folds into a) and `B_d` (7 x 21: China, ToT,
confidence at h = 1..7). The h0 row is fixed by the anchor and dropped.

| draws | MC se of q05 / q95, unconditional (max over h1..7) | same, base scenario | JSON {a, B, e} 3 decimals | JSON {a+e, B} | gzip {a+e, B} |
|:-|:-|:-|:-|:-|:-|
| 250 | 0.40 / 0.31 | 0.24 / 0.22 | 279 KB | 242 KB | 58 KB |
| 500 | 0.35 / 0.23 | 0.19 / 0.16 | 558 KB | 483 KB | 114 KB |
| 1000 | 0.21 / 0.16 | 0.12 / 0.12 | 1116 KB | 966 KB | 226 KB |
| 2000 | 0.15 / 0.12 | 0.08 / 0.10 | 2232 KB | 1932 KB | 451 KB |

1000 draws keep the scenario 90% bounds within about 0.12 pp (one MC se) at
226 KB gzipped; the unconditional fan needs no browser computation (precompute
its quantiles from all draws). Example payload:
`output/browser_export_BVAR_1000.json`. The map is valid only for the fixed
selection (all three variables at all seven horizons); leaving a variable
"free" in the browser would need a second map per subset (8 subsets for three
variables, or one map per variable set the UI offers).

### 8. Caveats

- Final-vintage data with release lags (pseudo real time); GDP revisions and
  the nowcast members' seasonal-adjustment look-ahead
  (`2026-12-04_sa_lookahead.md`) are not modelled.
- Early anchor pools are tiny (5 at the first origin).
- h0 ragged edge: partial-quarter means are imposed as quarterly values.
- Conditioning does not reweight parameters by the imposed path (standard).
- Coverage intervals and PIT p-values ignore the overlap across horizons.
- The production comparator is scored from frozen calibration assets with
  the production fan rule refitted per origin; it is a normal predictive (the
  adopted symmetric TPN), scored in closed form.

### 9. Recommendation

1. **Do not replace the current production h > 0 forecast with this BVAR on
   accuracy grounds.** On the common sample the BVAR's CRPS is 9% worse than
   production (0.884 vs 0.809, DM p 0.36), level at h = 2..4 and worse at
   h = 5..7 because of its upward long-horizon bias. It does dominate RW, AR
   and TVP-SV.
2. **Drop TVP-SV** (p = 5) for this system: 2.6 times the BVAR's CRPS, fans
   of 30 to 60 pp.
3. If the owner wants the draw-based fan and browser scenarios now, the BVAR
   is the engine to use and the cost is a statistically insignificant density
   loss; `forecast/conditional.py` is ready for that. Before adopting it, the
   one fix with a clear diagnosis is the long-horizon mean (a steady-state
   prior, MacroPy `ss_mean`, or sum-of-coefficients shrinkage). That is a NEW
   variant: pre-register it and score it on the same design rather than
   tuning on these results.
4. Scenario fans at h = 1..4 are model-consistent but not more accurate (the
   ex-post conditional loses at those horizons); label them as such.
5. h0 centring: decide explicitly whether the anchor draws should carry the
   pool's bias (today 2.89 instead of 3.19) or be recentred on the nowcast
   like production's TPN mode.

## Pre-registration, variant 2

Written 2026-12-04 at 19:33 CET, after the owner approved the follow-up and
BEFORE any variant-2 forecast or score was computed. The spec is the owner's
and is not changed after seeing results. Everything not listed here is as in
variant 1: data snapshot (run `2026-12-04__183126`), 106 origins (h0
2011Q2-2026Q2, 2020-2021 skipped, leads -90 and -45), variable order
`[china, tot, conf, gdp]`, p = 5, 2000 draws, Lenza-Primiceri scaling on
2020Q1-2021Q4 with 8 free scales, release lags, h0 ragged-edge conditions and
the scoring code (`score.py` logic).

1. **BVAR-SOC (primary variant).** The variant-1 BVAR plus the
   sum-of-coefficients (Doan-Litterman-Sims) and dummy-initial-observation
   priors, with `lambda1`, `soc` and `dio` chosen by marginal likelihood at
   every estimation (Giannone-Lenza-Primiceri 2015), exactly as the production
   monthly BVAR does (`nowcast/state_space.py:_bvar_fit`):
   start values `mn_mean 1, lambda1 0.2, lambda2 0.5, lambda3 1, lambda4 1e5,
   soc 1, dio 1`; `select_hyperparameters(select=("lambda1", "soc", "dio"))`
   with MacroPy's default bounds (lambda1 in [0.01, 5], soc and dio in
   [0.1, 10]); two alternations with the Lenza-Primiceri scales when the
   sample reaches 2020Q1, one otherwise. The sampler is then built with the
   selected hyperparameters and the variant-1 settings (`prior_type=2`, 4000
   sweeps, half burn-in); its LP scales are re-estimated at construction
   given those hyperparameters. No subjective steady-state mean. A selected
   value within 1% of a bound is flagged.
2. **Anchor recentring, for every model in this round** (BVAR v1, BVAR-SOC,
   RW, AR): the resampled residuals are `u_d - median(pool)`, with the same
   seeds and resampled indices as variant 1, so the h0 median equals the EW3
   nowcast and only the spread comes from the knowable pool. v1, RW and AR
   are re-scored with the recentred anchor (so the prior effect is isolated);
   TVP-SV is dropped and not rerun. Outputs: `output/bt_v2/`.
3. **Selection rule** (both recentred): lower CRPS averaged over every scored
   cell (h = 1..7, both lead sets). If the HLN-DM p of the per-target-quarter
   loss differential (NW Bartlett 6 lags, HLN h = 7, t(n-1), two-sided)
   exceeds 0.10, keep the simpler model, BVAR v1.
4. **Against production**: S1 day-1 with the production fan rule (154
   cells) and, secondary, the exact chain day-30, both against the lead -45
   set on the common cells: CRPS overall and by h, DM p. "Significantly worse
   than production" means production has the lower CRPS and p <= 0.10, for:
   overall (per-base mean over all h, NW 6 lags, HLN h = 7); each h = 5, 6, 7
   (per-base, NW lag h-1, HLN h); and h = 5..7 pooled (per-base mean over
   h = 5..7, NW 6 lags, HLN h = 7).
5. **Diagnostics**: bias of the median by h before 2020 and after 2022,
   coverage 30/60/90 with Wilson intervals, 90% width by h, PIT counts, and
   the distribution of the selected `lambda1`, `soc`, `dio` across origins
   (bound hits flagged).
6. **Validation** as in variant 1 on the BVAR-SOC model at today's sample:
   unconditional and conditional moments vs MacroPy (max MC-se ratio < 4),
   hard conditions hold, affine vs direct solve < 1e-10. A SOC case is added
   to `tests/test_forecast_conditional.py` (coefficient layout with the dummy
   observations active).
7. **Today** (h0 = 2026Q4): nowcast 3.1878 and its 31-residual pool from run
   `2026-12-04__191904` (identical to `__183126`), recentred on the pool
   median; the winner's unconditional fan 30/60/90 for h = 0..7 and the
   base / optimistic / pessimistic scenarios with the variant-1 rule (China
   from that run's satellite path and scale; ToT and confidence sd from the
   winner's variant-2 back-test errors).

## Results, variant 2 (computed after the variant-2 pre-registration; nothing in it was changed)

Outputs: `notebooks/peru/forecast_var/output/v2/` (driver
`run_backtest_v2.py`, `score_v2.py`, `validate_v2.py`, `today.py BVAR v2`).

### V2.1 Validation (BVAR-SOC at today's sample: lambda1 0.48, soc 3.11, dio 0.10, 5 dummy rows)

| check | value | threshold |
|:-|:-|:-|
| no-shock path vs MacroPy `mean_forecasts`, same draws | max abs diff 7e-14 | |
| (i) unconditional vs `forecast`, max abs diff / MC se | 2.87 (q95) | 4 |
| (ii) conditional vs `conditional_forecast(shock_uncertainty=True)` | 3.15 (q95) | 4 |
| (ii) hard conditions hold | 3.1e-13 (own), 1.8e-13 (MacroPy) | |
| (iii) affine vs direct SVD solve, 20 random paths | 4.1e-13 | 1e-10 |

New unit test `test_bvar_system_with_soc_dio_dummies` (layout and affinity
with the dummies active); 11 tests pass in about 1.4 s. The forecast code path
did not change: SOC and DIO only alter the posterior.

### V2.2 Scoreboard (recentred anchor for every model; 602 cells each)

| model | CRPS | RMSE of median | log score | cov30 | cov60 | cov90 | width90 |
|:-|:-|:-|:-|:-|:-|:-|:-|
| BVAR-SOC | **0.928** | **1.68** | **-1.93** | 0.34 [0.30, 0.37] | 0.69 [0.66, 0.72] | 0.97 [0.95, 0.98] | 6.69 |
| BVAR v1 | 0.969 | 1.72 | -1.97 | 0.32 [0.29, 0.35] | 0.65 [0.61, 0.68] | 0.96 [0.94, 0.97] | 6.57 |
| RW | 1.286 | 2.27 | -2.31 | 0.35 | 0.69 | 0.98 | 11.31 |
| AR | 1.702 | 3.67 | -10.55 | 0.30 | 0.56 | 0.85 | 7.13 |

CRPS by horizon (h = 1..7):

| h | BVAR-SOC | BVAR v1 | RW | AR | SOC/v1 (DM p) | v1/RW (DM p) | v1/AR (DM p) |
|:-|:-|:-|:-|:-|:-|:-|:-|
| 1 | 0.881 | 0.805 | 0.831 | 1.557 | 1.09 (0.37) | 0.97 (0.71) | 0.52 (0.12) |
| 2 | 0.770 | 0.782 | 1.010 | 1.568 | 0.98 (0.80) | 0.77 (0.004) | 0.50 (0.11) |
| 3 | 0.820 | 0.846 | 1.271 | 1.812 | 0.97 (0.74) | 0.67 (0.001) | 0.47 (0.09) |
| 4 | 0.848 | 0.871 | 1.425 | 1.918 | 0.97 (0.83) | 0.61 (<0.001) | 0.45 (0.09) |
| 5 | 1.002 | 1.048 | 1.480 | 1.943 | 0.96 (0.71) | 0.71 (0.02) | 0.54 (0.11) |
| 6 | 1.066 | 1.175 | 1.549 | 1.646 | 0.91 (0.38) | 0.76 (0.03) | 0.71 (0.08) |
| 7 | 1.142 | 1.313 | 1.513 | 1.468 | 0.87 (0.17) | 0.87 (0.35) | 0.90 (0.29) |

**Rule outcome.** BVAR-SOC 0.928 vs BVAR v1 0.969 (4% lower), HLN-DM on 46
target quarters: statistic 0.32, p = 0.75. **p > 0.10, so the simpler model
is kept: the winner is BVAR v1 (recentred).** BVAR-SOC is lower at h = 2..7
and higher at h = 1; none of the per-horizon differences is significant.

The recentring itself moved v1 from 0.978 to 0.969.

**Bias of the median** (outcome minus median):

| model | period | h1 | h2 | h3 | h4 | h5 | h6 | h7 |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| BVAR v1 | bases before 2020 | -0.31 | -0.48 | -0.75 | -1.05 | -1.43 | -1.78 | -2.08 |
| BVAR v1 | bases 2022+ | 0.26 | 0.21 | 0.07 | -0.08 | -0.14 | -0.10 | 0.01 |
| BVAR-SOC | bases before 2020 | -0.06 | 0.01 | -0.09 | -0.28 | -0.66 | -1.10 | -1.48 |
| BVAR-SOC | bases 2022+ | 0.39 | 0.10 | -0.13 | -0.28 | -0.41 | -0.28 | -0.07 |
| RW | bases before 2020 | -0.29 | -0.39 | -0.61 | -0.80 | -0.94 | -1.19 | -1.56 |

The recentring raised the pre-2020 anchor (EW3 pools had negative medians),
so v1's pre-2020 long-horizon bias grew from -1.49 to -2.08 at h7. SOC/DIO
cuts the pre-2020 bias by roughly 0.6 to 0.8 pp at every horizon but does not
remove it; even RW over-predicts by 1.6 pp at h7 before 2020 (growth fell
over the window), so part of the bias is the data, not the prior.

**Coverage and width** (30/60/90; width90): v1 h1 0.28/0.58/0.90 (4.5) to
h7 0.30/0.52/0.98 (8.3); SOC h1 0.26/0.61/0.89 (4.6) to h7 0.32/0.70/0.99
(8.7). Both still over-cover at 90% for h >= 2 (0.96 to 1.00). PIT counts,
10 bins low to high: v1 64 107 89 71 69 58 54 48 29 13; SOC 33 84 93 82 63
61 72 47 45 22 (SOC's PIT is visibly flatter, less mass in the low tail).

**Selected hyperparameters across the 106 origins.** lambda1 0.26 to 0.54
(median 0.30), never at a bound. **soc sits at its upper bound 10 (the
loosest value, close to "off") at 68 of 106 origins**, otherwise 3.1 to 4.4.
**dio sits at its lower bound 0.1 (the tightest) at 90 of 106 origins**, max
0.23. Marginal-likelihood optimizer failures: 2 of 106. So the "SOC" variant
is in practice a tight dummy-initial-observation (co-persistence) prior with
SOC mostly switched off, and both selections are boundary solutions: the
bounds, not the data, determine them.

**Ex-post conditional**: SOC 0.928 to 0.919 overall; v1 0.969 to 0.893. Same
pattern as variant 1: worse at h = 1..4, better at h = 5..7.

**h0 centring.** With an even-sized pool the pool median is not itself a
residual, so the median of the resampled anchor draws differs from the nowcast
by half the middle gap: mean 0.05, max 0.34 pp across origins. Today's pool
has 31 residuals, so the h0 median equals 3.19 exactly.

Runtime per estimation (7 workers): BVAR v1 5.1 s, BVAR-SOC 5.2 s (two
marginal-likelihood alternations plus the sampler). Whole back-test: 2.8 min.

### V2.3 Against production (lead -45 set, common cells)

| comparison | cells | production | BVAR v1 (winner) | BVAR-SOC | RW |
|:-|:-|:-|:-|:-|:-|
| S1 day-1, overall | 154 | 0.809 | 0.883 (p 0.37) | 0.905 (p 0.49) | 1.254 |
| S1 day-1, h5..7 pooled | 54 | 0.874 | 1.092 (p 0.15) | 1.126 (p 0.12) | |
| S1 day-1, h5 | 20 | 0.882 | 0.958 (p 0.71) | 1.049 (p 0.52) | |
| S1 day-1, h6 | 18 | 0.894 | 1.092 (p 0.22) | 1.128 (p 0.19) | |
| S1 day-1, h7 | 16 | 0.843 | **1.259 (p 0.012)** | **1.222 (p 0.008)** | |
| chain day-30, overall | 105 | 0.764 | 0.794 (p 0.83) | 0.891 (p 0.71) | 1.313 |
| chain day-30, h5..7 pooled | 39 | 0.931 | 0.914 (p 0.99) | 1.042 (p 0.85) | |

S1 day-1 by horizon (h = 1..7): production 0.767 0.695 0.819 0.827 0.882
0.894 0.843; v1 0.813 0.685 0.798 0.786 0.958 1.092 1.259; SOC 0.948 0.640
0.746 0.794 1.049 1.128 1.222.

**Is the winner significantly worse than production?** Overall: no (p 0.37).
h5..7 pooled: no (p 0.15). h5: no. h6: no. **h7: yes (p 0.012, 1.26 vs
0.84, 16 bases).** BVAR-SOC is also significantly worse at h7 (p 0.008). On
the common (post-2016) sample SOC is not better than v1 (0.905 vs 0.883):
its full-sample gain comes from the pre-2016 bases.

### V2.4 Today's forecast (winner BVAR v1, recentred; run `2026-12-04__191904`)

Anchor 3.1878, pool of 31 (median -0.30) recentred: the h0 median is 3.19.

| h | quarter | lo90 | lo60 | lo30 | median | hi30 | hi60 | hi90 |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| 0 | 2026Q4 | 1.50 | 2.52 | 2.89 | 3.19 | 3.71 | 3.85 | 4.88 |
| 1 | 2027Q1 | 0.64 | 1.76 | 2.37 | 2.92 | 3.42 | 4.04 | 5.24 |
| 2 | 2027Q2 | -0.21 | 1.12 | 1.81 | 2.47 | 3.05 | 3.78 | 4.95 |
| 3 | 2027Q3 | -0.96 | 0.59 | 1.45 | 2.10 | 2.77 | 3.52 | 4.91 |
| 4 | 2027Q4 | -1.24 | 0.35 | 1.20 | 1.95 | 2.66 | 3.54 | 5.02 |
| 5 | 2028Q1 | -1.45 | 0.18 | 1.18 | 1.99 | 2.78 | 3.71 | 5.17 |
| 6 | 2028Q2 | -1.72 | 0.19 | 1.22 | 2.07 | 2.92 | 3.98 | 5.60 |
| 7 | 2028Q3 | -1.68 | 0.31 | 1.36 | 2.27 | 3.15 | 4.16 | 6.02 |

Scenarios (hard conditions on China, ToT, confidence at h = 1..7; base China =
satellite path 4.39 to 4.65, ToT 2.0 to 9.1 and confidence 47.6 to 51.3 =
the model's own medians; optimistic / pessimistic = +/- 1 sd jointly):

| h | quarter | base | base 90% | optimistic | opt. 90% | pessimistic | pess. 90% |
|:-|:-|:-|:-|:-|:-|:-|:-|
| 1 | 2027Q1 | 2.87 | [0.68, 5.03] | 2.84 | [0.70, 5.08] | 2.87 | [0.67, 5.09] |
| 2 | 2027Q2 | 2.47 | [0.26, 4.81] | 2.78 | [0.53, 5.11] | 2.17 | [-0.06, 4.54] |
| 3 | 2027Q3 | 2.24 | [-0.09, 4.39] | 3.12 | [0.75, 5.28] | 1.34 | [-1.01, 3.59] |
| 4 | 2027Q4 | 2.09 | [-0.16, 4.40] | 3.17 | [0.82, 5.44] | 0.99 | [-1.24, 3.40] |
| 5 | 2028Q1 | 2.14 | [-0.12, 4.47] | 3.29 | [0.97, 5.67] | 0.96 | [-1.43, 3.42] |
| 6 | 2028Q2 | 2.26 | [-0.04, 4.54] | 3.56 | [1.19, 5.86] | 0.96 | [-1.43, 3.35] |
| 7 | 2028Q3 | 2.41 | [0.16, 4.79] | 3.73 | [1.39, 6.18] | 1.09 | [-1.24, 3.47] |

Browser export unchanged in size: 1000 draws give about 0.12 pp MC error on
the scenario 90% bounds at 226 KB gzipped (`output/v2/browser_export_BVAR_1000.json`).

### V2.5 Recommendation

1. The pre-registered rule keeps **BVAR v1**. BVAR-SOC is 4% lower on CRPS
   and less biased before 2020, but the difference is far from significant
   (p 0.75), it is worse at h1, and its hyperparameters are boundary
   solutions (dio at the tight bound at 90 of 106 origins, soc at the loose
   bound at 68). Do not adopt it.
2. Keep the anchor recentring: the h0 median now equals the published
   nowcast (exactly today; within 0.05 pp on average in the back-test), and it
   slightly improved v1's CRPS.
3. Against production the conclusion of variant 1 stands: v1 is not better
   overall (0.883 vs 0.809, p 0.37) and is **significantly worse at h7** (p
   0.012); h5..7 pooled is not significant (p 0.15). Replacing the
   production h > 0 forecast with v1 trades a worse long end for a draw-based
   fan and browser scenarios. If that trade is accepted, a hybrid is the
   defensible design: the BVAR as the scenario engine (conditional fans,
   which also beat the unconditional at h = 5..7 ex post) while the headline
   unconditional path and bands at h >= 5 stay on production. That hybrid has
   not been back-tested here and would need its own pre-registration.

## Decision (2026-12-04): lab closed with v1 documented

- **Documented model:** BVAR v1 (VAR order china, tot, conf, gdp; YoY; p = 5;
  MacroPy `prior_type=2`, Normal-inverse-Wishart with Minnesota moments at the
  fixed MacroPy defaults lambda1 0.2, lambda2 0.5, lambda3 1; Lenza-Primiceri
  COVID scaling with 8 free scales; draw-based fans recentred on the published
  nowcast at h0). Variant 2 (sum-of-coefficients and dummy-initial-observation
  priors) is rejected: not significantly better (p 0.75) and its
  hyperparameters are boundary solutions.
- **Production is not changed.** The headline h > 0 path and bands stay on the
  production forecast: v1 is not better overall and is significantly worse at
  h7 (p 0.012).
- **Not pursued:** the hybrid (BVAR as scenario engine, production headline at
  h >= 5). It stays an untested idea; reopening it requires a new
  pre-registration, not a re-read of these results.
- `forecast/conditional.py` (path systems for BVAR and TVP-VAR draws,
  Waggoner-Zha conditional forecasts, CRPS and log score from draws) and its
  tests remain as reusable machinery; nothing in the pipeline imports them.
  The h0 recentring lives in the lab driver (`notebooks/peru/forecast_var/`).

