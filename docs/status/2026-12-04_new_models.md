# New Peru nowcasters: M-AR (B2) and Bridge (INEI flash) (Q1), 2026-12-04

**Update (afternoon): diff A was applied and run as `2026-12-04__161358`; the primary/non-primary split was tested. See section 11.**

Regime of every score: `pseudo_real_time_final_vintage` (final-vintage data, full-sample X13, scalar release lags). Production behavior was NOT changed: `pipeline/config/metadata.py`, `params.py` and the Adaptive-IC member list are untouched. Nothing was committed.

## Executive summary

1. Both models are implemented in `nowcast/models.py` on the MIDAS `BaseNowcaster` contract, run in the unchanged production harness, and the existing ladder reproduces the production run exactly (1404 rows, max abs diff 0.0).
2. **Bridge (INEI flash)** uses electricity and cement from INEI's Avance Coyuntural (verified lag 31 to 32 days, 19 to 20 days ahead of monthly GDP); agro and manufacturing come out after monthly GDP and mining is not in the bulletins, so they were not usable.
3. Late cycle it is the best single model: at leads -15/-1, RMSE 0.42 vs 0.61 for production Adaptive-IC (last 10y ex-COVID, 31 quarters; DM p = 0.16) and 0.49 vs 0.75 on 2010-2026 ex-COVID (59 quarters; DM p = 0.003). Clark-West vs M-AR rejects at every lead where a flash month arrives (p <= 0.03).
4. Early cycle it does not help: at -90/-75 neither new model beats RW (M-AR 1.24, Bridge 1.24/1.05 of RW); the -90/-75 hole stays open.
5. **M-AR** (identity only, no indicators) is 0.47 of RW from -30 on, beating Bridge(leaders) (0.49), so the 4-leader bridge adds nothing over the identity late in the cycle; M-AR is worse than RW at -90/-75 (mean reversion to a ~4% long-run mean, bias +0.36).
6. Research Adaptive-IC (production members + both new models): all-leads RMSE 0.986 vs 1.050 (last 10y; pooled DM p = 0.28) and 1.057 vs 1.189 (2010-2026 ex-COVID; p = 0.016). It is WORSE than production at -90 to -60 (equal weights in bins 1-2).
7. **Red flag:** since January 2026 every monthly bridge residual is negative (mean about -1.6pp): electricity (+5 to +7%) and cement (+8 to +16%) run far above GDP. On the only clean prospective outcomes (2026Q2, 2026Q3) the bridge erred +0.93 and +1.01 at -1, vs +0.23 and +0.28 for production.
8. Today (origin 2026-12-04, lead -78): M-AR **3.03**, Bridge (INEI flash) **3.81** (October flash: electricity +6.5%, cement +7.6%), research Adaptive-IC 3.19, production Adaptive-IC 2.96 (reproduced). A post-hoc 6-month intercept correction gives 2.68: today's bridge number is fragile.
9. Recommendation: add both as **scoreboard-only shadows now** (diff A, no headline change), and promote the bridge to an Adaptive-IC member (diff B) only after a pre-registered prospective check, because the gain is not significant on the production window and the 2026 break works against it.
10. Small sample caveat: 31 quarters; the DM tests are per lead with h = 1 and the pooled test averages the leads per quarter; all inference is on final-vintage data with a scalar, partly unverifiable flash lag.

## 1. What was built

### Model B2: `MonthlyYoYARNowcaster` ("M-AR")

- AR(p) on `g_pbim_yoy` (monthly GDP YoY, log), p by BIC over 1..12 on a COMMON sample (all orders scored on the same rows), stepped down until stationary, expanding window, iterated to the end of the target quarter, released months used as they are, the three months averaged. Selected p = 7 at every recent origin; sum of AR coefficients 0.75 to 0.78; implied long-run mean 4.4 (2016) to 4.0 (2026).
- **Why not MIDAS `MonthlyARNowcaster(monthly_gdp="g_pbim_yoy")`:** with that column its transform IS correct (mean of monthly YoY = quarterly YoY), so it is not wrong, but its order is fixed (default 2, no criterion) and it has no estimation-exclusion window. It was run as a sensitivity ("M-AR(2) [MIDAS class]", COVID in): see section 5.
- **COVID:** months 2020-03 to 2021-12 are excluded from estimation (any row whose left-hand side or any lag falls in the window is dropped); they still serve as lags when they are the most recent data. This departs from the quarterly ladder convention (COVID in estimation, no dummies); `exclude=None` restores it and is reported as a sensitivity.

### Model Q1: `FlashBridgeNowcaster` ("Bridge (INEI flash)")

- Monthly bridge, expanding window, COVID rows excluded: `y_t = c + phi y_{t-1} + b_e elec_t + b_c cem_t + e_t` (y = `g_pbim_yoy`, x = 100 x 12-month log change of the INEI chained levels). One OLS per non-empty subset of indicators, so a month with a partial flash uses what is released.
- At each origin, month by month from the first unreleased monthly GDP month to the end of the target quarter: released monthly GDP if any; else the bridge if that month's flash is released; else one M-AR step from the filled path (same AR coefficients as M-AR). The three months are averaged. With no flash month beyond the last GDP month the model returns exactly M-AR, so Bridge minus M-AR is the value of the flash data, and the pair is nested (Clark-West applies).
- Missing flash: handled by the subset equations; months with no flash fall back to M-AR. Cement history starts 2005 (YoY 2006), so until about 2011 the full equation has fewer than 60 rows and the electricity-only equation is used.
- Today's estimated full equation (n = 226): c 0.313, phi 0.365, b_e 0.322, b_c 0.131, in-sample RMSE 1.40pp per month.
- Research option `intercept_correction=k` (default 0, off): adds the mean of the last k in-sample residuals to each bridge step. Added AFTER seeing the 2026 residuals; reported as a post-hoc diagnostic only.

### Indicator choice (coverage, timeliness, fit)

Checked in the vintage lake (`input/inei/inei_vintages.parquet`):

| indicator | sector | lag in the six regular 2026 bulletins | clean history |
|-|-|-|-|
| prod_electricidad | electricity | 31 to 32 days | 2001 onward, no gaps |
| consumo_cemento | construction proxy | 31 to 32 days | 2005 onward, no gaps |
| prod_agropecuaria, prod_manufactura | agro, manufacturing | 62 to 63 days (after monthly GDP at 51) | 2002 / 2014 |
| prod_hidrocarburos, prod_pesca | hydrocarbons, fishing | 31 to 92, irregular | broken in the lake |
| mining | mining | absent from the parsed bulletins | none |
| IPC, FX, WTI, rates, reserves | not GDP components | 1 day | |

- **Lag verification.** The 2026 bulletins n-8 to n-12 were uploaded on the 1st of each month (CDN `?v=` stamps decode to 07:40 to 10:31 Lima time, including a Saturday and a Sunday), carrying electricity and cement through month m-2 and CPI through m-1. The report that "a bulletin dated 2026-09-01 already covered August" is TRUE only for CPI, FX, WTI, rates and reserves; production indices cover July. Scalar delay used: 32 days after month end (exact for 30-day months, one day conservative for 31-day months).
- **Historical lag: NOT verifiable.** Pre-2026 `pub_date`s in the lake are gob.pe re-upload dates (e.g. the October 2024 bulletin is stamped 2025-05-01). What IS stable 2003-2026: every bulletin carries CPI one month ahead of electricity and cement, so the lag was never below ~31 days. The upper bound is assumed. A 45-day sensitivity is in section 5.
- **Fit screen** (one-step monthly OOS, tuning window 2008-2016, before the evaluation window, COVID excluded): relative to AR(1), electricity alone 0.87, cement 0.88, both 0.69 (2011-2016 only: 0.88); adding imports gained at most 0.02 to 0.03. The two-indicator ARDL(1,0) was fixed before running the release-cycle evaluation. Nominal indicators (IGV, imports, government spending) were weaker and are not sector production indices.
- **Flash revisions** (first print vs latest vintage, ~60 months): RMSE 0.46pp (cement) and 0.72pp (electricity) on YoY; through the coefficients this is about 0.08pp on a quarter with one flash month. Small, but not zero, and the backtest uses the latest vintage.

## 2. Results: last 10 years ex-COVID (production window)

Ref quarters 2017Q1 to 2026Q3, 31 ex-COVID quarters, same origins (leads -120..-15 every 15 days plus -1), same 51-day target and panel masking, Adaptive-IC re-estimated on this window exactly as production does. Cells: RMSE (ratio to RW on the same rows).

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| RW | 2.015 (1.00) | 2.015 (1.00) | 1.254 (1.00) | 1.254 (1.00) | 1.254 (1.00) | 1.254 (1.00) | 1.254 (1.00) | 1.254 (1.00) | 1.254 (1.00) |
| Q-AR | 1.727 (0.86) | 1.727 (0.86) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) | 1.383 (1.10) |
| M-AR | 1.889 (0.94) | 1.889 (0.94) | 1.557 (1.24) | 1.557 (1.24) | 1.208 (0.96) | 0.963 (0.77) | 0.585 (0.47) | 0.585 (0.47) | 0.585 (0.47) |
| Bridge(leaders) | n/a | n/a | n/a | n/a | 0.981 (0.75) | 1.001 (0.80) | 0.612 (0.49) | 0.612 (0.49) | 0.612 (0.49) |
| P-MIDAS(leaders) | 1.504 (0.75) | 1.608 (0.80) | 1.318 (1.05) | 1.324 (1.06) | 1.070 (0.85) | 1.016 (0.81) | 0.932 (0.74) | 0.932 (0.74) | 0.932 (0.74) |
| Bridge (INEI flash) | 1.889 (0.94) | 1.625 (0.81) | 1.557 (1.24) | 1.314 (1.05) | 1.087 (0.87) | 0.747 (0.60) | 0.585 (0.47) | **0.423 (0.34)** | **0.423 (0.34)** |
| Adaptive-IC (production) | 1.474 (0.73) | 1.499 (0.74) | 1.210 (0.96) | 1.216 (0.97) | 0.887 (0.71) | 0.800 (0.64) | 0.613 (0.49) | 0.613 (0.49) | 0.613 (0.49) |
| Adaptive-IC (research) | 1.282 (0.64) | 1.263 (0.63) | 1.342 (1.07) | 1.237 (0.99) | 0.967 (0.77) | 0.747 (0.60) | 0.537 (0.43) | 0.450 (0.36) | 0.450 (0.36) |

Where the flash enters (scalar 32-day lag): -105 (month 3 of the PREVIOUS quarter, before its GDP), -75 (month 1; still the newest month-1 information at -60 in the ~23% of quarters whose month-1 GDP is not yet out, which is why Bridge(leaders) is finite in only 77% of quarters there), -45 (month 2), -15 and -1 (month 3, which monthly GDP never reveals before publication). At -120, -90 and -30 the bridge equals M-AR by construction.

**Availability share by lead** (share of the 31 quarters with a finite nowcast): 1.00 at every lead for RW, Q-AR, M-AR, P-MIDAS, Bridge (INEI flash) and both combinations. Bridge(leaders): 0, 0, 0, 0, 0.77, 1, 1, 1, 1. The INEI flash month was present for every quarter at -105, -75, -45, -15 and -1 (no holes in the electricity and cement history since 2006).

