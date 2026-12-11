# Research: Peru forecast fan, phase 4 (MacroPy 0.3.4: no stationarity filter, SOC on GDP only), 2026-12-11

**Status: RUN 2026-12-11. Outcome: no candidate qualifies; C1 stays and
production keeps MacroPy 0.3.3. Dropping the stationarity filter costs 3.9% in
CRPS (my expectation of "within 1%" was wrong); SOC on GDP alone costs 14.8%.**
Pre-registered 2026-12-11 (commit 1625827), before the run. No phase-4 forecast or
score had been computed when this was written. What was looked at is listed
under "Diagnosis". Results go in a separate section; nothing above it changes
after seeing them.

Follows `2026-12-11_forecast_phase2.md` and `..._production.md`: production is
**C1**, the level BVAR with its spread recalibrated (CRPS 0.802). MacroPy 0.3.4
(released 2026-12-11) adds `stationary` / `max_root` (the sampler no longer has
to reject draws with a root outside the unit circle), a per-variable Minnesota
mean and a per-variable sum-of-coefficients prior. The owner asked to test the
level BVAR without the filter. Research only: production keeps MacroPy 0.3.3
(`.venv-macos`); the lab runs in a separate environment (`.venv-mp034`).

## Compatibility (checked before anything else)

Run `2026-12-08__124024`, production seed, 10000 draws. With the new options
at their defaults MacroPy 0.3.4 returns the same `beta_draws` and `Sigma_draws`
as 0.3.3 bit for bit (sha256 equal) for the growth-rate model and for the level
model, and the stage's fan is bit-identical. So the A4 draws stored in
`output/bt_p0/` (made with 0.3.3) are a valid comparator.

## Diagnosis (exploratory, before this pre-registration)

The level model fitted at four origins (lead 45 days, 2000 draws), with the
filter, without it, and without it plus SOC on GDP alone (tightness 1):

| base | share of proposals inside the unit circle | largest root, median (filter / none / SOC gdp) | share of kept draws with root > 1 (none / SOC gdp) | growth at h = 7, 20, 60: filter | no filter | SOC gdp |
|:-|:-|:-|:-|:-|:-|:-|
| 2015Q1 | 0.920 | 0.987 / 0.987 / 1.000 | 0.086 / 0.46 | 3.95, 3.17, 1.80 | 4.09, 3.34, 1.98 | 5.32, 5.51, 5.48 |
| 2019Q1 | 0.991 | 0.985 / 0.985 / 1.000 | 0.013 / 0.40 | 2.65, 2.36, 1.30 | 2.63, 2.34, 1.29 | 3.70, 4.38, 4.53 |
| 2024Q1 | 0.999 | 0.983 / 0.983 / 0.999 | 0.001 / 0.35 | 2.31, 1.73, 0.88 | 2.27, 1.70, 0.86 | 3.15, 3.71, 3.83 |
| 2026Q1 | 0.996 | 0.986 / 0.986 / 0.999 | 0.003 / 0.38 | 2.63, 1.88, 1.08 | 2.62, 1.88, 1.08 | 3.27, 3.56, 3.75 |

(Growth: YoY of the path iterated with no shocks at the posterior mean.)

1. **The filter is not what makes growth decay.** It rejects 8% of proposals
   in 2015 and under 1% from 2019. Without it the median root and the growth
   path are the same to the second decimal from 2019 on. The posterior itself
   sits at a root of about 0.985. The sentence in the methodology note and in
   `AGENTS.md` that blames "MacroPy keeps only stationary draws" for the decay
   is therefore wrong as a cause: the cause is the posterior of a Minnesota VAR
   in levels with a constant (the deterministic component absorbs the trend).
   This was my own misattribution in phase 2, point 2.
2. **SOC on GDP alone behaves like SOC on everything** (phase 2, L1): growth
   flat at the sample's drift, 5.3% from 2015Q1 and 3.3 to 3.7% today, with 35
   to 46% of draws mildly explosive (largest root at most 1.09).

## Design

Identical to phases 0 to 2: snapshot `2026-12-04__231130`, 106 origins, 602
scored cells, recentred EW3 anchor draws, the seeds of `run_backtest_v3.py`,
2000 draws per model, A4's conditions. A4's draws come from `output/bt_p0/`.

### Candidates

- **N1 (level, no filter).** A4 with `stationary=False`, no bound on the roots.
- **N2 (level, no filter, SOC on GDP only).** N1 with
  `prior_params={"soc": {"gdp": 1.0}}`: the unit-root belief applied to the one
  series in levels, which phase 2 could not do (declared limit there).

No tightness is tuned. Each is recalibrated exactly as C1 (factor per horizon
group on the candidate's OWN past forecasts, grid 0.40 to 1.20 by 0.05, 1 below
30 cells, the scoring code of phase 2): N1-cal, N2-cal. Comparator: C1.

### Expectations, stated before the run

- N1-cal: CRPS within 1% of C1 and the same bias score. The filter barely
  binds, so there is little to gain or lose.
- N2-cal: fails as L1-cal did (17% worse, vetoed at h = 3 to 7), because the
  failure came from GDP's drift, not from the stationary variables.

### Metrics and rules (those of phase 2, fixed now)

