# Research: Peru BVAR fan, variant 3 (time-varying steady state from the real-time WEO), 2026-12-07

**Status: CLOSED 2026-12-07. Outcome: V3 not adopted (CRPS 0.968 vs 0.969, p 0.74); v1 stays.** Pre-registered 2026-12-07 10:05 CET. No variant-3 forecast or score
had been computed when this was written. Results go in a separate section
below; nothing in the pre-registration is changed after seeing them.

Follows `2026-12-04_forecast_var.md` (variants 1 and 2, closed). Since
2026-12-07 the published h > 0 forecast IS the BVAR v1 fan
(`forecast/var_fan.py`), so v1 is now the incumbent and the comparator.
Research only: the production pipeline, MIDAS and MacroPy are not changed by
this lab. Lab code: `notebooks/peru/forecast_var/` (git-ignored).

## Why

v1 reverts to the constant implied by its estimation sample (2002 onward,
the boom included). Before 2020 its median over-predicted by 1.05 pp at h4
and 2.08 pp at h7 (recentred anchor); after 2022 the bias is about zero.
Variant 2 (sum-of-coefficients and dummy-initial-observation priors) cut
that bias by 0.6 to 0.8 pp but was not significantly better (p 0.75), and its
hyperparameters sat on their bounds.

The suggestion under test: let the long-run mean move over time. The
anchor must be (i) known at every origin, so no two-sided filter; (ii) not
produced by this forecast, so not NowForecasting's own UC potential growth,
which is estimated on data augmented with the BVAR fan and smoothed on the
full sample (circular and forward-looking). The IMF WEO five-year-ahead
projection meets both; its real-time vintages are in the project cache.

**Hypothesis.** Tying GDP's long run to the real-time WEO anchor lowers the
CRPS of the fan, mostly at h >= 4 through a smaller long-horizon bias,
without hurting h <= 3.

**Known risk, declared before any result.** The WEO anchor itself lagged
the slowdown: the April 2014 round still had 5.8% for 2019, and the anchor only
fell below 4.5% from April 2015. If the anchor errs like the sample mean
does, the variant cannot help much before 2020. That is a possible outcome,
not a reason to change the design.

## Pre-registration

### Data (same design as variants 1 and 2, one input added)

- Variables and order `[china, tot, conf, gdp]`, YoY %, quarterly dated at
  the first day of the end month; delays gdp 51, china 18, tot 40 per month,
  conf 7 per month; sample from 2002Q2; expanding window; released h0 months
  of tot and conf as hard conditions (as before).
- **Snapshot: run `output/runs/2026-12-04__231130/data`.** The variant-1/2
  snapshot (`__183126`) and the lab's outputs no longer exist (2026-12-07
  cleanup), so **v1 is re-run on this snapshot** together with variant 3:
  both models see identical data. The documented v1 CRPS (0.969, recentred)
  is reported next to the re-run as a reproducibility check; no decision
  depends on it.