Summary (same window). "All leads" = RMSE over all 9 leads (Bridge(leaders) on its own 53% of rows); "common" = production convention, the rows where every model is finite (Bridge(leaders) late leads only).

| model | RMSE all leads (rel RW) | RMSE common (rel RW) |
|-|-|-|
| Adaptive-IC (research) | 0.986 (0.68) | 0.614 (0.49) |
| Adaptive-IC (production) | 1.050 (0.72) | 0.695 (0.55) |
| Bridge (INEI flash) | 1.193 (0.82) | 0.635 (0.50) |
| P-MIDAS(leaders) | 1.207 (0.83) | 0.969 (0.77) |
| M-AR | 1.308 (0.90) | 0.741 (0.59) |
| Bridge(leaders) | 0.775 on 53% of rows | 0.775 (0.61) |
| RW | 1.458 (1.00) | 1.262 (1.00) |
| Q-AR | 1.467 (1.01) | 1.386 (1.10) |

## 3. Results by sub-period (full 2010-2026 floor)

One backtest over 2010-2026; combinations re-estimated from 2010 (as in the research notebooks). Ratio to RW by lead; RW RMSE in the first row.

**2010-2019 (40 quarters)**

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| RW (RMSE) | 2.136 | 2.136 | 1.477 | 1.477 | 1.477 | 1.477 | 1.477 | 1.477 | 1.477 |
| Q-AR | 0.88 | 0.88 | 0.95 | 0.95 | 0.95 | 0.95 | 0.95 | 0.95 | 0.95 |
| M-AR | 0.80 | 0.80 | 1.03 | 1.03 | 0.75 | 0.69 | 0.42 | 0.42 | 0.42 |
| Bridge(leaders) | n/a | n/a | n/a | n/a | 0.81 | 0.84 | 0.45 | 0.45 | 0.45 |
| P-MIDAS(leaders) | 0.80 | 0.78 | 0.89 | 0.89 | 0.76 | 0.75 | 0.66 | 0.66 | 0.66 |
| Bridge (INEI flash) | 0.80 | 0.76 | 1.03 | 0.79 | 0.71 | 0.62 | 0.42 | 0.33 | 0.33 |
| Adaptive-IC | 0.87 | 0.87 | 0.93 | 0.93 | 0.72 | 0.70 | 0.57 | 0.57 | 0.57 |
| Adaptive-IC (research) | 0.75 | 0.74 | 0.95 | 0.86 | 0.71 | 0.64 | 0.47 | 0.44 | 0.44 |

**2010-2026 ex-COVID (59 quarters)**

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| RW (RMSE) | 2.182 | 2.182 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 |
| Q-AR | 0.86 | 0.86 | 1.03 | 1.03 | 1.03 | 1.03 | 1.03 | 1.03 | 1.03 |
| M-AR | 0.78 | 0.78 | 1.09 | 1.09 | 0.84 | 0.71 | 0.44 | 0.44 | 0.44 |
| Bridge(leaders) | n/a | n/a | n/a | n/a | 0.81 | 0.83 | 0.48 | 0.48 | 0.48 |
| P-MIDAS(leaders) | 0.75 | 0.77 | 0.95 | 0.95 | 0.80 | 0.78 | 0.72 | 0.72 | 0.72 |
| Bridge (INEI flash) | 0.78 | 0.71 | 1.09 | 0.90 | 0.77 | 0.65 | 0.44 | 0.36 | 0.36 |
| Adaptive-IC | 0.80 | 0.80 | 0.93 | 0.94 | 0.73 | 0.70 | 0.56 | 0.56 | 0.56 |
| Adaptive-IC (research) | 0.66 | 0.65 | 0.97 | 0.90 | 0.74 | 0.65 | 0.48 | 0.44 | 0.44 |

**2022-2026 (19 quarters; INSPECTED in the August audits, not a holdout)**

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| RW (RMSE) | 2.276 | 2.276 | 0.978 | 0.978 | 0.978 | 0.978 | 0.978 | 0.978 | 0.978 |
| Q-AR | 0.83 | 0.83 | 1.34 | 1.34 | 1.34 | 1.34 | 1.34 | 1.34 | 1.34 |
| M-AR | 0.74 | 0.74 | 1.37 | 1.37 | 1.18 | 0.82 | 0.56 | 0.56 | 0.56 |
| Bridge(leaders) | n/a | n/a | n/a | n/a | 0.79 | 0.74 | 0.59 | 0.59 | 0.59 |
| P-MIDAS(leaders) | 0.66 | 0.74 | 1.20 | 1.21 | 0.98 | 0.92 | 0.95 | 0.95 | 0.95 |
| Bridge (INEI flash) | 0.74 | 0.61 | 1.37 | 1.28 | 0.99 | 0.80 | 0.56 | 0.49 | 0.49 |
| Adaptive-IC | 0.64 | 0.67 | 0.97 | 0.98 | 0.78 | 0.68 | 0.51 | 0.51 | 0.51 |
| Adaptive-IC (research) | 0.44 | 0.46 | 1.10 | 1.04 | 0.87 | 0.68 | 0.53 | 0.45 | 0.45 |

All-leads RMSE (rel RW): 2010-2019: research 1.151 (0.70), production 1.289 (0.78), Bridge (INEI) 1.154 (0.70), M-AR 1.239 (0.75). 2010-2026 ex-COVID: research 1.057 (0.68), production 1.189 (0.76), Bridge (INEI) 1.130 (0.72), M-AR 1.215 (0.78). 2022-2026: research 0.825 (0.60), production 0.945 (0.69), Bridge (INEI) 1.075 (0.78), M-AR 1.162 (0.84).

Reading: the late-cycle gain of the flash bridge is large in 2010-2019 (and 2017-2019: -1 RMSE 0.32 vs 0.76 for production) but small in 2022-2026 (0.475 vs 0.494 at -1). Its advantage is concentrated in the earlier part of the sample, and it reverses in 2026 (section 6).

## 4. Tests (one error per quarter per lead; small samples)

Ratio = RMSE(a)/RMSE(b) on common rows; p in brackets. DM: Harvey-corrected, two-sided, squared loss, h = 1 (`core.evaluation.dm`). CW: Clark-West one-sided for nested pairs (`core.evaluation.cw`); CW is reported where the flash adds information, and is uninformative (ratio 1, p 0.5) where the two models coincide. "Pooled": per quarter, the mean squared error over the 9 leads, then DM on that one series (one observation per quarter, so within-quarter dependence across leads is not double counted).

**Last 10y ex-COVID (n = 31)**

| a vs b | test | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 | pooled |
|-|-|-|-|-|-|-|-|-|-|-|-|
| M-AR vs RW | DM | 0.94 (0.73) | 0.94 (0.73) | 1.24 (0.09) | 1.24 (0.09) | 0.96 (0.84) | 0.77 (0.12) | 0.47 (0.002) | 0.47 (0.002) | 0.47 (0.002) | 0.90 (0.19) |
| Bridge (INEI) vs RW | DM | 0.94 (0.73) | 0.81 (0.36) | 1.24 (0.09) | 1.05 (0.75) | 0.87 (0.40) | 0.60 (0.02) | 0.47 (0.002) | 0.34 (0.002) | 0.34 (0.002) | 0.82 (0.04) |
| Bridge (INEI) vs M-AR | CW | = | 0.86 (0.017) | = | 0.84 (<0.001) | 0.90 (0.026) | 0.78 (0.002) | = | 0.72 (0.001) | 0.72 (0.001) | 0.91 (0.04, DM) |
| Bridge (INEI) vs Adaptive-IC | DM | 1.28 (0.22) | 1.08 (0.61) | 1.29 (0.04) | 1.08 (0.55) | 1.23 (0.13) | 0.93 (0.68) | 0.95 (0.80) | 0.69 (0.16) | 0.69 (0.16) | 1.14 (0.22) |
| Adaptive-IC research vs production | DM | 0.87 (0.32) | 0.84 (0.19) | 1.11 (0.10) | 1.02 (0.78) | 1.09 (0.29) | 0.93 (0.42) | 0.88 (0.17) | 0.73 (0.03) | 0.73 (0.03) | 0.94 (0.28) |
| M-AR vs Q-AR | DM | 1.09 (0.65) | 1.09 (0.65) | 1.13 (0.34) | 1.13 (0.34) | 0.87 (0.43) | 0.70 (0.04) | 0.42 (0.001) | 0.42 (0.001) | 0.42 (0.001) | 0.89 (0.40) |

**2010-2026 ex-COVID (n = 59)**

| a vs b | test | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 | pooled |
|-|-|-|-|-|-|-|-|-|-|-|-|
| Bridge (INEI) vs RW | DM | 0.78 (0.10) | 0.71 (0.05) | 1.09 (0.37) | 0.90 (0.37) | 0.77 (0.05) | 0.65 (0.005) | 0.44 (<0.001) | 0.36 (<0.001) | 0.36 (<0.001) | 0.72 (0.007) |
| Bridge (INEI) vs M-AR | CW | = | 0.91 (0.013) | = | 0.82 (<0.001) | 0.91 (0.006) | 0.91 (0.001) | = | 0.82 (<0.001) | 0.82 (<0.001) | 0.93 (0.011, DM) |
| Bridge (INEI) vs Adaptive-IC | DM | 0.98 (0.87) | 0.88 (0.31) | 1.17 (0.07) | 0.96 (0.67) | 1.05 (0.62) | 0.93 (0.42) | 0.79 (0.05) | 0.65 (0.003) | 0.65 (0.003) | 0.95 (0.57) |
| Adaptive-IC research vs production | DM | 0.83 (0.016) | 0.81 (0.007) | 1.04 (0.35) | 0.96 (0.34) | 1.00 (0.92) | 0.93 (0.11) | 0.86 (0.007) | 0.79 (<0.001) | 0.79 (<0.001) | 0.89 (0.016) |
| M-AR vs RW | DM | 0.78 (0.10) | 0.78 (0.10) | 1.09 (0.37) | 1.09 (0.37) | 0.84 (0.22) | 0.71 (0.013) | 0.44 (<0.001) | 0.44 (<0.001) | 0.44 (<0.001) | 0.78 (0.022) |

Caveats on inference: (i) with 31 quarters, a DM t of 2 needs a mean loss differential of about 0.36 of its standard deviation; (ii) h = 1 assumes no serial correlation of loss differentials across consecutive quarters, which the persistent 2026 bridge errors already contradict; (iii) every pair here was looked at after the tuning window, so p-values are descriptive, not confirmatory; (iv) the research combination nests the production one only loosely (different member sets), so DM is a convenience, not a nested test.

## 5. Sensitivities (last 10y ex-COVID, ratio to RW; full tables in the CSVs)

