# Research: Peru forecast fan, phase 0 (audit of the BVAR's connections), 2026-12-11

**Status: PRE-REGISTERED 2026-12-11, not yet run.** No phase-0 forecast or score
had been computed when this was written. Feasibility only was checked on one
in-sample fit (2026Q2, lead -45): `b_exo` pins the excluded lags at zero under
`prior_type=2`, `mn_mean` is a scalar, a fit takes about 3 s, and the current
SA level of GDP reproduces the lab snapshot's YoY series exactly (max abs
difference 0.0 over 127 quarters). Results go in a separate section below;
nothing above it changes after seeing them.

Follows `2026-12-04_forecast_var.md` (v1, v2) and `2026-12-07_forecast_var_v3.md`
(V3). Research only: production, MIDAS and MacroPy are not changed. Lab code:
`notebooks/peru/forecast_var/` (git-ignored).

## Why, and what changes in how we decide

The owner's concern (2026-12-10): the model (BVAR) and the variables are
right, but the way they are connected may be untidy. The plan agreed that day
has five phases: 0, an audit of v1's connections (this note); 1, new members of
different mechanisms (an anchored glide path with error-based bands, a
short-memory BVAR, a direct regression on the BCRP 12-month GDP expectation);
2, an equal-weight mixture of densities; 3, a pre-registered evaluation; 4,
production only if 3 supports it.

**The decision rule changes.** Three labs ended in "not significant, the
incumbent stays". With 46 scored target quarters a 5 to 10% CRPS gain almost
never reaches p < 0.10, so that rule guarantees inertia. From this phase on the
question is whether a specification EARNS A PLACE, not whether it wins:
simplifications are kept unless they cost accuracy, and distinct models are
kept as candidate members of the mixture unless they are clearly worse. DM
p-values are reported, and used only to veto (a horizon made significantly
worse). The thresholds are fixed below, before any result.

**Production does not change in phase 0,** whatever the outcome. Phase 0 only
fixes which BVAR specification(s) go into phases 1 to 3.

## Evidence that motivates each arm (from the closed labs)

- Conditioning on the realised China, ToT and confidence paths made the fan
  WORSE at h = 1..4 (0.807 to 0.849, 0.780 to 0.929, 0.846 to 0.968, 0.880 to
  0.911): the contemporaneous covariance between GDP and those variables is not
  a reliable channel. v1 nevertheless imposes the mean of one or two released
  months of ToT and confidence as a HARD condition on the h0 quarter.
- v1 lets lagged Peruvian GDP and confidence enter China's and the terms of
  trade's equations: 4 variables x 5 lags on about 97 quarters, with
  coefficients a small open economy should not need (Cushman and Zha 1997).
- v1's Minnesota prior centres every own first lag at 1 (a random walk) though
  the variables are year-on-year rates.
- The AR benchmark's collapse on the 2022 bases, and the 8 free COVID scales
  v1 needs, both come from the 4-quarter echo of base effects in YoY data. In
  log levels base effects are arithmetic, not estimated dynamics.

## Design (identical to variants 1 to 3 unless stated)

- Snapshot: `output/runs/2026-12-04__231130/data` (the lab's frozen
  `output/data_quarterly.parquet`, `data_monthly.parquet`). Variables and order
  `[china, tot, conf, gdp]`; delays gdp 51, china 18, tot 40 per month, conf 7
  per month; sample from 2002Q2; expanding window, re-estimated at each origin.
- Origins: h0 quarters 2011Q2 to 2026Q2 without 2020-2021 (53), leads -90 and
  -45: 106 origins. Scored cells: targets 2013Q1 to 2026Q3, h = 1..7, a cell
  dropped if its base or target is in 2020-2021 (602 per model).
- h0 anchor: EW3 at the lead plus residuals resampled from the knowable pool,
  RECENTRED (pool median removed), as in variants 2 and 3. The same anchor
  draws and seeds (those of `run_backtest_v3.py`) feed every arm.
