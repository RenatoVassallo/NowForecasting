# Research: Peru forecast fan, phase 0 (audit of the BVAR's connections), 2026-12-11

**Status: RUN 2026-12-11. Outcome: GDP in log levels (A4) becomes the reference
BVAR for phases 1 to 3 (CRPS 0.834 vs 0.969, 14% lower, p 0.03, no horizon
vetoed); block exogeneity (A2) is kept for the YoY BVAR; the partial-quarter
conditions stay; the prior mean stays. Production unchanged.** Pre-registered
2026-12-11 (commit 0e862d9), before the run. No phase-0 forecast or score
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

## Results (computed after the pre-registration above; nothing in it was changed)

Driver `run_backtest_p0.py`, scoring `score_p0.py` (`notebooks/peru/forecast_var/`,
outputs in `output/bt_p0/` and `output/p0/`). 106 origins, 15.8 min wall on 7
workers. v1 re-run: CRPS 0.96864 (documented 0.9686). GDP at h0 against the
anchor draws, every arm: max abs 5.2e-13.

### Scoreboard (602 cells per model)

| model | CRPS | vs v1 | DM p | vetoed h | RMSE median | cov30 | cov60 | cov90 | width90 |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| v1 | 0.969 | | | | 1.72 | 0.32 | 0.65 | 0.96 | 6.57 |
| A1 no-edge | 0.978 | +0.9% | 0.84 | 4, 7 | 1.74 | 0.33 | 0.66 | 0.96 | 6.74 |
| A2 block | 0.948 | -2.2% | 0.21 | none | 1.67 | 0.32 | 0.65 | 0.96 | 6.53 |
| A3 prior | 0.969 | +0.0% | 0.79 | none | 1.72 | 0.31 | 0.64 | 0.95 | 6.26 |
| **A4 level** | **0.834** | **-13.9%** | **0.03** | none | 1.42 | 0.43 | 0.78 | 0.99 | 6.95 |
| A5 tidy | 0.952 | -1.8% | 0.47 | none | 1.69 | 0.34 | 0.66 | 0.95 | 6.42 |
| A6 tidy level | 0.871 | -10.1% | 0.06 | none | 1.51 | 0.44 | 0.77 | 0.99 | 7.05 |
| MIX v1+A4 | 0.873 | -9.8% | 0.02 | none | 1.51 | 0.39 | 0.75 | 0.98 | 6.93 |
| RW | 1.286 | | | | 2.27 | 0.35 | 0.69 | 0.98 | 11.31 |
| AR | 1.702 | | | | 3.67 | 0.30 | 0.56 | 0.85 | 7.13 |

CRPS by horizon (DM p of A4 against v1):

| h | v1 | A2 | A4 | A6 | MIX | A4/v1 (p) |
|:-|:-|:-|:-|:-|:-|:-|
| 1 | 0.805 | 0.805 | 0.641 | 0.629 | 0.686 | 0.80 (0.02) |
| 2 | 0.782 | 0.789 | 0.733 | 0.710 | 0.734 | 0.94 (0.21) |
| 3 | 0.846 | 0.865 | 0.870 | 0.851 | 0.837 | 1.03 (0.52) |
| 4 | 0.871 | 0.869 | 0.850 | 0.885 | 0.853 | 0.98 (0.57) |
| 5 | 1.048 | 1.017 | 0.917 | 0.970 | 0.960 | 0.88 (0.06) |
| 6 | 1.175 | 1.119 | 0.936 | 1.028 | 1.020 | 0.80 (0.02) |
| 7 | 1.313 | 1.217 | 0.923 | 1.071 | 1.067 | 0.70 (0.002) |

CRPS by base period (cells: 392 before 2020, 56 in 2022, 154 from 2023):

| model | pre-2020 | 2022 | 2023+ |
|:-|:-|:-|:-|
| v1 | 1.055 | 1.221 | 0.657 |
| A2 block | 1.031 | 1.139 | 0.666 |
| A4 level | 0.887 | 0.976 | 0.647 |
| A6 tidy level | 0.926 | 1.120 | 0.641 |
| MIX | 0.940 | 1.048 | 0.641 |