| variant | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| M-AR (main: COVID excluded) | 0.94 | 0.94 | 1.24 | 1.24 | 0.96 | 0.77 | 0.47 | 0.47 | 0.47 |
| M-AR, COVID in estimation | 0.91 | 0.91 | 1.40 | 1.40 | 0.96 | 0.83 | 0.53 | 0.53 | 0.53 |
| M-AR(2), MIDAS class, COVID in | 0.79 | 0.79 | 1.27 | 1.27 | 0.89 | 0.77 | 0.52 | 0.52 | 0.52 |
| Bridge (INEI) (main) | 0.94 | 0.81 | 1.24 | 1.05 | 0.87 | 0.60 | 0.47 | 0.34 | 0.34 |
| Bridge (INEI), COVID in estimation | 0.91 | 1.00 | 1.40 | 1.25 | 0.96 | 0.84 | 0.53 | 0.40 | 0.40 |
| Bridge (INEI), flash lag 45 days | 0.94 | 0.94 | 1.24 | 1.24 | 0.87 | 0.77 | 0.47 | 0.47 | 0.34 |
| Bridge (INEI), intercept correction 6m (post hoc) | 0.94 | 0.81 | 1.24 | 0.98 | 0.84 | 0.53 | 0.47 | 0.26 | 0.26 |
| Bridge (INEI), intercept correction 12m (post hoc) | 0.94 | 0.83 | 1.24 | 1.06 | 0.88 | 0.57 | 0.47 | 0.28 | 0.28 |

- Excluding COVID from estimation matters (in 2022-2026 the COVID-in bridge is 0.59 of RW at -1 vs 0.49). In 2010-2019 the variants coincide, as they must.
- MIDAS's fixed AR(2) is better than the BIC M-AR at -120/-105 and worse late; neither beats RW at -90/-75.
- If the true flash lag were 45 days, the month-1 and month-2 flash would still arrive before GDP but miss the -75/-45 grid nodes; the month-3 gain at -1 survives.
- The intercept correction cuts the 2022-2026 -1 RMSE from 0.475 to 0.301 but slightly worsens 2010-2019 (0.490 to 0.503). It was designed after seeing the 2026 residuals and the 2022-2026 window was already inspected: treat it as a hypothesis to pre-register, not as evidence.

## 6. The 2026 break (why the prospective record is bad)