- Engine: MacroPy 0.3.3 `BayesianVAR`, p = 5, constant, `prior_type=2`,
  Minnesota defaults (lambda1 0.2, lambda2 0.5, lambda3 1, lambda4 1e5,
  `mn_mean` 1), Lenza-Primiceri on 2020Q1-2021Q4 with 8 free scales once the
  sample reaches 2020Q1, 4000 sweeps, half burn-in (2000 draws). One
  Waggoner-Zha draw per parameter draw (`forecast.conditional`).

### Arms

| arm | what differs from v1 |
|:-|:-|
| **v1** | nothing (re-run; reproducibility check against 0.9686) |
| **A1 no-edge** | the released h0 months of `tot` and `conf` are NOT conditioned; only GDP at h0 is |
| **A2 block** | `b_exo`: China's equation excludes the lags of tot, conf, gdp; the terms of trade's equation excludes the lags of conf and gdp; conf and gdp unrestricted |
| **A3 prior** | `mn_mean = 0.75` for every variable: the first autocorrelation of a 4-quarter sum of i.i.d. quarterly growth, i.e. the persistence overlap alone gives a YoY rate. Fixed here; no search |
| **A4 level** | GDP enters as 100 x log of the SA level (BCRP SA quarterly level, the series whose YoY is the target; `input/peru/quarterly_sa_spec3.parquet`, frozen into the lab output before the run); the other three as in v1; prior as v1 (`mn_mean` 1, now a random walk with drift in the level). h0 condition: level(Q) = level(Q-4) + anchor draw. YoY at h = level(Q+h) minus level(Q+h-4), with the published level where Q+h-4 < Q |
| **A5 tidy** | A1 + A2 + A3 together |
| **A6 tidy level** | A4 + A1 + A2 (not A3: the level needs the unit-root prior mean) |

Benchmarks RW and AR as before, same anchor draws.

Also computed, with no new estimation: **MIX**, the equal-weight mixture of
v1's and A4's draws (1000 each, the first 1000 of each arm).

### Metrics

Primary: sample CRPS averaged over the 602 cells. Reported for every arm:
CRPS by horizon; mean error of the median by horizon, for bases before 2020 and
from 2022; coverage of the 30/60/90% intervals with Wilson intervals; 90%
width; PIT counts (10 bins); HLN-corrected DM against v1 on per-target-quarter
losses (Newey-West, 6 lags overall and h-1 by horizon), two-sided.

### Rules (fixed now)

A difference is **material** when it exceeds 2% of v1's CRPS overall. A
horizon is **vetoed** when the arm's CRPS there is higher than v1's with DM
p < 0.10.

1. **Simplifications (A1, A2).** Kept unless the arm is materially WORSE than
   v1 or has a vetoed horizon. A tie goes to the simpler connection (fewer
   conditions, fewer free coefficients).
2. **Prior mean (A3).** Not a simplification: kept only if materially BETTER
   than v1 with no vetoed horizon.
3. **Reference YoY BVAR for phases 1 to 3.** If every switch kept by rules 1
   and 2 is also in A5 and A5 is not materially worse than v1 with no vetoed
   horizon, the reference is v1 plus the kept switches (their combination is
   run if it is not already an arm). Otherwise the reference is v1 plus the
   single kept switch with the lowest CRPS, or v1 if none is kept.
4. **Level model (A4, A6).** A different model, not a switch. The better of
   A4 and A6 is a CANDIDATE MEMBER for phase 2 if its CRPS is within 5% of
   v1's. It REPLACES the YoY BVAR as the reference only if it is materially
   better with no vetoed horizon.
5. **MIX** is reported as a first reading of what pooling does to CRPS,
   coverage and width; no decision hangs on it (phase 2 pre-registers the
   mixture properly).

### Declared limits

- Seven comparisons on 46 target quarters: the rules above accept or reject on
  thresholds, not on significance, and a kept switch is a provisional choice
  that phase 3 re-scores inside the mixture.
- Pseudo real time: revised data with publication lags; the SA level in A4 and
  A6 is today's vintage, as is the YoY target of every arm.
- A1 changes the information set at h0 only; its effect on h >= 1 runs through
  the VAR's dynamics.
- `mn_mean` is a scalar in MacroPy 0.3.3, so A3 moves confidence (a level
  index) to 0.75 as well.

## Results

(to be written after the run)
