# F2 research: monthly BVAR nowcast by ragged-edge conditional forecasting (Peru GDP), 2026-12-04

**Verdict.** The pre-registered rule gives **R1 = TRUE** (scoreboard challenger) and **R2 = FALSE** (Adaptive-IC candidate). R2 fails because the W2 Diebold-Mariano p-value is 0.116 under the pre-registered h = 2 test. With h = 1 it would be 0.060; I did not switch tests.

**The headline numbers overstate the model, so read them with the post hoc finding in section 5.** A large part of the BVAR's edge comes from the full-sample X13 seasonal adjustment of monthly GDP. That adjustment is a look-ahead, and a model in m/m levels exploits it far more than the YoY bridges do. With monthly GDP seasonally adjusted in real time:

- the late-cycle edge over the sectoral flash bridge disappears;
- the early-cycle edge over Adaptive-IC is no longer significant (p 0.21 and 0.63);
- R1 still holds, but only barely (0.99 of RW at -90 in W2).

So the R1 pass is provisional twice over: it is a pass on a pseudo-real-time design that flatters this model class specifically. Research only: no pipeline, target, test or committed file was touched, nothing was committed, and the production pipeline was not run.

## 1. Design (pre-registered in the docstring of `notebooks/peru/nowcast/eval_bvar.py` before any out-of-sample score)

- **Engine.** MacroPy 0.1.11, the wheel in `.venv-macos`; the 0.3.3 checkout was not needed. It supplies the conjugate Normal-inverse-Wishart moments, the GLP marginal likelihood with sum-of-coefficients (soc) and dummy-initial-observation (dio) priors, and Lenza-Primiceri scaling. The conditional forecast is my own code, because MacroPy's simulates draws and does not take a ragged edge. It computes the exact Gaussian conditional mean of the stacked VAR path given every released cell, at posterior-mean parameters, with no measurement error.
- **Variables (9).** They were chosen by content and timeliness, with no correlation screen:
  - monthly GDP `pbim`: SA level, 51 days;
  - INEI flash electricity and cement: NSA levels, X13 SA, 32 days;
  - `exp_sec3m`, `exp_eco3m`, `exp_ven`, `exp_ord`: levels, 7 days;
  - US industrial production: SA, 15 days;
  - terms of trade: 40 days.

  Real series enter as 100*log level and surveys in levels. No money or credit. BCRP `cem` is left out of the primary set and kept as a sensitivity, for three reasons: it is a YoY rate, not a level; it arrives at 51 days; and its YoY correlation with INEI cement is 0.98 (2006-2019) and 0.999 (since 2022).
- **Model.** VAR(13) with a constant, estimated from 2005-01, the first month of INEI cement.
  - Why 13 lags: it is the standard for monthly level BVARs (BGR 2010, GLP 2015, BGL 2015) and spans the 12-month structure of the YoY target. p = 6 is a sensitivity.
  - Prior: conjugate NIW Minnesota moments, random walk for every variable, lag decay 1/l^2, diffuse constant, plus soc and dio.
  - Hyperparameters: lamda1, soc and dio maximise the GLP marginal likelihood at every origin, with a flat hyperprior.
  - Point parameters: the closed-form posterior means of B and Sigma.
- **COVID.** The primary variant uses Lenza-Primiceri scaling from 2020-03 to the end of the sample: three free scales, then geometric decay, alternated twice with the hyperparameters. Today's scales are 7.6, 18.9 and 6.2 for March-May 2020. Sensitivities: "dummies" (2020-03..2021-06 dropped from 2021-07 origins) and "none".
- **Real time.**
  - Origins: the harness grid, i.e. the bt_sectoral rows: 67 quarters x 9 leads = 603, lead 0 excluded.
  - Release rule: month end + delay <= origin.
  - Data: final vintage.
  - Re-estimation: at every origin, not once per quarter, because a fit costs 0.2 s. In practice the posterior only changes when the balanced sample grows, which happens on monthly GDP release days.
  - Leakage audit: 25 random origins were recomputed with every cell after the origin deleted from the frame. Max difference 0.0.
