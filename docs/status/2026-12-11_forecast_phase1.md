# Research: Peru forecast fan, phase 1 (candidate members and a sharper level fan), 2026-12-11

**Status: PRE-REGISTERED 2026-12-11, not yet run.** No phase-1 forecast or score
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

## Results

(to be written after the run)
