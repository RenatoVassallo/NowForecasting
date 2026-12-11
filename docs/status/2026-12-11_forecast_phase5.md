# Research: Peru forecast fan, phase 5 (steady-state prior on GDP growth, Villani 2009), 2026-12-11

**Status: RUN 2026-12-11. Outcome: no candidate qualifies; C1 stays. The
steady-state prior improves the growth-rate model it is applied to (CRPS 0.930
to 0.874 with the WEO anchor) but stays 9 to 11% behind the level model, with
h = 5 to 7 vetoed. The long-run question is closed for the published horizon.**
Pre-registered 2026-12-11 (commit d12456d), before the run. No phase-5 forecast or
score had been computed when this was written. What was looked at is listed
under "Diagnosis". Results go in a separate section; nothing above it changes
after seeing them.

Follows `2026-12-11_forecast_phase4.md`. Production is **C1**, the level BVAR
with a recalibrated spread (CRPS 0.802); its growth decays with the horizon
because the posterior's largest root is about 0.985. The one remedy not yet
tested is a prior on mean growth itself (Villani 2009), in MacroPy 0.3.4 as
`ss_mean` / `ss_sd`. The owner chose the anchors on 2026-12-11 (1 and 3 of the
three proposed). Research only: production keeps MacroPy 0.3.3; the lab runs
in `.venv-mp034`.

## Diagnosis (exploratory, before this pre-registration)

Candidate anchors computed with what was known 45 days before each Q1 GDP
release, against the mean YoY growth observed 4 to 7 quarters later:

| base | IMF WEO, year + 5 | mean of the last 10 years | discounted mean, half-life 5 years | full-sample mean | outcome |
|:-|:-|:-|:-|:-|:-|
| 2011Q1 | 5.7 | 5.7 | 5.4 | 4.6 | 6.0 |
| 2013Q1 | 6.0 | 6.1 | 5.6 | 4.8 | 2.4 |
| 2015Q1 | 5.5 | 6.0 | 5.1 | 4.7 | 3.9 |
| 2017Q1 | 3.5 | 5.3 | 4.7 | 4.6 | 3.9 |
| 2023Q1 | 3.0 | 3.3 | 3.9 | 4.3 | 3.4 |
| 2024Q1 | 3.0 | 2.5 | 3.3 | 4.2 | 3.4 |
| 2025Q1 | 2.3 | 2.7 | 3.4 | 4.1 | 3.1 (3 quarters) |
| 2026Q1 | 2.5 | 2.7 | 3.4 | 4.1 | |

(Means exclude 2020 and 2021.) Every anchor was 1 to 3.5 pp too high before
2016. The WEO adjusts fastest and is low from 2024; the discounted mean is
right today and slowest to fall. One probe fit (2026Q1, anchor 2.5, sd 0.5
annual): posterior mean growth 2.6% with sd 0.5, so at that tightness the
prior decides the long run; the sample mean of quarterly growth is 4.1%
annual.

Already known: the WEO anchor as a fixed time-varying mean of the growth-rate
BVAR tied with it (variant 3, 2026-12-07, CRPS 0.968 against 0.969).

## Design

Identical to phases 0 to 4: snapshot `2026-12-04__231130`, 106 origins, 602
scored cells, recentred EW3 anchor draws, the seeds of `run_backtest_v3.py`,
2000 draws per model, A4's conditions, the default stationarity filter. A4's
draws come from `output/bt_p0/`.

**Model.** `[china, tot, conf, gdp]`, p = 5, `prior_type=2`, Lenza-Primiceri
COVID scaling, as A4, except that GDP enters as QUARTERLY growth, the first
difference of 100 log of the SA level (a level has no steady state). The
Minnesota mean of GDP's own first lag is 0 (white-noise growth, the unit root
in the level that A4's prior centres on); the other variables keep 1. The h0
condition is on growth: level(h0) = level(-4) + anchor draw, as in A4, minus
level(-1). YoY comes back by identity from the cumulated growth. The intercept
of each draw is (I - A_1 - ... - A_p) mu, from MacroPy's `mu_draws`.

### Candidates

- **S1 (WEO).** `ss_mean = {"gdp": tau / 4}`, `ss_sd = {"gdp": 0.125}` (0.5 pp
  of annual growth), tau the WEO projection for Peru five years ahead in the
  last round released by the origin (`weo_anchor.py`, as in variant 3).
- **S3 (average).** The same with tau = the mean of the WEO anchor and the
  discounted mean of YoY growth published by the origin: weights 0.5 to the
  power (age in years / 5), 2020 and 2021 left out.

The other variables get MacroPy's diffuse prior on their mean. Nothing is
tuned. **Control, not a candidate: G0**, the same growth-rate model with a
constant and no steady-state prior, to separate the change of GDP's form from
the anchor.

Each is recalibrated exactly as C1 (S1-cal, S3-cal, G0-cal). Comparator: C1.

### Expectations, stated before the run

Neither candidate replaces C1. CRPS between C1's 0.80 and the growth-rate
BVAR's 0.97; pre-2020 bias worse than C1's (anchors at 5 to 6% until 2015);
bias on bases from 2023 smaller for S3 than for C1. My phase-4 expectation was
wrong, so this is stated to be checked, not trusted.

### Metrics and rules (those of phase 4, fixed now)