- **Quarterly link.** y_hat = 100 x (log of the mean of the three SA monthly GDP levels of the quarter, released or forecast, minus the same four quarters earlier). The base is always released.

  Identity on history, the quarter-mean of SA monthly levels against `g_pbiq`:

  | sample | RMSE (pp) | max abs (pp) |
  |-|-|-|
  | 2010+ ex-COVID | 0.078 | 0.18 |
  | last 10y ex-COVID | 0.078 | |
  | 2022+ | 0.054 | |
  | 1995+ | 0.122 | |

  The geometric mean and the mean of the monthly YoY rates give 0.078 as well (`identity_summary.csv`).

## 2. The rule

| window | R1: BVAR / RW at -120 ... -1 | R1 | R2: early-lead RMSE BVAR vs IC (n q) | DM p, h = 2 (h = 1) | R2 |
|-|-|-|-|-|-|
| W1 2010-2026 ex-COVID | 0.55 0.50 0.73 0.57 0.48 0.44 0.32 0.23 0.24 | TRUE | 1.019 vs 1.517 (59) | **0.033** (0.006) | TRUE |
| W2 last 10y ex-COVID | 0.60 0.57 0.78 0.56 0.47 0.41 0.37 0.26 0.26 | TRUE | 1.028 vs 1.357 (31) | **0.116** (0.060) | FALSE |

**R1 = TRUE, R2 = FALSE** (`rule.json`).

DM test details: `core.evaluation.dm` calls MIDAS `dm_test` on the per-quarter root-mean losses over leads -120/-105/-90/-75. One observation per quarter, two-sided, HLN correction, t(T-1), Newey-West with one autocovariance (h = 2). h = 2 was pre-registered because at -120/-105 the previous quarter is unpublished, so consecutive quarterly losses can overlap.

## 3. RMSE by lead (pp; ratio to RW in brackets)

The W2 comparison rows are read from run `2026-12-04__171348`. W1 RW, M-AR, sectoral and Q-AR come from the research back-tests, which match that run exactly on the overlap (max diff 0.0). W1 Adaptive-IC is the research ladder trained from 2010, as in eval_dfm.py. It differs from the run's rows by up to 3.4pp on the overlap because the training windows differ, which is expected. The run's Adaptive-IC W2 numbers equal those in the DFM note.

W1 = 2010-2026 ex-COVID (59 quarters)

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| **BVAR (primary)** | 1.191 (0.55) | 1.097 (0.50) | 0.970 (0.73) | 0.767 (0.57) | 0.641 (0.48) | 0.593 (0.44) | 0.429 (0.32) | 0.310 (0.23) | 0.315 (0.24) |
| BVAR rt-SA all [post hoc] | 1.404 (0.64) | 1.250 (0.57) | 1.236 (0.92) | 1.104 (0.83) | 0.922 (0.69) | 0.695 (0.52) | 0.517 (0.39) | 0.429 (0.32) | 0.431 (0.32) |
| RW | 2.182 | 2.182 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 |
| Q-AR | 1.881 (0.86) | 1.881 (0.86) | 1.373 (1.03) | 1.373 (1.03) | 1.373 (1.03) | 1.373 (1.03) | 1.373 (1.03) | 1.373 (1.03) | 1.373 (1.03) |
| M-AR | 1.698 (0.78) | 1.698 (0.78) | 1.462 (1.09) | 1.462 (1.09) | 1.129 (0.84) | 0.955 (0.71) | 0.593 (0.44) | 0.593 (0.44) | 0.593 (0.44) |
| Bridge (INEI flash, sectoral) | 1.567 (0.72) | 1.441 (0.66) | 1.334 (1.00) | 1.188 (0.89) | 0.904 (0.68) | 0.820 (0.61) | 0.497 (0.37) | 0.407 (0.30) | 0.407 (0.30) |
| Adaptive-IC | 1.736 (0.80) | 1.753 (0.80) | 1.248 (0.93) | 1.251 (0.94) | 0.979 (0.73) | 0.934 (0.70) | 0.750 (0.56) | 0.750 (0.56) | 0.750 (0.56) |