One-step monthly bridge residuals (actual minus fitted, today's coefficients) were negative in every month from January to September 2026 (mean about -1.6pp; September -3.0: electricity +7.4%, cement +11.5%, GDP +2.4%). Prospective outcomes, error (nowcast minus outcome) by lead:

| quarter | model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|-|
| 2026Q2 (2.86) | Adaptive-IC | 0.50 | -0.02 | 0.38 | 0.38 | 0.85 | 0.85 | 0.23 | 0.23 | 0.23 |
| | Adaptive-IC (research) | 0.70 | 0.51 | 0.57 | 0.83 | 0.98 | 1.14 | 0.35 | 0.58 | 0.58 |
| | Bridge (INEI flash) | 0.89 | 1.19 | 0.75 | 1.80 | 1.04 | 1.41 | 0.41 | 0.93 | 0.93 |
| | M-AR | 0.89 | 0.89 | 0.75 | 0.75 | 1.04 | 1.04 | 0.41 | 0.41 | 0.41 |
| 2026Q3 (3.04) | Adaptive-IC | 0.69 | 1.09 | 0.23 | 0.23 | 0.33 | 0.33 | 0.28 | 0.28 | 0.28 |
| | Adaptive-IC (research) | 0.52 | 0.87 | 0.03 | 0.32 | 0.18 | 0.52 | 0.25 | 0.58 | 0.58 |
| | Bridge (INEI flash) | 0.35 | 0.94 | -0.17 | 1.00 | 0.10 | 0.90 | 0.23 | 1.01 | 1.01 |
| | M-AR | 0.35 | 0.35 | -0.17 | -0.17 | 0.10 | 0.10 | 0.23 | 0.23 | 0.23 |

Every flash arrival in 2026 moved the bridge UP and away from the outcome. Two readings, which the data cannot yet separate: a structural shift in what electricity and cement say about GDP (new large electricity loads or a construction-specific boom; I did not verify either), or a transitory divergence. The expanding-window OLS adapts slowly either way, and the bin-3 inverse-MSE weights (about 0.43 on the bridge in the research combination, 0.57 in the +INEI-only variant) would pass the bias into the headline late in the quarter (2026Q3 at -1: research +0.58 vs production +0.28).

## 7. Today's 2026Q4 nowcast (origin 2026-12-04, lead -78, info index 0.649, bin 2)

Data at the origin: monthly GDP through September 2026; INEI flash through October 2026 (bulletin n-12, 2026-12-01).

| model | 2026Q4 YoY | months Oct / Nov / Dec |
|-|-|-|
| RW | 3.04 | |
| Q-AR | 3.41 | |
| P-MIDAS(leaders) | 2.87 | |
| Bridge(leaders) | NaN (no October GDP yet) | |
| **M-AR** | **3.03** | 2.88 / 2.95 / 3.27 (all AR, p = 7) |
| **Bridge (INEI flash)** | **3.81** | 4.27 (flash: electricity +6.48%, cement +7.59%) / 3.42 (AR) / 3.74 (AR) |
| Adaptive-IC (production, reproduced) | 2.96 | weights RW 0.5, P-MIDAS 0.5 |
| Adaptive-IC (research) | 3.19 | equal weights 0.25 over RW, P-MIDAS, M-AR, Bridge (INEI); Bridge(leaders) missing |
| Bridge (INEI), intercept correction 6m (post hoc) | 2.68 | |
| Bridge (INEI), intercept correction 12m (post hoc) | 3.01 | |

Live path of the bridge: 3.32 (Oct 23 to 30), 4.20 (Nov 6, September flash), 3.03 (Nov 20, September GDP 2.38 replaces the flash), 3.81 (Dec 4, October flash). Its record at this point of the cycle is about RW-level (1.05 of RW at -75 in the last 10y) and the 2026 residual pattern says the October signal is likely overstated; the intercept-corrected range 2.7 to 3.0 is closer to the production 2.96.

## 8. Proposed production diffs (diff A APPLIED later the same day, see section 11; diff B not applied)

**Diff A (recommended now): shadow both models, no headline change.** They appear in `nowcasts.parquet`, `latest.parquet` and the scoreboard; Adaptive-IC is unchanged.

File `targets/peru_gdp.py`, function `load_panel` (append the flash block to every Peru panel; this changes no information-index bin: checked on 603 origin rows, max index change 0.003):

```
 def load_panel(extra: pd.DataFrame | None = None, extra_meta: list | None = None):
     monthly, q_sa, m_sa, mm = load_processed()
     ...
+    fl, fl_meta = inei_flash_block()
+    extra = fl if extra is None else pd.concat([extra, fl], axis=1)
+    extra_meta = list(extra_meta or []) + fl_meta
     if extra is not None:
```

File `pipeline/lib/modelset.py`:

```
+from nowcast.models import FlashBridgeNowcaster, MonthlyYoYARNowcaster
 CLASSES = {c.__name__: c for c in [
     RandomWalkNowcaster, ARNowcaster, BridgeNowcaster, PooledMIDASNowcaster,
     ADLMIDASNowcaster, BVARNowcaster, DFMNowcaster, DirectARXNowcaster, GBTreesNowcaster,
+    MonthlyYoYARNowcaster, FlashBridgeNowcaster,
 ]}
```

File `pipeline/config/metadata.py`:

```
 PERU_LEADERS = ["g_pbim_yoy", "exp_sec3m", "exp_eco3m", "cem"]     # proxy + 3m expectations + cement
+PERU_FLASH = ["inei_prod_electricidad", "inei_consumo_cemento"]    # INEI Avance Coyuntural, 32-day lag
 ...
     "peru_gdp": {
         "RW":               ("RandomWalkNowcaster", {}),
         "Q-AR":             ("ARNowcaster", {"order": 1}),
+        "M-AR":             ("MonthlyYoYARNowcaster", {"monthly_gdp": "g_pbim_yoy"}),
         "Bridge(leaders)":  ("BridgeNowcaster", {"indicators": PERU_LEADERS}),
         "P-MIDAS(leaders)": ("PooledMIDASNowcaster", {"monthly_vars": PERU_LEADERS}),
+        "Bridge (INEI flash)": ("FlashBridgeNowcaster", {"monthly_gdp": "g_pbim_yoy",
+                                                        "flash": PERU_FLASH}),
```

**Diff B (only after the prospective check below): make the bridge an Adaptive-IC member.** M-AR stays a benchmark (it is nested in the bridge, and equal weights in bins 1-2 would give its weak -90 forecasts a quarter of the weight).

```
-    "peru_gdp": ["RW", "Bridge(leaders)", "P-MIDAS(leaders)"],
+    "peru_gdp": ["RW", "Bridge(leaders)", "P-MIDAS(leaders)", "Bridge (INEI flash)"],
```

For reference, this +INEI-only member set (chosen after seeing the results) scores all-leads RMSE 0.955 vs 1.050 (last 10y; pooled DM p = 0.035) and 1.064 vs 1.189 (2010-2026 ex-COVID; p = 0.001), close to the pre-specified research set (0.986 / 1.057). Suggested pre-registered rule for diff B: over 2026Q4 to 2027Q2, promote if the bridge's mean squared error at -15/-1 is not above production Adaptive-IC's and its mean monthly residual since 2026-01 is back within one in-sample RMSE (1.4pp) of zero; otherwise pre-register the intercept-corrected variant and restart the clock.

Required with either diff: registry entries for the two `inei_*` columns (32-day lag, INEI source) in `pipeline/config/data_registry.json` (this changes the registry hash, so the next run re-runs the backtest instead of reusing it, which is correct), a preflight staleness rule for the flash, and a decision whether `load_panel` should fail closed when the INEI lake is missing (today `get_inei_series` raises `INEIError`).

## 9. Files

New or changed (uncommitted):

- `nowcast/models.py` (new): `MonthlyYoYARNowcaster`, `FlashBridgeNowcaster`, `fit_monthly_ar`, `quarter_months`, `COVID_WINDOW`.
- `targets/peru_gdp.py` (additive): `INEI_FLASH`, `INEI_FLASH_DELAY_DAYS`, `inei_flash_block()`; `load_panel` was unchanged at this stage (changed by diff A, section 11).
- `tests/test_nowcast_monthly_models.py` (new, 10 deterministic offline tests): BIC order recovery, COVID exclusion, manual AR iteration, refusal without history, flash-then-AR sourcing, equality with M-AR without new flash, subset equations for partial flash, released GDP wins, intercept correction.
- Evaluation script (git-ignored lab): `notebooks/peru/nowcast/eval_new_models.py` (`backtest` then `score`). Artifacts: `notebooks/peru/nowcast/output/new_models_2026-12-04/` (`bt_main.parquet`, `bt_lag45.parquet`, `bt_ic.parquet`, `live.parquet`, `live_ic.parquet`, `rmse_by_lead.csv`, `summary.csv`, `tests.csv`, `weights_*_last10y.csv`, `today_2026Q4.csv`, `live_path_2026Q4.csv`, `avail_combos_*.parquet`).

Test suite: `.venv-macos/bin/python -m pytest tests/ -q`: 308 passed (298 before + 10 new).

## 10. Open issues and what I could not verify

1. **Historical flash lag.** Verified only for the six regular 2026 bulletins (31 to 32 days). Before 2026 the lake's dates are re-upload dates; only a ~31-day lower bound is established. If INEI published later in some years, the backtest flatters the bridge at -75/-45/-15 (the 45-day sensitivity keeps the -1 gain only).
2. **Final-vintage flash and GDP.** The flash enters as the cross-vintage consensus, not the first print (first-print revisions: RMSE 0.46 to 0.72pp on YoY, about 0.08pp on the quarter). Monthly and quarterly GDP are final vintage with full-sample X13, like every other model.
3. **The 51-day monthly GDP lag is itself an assumption.** If INEI's monthly production report comes earlier (it is usually mid month), the window in which the flash is the newest information for months 1 and 2 is shorter than modelled; the month-3 advantage is unaffected because month 3 arrives with GDP.
4. **2026 break** in the electricity/cement to GDP relation (section 6): not explained; would need sector detail (mining electricity demand, public works) that the repo does not hold.
5. **M-AR mean reversion.** BIC picks p = 7 with persistence 0.75 to 0.78 and a full-sample long-run mean near 4%, against a post-2022 mean of 2.45: bias +0.36 at -90 and worse than RW there. A level-based M-AR (`MonthlyLevelARNowcaster`, m/m growth) or a rolling mean was NOT tried, deliberately (it would be tuning on the evaluation window).
6. **-90/-75 remains unsolved.** No model in the set beats RW right after the previous quarter's release. The available-members combination fix (status doc, item 7) does not cure it either: a counterfactual that learns weights over the members available at each origin gives research 1.08/0.99 of RW at -90/-75. The binning pools leads where RW is stale (-120/-105) with leads where it is fresh, which is the deeper issue.
7. **Coverage gaps of the flash:** mining (about 12% of GDP and the main swing sector) is absent from the parsed bulletins; hydrocarbons and fishing have broken histories in the lake. Fixing the parser for these is the natural next data task.
8. **Bands** were not evaluated for the research combination; the production band under-coverage (0.82 at 90%) would need re-checking if diff B is adopted.

## 11. Update, 2026-12-04 afternoon: diff A applied; primary/non-primary split

### 11.1 What was applied (production, scoreboard only)

The owner approved diff A. The Adaptive-IC member list is untouched (RW, Bridge(leaders), P-MIDAS(leaders)).

| change | file:line |
|-|-|
| `PERU_FLASH` constant | `pipeline/config/metadata.py:15` |
| challengers "M-AR" and "Bridge (INEI flash)" in `MODELS["peru_gdp"]` (comment: scoreboard only, not members) | `pipeline/config/metadata.py:32-37` |
| classes registered | `pipeline/lib/modelset.py:15`, `:20` |
| flash block appended to every Peru panel, fail-open (`inei_flash=True` default; a failing INEI store prints a WARNING and leaves the two columns ABSENT) | `targets/peru_gdp.py:58-110` (`if inei_flash:` at `:81`) |
| bridge returns NaN (never a silent M-AR) when a flash COLUMN is absent | `nowcast/models.py:282` |
| registry entries rewritten: lag 32, monitored (`target_panel`, column `inei_*`), `warn_if_stale: true`, `required_for_publication: false`, downstream = challenger | `pipeline/config/data_registry.json:3681` (cement), `:3965` (electricity) |
| non-blocking preflight warning for `warn_if_stale` non-required rows; listed as `challenger_warnings` in the manifest; headline inputs still fail closed through `evaluate` | `pipeline/lib/preflight.py:69` (function), `:142`, `:156` |
| input contract: challenger inputs are a separate consumer class that must be registered and monitored but NOT required | `tests/test_input_contract.py:39-40`, `:86`, new test at the end |
| new tests: missing INEI store (panel loads, columns absent, loud message, bridge NaN, M-AR still finite), flash present by default with the 32-day delay, stale flash warns and never blocks, headline input still blocks, challengers not in Adaptive-IC | `tests/test_peru_flash_challengers.py` (5 tests) |

The registry hash changed (`f570fd52...`), so the run did a fresh back-test, as intended.

### 11.2 Production run and verification

Run **`2026-12-04__161358`**: status success, promoted (`_SUCCESS`, `output/runs/latest` points to it), all stages ok, preflight blocking none, `challenger_warnings` empty (both flash rows `not_yet_released`: last observation 2026-10, November due 2027-01-01), 22 artifacts published. The data refresh found nothing new.

| check against run `2026-12-04__150712` | result |
|-|-|
| 2026Q4 headline (`peru_nowcast_official.csv`) | **2.9572**, identical |
| Adaptive-IC rows in `nowcasts.parquet` (358 rows, backtest plus live) | max abs diff **0.0**, no NaN mismatch |
| RW, Q-AR, Bridge(leaders), P-MIDAS(leaders) rows | max abs diff 0.0 |
| live sweep `peru_nowcast_sweep.csv` y_hat | max abs diff 0.0 |
| bands (`bands.parquet`), fan centres/bands (`peru_gdp_fan.csv`), S1/S2 paths | identical |
| only difference | the reported `information_index` label: 0.649 to 0.651 (two more panel columns in the share); bin 2 unchanged, so weights, bands and fan are unchanged |

Challengers in the run: `latest.parquet` has M-AR 3.0318 and Bridge (INEI flash) 3.8120 at origin 2026-12-04; `nowcasts.parquet` challenger rows equal my evaluation back-test exactly (702 rows, max diff 0.0); `metrics/summary_last_10y_ex-COVID.csv`: Bridge (INEI flash) rmse 1.193, common 0.635, rel_RW 0.503; M-AR 1.308 / 0.741 / 0.587 (same as section 2). RMSE by lead from the production nowcasts reproduces section 2 to the third decimal.

### 11.3 Primary / non-primary split: data and identity

- Primary (`pbim_prim`, PN01771AM) and non-primary (`pbim_noprim`, PN01772AM) are in the spec3 caches as 2007=100 indices; the panel carries them only as annualized m/m. I used the SA LEVELS (`input/peru/monthly_sa_spec3.parquet`) and built 12-month log YoY.
- Weights: on the RAW levels, total = 0.25394 primary + 0.74606 non-primary exactly (max relative error 8e-15): the 2007 base structure. Lagged level share of primary: s_t = w_p P_{t-12} / (w_p P_{t-12} + w_n N_{t-12}); 0.256 in 2008, 0.214 in 2020, 0.212 now.
- Identity check of the share-weighted aggregate of SA component YoY against `g_pbim_yoy` (SA total): monthly RMSE 0.147pp since 2010 (max 0.60), mean +0.003; quarterly RMSE 0.134pp vs 0.078 for the plain mean of total monthly YoY. The extra noise comes from SA of the total not being the sum of SA components; it is unbiased and used as is. (NSA components: 0.197 monthly, worse.)

### 11.4 Diagnosis: is the 2026 overshoot a composition shift?

Contributions to monthly GDP YoY (pp, arithmetic):

| period | total YoY | primary YoY | non-primary YoY | primary contribution | non-primary contribution |
|-|-|-|-|-|-|
| 2025 average | 3.38 | 2.93 | 3.51 | 0.65 | 2.79 |
| 2026 Jan-Sep average | 3.15 | **-1.95** | **4.56** | **-0.42** | 3.64 |

Primary GDP fell in 7 of 9 months of 2026 (to -5.9% in May, -6.5% in June, -4.4% in September) while non-primary ran at 3.9 to 5.0%. So the composition shift is real.

Monthly bridge residuals (electricity, cement, own lag; COVID excluded), 2026 January to September:

| bridge target | in-sample mean residual 2026 | months negative | real-time one-step mean residual 2024 / 2025 / 2026 |
|-|-|-|-|
| total GDP (current bridge) | -1.66 | 9 of 9 | +1.25 / +0.03 / **-1.77** |
| non-primary GDP only | -1.21 | 9 of 9 | +0.81 / -0.30 / **-1.28** |
| primary GDP | -2.95 (in-sample RMSE 4.55) | 8 of 9 | |

**The drift does NOT disappear.** Targeting non-primary GDP shrinks the 2026 bias by about a quarter to a third (-1.77 to -1.28 real time), and the non-primary residual is still negative in every 2026 month: electricity (+5 to +7%) and cement (+8 to +16%) overstate even non-primary growth (+4.6%). The composition story explains part of the overshoot, not most of it.

### 11.5 Model "Bridge (INEI flash, sectoral)"

`SectoralFlashBridgeNowcaster` (`nowcast/models.py:325`): non-primary YoY from a `FlashBridgeNowcaster` on non-primary (electricity, cement, own lag; same fallback: released, else flash, else its AR step); primary YoY from a BIC M-AR on primary YoY; months aggregated with the lagged level shares; released total monthly GDP always wins; the three months averaged. Panel inputs: `pbim_prim_sa`, `pbim_noprim_sa` (SA levels, 51-day lag; `targets/peru_gdp.py:144` `sector_level_block()`, research only, not in the production panel). Unit tests: 2 more in `tests/test_nowcast_monthly_models.py` (aggregation formula with lagged shares, released total wins, absent flash gives NaN).

Primary indicator search (one-step monthly OOS vs AR(1) on primary YoY, tuning windows before 2017): traditional exports value (40-day lag, panel from 2012 only) 0.93 to 0.94; exports deflated by the export price index 0.94 to 0.95; copper and gold prices (3 days) 1.00 to 1.02 (no help); the INEI flash has no mining, and its hydrocarbons/fishing histories are broken; BCRP mining/hydrocarbon/fishing sub-indices arrive at 51 days with GDP. A 5 to 7% gain on a 21% GDP share, from a 2012 start, available only at -1 under a 40-day lag, does not justify an indicator, so **primary is an AR** (BIC picks p = 12).

Same harness, origins, masking and windows as sections 2-3 (one 2010-2026 back-test). RMSE (ratio to RW):

| window | model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 / -1 | all leads |
|-|-|-|-|-|-|-|-|-|-|-|
| last 10y ex-COVID (31 q) | Bridge (INEI flash) | 1.889 (0.94) | 1.625 (0.81) | 1.557 (1.24) | 1.314 (1.05) | 1.087 (0.87) | 0.747 (0.60) | 0.585 (0.47) | 0.423 (0.34) | 1.193 |
| | **sectoral** | 1.771 (0.88) | 1.510 (0.75) | 1.395 (1.11) | 1.244 (0.99) | 0.928 (0.74) | 0.734 (0.59) | 0.508 (0.41) | **0.363 (0.29)** | **1.097** |
| | M-AR | 1.889 (0.94) | 1.889 (0.94) | 1.557 (1.24) | 1.557 (1.24) | 1.208 (0.96) | 0.963 (0.77) | 0.585 (0.47) | 0.585 (0.47) | 1.308 |
| 2010-2026 ex-COVID (59 q) | Bridge (INEI flash) | 1.698 (0.78) | 1.549 (0.71) | 1.462 (1.09) | 1.197 (0.90) | 1.025 (0.77) | 0.871 (0.65) | 0.593 (0.44) | 0.485 (0.36) | 1.130 |
| | **sectoral** | 1.567 (0.72) | 1.441 (0.66) | 1.334 (1.00) | 1.188 (0.89) | 0.904 (0.68) | 0.820 (0.61) | 0.497 (0.37) | **0.407 (0.30)** | **1.043** |
| | M-AR | 1.698 (0.78) | 1.698 (0.78) | 1.462 (1.09) | 1.462 (1.09) | 1.129 (0.84) | 0.955 (0.71) | 0.593 (0.44) | 0.593 (0.44) | 1.215 |

Sectoral vs unsplit, DM (two-sided, h = 1), ratio (p): last 10y: -90 0.90 (0.09), -60 0.85 (0.13), -30 0.87 (0.04), -15/-1 0.86 (0.12); 2010-2026 ex-COVID: -120 0.92 (0.10), -90 0.91 (0.08), -60 0.88 (0.06), -30 0.84 (0.011), -15/-1 0.84 (0.06). 2022-2026: -15/-1 0.81 (0.09), but -120/-105 slightly worse (1.03 to 1.04). Historically the split is better at almost every lead, including -30, where no flash is involved: the gain there comes from forecasting primary and non-primary separately, not from the flash.

**Prospective 2026Q2-Q3** (error = nowcast minus outcome):

| quarter | model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|-|
| 2026Q2 | Bridge (INEI flash) | 0.89 | 1.19 | 0.75 | 1.80 | 1.04 | 1.41 | 0.41 | 0.93 | 0.93 |
| | sectoral | 1.67 | 2.17 | 1.58 | 2.37 | 1.35 | 1.44 | 0.37 | 0.77 | 0.77 |
| 2026Q3 | Bridge (INEI flash) | 0.35 | 0.94 | -0.17 | 1.00 | 0.10 | 0.90 | 0.23 | 1.01 | 1.01 |
| | sectoral | 0.90 | 1.49 | 0.63 | 1.31 | 0.58 | 0.78 | 0.22 | 0.65 | 0.65 |

Mean error over 2026Q2-Q3: all 9 leads, unsplit **+0.82**, sectoral **+1.10**; at -15/-1 only, unsplit +0.97, sectoral +0.71. Early in the cycle the sectoral model is WORSE in 2026 because its primary AR expects primary GDP to rebound after the falls (per modelled month, the primary contribution error is +1.7 to +1.8pp in 2026Q2 at -120/-75). Late in the cycle it is better because only one month is modelled and the non-primary bridge overshoots less than the total bridge. Its non-primary part still overshoots: at -1, contribution errors of +1.34 (2026Q2) and +1.61 (2026Q3) pp per modelled month.

### 11.6 Rule outcome: does NOT fire; the unsplit challenger stays

Pre-registered rule as given: replace iff (a) lower RMSE than the unsplit bridge at -15/-1 on 2010-2026 ex-COVID AND (b) smaller |mean error| on 2026Q2-Q3. The rule did not name the leads for (b). Before scoring I fixed "all 9 leads x 2 quarters" as the reading (docstring of `notebooks/peru/nowcast/eval_sectoral.py`) and the -15/-1 reading as secondary.

- (a) 0.407 / 0.407 vs 0.485 / 0.485: **TRUE**.
- (b) all leads: |1.095| vs |0.817|: **FALSE**. Secondary reading (-15/-1): |0.708| vs |0.967|: TRUE.
- **Outcome: the rule does not fire under the pre-fixed reading.** "Bridge (INEI flash)" remains the production challenger; the sectoral model stays research; no second pipeline run was needed. The owner should know the outcome depends on that reading: under the -15/-1 reading it would fire. I did not switch readings after seeing the results.

My read: the sectoral model is the better historical model (all-leads 1.043 vs 1.130 on 2010-2026 ex-COVID) and the better late-cycle one even in 2026, but its primary AR hurts precisely in a primary slump. It is a natural candidate for the next pre-registered prospective round, together with an intercept correction; neither fixes the core problem that the flash itself has decoupled from activity in 2026.

### 11.7 Today's values of every challenger (2026Q4, origin 2026-12-04, lead -78)

| model | 2026Q4 | role |
|-|-|-|
| Adaptive-IC (headline) | 2.957 | production |
| M-AR | 3.032 | production challenger (scoreboard) |
| Bridge (INEI flash) | 3.812 | production challenger (scoreboard) |
| Bridge (INEI flash, sectoral) | 3.860 | research: October 3.42 (primary contribution -0.58, non-primary +4.06; flash), November 4.15 and December 4.01 (both AR; the primary AR rebounds to +0.6 to +0.8 contribution) |
| Bridge (INEI flash), intercept correction 6m / 12m | 2.68 / 3.01 | research, post hoc |
| Adaptive-IC (research, + M-AR + unsplit bridge) | 3.19 | research |

### 11.8 Files added or changed in this update

`pipeline/config/metadata.py`, `pipeline/lib/modelset.py`, `pipeline/lib/preflight.py`, `pipeline/config/data_registry.json`, `targets/peru_gdp.py` (`load_panel` flash block, `sector_level_block`), `nowcast/models.py` (absent-flash guard, `SectoralFlashBridgeNowcaster`, `PERU_SECTOR_WEIGHTS`), `tests/test_input_contract.py`, `tests/test_peru_flash_challengers.py` (new), `tests/test_nowcast_monthly_models.py` (+2 tests). Lab: `notebooks/peru/nowcast/eval_sectoral.py`; artifacts `bt_sectoral.parquet`, `live_sectoral.parquet`, `sectoral_vs_unsplit_dm.csv` under `notebooks/peru/nowcast/output/new_models_2026-12-04/`. Nothing committed.

## 12. Update, 2026-12-04 evening: sectoral bridge promoted to second challenger (scoreboard only)

Owner decision: "Bridge (INEI flash, sectoral)" joins production as a SECOND challenger next to "Bridge (INEI flash)" and "M-AR". Both flash challengers are judged prospectively on 2026Q4 to 2027Q2. The rule outcome of section 11.6 is not reinterpreted. Adaptive-IC members are unchanged: RW, Bridge(leaders), P-MIDAS(leaders).

### 12.1 Wiring

- `pipeline/config/metadata.py:41-43`: new `MODELS["peru_gdp"]` entry `SectoralFlashBridgeNowcaster` (monthly_gdp `g_pbim_yoy`, levels `pbim_prim_sa` / `pbim_noprim_sa`, flash `PERU_FLASH`). `ADAPTIVE_MEMBERS` untouched.
- `pipeline/lib/modelset.py:16,22`: class registered.
- `targets/peru_gdp.py:58-110`: `load_panel(..., sector_levels=True)` appends the SA primary and non-primary levels through `sector_level_block` (`:152-155`; 51 day delay, same as the target proxy). Both optional blocks (INEI flash, sector levels) are fail-open: a failure prints a WARNING, the columns are absent, the headline is unaffected.
- `nowcast/models.py:370-389`: absent level or flash columns give `NaN` with `extra["absent_inputs"]`, never a fallback value.
- `pipeline/config/data_registry.json`: `pbim_noprim_sa` (:3236) and `pbim_prim_sa` (:3373), lag 51, monitored in the target panel, `warn_if_stale: true`, `required_for_publication: false`. Registry now has 118 series. Stale levels raise the existing non-blocking `[preflight] WARNING (challenger input, non-blocking)`.

### 12.2 Tests (318 passed)

`tests/test_peru_flash_challengers.py`: sectoral is in MODELS and not in Adaptive-IC; present by default with finite values; levels present with a 51 day delay; missing INEI store gives NaN with an absent list; missing level columns (monkeypatched SA cache) give NaN plus a WARNING and the run continues; stale flash or level inputs warn and never block. `tests/test_input_contract.py`: challenger inputs (flash and levels) must be registered, monitored, warn only and not required.

### 12.3 Pipeline run 2026-12-04__163856 (success, promoted to `latest`)

- 2026Q4 headline 2.9572 (identical). Every pre-existing model row in `nowcasts.parquet` (2506 rows, Adaptive-IC 358) has `y_hat` / `y_true` max difference 0.0; Adaptive-IC weights identical; China satellite identical; fan, bands, model paths and sweep differ only in the `information_index` label (max 0.0053) and `run_id`. Information bins: 0 changes.
- Sectoral rows: 358 in production (2017Q1 to 2026Q4). The 351 back-test rows match `bt_sectoral.parquet` with max difference 0.0; the 7 live 2026Q4 rows match `live_sectoral.parquet` exactly. Today (lead -78): 3.860.
- `metrics/summary_last_10y_ex-COVID.csv` (rmse / rmse_common / rel_RW / finite): sectoral 1.0971 / 0.5729 / 0.4541 / 1.0; Bridge (INEI flash) 1.1925 / 0.6351 / 0.5034 / 1.0; M-AR 1.3079 / 0.7410 / 0.5873 / 1.0; Adaptive-IC 1.0497 / 0.6946 / 0.5506 / 1.0.
- Availability: `pbim_prim_sa` / `pbim_noprim_sa` last observation 2026-09, next expected 2026-12-21, status not_yet_released; no challenger warnings.

### 12.4 Caveats

- The information index counts all monthly panel columns, so adding two columns moved it by up to 0.0053 while the nearest bin edge was 0.0059 away. No bin changed this time, but the margin is thin: the next challenger column could move a headline weight bin without any change to a member. Decoupling the index from challenger-only columns would remove this fragility; not done here (it would touch the headline path).
- The scoreboard ranking (sectoral rel_RW 0.45 best) is an in-sample choice made after seeing these numbers; it is not evidence for promotion. The prospective 2026Q4 to 2027Q2 record is the test, and with three quarters it will be weak evidence either way.

Note added later the same day: the information index coupling flagged above was fixed by the coordinator (`Target.index_exclude`, `nowcast.release_cycle.index_panel`), and the owner later removed the unsplit "Bridge (INEI flash)" from production MODELS (run 2026-12-04__165924 is the last run that still has it).

## 13. Research: F1 monthly-GDP-centred mixed-frequency DFM (statsmodels DynamicFactorMQ)

**Verdict: the pre-registered rule does NOT fire. The DFM is neither a production challenger (R1) nor an Adaptive-IC candidate (R2).** It loses to RW at -90 / -75 in both windows, and from -60 onward to both flash bridges. A post hoc panel fix narrows the gap but still fails R1. Research only: nothing outside the git-ignored lab was edited and no pipeline was run.

### 13.1 Design (pre-registered in the docstring of `notebooks/peru/nowcast/eval_dfm.py` before any out-of-sample score)

- statsmodels 0.14.6 `DynamicFactorMQ`, factor VAR(2), idiosyncratic AR(1), EM (maxiter 500, tol 1e-6), estimation from 2004-01, standardization from the estimation data.
- Panel (P1). Core: g_pbim_yoy, exp_sec3m, exp_eco3m, cem, inei_prod_electricidad, inei_consumo_cemento. Extras come from a 24-series pool of activity-related series released before monthly GDP. A series is kept if its correlation with g_pbim_yoy over 2004-2016 is at least 0.40 in absolute value; at most 10 are kept. Selected: exp_pbi12m, g_liqmn, emiprim YoY, currency YoY, exp_ord, exp_act, exp_ven, g_credme, US IP YoY (15 series; `screen.csv`, `panel.json`).
- Quarterly link (P2). There is no quarterly observable; the nowcast is the mean of the three months of the smoothed monthly GDP YoY signal. Observation error is zero, so released months enter exactly (checked: 1e-11). Why: the target equals the mean of the monthly YoY rates to within 0.09pp RMSE. DynamicFactorMQ's Mariano-Murasawa weights are the wrong aggregation for a YoY target. And g_pbiq is published the same day as the third month (51d), so as an observable it adds no timeliness.
- Spec (P3). A (one global factor) vs B (global plus a hard-data block), tuned on 2010Q1-2016Q4 only. **A selected.** B's EM diverged in 14 of 252 tuning rows (errors above 10pp in 2011-2012; it is kept only as a sensitivity).
- Real time (P4). The origins are the harness grid (the bt_sectoral rows: 603 rows, 67 quarters x 9 leads). Masking follows RealtimeEngine's rule; the flash is at 32d. **EM is re-run at every origin**, not once per quarter: a fit takes 1.4 to 1.7 s, so the shortcut was not needed. This makes the backtest identical in discipline to the harness, which refits every model at every origin.
- COVID (P5). Variant (a) has no mask. Variant (b) sets 2020-03..2021-06 to missing in EM only, at origins from 2021-07 on. Before 2021-07, (b) equals (a) exactly (max diff 0.0). **The primary variant is (b).**

### 13.2 RMSE by lead (pp; rel RW in brackets). Comparison rows match run 2026-12-04__165924 exactly (max diff 0.0); Adaptive-IC W2 from that run, W1 from the research ladder trained from 2010

W1 = 2010-2026 ex-COVID (59 quarters)

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| DFM (b) primary | 1.889 (0.87) | 1.857 (0.85) | 1.658 (1.24) | 1.624 (1.21) | 1.286 (0.96) | 1.064 (0.80) | 0.629 (0.47) | 0.616 (0.46) | 0.610 (0.46) |
| DFM (a) | 1.424 (0.65) | 1.550 (0.71) | 1.588 (1.19) | 1.486 (1.11) | 1.032 (0.77) | 0.928 (0.69) | 0.630 (0.47) | 0.612 (0.46) | 0.619 (0.46) |
| DFM no-money (b), post hoc | 1.457 (0.67) | 1.445 (0.66) | 1.380 (1.03) | 1.299 (0.97) | 0.956 (0.72) | 0.888 (0.66) | 0.563 (0.42) | 0.547 (0.41) | 0.551 (0.41) |
| RW | 2.182 | 2.182 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 |
| M-AR | 1.698 | 1.698 | 1.462 | 1.462 | 1.129 | 0.955 | 0.593 | 0.593 | 0.593 |
| Bridge (INEI flash) | 1.698 | 1.549 | 1.462 | 1.197 | 1.025 | 0.871 | 0.593 | 0.485 | 0.485 |
| Bridge (INEI flash, sectoral) | 1.567 | 1.441 | 1.334 | 1.188 | 0.904 | 0.820 | 0.497 | 0.407 | 0.407 |
| Adaptive-IC | 1.736 | 1.753 | 1.248 | 1.251 | 0.979 | 0.934 | 0.750 | 0.750 | 0.750 |

W2 = last 10y ex-COVID (31 quarters)

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| DFM (b) primary | 2.194 (1.09) | 2.193 (1.09) | 1.885 (1.50) | 1.874 (1.49) | 1.481 (1.18) | 1.094 (0.87) | 0.571 (0.46) | 0.566 (0.45) | 0.556 (0.44) |
| DFM (a) | 1.372 (0.68) | 1.678 (0.83) | 1.767 (1.41) | 1.641 (1.31) | 1.036 (0.83) | 0.825 (0.66) | 0.572 (0.46) | 0.557 (0.44) | 0.574 (0.46) |
| DFM no-money (b), post hoc | 1.431 (0.71) | 1.472 (0.73) | 1.435 (1.14) | 1.370 (1.09) | 0.982 (0.78) | 0.890 (0.71) | 0.533 (0.43) | 0.521 (0.42) | 0.528 (0.42) |
| RW | 2.015 | 2.015 | 1.254 | 1.254 | 1.254 | 1.254 | 1.254 | 1.254 | 1.254 |
| M-AR | 1.889 | 1.889 | 1.557 | 1.557 | 1.208 | 0.963 | 0.585 | 0.585 | 0.585 |
| Bridge (INEI flash) | 1.889 | 1.625 | 1.557 | 1.314 | 1.087 | 0.747 | 0.585 | 0.423 | 0.423 |
| Bridge (INEI flash, sectoral) | 1.771 | 1.510 | 1.395 | 1.244 | 0.928 | 0.734 | 0.508 | 0.363 | 0.363 |
| Adaptive-IC | 1.474 | 1.499 | 1.210 | 1.216 | 0.887 | 0.800 | 0.613 | 0.613 | 0.613 |

Full tables, including 2010-2019, 2022-2026 and spec B: `scores_by_lead.csv`. In 2010-2019, (a) = (b), at 0.66 / 0.64 / 0.88 / 0.84 of RW for the first four leads.

### 13.3 The rule (P6), applied to DFM (b), spec A

- R1, W1: beats RW at 7 of 9 leads; **fails at -90 (1.24) and -75 (1.21)**.
- R1, W2: beats RW only at -45..-1; **fails at -120..-60**.
- R2 (early leads vs Adaptive-IC, per-quarter mean loss over -120..-75): W1 DFM 1.761 vs IC 1.517, DM p = 0.375; W2 2.043 vs 1.357, p = 0.112. Fails in both windows (the DFM is worse).
- R1 = False, R2 = False (`rule.json`). Variant (a) and the post hoc panel cannot trigger the rule. For the record, neither would pass R1 either: (a) is 1.19 / 1.11 of RW at -90 / -75 in W1; no-money (b) is 1.03 at -90 in W1 and 1.14 / 1.09 at -90 / -75 in W2.

### 13.4 Why it loses (diagnostics, partly post hoc)

1. **The COVID YoY echo.** Errors of the primary (b) concentrate in 2022Q1-Q3: +5.9, +3.2 and +3.0pp at -90 (2022Q1 at -120: +7.5). The top 3 quarters carry about 50% of its squared error in W2. The EM mask removes 2020-03..2021-06, but YoY data for 2021-03..2022-06 still carries the base effect. Nominal money (liquidity, monetary base, currency: +30% YoY in 2020-2021) then drives the factor up through parameters that never saw such values. Variant (a) errs the other way in the same quarters (-3.3 to -3.5pp). The pre-registered mask window was too short for YoY-transformed data.
2. **The panel screen picked nominal money.** The 2004-2016 correlations of 0.68-0.70 reflect the common boom-to-slowdown trend, not activity. Dropping the four money and credit series (post hoc) cuts the W1 RMSE at -120 from 1.889 to 1.457 and at -90 from 1.658 to 1.380, and it is still not enough at -90 / -75.
3. **Dilution of the flash.** Even the best DFM variant is 0.55 at -15 / -1 in W1, against 0.407 for the sectoral bridge and 0.485 for the unsplit bridge. With 15 series, the October flash moved today's DFM nowcast by only -0.017pp, while the bridges read the flash directly. This is the failure mode anticipated in the literature note.
4. **Where the DFM is competitive:** -120 / -105, before any month of the quarter is known. Variant (a) at -120 is the best model in both windows (W1 1.424 vs sectoral 1.567 vs IC 1.736; W2 1.372 vs IC 1.474). The post hoc no-money (b) is 0.67 of RW. This edge is not pre-registered evidence and is within the noise of 31 to 59 quarters; it is a lead for an F2/BVAR-type early-cycle model, not a promotion case.

### 13.5 Today (2026Q4, origin 2026-12-04, lead -78) and the news decomposition

- DFM (b) primary: **4.206** (Oct 3.85, Nov 4.33, Dec 4.44), against Adaptive-IC 2.957, sectoral bridge 3.860 and M-AR 3.032. The value is fragile to the pre-registered COVID choice and to the panel: DFM (a) 2.648, no-money (b) 3.993, no-money (a) 1.306. A 2.9pp spread across defensible specifications is not bulletin-grade.
- **News check (live path, 7 weekly origins, EM re-run at each).** At every step, total change = news impacts + revisions + re-estimation effect, with max residual 5.7e-12 pp (guard 0.01). The statsmodels news impacts equal the re-filtered change at the old parameters to 5.7e-12. Revisions are 0 by construction (final-vintage data). Re-estimation effects are -0.014 to +0.003 pp per step.
- News into today's origin (Oct flash released 2026-12-02): cement -0.013, electricity -0.004, re-estimation -0.0002; total -0.017.
- Cumulative since 2026-10-23 (4.892 to 4.206, change -0.687, parts sum exactly): monthly GDP (September) -0.441, exp_eco3m -0.100, exp_sec3m -0.094, currency -0.092, exp_pbi12m -0.057, g_credme +0.054, exp_act -0.048, INEI cement +0.039, cem +0.036, g_liqmn +0.028, others below 0.011 in absolute value, re-estimation -0.017 (`news_cumulative_2026Q4.csv`).
- The news machinery works and is exact. That is a reusable result for the bulletin whatever model hosts it: any linear Gaussian state-space nowcaster gets it for free.

### 13.6 Caveats and runtimes

- EM hit the 500-iteration cap in 39% of the primary fits (45% before 2021-07, when samples are short; 26% after). It also hit the cap in all live 2026Q4 fits. Point nowcasts at a capped EM are close to, but not at, the MLE; the decomposition identity is unaffected.
- The spec tuning (A vs B) and the panel screen used 2010-2016 / 2004-2016 data, which overlaps W1. This selection bias favours the DFM, and it still lost.
- The pseudo-real-time data are final-vintage, as in the existing harness. The flash lag (32d) is verified only for 2026.
- Runtimes (6 jobs, sharing the machine with a pipeline run): screen under 10 s; tuning 103 s (504 fits); backtest 333 s ((a)+(b), 1206 fits, 1.4 to 1.7 s per fit) plus 275 s (spec B) plus 268 s (post hoc); live path with news about 15 s. A production DFM refit costs 2 to 3 s per origin.
- Files: `notebooks/peru/nowcast/eval_dfm.py`; outputs under `notebooks/peru/nowcast/output/dfm_2026-12-04/` (`bt_dfm.parquet`, `bt_dfm_tune.parquet`, `bt_dfm_otherspec.parquet`, `bt_dfm_posthoc.parquet`, `live_dfm.parquet`, `scores_by_lead.csv`, `rule.json`, `screen.csv`, `panel.json`, `news_checks.csv`, `news_by_series.csv`, `news_cumulative_2026Q4.csv`).

## 14. Research: F1 re-specified in Banbura-Modugno form (m/m growth, level aggregation)

**Verdict: the pre-registered rule PASSES (R1 and R2), PROVISIONALLY.** This was a second specification attempt after the failure in section 13, so the most the pass can mean is a scoreboard challenger building a prospective record, never direct entry into Adaptive-IC. A post hoc check matters more than the pass itself. With real-time (concurrent) seasonal adjustment, which is what production would actually compute, the model still beats RW at every lead in both windows (R1 holds). But its early-lead advantage over Adaptive-IC is no longer significant in the last 10 years (R2 fails there). **Recommendation: a scoreboard challenger, scored with concurrent SA; not an Adaptive-IC candidate.**

### 14.1 Design (pre-registered in the docstring of `notebooks/peru/nowcast/eval_dfm_mm.py`)

- **Panel (by content and timeliness; no money or credit series).**
  - Hard series, as 100 x m/m log change of the SA level: monthly GDP (51d), INEI flash electricity and cement (32d), capital-goods / intermediate / consumer imports (40d, nominal USD, from 2012), US IP (15d), public investment (17d).
  - Soft series, as standardized levels: exp_sec3m, exp_eco3m, exp_act, exp_ord, exp_ven (7d).
  - BCRP cement is left out: the cache holds it only as YoY, and it is released with GDP; its content enters through INEI cement at 32d.
  - SA sources: the project X13 (`m_sa`) for GDP, imports and public investment; US IP is SA at source. The INEI flash levels were seasonally adjusted here, once on the full sample, with the same X13 call (MacroPy's x13as). Every SA factor is final-vintage; for the flash this is a flagged look-ahead.
  - Entry rule: a series enters once it has at least 24 observations at that origin (imports start in 2012).
- **Quarterly mapping.** Anchor at the last released SA monthly GDP level, chain the smoothed m/m path, average the quarter's three levels, and take the YoY against the known Q-4 levels.
  - Identity on history (SA monthly level average vs g_pbiq): RMSE 0.087pp in 2010-2019, 0.054 in 2022-2026 and 0.128 in 2020-2021; max 0.29.
  - The level average fits better than the mean-of-YoY mapping used in section 13 during COVID (0.128 vs 0.382).
- **Factors.** VAR(2) factors, idiosyncratic AR(1). Spec A (one global factor) vs spec B (global + hard-block + soft-block factors), chosen on 2010Q1-2016Q4 only.
  - **B was selected**, at a pooled RMSE of 0.831 vs 0.866.
  - EM maxiter 2000, tolerance 1e-6, fixed by a convergence-only test. **The convergence rate was 100%** in every run (median 201 to 219 iterations), against 61% for section 13.
- **COVID.** Variant (b), the primary, masks 2020-03..2021-06 in estimation from 2021-07 origins; before 2021-07, (b) equals (a) exactly (max diff 0.0). Variant (a) has no mask.
- **Rule and comparison rows.** The rule is R1/R2 from section 13, unchanged. Comparison rows come from run 2026-12-04__171348: the research rows for RW, Q-AR, M-AR and the sectoral bridge match it exactly (1404 rows, max diff 0.0). Adaptive-IC for W2 is taken from 171348; for W1 it comes from the research ladder trained from 2010.

### 14.2 RMSE by lead (pp; rel RW in brackets). Rows marked post hoc were added after the pass and cannot change the verdict

W1 = 2010-2026 ex-COVID (59 quarters)

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| **DFM-MM (b) primary** | 1.141 (.52) | 1.122 (.51) | 0.908 (.68) | 0.850 (.64) | 0.707 (.53) | 0.599 (.45) | 0.407 (.30) | 0.358 (.27) | 0.365 (.27) |
| DFM-MM (b), real-time SA, post hoc | 1.253 (.57) | 1.214 (.56) | 1.175 (.88) | 1.158 (.87) | 0.940 (.70) | 0.704 (.53) | 0.477 (.36) | 0.450 (.34) | 0.449 (.34) |
| DFM-MM (a) | 1.345 | 1.352 | 1.172 | 0.939 | 0.876 | 0.661 | 0.477 | 0.345 | 0.351 |
| Level carry, post hoc | 1.106 | 1.106 | 0.998 | 0.998 | 0.779 | 0.723 | 0.432 | 0.432 | 0.432 |
| Level carry, real-time SA, post hoc | 1.253 | 1.253 | 1.338 | 1.338 | 1.043 | 0.773 | 0.521 | 0.521 | 0.521 |
| F1 DFM (b), YoY panel (section 13) | 1.889 | 1.857 | 1.658 | 1.624 | 1.286 | 1.064 | 0.629 | 0.616 | 0.610 |
| RW | 2.182 | 2.182 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 | 1.337 |
| M-AR | 1.698 | 1.698 | 1.462 | 1.462 | 1.129 | 0.955 | 0.593 | 0.593 | 0.593 |
| Bridge (INEI flash, sectoral) | 1.567 | 1.441 | 1.334 | 1.188 | 0.904 | 0.820 | 0.497 | 0.407 | 0.407 |
| Adaptive-IC | 1.736 | 1.753 | 1.248 | 1.251 | 0.979 | 0.934 | 0.750 | 0.750 | 0.750 |

W2 = last 10y ex-COVID (31 quarters)

| model | -120 | -105 | -90 | -75 | -60 | -45 | -30 | -15 | -1 |
|-|-|-|-|-|-|-|-|-|-|
| **DFM-MM (b) primary** | 1.057 (.52) | 1.079 (.54) | 0.850 (.68) | 0.788 (.63) | 0.592 (.47) | 0.484 (.39) | 0.405 (.32) | 0.367 (.29) | 0.385 (.31) |
| DFM-MM (b), real-time SA, post hoc | 1.160 (.58) | 1.160 (.58) | 1.135 (.91) | 1.103 (.88) | 0.869 (.69) | 0.677 (.54) | 0.436 (.35) | 0.412 (.33) | 0.413 (.33) |
| DFM-MM (a) | 1.442 | 1.500 | 1.329 | 0.960 | 0.928 | 0.619 | 0.531 | 0.343 | 0.358 |
| Level carry, post hoc | 1.087 | 1.087 | 1.037 | 1.037 | 0.727 | 0.625 | 0.454 | 0.454 | 0.454 |
| Level carry, real-time SA, post hoc | 1.291 | 1.291 | 1.391 | 1.391 | 1.047 | 0.712 | 0.497 | 0.497 | 0.497 |
| RW | 2.015 | 2.015 | 1.254 | 1.254 | 1.254 | 1.254 | 1.254 | 1.254 | 1.254 |
| M-AR | 1.889 | 1.889 | 1.557 | 1.557 | 1.208 | 0.963 | 0.585 | 0.585 | 0.585 |
| Bridge (INEI flash, sectoral) | 1.771 | 1.510 | 1.395 | 1.244 | 0.928 | 0.734 | 0.508 | 0.363 | 0.363 |
| Adaptive-IC | 1.474 | 1.499 | 1.210 | 1.216 | 0.887 | 0.800 | 0.613 | 0.613 | 0.613 |

Also in `scores_by_lead.csv`: 2010-2019, where (a) = (b) at 0.60 / 0.58 / 0.67 / 0.62 of RW over the first four leads, and 2022-2026, where (b) is 0.34 to 0.74 of RW and (a) is 0.65 / 0.68 / 1.53 / 1.00.

### 14.3 The rule (DFM-MM (b), spec B)

- **R1:** beats RW at all 9 leads in both W1 and W2. TRUE.
- **R2** (early leads -120..-75 vs Adaptive-IC): TRUE in both windows.
  - W1: 1.013 vs 1.517, DM p = 0.009.
  - W2: 0.952 vs 1.357, p = 0.019.
- **PROVISIONAL pass** (`rule.json`).
- **Post hoc, real-time SA:**
  - R1 still holds in both windows (worst case 0.91 of RW, at -90 in W2).
  - R2 holds in W1 (1.201 vs 1.517, p = 0.080) but **fails in W2** (1.140 vs 1.357, p = 0.185).

### 14.4 What the post hoc checks say (read these before the headline numbers)

1. **Seasonal-factor look-ahead is real and material for an m/m model.** X13 re-run at every origin on the raw levels released by then (the same X13 call, which reproduces `m_sa` exactly on the full sample) raises the RMSE by:
   - about 0.11 at -120;
   - about 0.27 to 0.31 at -90 / -75;
   - about 0.06 to 0.09 at -15 / -1.

   The final-vintage backtest overstates what production would achieve. Production re-runs X13 on every rebuild, so its live values ARE concurrent-SA values. Today's value is unaffected, because at the as-of date final vintage and concurrent coincide. The YoY-based production models carry the same look-ahead in `g_pbim_yoy`, but YoY is far less sensitive to it; I did not measure it there.
2. **Much of the gain is the level identity (acquired growth), not the factors.**
   - Under final-vintage SA, a no-model benchmark (unreleased months grow at the median m/m of the last 60 months) is about as good as the DFM at -120, and it beats Adaptive-IC at every lead in both windows.
   - Under real-time SA, level carry fails R1 at -90 / -75 (1.00 and 1.11 of RW).
   - The DFM beats carry at every lead except a tie at -120 in W1. In W1 this is 0.88 vs 1.00 at -90, 0.70 vs 0.78 at -60, and 0.34 vs 0.39 at -1.

   So the factors (flash, surveys, imports) add real value on top of the identity. The identity explains why the YoY models, including section 13's F1, leave accuracy on the table early in the cycle.
3. **Against the sectoral bridge:**
   - Early (-120 to -75): the DFM is better even with real-time SA, e.g. W2 at -90: 1.135 vs 1.395.
   - At -60: about a tie (0.869 vs 0.928 in W2; 0.940 vs 0.904 in W1).
   - Late (-15 / -1): the sectoral bridge is better under real-time SA (0.363 vs 0.412 in W2; 0.407 vs 0.450 in W1). The flash bridge reads the flash directly, while the DFM dilutes it.

### 14.5 Today (2026Q4, origin 2026-12-04, lead -78)

- **DFM-MM (b): 3.186.**
  - Live path: 3.922 (-120), 4.029 (-106), 3.721 (-99), 3.254 (-92), 3.186 today.
  - Comparison: Adaptive-IC 2.957, sectoral bridge 3.860, M-AR 3.032.
- **Sensitivity across 12 choices** (panel full / no trade+fiscal / no extra surveys x spec A/B x variant (a)/(b)): range **2.307 to 3.297, a spread of 0.99pp**, against 2.9pp for F1.
  - Within the primary variant (b): 2.784 to 3.297 (0.51).
  - Within the selected spec and panel, the COVID choice alone moves it from 2.663 (a) to 3.186 (b).
  - This is better than F1 but still sizeable; the COVID treatment is the largest single lever.
- **News exactness on the live path** (7 weekly origins, EM re-run at each):
  - In m/m space, the statsmodels news impacts equal the change in the smoothed signal to 6.7e-12.
  - The YoY mapping is nonlinear, so contributions use the trapezoid gradient; the linearization residual is at most 2.2e-9 pp.
  - Total change = news + linearization residual + re-estimation, with an identity residual of 0.0 against the 0.01 guard.
  - Anchoring at the old or new released month gives identical nowcasts (difference 0.0).
- **News into today** (October flash, 2026-12-02): INEI cement -0.056, INEI electricity -0.012, re-estimation +0.0001.
- **Cumulative since 2026-10-23** (3.922 to 3.186, change -0.736, parts sum exactly):
  - d_pbim (September GDP) -0.490 and exp_sec3m -0.302;
  - US IP +0.054, intermediate imports +0.054, INEI cement +0.045, consumer imports -0.039, exp_eco3m -0.032, public investment -0.030, capital imports -0.019, exp_ven +0.016, others below 0.002;
  - re-estimation +0.010.

### 14.6 Caveats and runtimes

- **2020 explosions.** In 2020 the model produced unusable nowcasts at 9 origins (2020Q1 to Q3): 6 non-finite, and 3 between -68 and -159 for a -35.5 outcome. These are outside every scored window. Production would need a guard: NaN, plus a warning, beyond a plausibility range.
- **Small samples.** Windows of 31 and 59 quarters; the DM tests use one loss per quarter.
- **Data vintages.** The data are final-vintage everywhere (as in the harness); only the seasonal factors were made real time in the check. The INEI flash lag is verified only for 2026. Imports and public investment are nominal.
- **Selection after failure.** This is the second DFM specification after a failure; the A/B choice used 2010-2016 data that overlaps W1. Hence PROVISIONAL.
- **Runtimes:**
  - convergence test: a few seconds;
  - tuning: 66 s (504 fits);
  - backtest: 136 s (1206 rows; (b) reuses (a) before 2021-07; about 1.0 s per fit);
  - real-time SA backtest: 287 s (X13 per origin, cached per series and month; 2.6 s per origin);
  - level carry: under a minute;
  - live path + news + 12-choice spread: about 40 s.
- **Files:** `notebooks/peru/nowcast/eval_dfm_mm.py` (steps convtest, tune, backtest, rtsa, carry, live, score). Outputs are in `notebooks/peru/nowcast/output/dfm_mm_2026-12-04/`:
  - backtests: `bt_dfm_mm.parquet`, `bt_dfm_mm_tune.parquet`, `bt_dfm_mm_rtsa.parquet`, `bt_carry.parquet`;
  - live path and scoring: `live_dfm_mm.parquet`, `scores_by_lead.csv`, `rule.json`, `spec.json`, `identity_gap.json`, `today_spread.csv`;
  - news: `news_checks.csv`, `news_by_series.csv`, `news_cumulative_2026Q4.csv`.

## 15. Update, 2026-12-04 night: three level-based challengers wired into production (scoreboard only)

Owner decision 2026-12-04: "DFM (m/m)" (section 14, spec B, COVID variant (b)), "BVAR (monthly)" (docs/status/2026-12-04_bvar_monthly.md: 9 variables, 13 lags, GLP hyperparameters, Lenza-Primiceri scaling from 2020-03, conditional forecast at the posterior mean) and "Level carry" (median m/m of the last 60 released months, quarter average of levels, YoY against the known Q-4 levels) enter `MODELS["peru_gdp"]`. They are NOT in `ADAPTIVE_MEMBERS`; the headline is unchanged. PROVISIONAL, judged prospectively from 2026Q4.

### 15.1 Wiring

- **Models:** `nowcast/state_space.py` (new). One base class `_LevelChallenger` (BaseNowcaster contract) carries the shared machinery; the three subclasses port the research code with the evaluated specs.
  - **Real-time SA inside the models.** Every NSA level is truncated to the information set (first to last released value) and adjusted by X13 at each origin, with the project's own call (`core.preprocess._seasonally_adjust_series`, MacroPy's darwin-arm64 `x13as`). US IP is SA at source and the BVAR's US IP and terms-of-trade levels are used as they are; surveys are untouched. X13 results are memoized on the values.
  - **Absent inputs:** NaN with `extra["absent_inputs"]`.
  - **Plausibility guard:** a non-finite nowcast, or one outside [min, max] of the RELEASED quarterly target widened by 10pp, gives NaN, `extra["implausible"]`, `extra["bounds"]` and a RuntimeWarning.
  - **Disk cache:** `output/cache/challengers/<model>/`, one JSON per call, keyed by sha256 of the code version, class, name, spec, target, target quarter, origin, and the index and values of the model's monthly inputs and of the released target. Any data revision changes the key. Exceptions are never cached. `NOWCAST_CHALLENGER_CACHE=off` disables it; bump `CODE_VERSION` when the numerics change.
- **Panel:** `targets/peru_gdp.py:load_panel(level_challengers=True)` appends two fail-open blocks: the raw spec3 levels (`nsa_pbim`, `nsa_imp_bk`, `nsa_imp_ins`, `nsa_imp_bc`, `nsa_fis_fbk`, `lvl_us_indpro`, `lvl_tdi`, each at the lag of its `g_` transform) and the INEI NSA levels (`nsa_inei_elec`, `nsa_inei_cem`, 32 days). A missing block leaves the panel loadable, the columns absent, and a loud WARNING line. All 9 columns are in `CHALLENGER_ONLY_COLUMNS`, hence `Target.index_exclude`.
- **Registry:** 9 new entries (target_panel monitor, `warn_if_stale`, not required); `exp_act`, `exp_ord`, `exp_ven` now also `warn_if_stale`. 127 series.
- **Specs:** `pipeline/config/metadata.py` (`PERU_LEVEL_HARD` and the three entries); classes registered in `pipeline/lib/modelset.py`.
- **Tests:** `tests/test_state_space_challengers.py` (13 tests: scoreboard only, `index_exclude` coverage, absent inputs, four implausible values, the guard passing a plausible value, cache hit identical and revision miss, cache off switch, fail-open panel, default panel delays, real-time SA reproduction); `tests/test_input_contract.py` reads the new kwargs; `tests/test_peru_flash_challengers.py` updated for the larger `index_exclude`. Full suite: 332 passed.

### 15.2 Verification

- **Real-time SA equals the project SA on the full sample.** The in-model X13 of the full released span of `nsa_pbim` equals `m_sa["pbim"]` to 0.0 (test `test_realtime_sa_reproduces_the_project_sa_on_the_full_sample`, atol 1e-9; MacroPy `seasonal_adjust` also matched to 0.0 on full and truncated pbim and the INEI series during the research).
- **Pre-existing artifacts unchanged.** Runs 2026-12-04__180307 (cold cache) and 2026-12-04__181457 (warm) against 2026-12-04__171348: every pre-existing row of `domestic/peru_gdp/nowcasts.parquet` is present, with y_hat, y_true, info_index and y_std max |diff| 0.0 and identical NaN patterns. `peru_nowcast_official.csv` is identical (2.9572, information index 0.6491, sigmas 0.3857 / 0.9253 / 1.3897). The pre-existing rows of `summary_last_10y_ex-COVID.csv` are identical (the new models are finite on every scored row, so the common sample does not move).
- **New back-test rows equal the research real-time-SA rows.** Against `bt_dfm_mm_rtsa.parquet`, `bt_bvar_posthoc.parquet` and the "Level carry [real-time SA]" rows of `bt_carry.parquet`: max |diff| 0.0 on every row where both are finite (331, 334 and 333 rows). The only differences are guard-nulled rows, all in 2020-2021 (DFM 20, BVAR 17, carry 18): research values of -18 to -160 or inf for 2020Q2 and 2020Q3, and +33 to +42 for 2021Q2. Per-lead rel_RW in the last-10y ex-COVID window reproduces the research tables (BVAR 0.71/0.63/0.99/0.85/0.72/0.51/0.40/0.29/0.29).
- **Cold and warm runs agree.** All 3580 rows identical (max |diff| 0.0, same NaN pattern); 1074 cache records (4.2 MB).
- **Live path.** Today's values equal the research live runs exactly (DFM 3.186362, BVAR 2.517089). Earlier weekly points differ (for example DFM 3.899 vs 3.922 and BVAR 2.774 vs 2.646 on 2026-10-30) because the research live runs used full-sample SA; substituting the full-sample SA into the production models reproduces the research values exactly (3.9224, 2.6458 on 2026-10-30; 3.7210, 3.2087 on 2026-11-13). At today's origin the two SA choices coincide.

### 15.3 Today and the scoreboard

2026Q4 at origin 2026-12-04 (lead -78): DFM (m/m) 3.186, BVAR (monthly) 2.517, Level carry 2.851; Adaptive-IC 2.957, sectoral bridge 3.860, M-AR 3.032.

`summary_last_10y_ex-COVID.csv`, run 2026-12-04__181457:

| model | rmse_common | rel_RW |
|-|-|-|
| DFM (m/m) | 0.523 | 0.415 |
| BVAR (monthly) | 0.526 | 0.417 |
| Bridge (INEI flash, sectoral) | 0.573 | 0.454 |
| Level carry | 0.585 | 0.464 |
| Adaptive-IC | 0.695 | 0.551 |
| RW | 1.262 | 1.000 |

Caution: `rmse_common` is computed on rows where every model is finite, and Bridge(leaders) is finite on only 52% of rows (the second half of the cycle). That ranking therefore describes late leads, where the level models are strongest. By lead (last 10y ex-COVID, 31 quarters, ratio to RW, leads -120 to -1): DFM 0.58/0.58/0.91/0.88/0.69/0.54/0.35/0.33/0.33; BVAR 0.71/0.63/0.99/0.85/0.72/0.51/0.40/0.29/0.29; carry 0.64/0.64/1.11/1.11/0.84/0.57/0.40/0.40/0.40; Adaptive-IC 0.73/0.74/0.96/0.97/0.71/0.64/0.49/0.49/0.49.

### 15.4 Runtimes

| run | data | nowcast | forecast | total wall |
|-|-|-|-|-|
| 2026-12-04__171348 (reference, no new models) | 203 s | 46 s | 408 s | not recorded |
| 2026-12-04__180307 (cold cache) | 186 s | 230 s | 273 s | 700 s |
| 2026-12-04__181457 (warm cache) | 157 s | 20 s | 270 s | 458 s |

The cold nowcast stage adds about 185 s (1074 model calls, X13 at every origin). Warm, the stage is no slower than before. The data and forecast stages vary by run (network, machine load) and are unaffected by this change.

### 15.5 Caveats

- **The guard nulls real outcomes in 2020-2021.** Its bounds are the released history widened by 10pp: before the 2020Q2 print the minimum is about -5, so the BVAR and carry nowcasts of -18 to -50 for an actual -35.5 (2020Q2) are nulled together with the DFM's inf and -160; for 2020Q3 (actual -9.1) the nulled values of -28 to -41 were genuinely wrong. Before the 2021Q2 print the maximum is about 10.6, so nowcasts of +33 to +42 for an actual +35.4 are nulled too. No scored window includes 2020-2021, so no score changes, but the guard would misfire on any future break of COVID size. It trades that for never publishing an inf or -160.
- **Errors are silent apart from `extra["error"]`.** An exception inside a model (for example X13 failing) gives NaN without a warning; it is not cached, so the next run retries.
- **The live path refits only when the panel cell count changes** (harness behavior); the cache makes the extra refits cheap.
- **Data vintages:** only the seasonal factors are real time; the levels themselves are final vintage, as everywhere in the harness.
- **Provisional:** the DFM is the second specification after a failure and failed R2 in W2 under real-time SA (section 14); the BVAR selection is post hoc (its own document). Judge all three prospectively from 2026Q4.