Mean error of the median (outcome minus forecast), bases before 2020, h = 1..7:
v1 -0.31 -0.48 -0.75 -1.05 -1.43 -1.78 -2.08; A2 -0.32 -0.49 -0.76 -1.02
-1.36 -1.64 -1.86; A4 -0.37 -0.56 -0.69 -0.65 -0.66 -0.62 -0.62. From 2022:
v1 within 0.26 of zero at every h; A4 within 0.18 except +0.47 at h7.

### Rules applied

1. **A1 (no partial-quarter conditions): not kept.** Not materially worse
   (+0.9%) but vetoed at h = 4 and 7 (p 0.08 and 0.06). The released months of
   confidence and the terms of trade stay as conditions. The suspicion that
   they inject noise is not supported: without them h = 1..3 improve slightly
   (0.789, 0.759, 0.822) and h = 4..7 worsen.
   **A2 (block exogeneity): kept.** 2.2% lower, no veto, gains at h = 5..7.
2. **A3 (prior mean 0.75): not kept.** No difference (0.969 vs 0.969); it only
   narrows the bands and loses coverage.
3. **Reference YoY BVAR: v1 + block exogeneity (the A2 arm).** A2 is the one
   kept switch, it is in A5, and A5 is not materially worse.
4. **The level model replaces the YoY BVAR as the reference.** A4 beats A6
   (0.834 vs 0.871), is 13.9% better than v1 (material) and no horizon is
   vetoed. So phases 1 to 3 take **A4 as the BVAR member**; the YoY BVAR with
   block exogeneity remains a candidate member.
5. MIX (v1 + A4, equal weights): 0.873, between its members, as expected when
   one member is much better; coverage 0.39 / 0.75 / 0.98.

### Reading

- **Where the gain comes from.** At h = 1 (20%) and at h = 5..7 (12 to 30%).
  At h = 1 three of the four quarters of the YoY rate are already fixed; the
  level model uses that by arithmetic, the YoY VAR has to learn it through
  shrunk coefficients on lags 4 and 5. At long horizons the level model
  extrapolates a drift instead of reverting to the sample mean of YoY growth:
  the pre-2020 over-prediction at h = 7 falls from 2.08 to 0.62 pp. This is the
  bias that sum-of-coefficients priors (v2) and the WEO anchor (V3) did not
  remove.
- **It is not a COVID artefact.** The gain is 16% on bases before 2020, 20% on
  the 2022 bases and 1.5% from 2023 (where v1's bias is already about zero).
- **The level fan is too WIDE.** Coverage 0.43 / 0.78 / 0.99 against 0.30 /
  0.60 / 0.90; 100% at the 90% band for h >= 4; PIT counts 30 74 78 89 81 85 76
  65 20 4 (a hump: too few outcomes in the tails). Its CRPS gain comes from
  location, and it pays a penalty for dispersion: sharpening it is the first
  open question for phases 2 and 3 (the unit-root prior lets level uncertainty
  accumulate without bound).
- **Block exogeneity does not combine with the level model.** A6 (level +
  block + no edge) is worse than A4 at h = 4..7. The pre-registration did not
  include level + block alone, so which of the two switches costs it is not
  identified here.
- **Multiple comparisons.** Seven arms; the unadjusted p of A4 is 0.03
  (Bonferroni 0.21). The rules did not depend on significance, and the gain is
  14%, seven times the materiality threshold, present in two of three periods
  and at five of seven horizons. Phase 3 re-scores it.

### What phase 0 leaves for the next phases

- Reference BVAR: A4 (GDP in log levels, v1's prior and conditions).
- Candidate members so far: A4; the YoY BVAR with block exogeneity.
- Open: the level fan's over-dispersion; level + block alone; whether the
  scenario tool moves to the level model (its conditions are linear in the
  level, so the engine applies unchanged, but the browser payload is in YoY).
