# Research: Peru forecast fan, phase 4 (MacroPy 0.3.4: no stationarity filter, SOC on GDP only), 2026-12-11

**Status: PRE-REGISTERED 2026-12-11, before the run.** No phase-4 forecast or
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
