# Research: Peru forecast fan, phase 1 (candidate members and a sharper level fan), 2026-12-11

**Status: RUN 2026-12-11. Outcome: the recalibrated level fan (C1) replaces A4
(CRPS 0.802 vs 0.834, coverage 0.33 / 0.66 / 0.94); NO candidate enters the
pool, so the data do not support an ensemble for the forecast. The object for
production review is C1 alone. Production unchanged.** Pre-registered
2026-12-11 (commit 33a639b), before the run. No phase-1 forecast or score
had been computed when this was written. The only data looked at: the BCRP
12-month GDP expectation `exp_pbi12m` exists monthly from 2006-12 to 2026-10
with no gaps, in % (annual means 7.1 in 2008, 3.4 in 2017, 2.1 in 2023).
Results go in a separate section; nothing above it changes after seeing them.

Follows `2026-12-11_forecast_phase0.md`: the reference BVAR is now **A4** (GDP
as 100 x log SA level, YoY by identity; CRPS 0.834 against v1's 0.969), whose
fan is too wide (coverage 0.43 / 0.78 / 0.99). Research only: production, MIDAS
and MacroPy are not changed. Lab code: `notebooks/peru/forecast_var/`.

## Questions

1. Can the level fan be sharpened without losing its location gain?
2. Which models of a DIFFERENT mechanism add to A4 in an equal-weight pool?
3. Left open by phase 0: level + block exogeneity alone.

## Design

Identical to phase 0: snapshot `2026-12-04__231130`, order `[china, tot, conf,
gdp]`, delays, sample from 2002Q2, expanding window, 106 origins (h0 2011Q2 to
2026Q2 without 2020-2021, leads -90 and -45), 602 scored cells (targets 2013Q1
to 2026Q3, h = 1..7, base and target outside 2020-2021), recentred EW3 anchor
draws and the seeds of `run_backtest_v3.py`, 2000 draws per model. **A4 is not
re-estimated: its phase-0 draws (`output/bt_p0/`) are the comparator.**

"Known at the origin" below always means: quarter end + 51 days <= origin for
GDP, month end + 7 days <= origin for the survey.

### Candidates

**C1. A4-cal (recalibrated level fan).** A4's draws with their spread around
the median rescaled: `x' = med_h + k_g (x - med_h)`, one factor per horizon
group g (h = 1..3 and h = 4..7). At each origin `k_g` minimises the mean CRPS
of A4's OWN PAST forecasts at the same lead whose targets were published on or
before the origin (base and target outside 2020-2021), over the grid 0.40,
0.45, ..., 1.20. If a group has fewer than 30 such cells, `k_g = 1`. Real time
by construction: only forecasts and outcomes a forecaster at that origin held.

**C2. A7 (level + block exogeneity).** A4 with phase 0's `b_exo` mask (China's
equation without the lags of tot, conf, gdp; the terms of trade's without conf
and gdp), partial-quarter conditions kept.

**C3. A4-roll (short memory).** A4 estimated on the last 40 quarters before
h0 (Clark and McCracken 2010: averaging over windows protects against shifts
in the mean; a rolling window is their simplest instability device).

**C4. Glide (anchored path, error-based bands).** No VAR. With `tau_t` the
one-sided discounted mean of YoY GDP growth over the quarters known at t
(weights 0.95^j on the j-th most recent, 2020-2021 skipped) and direct
regressions without a constant, one per horizon,
`y(t+h) - tau_t = b_h (y(t) - tau_t) + e(t,h)`, OLS on the pairs known at the
origin with t from 2002Q2 and neither end in 2020-2021:
`y_d(Q+h) = tau + b_h (anchor_d - tau) + e_d,h`, where `tau` is computed at the
origin, `anchor_d` are the common anchor draws and `(e_d,1 .. e_d,7)` is the
residual vector of ONE base quarter drawn uniformly from the bases with all
seven residuals (cross-horizon dependence kept). The Faust and Wright (2013)
shape: from the nowcast toward a slow-moving local mean, with bands from the
rule's own errors (Reifschneider and Tulip 2019).

**C5. Survey glide.** No VAR. With `s_t` the BCRP 12-month GDP expectation
(`exp_pbi12m`), direct regressions without a constant
`y(t+h) - y(t) = c_h (s_t - y(t)) + e(t,h)`: the forecast moves from the
nowcast toward what firms and analysts expect, by a share `c_h` estimated per
horizon. History rows use the survey of the SECOND month of quarter t, from
2007Q1, pairs known at the origin with neither end in 2020-2021. At the origin
`s` is the latest released month (the first month of Q at lead -90, the second
at lead -45). `y_d(Q+h) = anchor_d + c_h (s - anchor_d) + e_d,h`, residual
vectors as in C4. If fewer than 12 pairs exist for a horizon at an origin, that
horizon uses `c_h = 0` and the RW benchmark's empirical changes.