W2 = last 10y ex-COVID (31 quarters)

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| **BVAR (primary)** | 1.211 (0.60) | 1.146 (0.57) | 0.975 (0.78) | 0.707 (0.56) | 0.584 (0.47) | 0.511 (0.41) | 0.470 (0.37) | 0.323 (0.26) | 0.324 (0.26) |
| BVAR rt-SA all [post hoc] | 1.430 (0.71) | 1.271 (0.63) | 1.238 (0.99) | 1.063 (0.85) | 0.898 (0.72) | 0.636 (0.51) | 0.502 (0.40) | 0.363 (0.29) | 0.365 (0.29) |
| RW | 2.015 | 2.015 | 1.254 | 1.254 | 1.254 | 1.254 | 1.254 | 1.254 | 1.254 |
| Q-AR | 1.727 (0.86) | 1.727 (0.86) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) |
| M-AR | 1.889 (0.94) | 1.889 (0.94) | 1.557 (1.24) | 1.557 (1.24) | 1.208 (0.96) | 0.963 (0.77) | 0.585 (0.47) | 0.585 (0.47) | 0.585 (0.47) |
| Bridge (INEI flash, sectoral) | 1.771 (0.88) | 1.510 (0.75) | 1.395 (1.11) | 1.244 (0.99) | 0.928 (0.74) | 0.734 (0.59) | 0.508 (0.41) | 0.363 (0.29) | 0.363 (0.29) |
| Adaptive-IC | 1.474 (0.73) | 1.499 (0.74) | 1.210 (0.96) | 1.216 (0.97) | 0.887 (0.71) | 0.800 (0.64) | 0.613 (0.49) | 0.613 (0.49) | 0.613 (0.49) |

Pre-registered sensitivities (`scores_by_lead.csv`; they can never trigger the rule). Every one except "no-COVID" also satisfies R1. Several (p6, COVID-dummies, core5, +cem) would also satisfy R2. Picking one of them after the fact would be a garden of forking paths, so I report the spread and keep the primary:

| variant | W1 at -120 / -90 / -1 | W2 at -120 / -90 / -1 |
|-|-|-|
| p6 | 1.090 / 0.924 / 0.305 | 1.047 / 0.919 / 0.309 |
| COVID-dummies | 1.062 / 0.884 / 0.309 | 0.956 / 0.803 / 0.313 |
| no-COVID | 1.480 / 1.320 / 0.316 | 1.714 / **1.573 (1.25 RW)** / 0.325 |
| core5 | 1.079 / 0.969 / 0.309 | 1.028 / 0.969 / 0.311 |
| +cem | 1.059 / 0.879 / 0.313 | 0.929 / 0.830 / 0.316 |
| rt-SA (INEI only) | 1.200 / 1.006 / 0.336 | 1.151 / 1.025 / 0.328 |

Other windows:
- 2010-2019: the primary is 0.57 / 0.65 / 0.21 of RW.
- 2022-2026: 0.50 / **1.01** / 0.33. The primary does not beat RW at -90 since 2022.
- Mean error: the primary is biased upward early (+0.43 at -120 in W1, +0.66 in W2) and is unbiased at -15/-1.
- 2026Q2-Q3: the mean error over all leads is +0.62, against +1.10 for the sectoral bridge.

## 4. Today (2026Q4, origin 2026-12-04, lead -78)

**BVAR primary: 2.52** (conditional sd 1.03).

- Month profile: October 2.15, November 3.59, December 1.82.
- That profile is the base effect, which the levels model reads directly: monthly GDP fell 1.36% m/m in November 2025 and rose 1.88% in December 2025.
- Same day: Adaptive-IC 2.957, sectoral bridge 3.860, M-AR 3.032, RW 3.041, Q-AR 3.414 (run 171348, `latest.parquet`).

Sensitivity grid (`today_sensitivity.csv`): 3 variable sets x lags {6, 13} x COVID {LP, dummies, none} = 18 specs. Real-time SA equals full-sample SA at this origin, because the data end there.

- **With a COVID treatment (LP or dummies, 12 specs): 2.52 to 3.14, a spread of 0.62pp.** The primary sits at the low end. By dimension: LP 2.52-2.98, dummies 2.63-3.14; core5 2.96-3.14, primary9 2.52-3.01, +cem 2.52-2.90.
- **No COVID treatment: 0.59 to 1.64.** Including these, the full spread is 2.54pp.

