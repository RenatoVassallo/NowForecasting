# Research: Peru forecast fan, phase 3 (a spread factor without a step), 2026-12-11

**Status: PRE-REGISTERED 2026-12-11, not yet run.** No phase-3 score had been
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

## Results

(to be written after the run)