CRPS over 602 cells, by horizon and base period, coverage, width, HLN-DM
against C1, and the bias score (mean over the three base periods of the
absolute mean error of the median at h = 4..7; C1's is 0.86). Material: 2% of
C1's CRPS. Vetoed horizon: CRPS above C1's with DM p < 0.10.

1. A candidate **replaces C1** if its CRPS is not materially worse, it has no
   vetoed horizon, and its bias score is lower by at least 0.05.
2. If both qualify: the lowest CRPS; a tie within 1% goes to the lowest bias
   score.
3. If N1 does not qualify and is within 2% of C1, the filter is declared
   immaterial: production keeps the default (`stationary=True`), and the note
   and `AGENTS.md` are corrected on the cause of the decay whatever the scores.
4. Production does not change in phase 4. A qualifying candidate would go to
   production only after the 22 December edition, with its own acceptance
   criteria and the MacroPy pin raised to 0.3.4.

### Declared limits

- Two more comparisons on the same 46 target quarters.
- The 0.05 margin on the bias score in rule 1 is new (phase 2 said "lower"):
  with 2000 draws a difference in the second decimal is noise.
- Not tested here: the steady-state prior of Villani (2009), which 0.3.4 also
  offers (`ss_mean`). It is the option that addresses the cause found in the
  diagnosis, but it needs GDP in quarterly growth and a real-time anchor for
  mean growth, a design choice for the owner. A later phase.

## Results (computed after the pre-registration above; nothing in it was changed)

Driver `run_backtest_p4.py`, scoring `score_p4.py`, outputs in `output/bt_p4/`
and `output/p4/`, environment `.venv-mp034` (MacroPy 0.3.4). 106 origins, 2.6
min wall on 7 workers. GDP at h0 against the anchor draws: max abs 5.3e-13.

| model | CRPS | vs C1 | DM p | vetoed h | cov30 | cov60 | cov90 | width90 | bias score |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| **C1 (A4-cal)** | **0.802** | | | | 0.33 | 0.66 | 0.94 | 5.59 | **0.86** |
| N1-cal (no filter) | 0.834 | +3.9% | 0.32 | none | 0.33 | 0.65 | 0.93 | 5.57 | 0.98 |
| N2-cal (no filter, SOC gdp) | 0.921 | +14.8% | 0.006 | 4 to 7 | 0.34 | 0.63 | 0.94 | 6.06 | 0.93 |

CRPS by horizon: C1 0.639 0.722 0.854 0.801 0.869 0.885 0.870; N1-cal 0.644
0.734 0.880 0.829 0.903 0.933 0.941; N2-cal 0.634 0.715 0.865 0.879 1.023
1.148 1.247. By base period (pre-2020 / 2022 / 2023+): C1 0.862 / 0.992 /
0.580; N1-cal 0.911 / 0.996 / 0.578; N2-cal 1.017 / 1.097 / 0.611.

Mean error of the median at h = 4..7 (pre-2020 / 2022 / 2023+): C1 -0.64 /
-1.24 / +0.70; N1 -0.98 / -1.25 / +0.70; N2 -1.54 / -1.02 / +0.25.

Share of proposals inside the unit circle, mean over origins: 0.76 for bases
to 2015, 0.97 for 2016 to 2019, 0.997 from 2020. N2: 37 to 48% of kept draws
with a root above 1, the largest 1.19.

### Rules applied

1. No candidate replaces C1. N1-cal is materially worse (3.9% > 2%) with a
   higher bias score; N2-cal is 14.8% worse with h = 4 to 7 vetoed.
3. Does not apply as written: N1 is not within 2% of C1, so the filter is NOT
   immaterial over the whole record. The note and `AGENTS.md` are corrected on
   the cause of the decay all the same, with this result stated.
4. Production unchanged; the MacroPy pin stays at 0.3.3.

### Reading

- **My expectation for N1 was wrong, and the diagnosis explains why.** I
  looked at four origins, three of them from 2019 on, where the filter does
  nothing. Up to 2015 it rejects a quarter of the proposals, and there it
  HELPS: the whole loss of N1 is on bases before 2020 (0.911 against 0.862;
  error at h = 4 to 7 of -0.98 against -0.64), nothing after (2022 and 2023+
  equal to the second decimal). On a short sample from the boom years the
  filter acts as an extra prior against persistent high growth, which was the
  right side to err on while growth was slowing. A favourable accident of
  that period, not a general property; the DM test does not reject equality
  (p = 0.32).
- **The filter is not the cause of the decay today.** From 2019 the
  forecasts with and without it coincide. The declared limitation stands, with
  its cause restated: the posterior of a Minnesota VAR in levels with a
  constant sits at a root of about 0.985.
- **N2 confirms phase 2.** Restricting SOC to GDP changes little against SOC
  on all variables (0.921 against 0.939): the cost comes from holding growth at
  the sample's drift, 5% in 2015. It halves the bias on bases from 2023 (+0.25
  against +0.70) and more than doubles it before 2020 (-1.54 against -0.64).
- **What is left.** Both views of the long run have now been tested twice. The
  remaining idea is a prior on mean growth itself (Villani 2009), which needs a
  real-time anchor that is right in both regimes; none tried so far is (the
  IMF's was too low after 2022, the sample's drift too high before 2020).
