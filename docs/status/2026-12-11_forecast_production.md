# Peru forecast fan: the recalibrated level BVAR in production, 2026-12-11

**Status: IMPLEMENTED 2026-12-11; criteria A to F met. The next scheduled run
(22 December 2026) publishes the new fan.** Acceptance criteria written and
committed (775b0cc) before the production code existed. Owner decision 2026-12-11: implement C1 of the forecast lab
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

## Results (after the criteria above; nothing in them was changed)

Code: `forecast/var_fan.py` (`to_yoy`, `spread_factors`, `fan(level=, spread=)`),
`forecast/scenario.py` and `publish/web/scenario_engine.js` (payload `spread`,
version 4), `pipeline/stages/forecast.py` (`sa_log_level`, the asset),
`pipeline/config/metadata.py:VAR_FAN` (`target_level`, `spread`). Asset frozen by
`notebooks/peru/forecast_var/freeze_record.py` (700 rows, 840 KB, manifest updated).

| criterion | result |
|:-|:-|
| A. asset fidelity | factors equal the lab's at 104 of 106 origins in both groups (2 differ, one grid step); cell counts identical |
| B. the model replicated (run 2026-12-08__124024, before recalibration) | medians within 0.045 pp, 90% edges within 0.083 pp of the lab's simulated fan |
| C. change of units | block Toeplitz check passes on the real payload; hand-differenced simulated level paths equal the YoY path (test, exact) |
| D. one engine | JavaScript against Python on the real payload: 1.5e-14 on the fan, 1.1e-14 on a scenario; tests with and without the factor |
| E. nothing else moves | with the level and the factor off the stage returns the published v1 fan of that run to 4e-16; h0 row identical to the published one |
| F. tests | 406 passed |

Downstream, on a copy of that run with the new fan and payload: the output gap
stage runs (gap +0.29, 60% -0.58 to +1.13, against +0.25; potential growth 2.76
against 2.80); the full site export and `publish.edition.check_local` pass with
no problem; calendar-year growth 2026 unchanged (3.19), 2027 at 2.30 (band
0.63 to 3.99) against 2.34 (0.32 to 4.35).

### The fan the new code gives on the data of 8 December (not published)

Factors at that origin (lead -74 days): 0.764 at h = 1..3, 0.618 at h = 4..7.

| quarter | published (YoY BVAR): median [90%] | new: median [90%] |
|:-|:-|:-|
| 2026Q4 | 3.00 [1.29, 4.47] | 3.00 [1.29, 4.47] |
| 2027Q1 | 2.73 [0.48, 4.98] | 2.66 [1.09, 4.19] |
| 2027Q2 | 2.38 [-0.14, 4.89] | 2.67 [0.80, 4.54] |
| 2027Q3 | 2.13 [-0.61, 4.84] | 2.00 [-0.21, 4.22] |
| 2027Q4 | 2.06 [-0.92, 5.00] | 1.82 [-0.13, 3.78] |
| 2028Q1 | 2.15 [-1.10, 5.35] | 1.74 [-0.32, 3.80] |
| 2028Q2 | 2.32 [-1.19, 5.76] | 1.80 [-0.35, 3.93] |
| 2028Q3 | 2.51 [-1.22, 6.15] | 1.86 [-0.33, 4.04] |

Scenario medians at h = 7 with the page's presets on the three variables: base
2.08, optimistic (+1 sd) 3.70, pessimistic (-1 sd) 0.46; the three are ordered
at every horizon.

### Found while implementing (not a change of the model)

MacroPy's `BayesianVAR` keeps only stationary draws (companion roots below 1,
hard-coded). With GDP in levels the Minnesota prior is centred on a unit root
that the sampler then excludes: this is the mechanism behind the decaying
growth diagnosed in phase 2. It was the same in every lab run, so the scores
stand. A level BVAR without that truncation is a variant nobody has tested; it
needs an option in MacroPy.

### Amended the same day (phase 3)

The factor per step is no longer a step: it is interpolated between 1 at h0,
the first group's factor at h = 2 and the second's at h = 5.5
(`2026-12-11_forecast_phase3.md`). The table above shows the step version;
the bands of the interpolated one are in that note. The page's fan chart
draws 20 quarters of history, never before 2022Q1 (it drew 12).

### Not done here

- The 8 December edition is not rewritten.
- The record's yearly refresh is a manual act (due December 2027).
- The methodology note (sections 4, 6 and 7, the seven-origins figure) is
  rebuilt; its PDF and the page's one-paragraph description go to the site's
  `develop` and reach the public site with the 22 December edition.