- **The anchor tau(t)**: WEO real GDP growth for Peru (`NGDP_RPCH`, `PER`) in
  year Y+5 of the latest round released on or before t, a round of year Y
  dated the 15th of its month. Rounds 2008-04 to 2025-04 (DBnomics; 2008-04
  to 2009-10 fetched into the lab's output, the production cache untouched),
  built by `notebooks/peru/forecast_var/weo_anchor.py` into
  `output/weo_tau.parquet`. Rules fixed now:
  - a round without a Y+5 value (2020-04) is skipped, the previous tau stays;
  - before 2008-04-15, tau = 5.5 (the first round's value): an imputation
    that touches only in-sample quarters 2002Q2 to 2008Q1, never an origin;
  - gaps on DBnomics: the September 2011, October 2025 and April 2026 rounds
    are missing, so origins between them and the next round use the previous
    one (the six origins with h0 2025Q4 to 2026Q2 use 2025-04; their scored
    horizons are h <= 3, where the anchor matters least);
  - the live round (IMF SDMX, cached as `2026-12-live`, the October 2026
    WEO) is dated 2026-10-15 and is used only for today's forecast.
- The anchor path (Y+5 value per round): 2008-04 5.5, 2008-10 6.5, 2009 5.5,
  2010-2014 between 5.5 and 6.0, 2015-04 4.51, 2015-10 4.01, 2016-2019 3.5 to
  4.0, 2020-10 3.80, 2021 3.25 then 3.17, 2022-2023 3.0, 2024 2.30 and 2.32,
  2025-04 2.50, live 3.0.

### Origins, anchor at h0, draws

As variant 2: h0 from 2011Q2 to 2026Q2 without 2020-2021 (53 quarters),
leads -90 and -45 (106 origins); 2000 draws; GDP at h0 = EW3 nowcast plus a
resampled residual from the knowable EW3 pool **recentred on the pool
median**, with the same seeds and resampled indices for every model (common
random numbers). EW3 from
`notebooks/peru/nowcast/output/combo_2026-12-04/combos.parquet`.

### Models

1. **v1 (incumbent, re-run)**: MacroPy `BayesianVAR`, p = 5, constant,
   `prior_type=2`, Minnesota moments at MacroPy defaults (lambda1 0.2,
   lambda2 0.5, lambda3 1, lambda4 1e5, own first lag mean 1),
   Lenza-Primiceri scaling on 2020Q1-2021Q4 with 8 free scales once the
   sample reaches 2020Q1, 4000 sweeps, half burn-in.
2. **V3, the variant under test (gap BVAR, Faust and Wright 2013; Clark
   2011)**: v1 with ONE change, Peru's GDP enters as the gap to the real-time
   anchor, `gdp_t - tau(end of quarter t)`; china, tot, conf unchanged; every
   prior and sampler setting as v1 (the constant stays, so the long run is
   tau(origin) plus whatever mean gap the data imply). Forecast: the gap
   draws plus tau(origin), held flat over h = 0..7; the h0 condition is
   `anchor_d - tau(origin)` on the gap. China stays in levels: one change at
   a time.
3. **V3-roll (secondary, reported, NOT eligible for adoption)**: v1 on a
   rolling window of the last 40 quarters before h0 (the production band
   lookback, 10 years), LP scaling when the window contains 2020Q1. It asks
   whether any gain comes from the external anchor or merely from
   forgetting the boom.
4. Benchmarks, as in variant 2: RW (anchor plus empirical h-step changes) and
   AR(5) on GDP, both on the same anchor draws.

A Villani steady-state prior with a constant mean (MacroPy `ss_mean`) is NOT
tested: one constant mean over 2002-2026 must fit the boom and the slowdown
at once, which is the problem being fixed, not a fix.

### Scoring and adoption rule

- Cells: targets 2013Q1-2026Q3, h = 1..7, both leads, a cell dropped if its
  base or its target is in 2020-2021 (602 cells per model, as before).
- **Primary metric**: CRPS from the draws, averaged over all scored cells
  (unchanged from variants 1 and 2, so the bar is the same).
- **Adopt V3 over v1 only if all three hold:**
  (a) V3's primary CRPS is lower;
  (b) the HLN-corrected Diebold-Mariano test of the per-target-quarter loss
  differential has p <= 0.10 (Newey-West Bartlett 6 lags, HLN factor h = 7,
  Student t with n-1 df, two-sided; the series skips the excluded quarters);
  (c) at no single h = 1..7 is V3 significantly worse than v1 (v1 lower and
  per-h DM p <= 0.10, per-target losses, NW lag h-1, HLN factor h).
  Otherwise v1 stays: it needs no external input.
- Adoption here means "recommended to the owner"; changing production
  (`forecast/var_fan.py`, the WEO feed in the run, tests) is a separate step
  that the owner decides.

### Reported, not selected on

- CRPS by h for v1, V3, V3-roll, RW, AR; DM p of V3 vs v1 and V3-roll vs v1
  per h; h = 5..7 pooled.
- Bias of the median by h for bases before 2020 and from 2022 (the mechanism:
  V3 should shrink the pre-2020 long-horizon bias; if it does not, the
  hypothesis fails even if CRPS moves).
- The implied long-run mean of GDP per origin from the posterior mean
  coefficients, `(I - A_1 - ... - A_p)^{-1} c` (plus tau for V3), for v1 and
  V3: does V3's long run actually follow tau?
- Coverage 30/60/90 with Wilson intervals, 90% width by h, PIT counts (10
  bins), RMSE of the median, log score (Gaussian KDE).

### Validation (thresholds fixed now)

1. Identity: at one origin, V3's level draws minus tau(origin) equal the gap
   BVAR's draws to 1e-12 (the transform is the only new code path; the
   conditional-forecast machinery is the one validated in variant 1).
2. The h0 condition holds: V3's GDP draws at h0 equal the anchor draws to
   1e-10.
3. The v1 re-run is reported against the documented 0.969 (no threshold).

### Today's forecast

Origin 2026-12-04, h0 2026Q4, run `2026-12-04__231130` (nowcast 3.1878, its
31-residual pool, recentred), tau = 3.0 (October 2026 WEO, year 2031). The
v1 and V3 fans side by side, quantiles 5/20/35/50/65/80/95, h = 0..7.

## Results (computed after the pre-registration above; nothing in it was changed)

Driver `run_backtest_v3.py`, scoring `score_v3.py`, today `today_v3.py`
(`notebooks/peru/forecast_var/`, outputs in `output/bt_v3/` and `output/v3/`).
106 origins, 4.2 min wall on 7 workers; about 5.4 s per estimation for each
model.

### Validation

| check | value | threshold |
|:-|:-|:-|
| V3 level draws minus tau(origin) vs gap draws, max abs | 1.8e-15 | 1e-12 |
| GDP at h0 vs anchor draws (v1 and V3), max abs | 2.2e-13 | 1e-10 |
| v1 re-run CRPS vs documented | 0.9686 vs 0.969 | none |

The v1 re-run reproduces variant 2's v1 to the third decimal, by horizon as
well (0.805, 0.782, 0.846, 0.871, 1.048, 1.175, 1.313): the `__231130`
snapshot carries the same data as `__183126`.

### Scoreboard (602 cells per model, recentred anchor, common random numbers)

| model | CRPS | RMSE of median | log score | cov30 | cov60 | cov90 | width90 |
|:-|:-|:-|:-|:-|:-|:-|:-|
| V3 | **0.968** | 1.72 | -1.97 | 0.34 [0.31, 0.37] | 0.67 [0.64, 0.70] | 0.95 [0.94, 0.96] | 6.61 |
| BVAR v1 | 0.969 | 1.72 | -1.97 | 0.32 [0.29, 0.35] | 0.65 [0.61, 0.68] | 0.96 [0.94, 0.97] | 6.57 |
| V3-roll | 1.011 | 1.78 | -2.02 | 0.30 [0.27, 0.33] | 0.65 [0.62, 0.68] | 0.95 [0.93, 0.96] | 6.70 |
| RW | 1.286 | 2.27 | -2.31 | 0.35 | 0.69 | 0.98 | 11.31 |
| AR | 1.702 | 3.67 | -10.55 | 0.30 | 0.56 | 0.85 | 7.13 |

CRPS by horizon and DM against v1 (per-target losses, NW lag h-1, HLN h):

| h | v1 | V3 | V3/v1 (DM p) | V3-roll | roll/v1 (DM p) |
|:-|:-|:-|:-|:-|:-|
| 1 | 0.805 | 0.838 | 1.04 (0.31) | 0.812 | 1.01 (0.88) |
| 2 | 0.782 | 0.843 | 1.08 (0.34) | 0.883 | 1.13 (0.09) |
| 3 | 0.846 | 0.892 | 1.05 (0.58) | 1.002 | 1.18 (0.05) |
| 4 | 0.871 | 0.867 | 1.00 (0.96) | 1.006 | 1.15 (0.11) |
| 5 | 1.048 | 1.005 | 0.96 (0.74) | 1.096 | 1.05 (0.43) |
| 6 | 1.175 | 1.121 | 0.95 (0.72) | 1.130 | 0.96 (0.44) |
| 7 | 1.313 | 1.251 | 0.95 (0.69) | 1.192 | 0.91 (0.17) |

h = 5..7 pooled: V3 1.124 vs v1 1.176 (p 0.64); V3-roll 1.138 (p 0.55).

**Rule outcome.** (a) V3 lower: yes, 0.968 vs 0.969 (0.1%). (b) HLN-DM on
46 target quarters: statistic 0.34, p = 0.74: **no**. (c) No horizon
significantly worse: yes. **V3 is not adopted; v1 stays.** V3-roll is worse
than v1 overall (1.011, p 0.80) and significantly worse at h = 2 and 3.

### Mechanism: the long run moves, the bias changes sign

Implied long-run mean of GDP (posterior-mean coefficients), averaged over the
origins of each base year:

| base year | tau(origin) | v1 | V3 | V3-roll | mean gap in sample |
|:-|:-|:-|:-|:-|:-|
| 2011-2013 | 5.7 to 6.0 | 6.0 to 6.2 | 6.3 to 6.4 | 6.1 to 6.2 | +0.3 to +0.4 |
| 2015 | 4.63 | 5.49 | 4.48 | 4.97 | -0.07 |
| 2016-2019 | 3.6 to 3.8 | 4.7 to 5.3 | 3.4 to 3.6 | 3.1 to 4.7 | -0.1 |
| 2022-2023 | 3.0 | 4.4 to 4.5 | 2.6 to 2.7 | 2.7 to 3.0 | -0.5 |
| 2024-2026 | 2.5 | 4.2 to 4.3 | 2.1 to 2.4 | 2.6 to 3.3 | -0.5 to -0.6 |

V3's long run follows the anchor, as designed (v1's stays at 4.2 to 5.5
throughout). Bias of the median (outcome minus median):