By the stated criterion, a spread of several pp is disqualifying, so the result hinges on whether "no treatment" counts as defensible. I argue it does not: it is the only variant that fails R1 (1.25 of RW at -90 in W2), and a levels VAR fed a 40% April 2020 collapse without treatment is misspecified. Even so, 0.62pp across defensible specs is large relative to the 0.9 gap between the BVAR and the sectoral bridge today. **Not bulletin-grade as a point value.**

Back-test calibration of y_std (ex-COVID, all leads; parameter uncertainty ignored):

| nominal coverage | all quarters | last 10 years |
|-|-|-|
| 50% | 0.50 | 0.58 |
| 70% | 0.68 | 0.77 |
| 90% | 0.88 | 0.94 |

## 5. The look-ahead finding (post hoc, labelled; can never trigger the rule)

Pre-registration B2 flagged the full-sample SA of the INEI series and offered a real-time INEI SA variant. That variant costs little: W1 at -1 goes from 0.315 to 0.336.

After the first score I added a variant that also seasonally adjusts **monthly GDP** in real time. It runs X13 at every origin on NSA `pbim` from `monthly_raw_spec3.parquet`; my full-sample X13 reproduces the project cache exactly, max diff 0.0. That variant loses much of the edge:

- W1: -90 0.970 to 1.236; -75 0.767 to 1.104; -60 0.641 to 0.922; -1 0.315 to 0.431. At -1 it is now worse than the sectoral bridge (0.407). In W2 it ties at 0.365 vs 0.363.
- Early leads vs Adaptive-IC: W1 1.253 vs 1.517, p 0.21; W2 1.257 vs 1.357, p 0.63. R2 fails clearly.
- R1 survives, barely: the worst lead is 0.92 of RW in W1 and **0.987** in W2 (at -90).

Mechanism: the m/m change of the latest month differs between concurrent and final X13 by 0.54pp RMSE, against an sd of 1.25 for the final m/m. A levels VAR conditions on exactly those end-of-sample m/m moves. The bridges use YoY of SA, which is nearly invariant to the seasonal factors.

Part of the real-time loss is a target-definition cost, not forecasting:
- the quarterly identity under concurrent SA is 0.14pp RMSE (vs 0.078);
- under NSA levels it is 0.135pp.

Netting that floor out leaves about 0.41 at -1 in W1, still no better than the sectoral bridge.

**Honest reading.** The edge that survives a real-time SA is early in the cycle: -120 to -75, 0.57-0.99 of RW (weakest at -90) and 0.81-0.93 of the sectoral bridge, insignificant against Adaptive-IC. The late-cycle "edge" in the primary table is mostly the look-ahead. If the BVAR enters the scoreboard, the live record will be real-time by construction, and it should be expected to look like the rt-SA-all rows, not the primary rows.

## 6. Interpretability: exact decomposition of the live path (2026Q4, 7 weekly origins, re-estimated at each)

At every step:

total change = sum over series of (gain x surprise at the old parameters) + re-estimation effect

Gains and surprises are computed from the conditional covariance of the stacked path. The path change is mapped to the quarterly YoY with an exact integrated gradient (24-node Gauss-Legendre), because quarter = log of the mean level is not linear.

| check (max over the 6 steps) | value |
|-|-|
| \|total minus (news + re-estimation)\| | **9.0e-14 pp** (guard 0.01) |
| \|sum of the series gains x surprises minus the re-conditioned path change\| | 9.9e-14 |
| \|news on the quarter minus the re-filtered change at old parameters\| | 0.0 |
| window-start invariance (conditioning from the old balanced month vs the new one) | 0.0 |

Revisions are zero by construction (final vintage). Re-estimation is non-zero only when the balanced sample grows: -0.021 on 2026-11-20, the September GDP release.

Path: 2.646 (Oct 23) to 2.646, then to **3.254** (Nov 6: September INEI flash, cement +0.394, electricity +0.214), then 3.209 (Nov 13: October surveys: exp_sec3m -0.244, exp_eco3m +0.130, ToT +0.074), then 2.635 (Nov 20: September monthly GDP -0.541, re-estimation -0.021), then 2.635, then **2.517** (Dec 4: October INEI flash, cement -0.122, electricity +0.005).

