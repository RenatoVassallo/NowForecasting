# Research: Peru forecast fan, phase 2 (the level model's long-run growth), 2026-12-11

**Status: RUN 2026-12-11. Outcome: no candidate qualifies; C1 stays. The
long-run priors cost 6 to 17% in CRPS and RAISE the bias score. The decay of
C1's growth beyond the fan's horizon is a declared limitation. Production
unchanged.** Pre-registered 2026-12-11 (commit 2980067), before the run. No phase-2 forecast or score
had been computed when this was written. What was looked at is listed under
"Diagnosis" (errors of models already scored, and an in-sample property of the
fitted models at four origins). Results go in a separate section; nothing above
it changes after seeing them.

Follows `2026-12-11_forecast_phase1.md`: the candidate for production is **C1**,
the level BVAR (A4) with its spread recalibrated in real time (CRPS 0.802).
The owner asked (2026-12-11) to deal with its long-horizon under-prediction
since 2023 before production: today it projects 1.9% for 2028, below the
BCRP, the MEF and the IMF. Research only; production, MIDAS and MacroPy are not
changed. Lab code: `notebooks/peru/forecast_var/`.

## Diagnosis (exploratory, before this pre-registration)

1. **The recent "bias" is mostly one episode.** A4's mean error at h = 4..7 by
   target year: 2023 -2.24, 2024 +0.83, 2025 +0.69, 2026 +0.39; by base year:
   2022 -1.24, 2023 +0.92, 2024 +0.71, 2025 +0.08. A recession nobody had (the
   survey regression -2.13, the random walk -3.22 on 2023 targets), then a
   recovery every model under-predicted (survey +1.2, random walk +2.1 to 2.5).
   That part is forecast error, not a defect to engineer away.
2. **But the level model has a defect of its own: its growth decays with the
   horizon.** Iterating the posterior-mean coefficients with no shocks from
   the 2026Q1 origin, YoY growth is 2.6% at h = 7, 1.9% at h = 20 and 1.1% at
   h = 60 (2015Q1: 4.0, 3.2, 1.8; 2019Q1: 2.6, 2.3, 1.3). The largest root is
   0.983 to 0.986: the Minnesota prior centres on a unit root but the posterior
   settles just inside it, so the log level reverts to a finite mean and growth
   tends to zero. This is the known weakness of flat-prior and Minnesota VARs
   in levels (Sims 1996, 2000; Giannone, Lenza and Primiceri 2019): the
   deterministic component absorbs too much of the low-frequency variation.
3. **Its good pre-2020 record owes something to that defect.** The decay
   pulled forecasts below the boom-era mean exactly when growth was slowing.
4. **The textbook remedy restores the other problem.** With the
   sum-of-coefficients prior (Doan, Litterman and Sims 1984; Sims and Zha
   1998) at the Giannone-Lenza-Primiceri default tightness 1, the largest root
   is 0.998 to 0.999 and growth is flat in the horizon at the sample's drift:
   5.2% from 2015Q1, 4.2% from 2019Q1, 3.5% from 2024Q1 and 2026Q1. Right for
   today, too high before 2020 (outcomes about 3%). Adding the
   dummy-initial-observation prior changes these by less than 0.1.

So two views of the long run are on the table, each wrong in one regime:
growth that decays (A4) and growth that stays at the sample's drift (SOC).
Nobody knows which holds over the next two years. The pre-registered question
is whether averaging over the two is better than betting on either.

## Design

Identical to phases 0 and 1: snapshot `2026-12-04__231130`, 106 origins, 602
scored cells, recentred EW3 anchor draws, seeds of `run_backtest_v3.py`, 2000
draws per model, A4's conditions (GDP level at h0; released months of `tot`
and `conf`). A4's draws come from `output/bt_p0/`.

### Candidates

- **L1 (level + SOC).** A4 with `prior_params={"soc": 1.0}`.
- **L2 (level + SOC + DIO).** A4 with `{"soc": 1.0, "dio": 1.0}`: the
  standard prior set for VARs in levels (Giannone, Lenza and Primiceri 2015).
- **LMIX.** Equal-weight mixture of A4 and L1 (the first 1000 draws of each):
  half the mass on decaying growth, half on persistent growth.

No tightness is tuned: 1 is the published default, and marginal-likelihood
selection put the hyperparameters on their bounds in variant 2.

Every candidate is then **recalibrated exactly as C1**: spread around the
median rescaled by a factor per horizon group (h = 1..3, h = 4..7) that
minimises the CRPS of the candidate's OWN past forecasts at the same lead with
targets published by the origin (grid 0.40 to 1.20 by 0.05; 1 below 30 cells).
For LMIX the pooled draws are recalibrated on the pool's own record. Named
L1-cal, L2-cal, LMIX-cal; the comparator is C1.

### Metrics

As before (CRPS over 602 cells, by horizon and base period, coverage and width,
PIT, HLN-DM against C1), plus the **bias score**: the mean over the three base
periods (before 2020, 2022, from 2023) of the absolute mean error of the
median at h = 4..7. C1's is known: (0.64 + 1.24 + 0.71) / 3 = 0.86.

### Rules (fixed now)

Material: 2% of C1's CRPS. Vetoed horizon: CRPS above C1's with DM p < 0.10.

1. A candidate **replaces C1** if its recalibrated CRPS is not materially
   worse than C1's, it has no vetoed horizon, and its bias score is lower.