### Pools (no new estimation)

For each of C2..C5 and for the YoY BVAR with block exogeneity (phase 0's A2
draws): **POOL(A4, X)**, the equal-weight mixture of 1000 draws of A4 and 1000
of X (the first 1000 of each).

### Metrics

As phase 0: CRPS over the 602 cells (primary), by horizon and base period,
mean error of the median, coverage 30/60/90 with width, PIT counts, HLN-DM
against A4 (per-target losses; 6 lags overall, h-1 by horizon). For C1 also the
path of `k_g` over time.

### Rules (fixed now)

**Material**: more than 2% of A4's overall CRPS. **Vetoed horizon**: CRPS
higher than A4's with DM p < 0.10. **Calibration distance**: |cov30 - 0.30| +
|cov60 - 0.60| + |cov90 - 0.90|.

1. **C1 replaces A4** as the level member if it is not materially worse than
   A4, has no vetoed horizon, and its calibration distance is smaller. (A
   sharper fan with equal accuracy is the more informative product, which is
   the stated goal.)
2. **C2 replaces A4** only if materially better with no vetoed horizon.
3. **Membership (C3, C4, C5, A2).** A candidate enters the phase-2 pool if
   POOL(A4, X) has a lower CRPS than A4 alone and no vetoed horizon. Its own
   CRPS is reported, not used: a member can be worse alone and still add.
4. If no candidate enters, phase 2 is the level member alone (A4 or C1) and
   the plan's "ensemble" is not supported by the data: said so plainly.
5. Phase 2 will pre-register the final mixture (members from rule 3, the
   level member from rules 1 and 2, and whether the recalibration of C1 is
   applied to members or to the pool). Production does not change in phase 1.

### Declared limits

- Eight comparisons on 46 target quarters; rules on thresholds, DM only as a
  veto; phase 3 re-scores the final object.
- C1's factor is fitted on A4's pseudo-real-time record, which starts with the
  2011Q2 base: the first origins run with `k = 1`, so the gain is understated
  early and the scored sample mixes calibrated and uncalibrated origins.
- C4 and C5 use in-sample residuals of their regressions as error draws:
  slightly optimistic bands.
- C5's survey history is short at the first origins (about 16 quarters); the
  12-pair floor is its guard.
- C4's discount (0.95) and C3's window (40) are fixed here, not tuned.

## Results (computed after the pre-registration above; nothing in it was changed)

Driver `run_backtest_p1.py`, scoring `score_p1.py`, outputs in `output/bt_p1/`
and `output/p1/`. 106 origins, 9.1 min wall on 7 workers.

### Scoreboard (602 cells per model; "vs A4" and DM against A4)

| model | CRPS | vs A4 | DM p | vetoed h | cov30 | cov60 | cov90 | width90 | cal. distance |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| A4 level (reference) | 0.834 | | | | 0.43 | 0.78 | 0.99 | 6.95 | 0.40 |
| **C1 A4-cal** | **0.802** | **-3.8%** | 0.02 | none | 0.33 | 0.66 | 0.94 | 5.59 | 0.13 |
| C2 A7 level + block | 0.860 | +3.1% | 0.15 | 7 | 0.42 | 0.76 | 0.99 | 6.90 | 0.37 |
| C3 A4-roll | 0.941 | +12.8% | 0.44 | none | 0.36 | 0.66 | 0.99 | 7.01 | 0.21 |
| C4 Glide | 1.472 | +76.5% | 0.001 | all | 0.26 | 0.50 | 0.96 | 9.07 | 0.20 |
| C5 Survey glide | 1.223 | +46.6% | 0.02 | all | 0.35 | 0.71 | 0.96 | 8.54 | 0.21 |
| A2 YoY + block | 0.948 | +13.6% | 0.06 | 1, 6, 7 | 0.32 | 0.65 | 0.96 | 6.53 | 0.13 |
| POOL A4 + A7 | 0.845 | +1.3% | 0.23 | none | 0.43 | 0.78 | 0.99 | 6.95 | |
| POOL A4 + roll | 0.859 | +2.9% | 0.67 | none | 0.40 | 0.78 | 0.99 | 7.17 | |
| POOL A4 + Glide | 1.056 | +26.6% | 0.004 | all | 0.39 | 0.75 | 0.99 | 8.40 | |
| POOL A4 + Survey | 0.955 | +14.4% | 0.07 | 1 to 5 | 0.41 | 0.81 | 0.99 | 8.17 | |
| POOL A4 + A2 | 0.868 | +4.0% | 0.12 | 1, 7 | 0.39 | 0.75 | 0.98 | 6.88 | |
| RW | 1.286 | | | | 0.35 | 0.69 | 0.98 | 11.31 | |