| model | bases | h1 | h2 | h3 | h4 | h5 | h6 | h7 |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| v1 | before 2020 | -0.31 | -0.48 | -0.75 | -1.05 | -1.43 | -1.78 | -2.08 |
| V3 | before 2020 | +0.02 | +0.14 | +0.02 | -0.20 | -0.59 | -1.01 | -1.40 |
| v1 | 2022+ | +0.26 | +0.21 | +0.07 | -0.08 | -0.14 | -0.10 | +0.01 |
| V3 | 2022+ | +0.56 | +0.81 | +0.94 | +0.98 | +1.03 | +1.14 | +1.30 |

The mechanism prediction holds before 2020: the long-horizon over-prediction
falls by 0.7 to 0.9 pp at every h. After 2022 V3 **under-predicts** by about
1 pp at h >= 2, because the IMF's own anchor was too pessimistic: 2.3% in the
2024 rounds and 2.5% in April 2025, against realised growth of about 3 to
3.5%, and the in-sample mean gap (-0.5) pushes the long run lower still. The
two errors offset in the pooled CRPS. PIT counts (10 bins, low to high): v1
64 107 89 71 69 58 54 48 29 13; V3 47 39 57 67 61 75 75 68 77 36. V3 moves
the mass from the low tail to the high tail.