Cumulative since 2026-10-23, change -0.129. The parts sum exactly:

| series | contribution (pp) |
|-|-|
| monthly GDP | -0.541 |
| INEI cement | +0.272 |
| exp_sec3m | -0.244 |
| INEI electricity | +0.219 |
| exp_eco3m | +0.130 |
| terms of trade | +0.074 |
| US IP | -0.012 |
| exp_ord | -0.012 |
| exp_ven | +0.006 |
| re-estimation | -0.021 |

Unlike the DFM (October flash moved it by -0.017), the BVAR reads the flash strongly. This is the property the bulletin wants.

## 7. Runtimes (shared machine)

| task | time |
|-|-|
| one fit (two LP/hyperparameter rounds + closed-form posterior + conditioning) | 0.05-1.3 s, mean 0.21 s (primary) |
| primary back-test, 603 fits, 5 workers | 27 s wall |
| six sensitivities, 3618 fits | 229 s |
| post hoc real-time SA of monthly GDP and INEI, X13 at each origin | 118 s |
| live path + decomposition + 18-spec grid | about 20 s |
| identity check | under 10 s |

## 8. Caveats

- **Look-ahead in SA** (section 5): this is the main one. The primary uses full-sample X13 for monthly GDP (project convention) and for the INEI series (B2). A levels model is far more exposed to it than the YoY models it is compared with, so the comparison is not apples to apples.
- **Final vintage.** INEI chained levels and monthly GDP are latest vintage. Monthly GDP revisions reach 0.35pp in 2026 (data note), and the BVAR conditions on levels, so it is again more exposed than YoY models.
- **Selection bias.** The variables were chosen by content, not screening. But I chose them knowing the DFM result (money ruined it; the flash and surveys matter) and the sample's history; W1 overlaps everything earlier work looked at. Only the 2026Q4 onward prospective record is clean.
- **Flash lag.** The 32-day flash lag is verified only for 2026. Historical INEI bulletin dates are not recoverable.
- **2026 drift.** The BVAR shares the 2026 upward drift: 2026Q2 errors +0.4 to +1.5pp. It is less than the sectoral bridge's because the BVAR conditions on the September GDP level and the base effects.
- **Hyperparameters.** They are by marginal likelihood with no Gamma hyperpriors. soc hit the upper bound (10) in some fits. The point nowcast uses posterior-mean parameters, not the posterior mean of the conditional forecast. Densities ignore parameter uncertainty, although back-test coverage happens to be close to nominal.
- **Adaptive-IC W1 comparator** is a research reconstruction (training from 2010), not production rows. Production has no pre-2017 rows.

## 9. Recommendation

1. Do not put this BVAR into Adaptive-IC.
2. If the owner wants it on the scoreboard (R1 passed), run the **real-time-SA version** (X13 on NSA monthly GDP and INEI at each origin, as in variant "rt-SA all") so the live record is not flattered. Expect roughly 0.6-1.0 of RW at -120..-75 and parity with the sectoral bridge late in the cycle.
3. Its distinct value is the base-effect-aware month profile and the exact, flash-sensitive news decomposition, not late-cycle accuracy.

## 10. Files

- `notebooks/peru/nowcast/eval_bvar.py`: subcommands identity | fit | backtest | posthoc | live | score; the pre-registration is in its docstring.
- `notebooks/peru/nowcast/output/bvar_2026-12-04/`:
  - back-tests: `bt_bvar.parquet` (primary, 603 rows, harness columns plus month YoY, hyperparameters, timings), `bt_bvar_sensitivity.parquet`, `bt_bvar_posthoc.parquet`;
  - scores and rule: `scores_by_lead.csv`, `rule.json`, `rule_variants_diagnostic.csv`;
  - live and today: `live_bvar.parquet`, `today_sensitivity.csv`;
  - decomposition: `news_checks.csv`, `news_by_series.csv`, `news_cumulative_2026Q4.csv`;
  - identity: `identity.csv`, `identity_summary.csv`.