CRPS over 602 cells, by horizon and base period, coverage, width, HLN-DM
against C1, the bias score (C1's is 0.86). Material: 2% of C1's CRPS. Vetoed
horizon: CRPS above C1's with DM p < 0.10.

1. A candidate **replaces C1** if its CRPS is not materially worse, it has no
   vetoed horizon, and its bias score is lower by at least 0.05.
2. If both qualify: the lowest CRPS; a tie within 1% goes to the lowest bias
   score.
3. If none qualifies, C1 stays and the long-run question is closed for the
   published horizon: decaying growth, growth at the sample's drift and growth
   at an external anchor will each have been tested.
4. Production does not change in phase 5.

### Declared limits

- Two more comparisons (and a control) on the same 46 target quarters.
- The back-test scores h <= 7, where C1's decay is small (2.6% at h = 7 from
  2026Q1, inside the range of today's anchors). The defect this prior addresses
  shows mostly beyond the published horizon, which the record cannot judge.
- One tightness (0.5 pp), one half-life (5 years), not tuned.
- WEO release dates are set at the 15th of the round's month.

## Results (computed after the pre-registration above; nothing in it was changed)

Driver `run_backtest_p5.py`, scoring `score_p5.py`, outputs in `output/bt_p5/`
and `output/p5/`, environment `.venv-mp034` (MacroPy 0.3.4). 106 origins, 4.3
min wall on 7 workers. GDP at h0 against the anchor draws: max abs 3.4e-13.

| model | CRPS | vs C1 | DM p | vetoed h | cov30 | cov60 | cov90 | width90 | bias score |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| **C1 (A4-cal)** | **0.802** | | | | 0.33 | 0.66 | 0.94 | 5.59 | **0.86** |
| S1-cal (WEO) | 0.874 | +8.9% | 0.12 | 6, 7 | 0.34 | 0.67 | 0.95 | 5.87 | 0.89 |
| S3-cal (average) | 0.887 | +10.6% | 0.05 | 5 to 7 | 0.33 | 0.66 | 0.94 | 5.93 | 0.97 |
| G0-cal (control) | 0.930 | +15.9% | 0.006 | 4 to 7 | 0.34 | 0.63 | 0.94 | 6.12 | 0.98 |

CRPS by horizon: C1 0.639 0.722 0.854 0.801 0.869 0.885 0.870; S1-cal 0.639
0.711 0.856 0.825 0.948 1.053 1.137; S3-cal 0.639 0.715 0.864 0.845 0.972
1.075 1.155; G0-cal 0.639 0.720 0.874 0.890 1.040 1.160 1.255. By base period
(pre-2020 / 2022 / 2023+): C1 0.862 / 0.992 / 0.580; S1-cal 0.946 / 1.007 /
0.641; S3-cal 0.972 / 1.024 / 0.622; G0-cal 1.033 / 1.077 / 0.616.

Mean error of the median at h = 4..7 (pre-2020 / 2022 / 2023+): C1 -0.64 /
-1.24 / +0.70; S1 -1.20 / -0.70 / +0.78; S3 -1.34 / -0.98 / +0.60; G0 -1.58 /
-1.18 / +0.18.

Anchors and posterior mean growth by base year (annual %): WEO 5.7 to 6.0 in
2011 to 2014, 4.6 in 2015, 3.6 to 3.8 in 2016 to 2019, 3.0 in 2022 and 2023,
2.5 from 2024; discounted mean 6.2 falling to 4.3 by 2019 and 3.4 today.
Posterior mean of mu within 0.2 pp of the anchor at every origin (sd 0.45 to
0.5): at this tightness the prior decides.

### Rules applied

1. No candidate replaces C1: both are materially worse (8.9% and 10.6%), both
   have vetoed horizons, neither has a lower bias score.
3. **C1 stays. The long-run question is closed for the published horizon.**
   Tested and rejected against C1: growth at the sample's drift (SOC, phases 2
   and 4), no stationarity filter (phase 4), growth at an external or averaged
   real-time anchor (this phase).
4. Production unchanged; the MacroPy pin stays at 0.3.3.

### Reading

- **The expectations held** (CRPS between 0.80 and 0.97; worse before 2020;
  S3's bias from 2023 a little below C1's, +0.60 against +0.70).
- **The prior does what it is meant to do, on the wrong base.** Against its
  own control it cuts the CRPS by 6% and the pre-2020 over-prediction from
  -1.58 to -1.20. But moving GDP from the log level to quarterly growth costs
  16% before any anchor is added, and the anchor recovers under half of it.
  The level model's edge is in its dynamics, which a prior on the mean of the
  growth-rate model does not reproduce.
- **No anchor fixes the recent bias.** S1's error on bases from 2023 is +0.78,
  above C1's +0.70: the WEO at 2.5 to 3.0 is as low as C1's decaying path.
  The control G0, which reverts to the sample mean of 4.1%, has the smallest
  recent bias (+0.18) and the largest before 2020 (-1.58). It is the same
  trade as in phases 2 and 4.
- **What the record cannot say.** All of this is h <= 7. Whether C1's path
  beyond the published horizon (1.9% at h = 20) is too low is not testable
  here. If a longer horizon were ever published, a steady-state prior would be
  the natural tool, and this phase is its baseline.
