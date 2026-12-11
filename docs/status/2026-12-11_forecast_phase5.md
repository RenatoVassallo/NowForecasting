# Research: Peru forecast fan, phase 5 (steady-state prior on GDP growth, Villani 2009), 2026-12-11

**Status: PRE-REGISTERED 2026-12-11, before the run.** No phase-5 forecast or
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