CRPS by horizon: A4 0.641 0.733 0.870 0.850 0.917 0.936 0.923; C1 0.639 0.722
0.854 0.801 0.869 0.885 0.870 (DM p against A4: 0.73 0.20 0.09 0.00 0.04 0.04
0.01). By base period (pre-2020 / 2022 / 2023+): A4 0.887 / 0.976 / 0.647; C1
0.862 / 0.992 / 0.580; A4-roll 0.809 / 0.988 / 1.260.

The recalibration factor, mean by base year (k = 1 until 30 past cells exist):
h = 1..3: 1.00 through 2013, then 0.81, 0.87, 0.82, 0.79, 0.81, 0.82 (2014 to
2019) and 0.77 to 0.81 from 2022; h = 4..7: 1.00 through 2013, 0.84, 0.81,
0.70, then 0.64 to 0.68 every year from 2017. C1's PIT counts: 63 81 64 77 67
67 62 63 48 10 (A4: 30 74 78 89 81 85 76 65 20 4).

### Rules applied

1. **C1 replaces A4.** Not worse (3.8% better), no vetoed horizon, calibration
   distance 0.13 against 0.40. The 90% band is 20% narrower (5.59 against 6.95
   pp) and covers 94%.
2. **C2 does not replace A4** (3.1% worse, h = 7 vetoed). Phase 0's open
   question is answered: block exogeneity is what hurts the level model at
   long horizons.
3. **No candidate enters the pool.** Every POOL(A4, X) has a higher CRPS than
   A4 alone.
4. **So the ensemble is not supported by these data.** Phase 2 as planned
   (an equal-weight mixture) has nothing to mix: the forecast object is the
   level BVAR with a recalibrated spread, alone.

### Reading

- **The plan's premise failed, and the reason is visible.** Pooling helps
  when members are of similar accuracy and err differently. Here one model is
  13 to 75% better than each candidate, so every pool is pulled toward the
  worse member. The two non-VAR candidates were mine and they are poor: the
  discounted mean behind the Glide lags the slowdown badly (5.8 in 2013, 4.5
  in 2017; pre-2020 bias of -3 pp at h = 5..7), and the survey regression
  extrapolates (slopes of 1.5 at h = 4..7) and over-predicts by 1.2 to 1.9 pp
  before 2020. This rejects THESE members, not combination in general; but no
  member of a different mechanism is on the table that comes within 10% of
  the level model.
- **The rolling window is the one instructive failure.** A4-roll is the best
  model before 2020 (0.809, long-horizon bias about -0.1 pp) and the worst
  after 2023 (1.260, bias +2.6 pp): its 40 quarters then hold 2020-2021. A
  short memory fixes the old bias and breaks on COVID.
- **The over-dispersion is structural and stable.** The factor settles at
  about 0.80 for h = 1..3 and 0.65 for h = 4..7 from 2017 on, through COVID and
  after. A stable factor is what makes a real-time recalibration safe; it also
  says the level model's own predictive variance is about 1.5 to 2.4 times too
  large at long horizons, which a model-based fix could address later.
- **Remaining weakness of the level model.** Its median under-predicts from
  2023 at long horizons (+0.45 to +0.86 pp at h = 4..7) and over-predicted on
  the 2022 bases (-1.6 to -1.8 at h = 4..5). C1 inherits both: recalibration
  moves the spread, not the centre.
- **Against the published fan.** C1 0.802 against v1 0.969: 17% lower CRPS,
  90% band 15% narrower (5.59 against 6.57 pp), coverage 0.33 / 0.66 / 0.94
  against 0.32 / 0.65 / 0.96.

### What is left before production (a decision for the owner)

- A production implementation of the level model in `forecast/var_fan.py`
  (the conditions are linear in the level, so the Rao-Blackwellised fan and
  the scenario engine apply; the browser payload and `forecast/annual.py` read
  YoY paths) and of the recalibration (the factor needs A4's back-test record:
  a frozen calibration asset, refreshed on a schedule).
- A pre-registered check that production reproduces the lab at the lab's
  origins, as was done for v1.
- The scenario tool: whether it moves to the level model with the forecast.