2. If several qualify: the lowest CRPS; a tie within 1% goes to the lowest
   bias score.
3. If none qualifies, C1 stays, and the decay of its growth beyond the fan's
   horizon is written into the methodology note as a declared limitation
   (the fan ends at h = 7, where the decay is still small).
4. Production does not change in phase 2.

### Declared limits

- Three more comparisons on the same 46 target quarters.
- The bias score rests on three periods, one of them 56 cells from a single
  year of bases (2022).
- SOC at one tightness applies to all four variables, including confidence (a
  bounded index) and the YoY rates of China and the terms of trade, for which
  a unit root is not a sensible belief; MacroPy 0.3.3 has no per-variable
  tightness.
- Not tested here, for a later phase if this one fails: GDP in quarterly
  growth with a steady-state prior (Villani 2009) centred on an external
  real-time anchor. It needs a per-variable Minnesota mean that MacroPy 0.3.3
  does not offer, and variant 3 found the IMF anchor too pessimistic after
  2022.

## Results (computed after the pre-registration above; nothing in it was changed)

Driver `run_backtest_p2.py`, scoring `score_p2.py`, outputs in `output/bt_p2/`
and `output/p2/`. 106 origins, 4.8 min wall on 7 workers. GDP at h0 against the
anchor draws: max abs 5.0e-13.

| model | CRPS | vs C1 | DM p | vetoed h | cov30 | cov60 | cov90 | width90 | bias score |
|:-|:-|:-|:-|:-|:-|:-|:-|:-|:-|
| **C1 (A4-cal)** | **0.802** | | | | 0.33 | 0.66 | 0.94 | 5.59 | **0.86** |
| L1-cal (SOC) | 0.939 | +17.1% | 0.005 | 3 to 7 | 0.34 | 0.64 | 0.92 | 5.98 | 1.02 |
| L2-cal (SOC + DIO) | 0.905 | +12.8% | 0.008 | 4 to 7 | 0.33 | 0.63 | 0.92 | 5.87 | 0.97 |
| LMIX-cal (A4 + L1) | 0.854 | +6.4% | 0.05 | 3, 4, 7 | 0.34 | 0.65 | 0.93 | 5.68 | 0.96 |

CRPS by horizon: C1 0.639 0.722 0.854 0.801 0.869 0.885 0.870; L1-cal 0.643
0.743 0.914 0.939 1.053 1.139 1.204; LMIX-cal 0.640 0.731 0.881 0.857 0.935
0.975 0.994. By base period (pre-2020 / 2022 / 2023+): C1 0.862 / 0.992 /
0.580; L1-cal 1.039 / 1.146 / 0.611; LMIX-cal 0.933 / 1.073 / 0.572.

Mean error of the median at h = 4..7 (pre-2020 / 2022 / 2023+): C1 -0.64 /
-1.24 / +0.70; L1 -1.56 / -1.46 / +0.03; L2 -1.40 / -1.43 / +0.08; LMIX -1.11
/ -1.38 / +0.37.

### Rules applied

1. No candidate replaces C1: all three are materially worse (6 to 17%), all
   have vetoed horizons, and all have a HIGHER bias score.
3. **C1 stays.** The decay of its growth beyond the fan's horizon goes into
   the methodology note as a declared limitation.

### Reading

- **The sum-of-coefficients prior does exactly what the diagnosis said, and
  it is a bad trade.** It removes the under-prediction from 2023 (+0.70 to
  +0.03 at h = 4..7) and brings back the pre-2020 over-prediction (-0.64 to
  -1.56), on 392 cells against 154. Even on the bases from 2023, where its
  centre is right, its CRPS is not better (0.611 against 0.580).
- **Averaging the two views does not rescue it** (0.854): it sits between its
  members, as every pool did in phase 1.
- **What this says about the long run.** Over 2013 to 2026 a model whose
  growth drifts down beat a model whose growth holds at the sample's average,
  because Peru's growth was in fact falling for most of the window. That is
  evidence about the sample, not a law: if trend growth has stabilised near
  3%, C1 will under-predict at h = 5..7 by something like the +0.7 pp seen
  from 2023. The back-test cannot tell these apart with three post-2022 years.
- **How much of the published product is exposed.** The fan ends at h = 7.
  The page's annual numbers are this year and the next: with the 8 December
  data both models give 2.3% for 2027. The difference is in the last three
  quarters of the chart (2028: 1.8 to 1.9% against 2.2 to 2.6%).

### State after phases 0 to 2

- Candidate for production: **C1**, the BVAR with GDP in log levels (v1's
  prior, conditions and COVID treatment) and a spread recalibrated in real
  time. CRPS 0.802 against the published v1's 0.969; coverage 0.33 / 0.66 /
  0.94; 90% band 15% narrower.
- Rejected with evidence: an ensemble (phase 1), block exogeneity in levels,
  a rolling window, long-run priors (this phase), a stationary prior mean and
  dropping the partial-quarter conditions (phase 0).
- Declared limitations of C1: growth decays slowly with the horizon (largest
  root about 0.985); under-prediction of 0.5 to 0.9 pp at h = 4..7 on bases
  from 2023, most of it one recovery episode; the 2022 bases over-predicted.
- Untested idea on record: GDP in quarterly growth with a steady-state prior
  on an external anchor (needs a per-variable Minnesota mean in MacroPy).
