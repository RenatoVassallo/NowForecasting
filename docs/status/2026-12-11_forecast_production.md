# Peru forecast fan: the recalibrated level BVAR in production, 2026-12-11

**Status: ACCEPTANCE CRITERIA WRITTEN 2026-12-11, before the production code
existed.** Owner decision 2026-12-11: implement C1 of the forecast lab
(`2026-12-11_forecast_phase0.md` to `phase2.md`) as the published fan. The
results go in a section at the end; nothing above it changes afterwards.

## What production must compute

1. **The model.** The published BVAR (same variables, order, lags, prior, COVID
   scaling, h0 anchors, observed cells) with Peru's GDP entering as 100 times
   the log of its seasonally adjusted level, the run's own vintage. YoY growth
   is recovered by identity, `yoy(h) = level(h) - level(h-4)`.
2. **The payload stays in YoY units.** The map from the level path to the YoY
   path is linear and time-invariant, so the stacked YoY path of a draw is
   still `m + M eta` with `M` block lower Toeplitz (impulse blocks
   `Theta_j - e e' Theta_{j-4}`). The browser engine, the annual bands and the
   output gap therefore read the same payload as before.
3. **The spread factor.** Per horizon group (h = 1..3, h = 4..7) the factor
   that minimises the CRPS of the level model's own past forecasts, grid 0.40
   to 1.20 by 0.05, targets published by the origin, 2020 and 2021 out, 1 when
   fewer than 30 cells: the lab's rule. The record is a frozen calibration
   asset (`calibration/peru_fan_level_backtest.parquet`): the lab's 106 origins
   by 7 horizons, each forecast as 199 quantiles, with the outcome.
4. **Applied as an affine map of the path**, `y' = med + k (y - med)` per
   quarter, `med` the predictive median of that quarter under the conditions in
   force. In the engine: each draw's conditional Gaussian has its mean and sd
   mapped; a linear combination `a . y'` has the sd of `(a k) . y`.

## Choices that the lab did not settle (declared)

- **The factor between the lab's two leads.** The lab scored origins 90 and 45
  days before the h0 quarter's publication, each with its own record. The
  factor at h = 1..3 differs by lead in every origin since 2016 (0.85 at 90
  days, 0.70 to 0.80 at 45). A production origin has any lead: the factor is
  interpolated linearly in the lead between the two records and held constant
  outside them. It equals the scored rule at both lab leads and has no jump
  between editions. (The figures shown to the owner on 2026-12-11 pooled the
  two leads, 0.75 and 0.60: the production numbers will differ slightly.)
- **Scenarios.** The lab scored the unconditional fan only. The scenario tool
  applies the same factor around the scenario's own median: the claim is that
  the model overstates its dispersion by that factor, whatever is conditioned
  on. Untested.
- **The record does not grow by itself.** It ends with the lab's last origin
  (h0 2026Q2). Refreshing it is a deliberate act (rerun the back-test, replace
  the asset and the manifest), due once a year.

## Acceptance criteria (fixed now)

A. **Asset fidelity.** The factors computed from the 199-quantile record with
   the production function, same lead, equal the lab's (`output/p1/
   cal_factors.csv`, from 2000 draws) at no fewer than 100 of the 106 origins
   in both groups, and never differ by more than one grid step.
B. **Replication of the model.** On the run `2026-12-08__124024`, the
   production fan BEFORE recalibration against the lab's simulated level fan
   of the same origin (`compare_today.py`, 4000 paths, same anchors): medians
   within 0.10 pp and 90% band edges within 0.25 pp at every horizon. (Chains
   of the production length move the edges by about 0.1 pp; the lab's 4000
   simulated paths by about 0.2.)
C. **Exactness of the change of units.** The YoY payload passes the block
   Toeplitz check, and simulated level paths differenced by hand match the
   engine's YoY moments (mean and sd per quarter within Monte Carlo error).
D. **One engine.** `publish/web/scenario_engine.js` and
   `forecast/scenario.py:Engine` agree on the recalibrated fan and on a
   scenario to 1e-6, as the existing test requires without the factor.
E. **Nothing else moves.** h0 is the published nowcast density at every band;
   with all factors at 1 and no level series the module returns the published
   v1 fan of that run to the third decimal.
F. The full test suite passes.

The published edition of 8 December is not rewritten: the new fan goes out
with the next scheduled run (22 December 2026).

## Results

(to be written after the implementation)
