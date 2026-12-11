# Research: Peru forecast fan, phase 3 (a spread factor without a step), 2026-12-11

**Status: RUN 2026-12-11. Outcome: S3 (knots from the nowcast) replaces the
step, in production the same day. Accuracy unchanged; the band narrows by
0.02 pp at the median origin instead of 0.09, and by 0.28 instead of 1.16 at
the worst tenth.** Pre-registered 2026-12-11 (commit 6603e70), before the run. No phase-3 score had been
computed when this was written. Results go in a section at the end; nothing
above it changes after seeing them.

## Why

The published rule (C1, `2026-12-11_forecast_production.md`) multiplies the
spread of GDP growth by one factor for h = 1..3 and another for h = 4..7. On
the data of 8 December (0.764 and 0.618) the 90% band is 4.43 pp wide at h = 3
and 3.90 at h = 4, and 3.10 at h = 1 against 3.18 at the nowcast: the band
narrows as the horizon grows, twice. Before recalibration its width is
monotone (3.18, 4.06, 4.90, 5.80, 6.31, 6.67, 6.93, 7.07). The step is an
artefact of the grouping; the owner saw it on the page (2026-12-11). That
observation, on one origin, is all that was looked at.

## Design

Scoring only: the draws of `output/bt_p0` (arm a4), the 106 origins, 602 cells
and metrics of phases 0 to 2. Every candidate's factors use, at each origin,
only forecasts of the same lead made earlier whose target was published by the
origin, 2020 and 2021 out, as C1.

### Candidates

All start from C1's two real-time factors, k1 (h = 1..3) and k2 (h = 4..7),
unchanged, and only change how they are spread over the steps. No new
parameter is estimated.

- **S2 (knots).** Linear interpolation between k1 at h = 2 and k2 at h = 5.5
  (the centres of the groups), constant outside: k(1) = k(2) = k1,
  k(6) = k(7) = k2.
- **S3 (knots from the nowcast).** As S2 with a third knot, factor 1 at h = 0
  (the nowcast density is not rescaled): linear from 1 at h = 0 to k1 at h = 2.
- **S1 (line).** k(h) = a + b (h - 4), the pair (a, b) on the grid a = 0.40 to
  1.20 by 0.05, b = -0.10 to 0.10 by 0.01 that minimises the CRPS of the past
  cells of all steps together (two estimated numbers, as C1); a = 1, b = 0
  below 60 cells. Clipped to [0.40, 1.20].

### Metrics

- CRPS over the 602 cells and by horizon; HLN-DM against C1; coverage of the
  30, 60 and 90% bands.
- **Narrowing share**: the share of the 106 origins at which the 90% band is
  narrower at some step h than at step h - 1, for h = 1..7 (h = 0 is the
  anchor's band), by more than 0.02 pp.

### Rules (fixed now)

Material: 2% of C1's CRPS. Vetoed horizon: CRPS above C1's with DM p < 0.10.

1. A candidate **qualifies** if its CRPS is not materially worse than C1's, it
   has no vetoed horizon, and its narrowing share is lower than C1's.
2. Among the qualifying, the lowest narrowing share wins; within 5 points of
   share, the lowest CRPS; S2 before S3 before S1 if still tied (fewest
   assumptions first).
3. If none qualifies, the step stays and the narrowing is declared in the note.
4. A winner replaces the step in production (`forecast/var_fan.py`), with the
   acceptance checks of the production note repeated for the changed function.

### Declared limits

- A fourth round of comparisons on the same 46 target quarters; the criterion
  here is the shape of the band, with accuracy as a constraint.
- The interpolation knots (2 and 5.5) are the group centres, chosen before
  scoring and not tuned.

## Results (computed after the pre-registration above; nothing in it was changed)

Scoring `notebooks/peru/forecast_var/score_p3.py`, output `output/p3/`.

| rule | CRPS | vs C1 | DM p | vetoed h | cov30 | cov60 | cov90 | narrowing share |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| C1 (step) | 0.8023 | | | | 0.33 | 0.66 | 0.94 | 0.61 |
| S2 (knots) | 0.8022 | -0.01% | 0.66 | none | 0.33 | 0.67 | 0.94 | 0.51 |
| **S3 (knots from h0)** | **0.8021** | -0.02% | 0.93 | none | 0.33 | 0.68 | 0.95 | **0.49** |
| S1 (line) | 0.7992 | -0.38% | 0.17 | none | 0.33 | 0.67 | 0.95 | 0.74 |

CRPS by horizon, S3: 0.638 0.722 0.849 0.805 0.870 0.885 0.870 (C1: 0.639
0.722 0.854 0.801 0.869 0.885 0.870).

### Rules applied

1. S2 and S3 qualify (CRPS within 2%, no vetoed horizon, lower narrowing
   share). S1 does not: its share is higher than the step's.
2. S3 has the lowest share (0.49); S2 is within 5 points (0.51), so the lowest
   CRPS decides: S3 (0.8021 against 0.8022). **S3 replaces the step.**

### Reading (the breakdown below was computed after the rule was applied)

- The three shapes are the same forecast for accuracy: the differences are in
  the fourth decimal of the CRPS. The choice is about the shape of the band.
- **The pre-registered metric understates the gain.** It counts any narrowing
  above 0.02 pp. Share of origins narrowing at each step h = 1..7: step 0.08,
  0, 0, **0.56**, 0, 0.07, 0.14; S3 0.01, 0, 0, 0.19, 0.35, 0.25, 0.14; no
  factor at all 0, 0, 0, 0, 0, 0.07, 0.15. The size of the worst narrowing per
  origin: median 0.09 pp with the step and 0.02 with S3; worst tenth 1.16 pp
  against 0.28 (0.10 with no factor).
- **Some narrowing remains and is not an artefact.** With S3 the factor still
  falls from h = 2 to h = 5.5 while the model's own width flattens, so the
  band is often flat or a few hundredths narrower between h = 4 and h = 6; and
  the model's own band narrows at h = 6 or 7 at 15% of origins (base effects
  of an unusual quarter leaving the window).
- S1 has the best CRPS (-0.4%, not significant) and the worst shape: a line
  that falls through h = 7 narrows the band at the far end.

### In production

`forecast/var_fan.py:spread_factors` builds the per-step path by interpolation
(`metadata.VAR_FAN[...]["spread"]["knots"]`); the two estimated factors, the
record and both engines are unchanged (the payload already carried one factor
per step). On the data of 8 December: factors 1, 0.882, 0.764, 0.722, 0.681,
0.639, 0.618, 0.618; 90% band width 3.18, 3.58, 3.74, 4.19, 4.30, 4.26, 4.28,
4.37 pp (with the step: 3.18, 3.10, 3.74, 4.43, 3.90, 4.12, 4.28, 4.37);
medians unchanged; 2027 growth 2.30 (0.57 to 4.04). 407 tests pass; the site
export and the edition check pass on a copy of the run.