Exploratory, not pre-registered (descriptive only): CRPS at h = 5..7 by base
year. V3 is far better for the 2015-2018 bases (0.67 to 0.87 vs 1.12 to 1.32)
and worse for 2011-2013 and 2023-2025 (for example 2024: 1.09 vs 0.57). V3
wins when the IMF read the trend change correctly, and loses when it did not.
With about a dozen base years, the test cannot tell those episodes from
noise.

### Today (origin 2026-12-04, h0 2026Q4, tau 3.0 from the October 2026 WEO)

Implied long run: v1 4.06, V3 2.75. GDP YoY %, median [90% band]:

| h | quarter | v1 | V3 |
|:-|:-|:-|:-|
| 0 | 2026Q4 | 3.19 [1.50, 4.88] | 3.19 [1.50, 4.88] |
| 1 | 2027Q1 | 2.92 [0.64, 5.24] | 2.83 [0.53, 5.26] |
| 2 | 2027Q2 | 2.47 [-0.21, 4.95] | 2.38 [-0.51, 5.16] |
| 3 | 2027Q3 | 2.10 [-0.96, 4.91] | 1.91 [-1.16, 4.95] |
| 4 | 2027Q4 | 1.95 [-1.24, 5.02] | 1.74 [-1.38, 5.00] |
| 5 | 2028Q1 | 1.99 [-1.45, 5.17] | 1.71 [-1.68, 5.02] |
| 6 | 2028Q2 | 2.07 [-1.72, 5.60] | 1.83 [-1.79, 5.10] |
| 7 | 2028Q3 | 2.27 [-1.68, 6.02] | 2.01 [-1.72, 5.33] |

The two paths differ by at most 0.3 pp within h <= 7, although their long
runs are 1.3 pp apart. At these horizons the fan is driven by persistence
from the anchor, not by the steady state.

### Decision

- **Production unchanged: v1 remains the published BVAR fan.** The real-time
  WEO steady state gives no measurable gain (0.1%, p 0.74). Before 2020 it
  removes about half of the long-horizon bias; after 2022 it adds about
  1 pp of bias in the opposite direction. Using it would swap the model's
  error for the IMF's error.
- A rolling window does not substitute for the anchor: it is worse at
  h = 2..4 and only better at h7.
- Not tested, and each would need its own pre-registration: an equal-weight
  mixture of v1 and V3 (the biases have opposite signs, so pooling them
  could hedge); a looser anchor (the Villani prior with tau as a prior mean
  and a finite standard deviation, so the data can pull away from it).
