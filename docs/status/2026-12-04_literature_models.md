# Frontier GDP nowcasting: literature sweep and model design for Peru (2026-12-04)

Scope: research and design only; no code was changed. Inputs:
`docs/status/2026-12-04_peru_data_context.md` (data brief), sections 3 to 5 of
`docs/status/2026-12-04_pipeline_status.md`, and `AGENTS.md`. Tags: **[E]** evidence
(a paper, or a verified repo fact); **[J]** my judgment; **[H]** a hypothesis
that the protocol in section 5 must test. Citations marked [W] were verified
by web search this session (authors, year, venue); [M] are from memory and
were not re-verified; [P] were partly verified (see the reference list).

## 0. Executive summary

1. Peru's nowcast is a **monthly** problem: quarterly YoY GDP is the mean of three monthly GDP YoY rates (RMSE 0.08pp). The error left at each lead is one third of the forecast error on the missing months. Today's figures imply about 1.8pp RMSE on month 3 (lead -30) and about 3.6pp on the summed three months (lead -90) [E, arithmetic on the brief's numbers].
2. So the best model must forecast the missing months of monthly GDP from timelier data (INEI flash ~1 to 31 days, COES electricity, surveys 7d) and then aggregate. This is the Bell et al. (2014) logic [W], and the BCRP's own ML work also targets monthly GDP (Flores et al. 2024 [W]).
3. **Frontier F1: monthly-GDP-centred mixed-frequency DFM** (Banbura-Modugno 2014 EM; news decomposition per Banbura et al. 2013). It is the bulletin engine because the news decomposition is native: statsmodels 0.14.6 `DynamicFactorMQ` results have a `news()` method [E, checked in the venv]. Effort M.
4. **Frontier F2: monthly BVAR nowcast by ragged-edge conditional forecasting** (Cimadomo et al. 2022; Banbura-Giannone-Lenza 2015), Minnesota/GLP prior with Lenza-Primiceri COVID scaling, all in MacroPy already. It is coherent with the S1 BVAR and the UC output gap. Effort S to M.
5. **Frontier F3 (phase 2): Bayesian DFM with stochastic volatility, Student-t outliers and a drifting long-run mean** (Antolin-Diaz, Drechsel and Petrella 2017, 2024). It is the density and secular-trend upgrade of F1. Effort L. The SV/outlier BVAR variant (Carriero-Clark-Marcellino-Mertens 2024; Chan) is the F2 analogue.
6. **Benchmarks:** B1 = quarterly random walk; B2 = **monthly AR on monthly GDP, aggregated** (BoE "M-AR", `MonthlyARNowcaster` with `g_pbim_yoy`). B2 is the honest "identity, no indicators" bar and should replace Q-AR as the reference for whether indicators add anything.
7. **Quick win, not frontier:** a Bell-style monthly bridge on the INEI flash indicators (bottom-up primary vs non-primary). By my priors [J] it is the most likely point-accuracy winner per unit of effort. A 1-day experiment (Gate 0) settles whether the flash data carry the hoped-for signal.
8. **ML alternatives for the website:** sparse-group LASSO MIDAS (Babii et al. 2022; linear, so exactly decomposable) and gradient-boosted trees with TreeSHAP and a quantile version. Both must train on the **monthly** target, about 12 times more observations than quarterly.
9. **"Best" = a combination** (combination beats selection when the leader changes within the quarter: Aastveit et al. 2014 [W]). Weights are set by a structural information state (months of monthly GDP known x flash available), shrunk toward equal. Contributions aggregate exactly across members: weighted member news plus a weight-shift term.
10. **Evaluation:** first-release targets (INEI archive; Winkelried, Cruz and Torres 2026 [W] show Peruvian revisions are *predictable*) and observed release dates. Scoring at the twice-monthly bulletin nodes from day 1, with CRPS/log score/coverage and small-sample DM (fixed-b), CW and MCS. 31 quarters cannot separate models differing by under ~15 to 20% in RMSE [J], so pre-register the specs and default to the combination.

## 1. Ranked recommendation

| rank | model | role | why it fits Peru | where in the cycle it should gain [H] | per-release contributions | stack path | effort | main risks |
|-|-|-|-|-|-|-|-|-|
| F1 | Monthly-GDP-centred MF-DFM, EM with arbitrary missing data, 2 to 3 blocks (global/prices, domestic real, primary volumes); target = monthly GDP YoY, quarterly = mean of 3 filtered months | candidate best single model; bulletin engine | handles the jagged edge natively; uses ALL timely series incl. flash and electricity; COVID months can be set to missing in EM | -142 to -61 (forecasting months 1-2 from flash, surveys, electricity), and -30 to -1 (month 3 from flash and electricity) | **native news** (Banbura-Modugno), revisions split from news; parameter re-estimation effect separable | `DFMNowcaster` (statsmodels `DynamicFactorMQ`) re-specified + `results.news()` | M | prior research DFM-F was 0.94 to 1.09 of RW [E]; BCRP's DFM lost to ML for total GDP (Flores et al. 2024) [E]; factor may dilute the identity if monthly GDP is just one of 57 series |
| F2 | Monthly BVAR (monthly GDP YoY + 8 to 15 timely series), Minnesota + GLP hyperpriors, Lenza-Primiceri COVID scaling; nowcast = conditional forecast given the released ragged edge | frontier member; density + scenario coherence | MacroPy already has every piece; coherent with S1 quarterly BVAR and the UC output gap; produces joint densities for months 1 to 3 | early cycle mainly; densities everywhere | exact: the conditional mean is linear in the released data given posterior-mean parameters, so news = gain x surprise (cast in state space and reuse the same news code) | `MacroPy.BayesianVAR` conditional forecasts (already wrapped as `ConditionalBVARNowcaster`, quarterly) | S to M | over-parameterization with ~230 monthly obs; YoY targets make the VAR highly persistent (use SA m/m in the VAR, report YoY) |
| F3 | Bayesian DFM with SV, Student-t errors, time-varying long-run growth, heterogeneous lead-lag (ADDP 2017, 2024) | phase-2 upgrade of F1, mainly for densities | Peru has a lower post-2022 mean (2.45 vs 4.4), 2017/2023 shocks, COVID; bands under-cover (0.82 at 90%) | density calibration all cycle; little point gain once months are known [J] | news decomposition carries over (conditionally Gaussian state space, Chan-Poon-Zhu 2023) | new code (Gibbs sampler; no Python package found) | L | engineering cost; MCMC every refresh; long-run growth component overlaps the owner's UC-SV-COVID model (could be a feature: one trend) |
| Q1 | Bell-style monthly bridge on INEI flash indicators, bottom-up (primary from volumes, non-primary from cement/electricity/IGV/surveys/credit) | quick-win ensemble member | the identity + the earliest hard data; Flores et al. (2024) find bottom-up aggregation is the most effective practice for Peru | -90 to -61 (month 1 flash) and -30 to -1 (month 3 flash) | exact linear contributions | `PooledBridgeNowcaster` / `BridgeNowcaster` on monthly target; wire `sources/inei.py` vintages | S to M | flash coverage of non-primary sectors is thin; scalar lags for flash unverified |
| B1 | Random walk (last published quarterly YoY) | benchmark | public, naive | n/a | none | `RandomWalkNowcaster` | none | two quarters stale before -92 |
| B2 | M-AR: AR on monthly GDP YoY (or SA level, `MonthlyLevelARNowcaster`, `target_transform="yoy"`), iterate to quarter end, average | benchmark ("identity only") | isolates the value of indicators from the value of the identity | strong from -60; weak before | trivial: by month | `MonthlyARNowcaster(monthly_gdp="g_pbim_yoy")` [E: class exists; default is `g_pbim` m/m, so the column must be set] | S | AR on overlapping YoY has MA(11) structure; prefer the level variant |
| ML1 | Sparse-group LASSO MIDAS on the monthly target | website alternative | high-dimensional, groups = release blocks | mid-cycle | exact (linear) | `SparseMIDASNowcaster` | S | tuning leakage; instability of selected groups |
| ML2 | Gradient-boosted trees (LightGBM/XGBoost) on the monthly target, quantile version for bands | website alternative | Peruvian ML evidence (GBM among best: Tenorio and Pérez 2025) | unclear [J] | TreeSHAP, differenced across vintages | `GBTreesNowcaster`/`BoostedMIDASNowcaster`; `shap`, `xgboost`, `lightgbm` are installed [E] | S to M | tiny samples for trees; extrapolation failure in tails (COVID, El Niño) |

Incumbent to beat: Adaptive-IC over {RW, Bridge(leaders), P-MIDAS(leaders)}, rel_RW 0.55 overall but 0.96 at -90/-75 [E]. Every candidate runs in the same harness at the same origins.

## 2. Evidence from the literature (what it says, and how it transfers to Peru)

**Dynamic factor models and news.** Giannone, Reichlin and Small (2008) [W] built the large-panel, jagged-edge DFM nowcast and showed that the timing of releases matters, with surveys carrying large marginal impact. Banbura, Giannone, Modugno and Reichlin (2013) [W] is the canonical survey ("now-casting and the real-time data flow"), including the decomposition of nowcast revisions into the news of each release. Banbura and Modugno (2014) [W] give the EM algorithm for arbitrary missing-data patterns, mixed frequencies and AR idiosyncratic components; the derivation of model-based news and its link to revisions is in the working-paper version (ECB WP 1189, 2010) [W]. Stock and Watson (2016) [W] survey DFM estimation (state space vs principal components) and use in monitoring. Transfer [J]: the news machinery is exactly the GDPNow-style bulletin the owner wants, and it is already in statsmodels. The weak spot is point accuracy: in Peru, a curated small panel around monthly GDP should beat a 57-series quarterly-target DFM, but that is [H].

**Bayesian DFM with trends, SV and fat tails.** Antolin-Diaz, Drechsel and Petrella (2017, REStat) [W] add a time-varying long-run growth rate and SV to a DFM and track the slowdown in real time. Their 2024 paper (J. Econometrics; earlier CEPR DP "secular trends, large shocks and new data") [W] adds heterogeneous lead-lag dynamics and fat tails, and reports beating benchmarks and professional forecasters for US GDP in real time. Note: the task brief's "2017 and 2024 versions" is correct; the 2024 version is in the *Journal of Econometrics*, not REStud. Transfer [J]: Peru's lower post-2022 mean, El Niño and social-unrest episodes and COVID are exactly the features it models. Most of the gain is in densities and in the early cycle, where intercept bias matters. Its long-run growth component overlaps the owner's UC model, which is an opportunity for one consistent trend.

**Mixed-frequency BVARs and volatility.** Schorfheide and Song (2015) [W] put a monthly/quarterly VAR in state space with a Minnesota prior, evaluated in real time. Carriero, Clark and Marcellino (2015) [W] showed that SV matters mainly for density nowcasts. Carriero, Clark, Marcellino and Mertens (2024) [W] model COVID as outlier-augmented SV (replication code public). Cimadomo, Giannone, Lenza, Monti and Sokol (2022) [W] show that large BVARs handle the ragged edge through conditional forecasting, giving real-time densities plus a scenario narrative. Chan, Poon and Zhu (2023) [P] give precision-based samplers for large conditionally Gaussian state spaces with missing data (DFMs and MF-BVARs, incl. weekly). Chan, Poon and Zhu (2025) [W] add TVP-MIDAS with SV for real-time US nowcasts with monthly, weekly and daily data. Transfer [J]: Peru does NOT need the quarterly-latent MF-VAR machinery, because monthly GDP is observed. A monthly BVAR plus conditional forecasting (F2) captures most of the MF-BVAR benefit at much lower cost. Lenza-Primiceri scaling is the cheap COVID fix today; CCMM's outlier-SV is the upgrade.

**Monthly-GDP bridges.** Bell, Co, Stone and Wallis (2014) [W] document the BoE practice: forecast missing months of monthly output, aggregate, and note that monthly-data models beat quarterly-only ones. Transfer [E+J]: Peru is the textbook case (identity RMSE 0.08pp).

**ML nowcasting.** Richardson, van Florenstein Mulder and Vehbi (2021) [W]: on real-time vintages of ~600 NZ predictors, ML beats AR and DFM. Babii, Ghysels and Striaukas (2022) [W]: sparse-group LASSO for mixed-frequency regressions, with theory under heavy tails and mixing. Goulet Coulombe, Leroux, Stevanovic and Surprenant (2022) [W]: the gain from ML is nonlinearity, concentrated in high-uncertainty and tight-financial-condition episodes; regularization is best done by factors. Buckmann and Joseph (2022) [W] and Joseph (2019) [W]: Shapley values and Shapley regressions to interpret and test ML forecasts (applied to unemployment; I found no BoE GDP-nowcast application).

**Density combination.** Aastveit, Gerdrup, Jore and Thorsrud (2014) [W]: combined density nowcasts beat model selection in log score and calibration *because the best model class shifts during the quarter*. That is precisely Peru's pattern (P-MIDAS early, Bridge late). Foundations: Hall and Mitchell (2007) and Geweke and Amisano (2011) [M].

**Peru and Latin America.**
- Flores, Gonzaga, Ruelas-Huanca and Tang (2024, BCRP DT 2024-019; also HEID WP 01-2025) [W]: 12 ML models, 170+ predictors, monthly YoY target. ML beats the BCRP DFM for total GDP and ties for non-primary GDP; **bottom-up sectoral aggregation is the most effective practice**.
- Tenorio and Pérez (2025, *Apuntes* 52(99)) [W]: monthly GDP with structured data plus sentiment from unstructured data. GBM, LASSO and EN cut errors 20 to 25% vs AR and DFMs, but they caution that the gain may depend on a crisis-heavy sample.
- **Winkelried, Cruz and Torres (2026, BCRP WP 2026-003)** [W]: a new real-time dataset of Peruvian monthly GDP. Revisions are **systematic and predictable** (driven by INEI benchmarking), so first releases are not efficient, and a revision-adjustment model improves early estimates. This is directly relevant to our +0.24pp revision problem and is the most important Peru-specific paper for this design.
- Martínez and Quineche (2014, BCRP Encuentro) [P]: a single-variable electricity leading indicator nowcasting monthly GDP with one week of data. It supports wiring COES daily electricity.
- Pérez, Ghurra and Grández (2017, BCRP DT 2017-001) [P]: Aruoba-type leading indicator.
- Revista Moneda 187 (2021) [P]: BCRP mixed-frequency (weekly/monthly) BVAR with mobility data during COVID; authors unconfirmed.
- Colombia, Galeano-Ramírez, Martínez-Cortés and Rojas-Martínez (2021, BdR Borradores 1168) [W]: DFM and Factor-MIDAS beat conventional methods, more so as information accrues; the DFM fit best during COVID.
- Mexico [P]: real-time small MF-DFM vs professional forecasters (Delajara et al. 2016, *Economía*) and Banxico's DFM/bridge comparison (Gálvez-Soriano 2020, *Estudios Económicos*).
- Chile: I found no Banco Central de Chile IMACEC nowcasting paper in this sweep (gap, not evidence of absence).

Reading of the regional evidence [J]: DFMs are the regional workhorse and are competitive but not dominant; in Peru, ML and bottom-up monthly models have the edge in the published (final-data, pseudo real-time) comparisons. None of the Peruvian papers scores against first releases with an observed calendar, so their rankings are fragile.

## 3. Details per recommendation

### Premises I challenge

- **"Late-cycle gains will be small"** (data brief, section 8). Partly wrong [J]. The -30 to -1 plateau (RMSE 0.61) exists because the *leader set* has nothing after month 2 under 51-day lags. Month 3 has real information in that window: the December INEI flash (bulletin about Feb 1, lead about -19; some indicators about 1 day after month end [E]), COES daily electricity, January surveys. Cutting month-3 error from about 1.8pp to 1.2pp would take the quarter RMSE from 0.61 to about 0.42 [arithmetic; the 1.2 is a hypothesis]. Note also: `cem` is carried at a 51-day lag although the INEI flash publishes cement far earlier.
- **Target definition.** YoY of an X13-SA series re-estimated on each rebuild adds revision noise and diverges from INEI's headline (NSA YoY: 3.08 vs 3.04 for 2026Q3 [E]). YoY is already nearly free of seasonality. Recommend an NSA log (or arithmetic) YoY target, matching what the public sees [J]; keep SA only where m/m dynamics enter a model (F1, F2).
- **COVID in estimation.** Current convention keeps COVID in the nowcast ladder estimation with no treatment. For F1, set Mar 2020 to Dec 2021 to missing in EM; for F2, use Lenza-Primiceri scaling. This is an owner decision because it departs from the ladder convention.
- **Information-index bins.** The 57-column share is not the economically relevant state, and bins 1-2 never learn [E]. Replace it with a structural state: s = (number of monthly-GDP months of the target quarter released in {0,1,2}, flash for the first missing month released yes/no), with at most 6 cells and each one populated every quarter [J].

### F1. Monthly-GDP-centred MF-DFM (best-single-model candidate and bulletin engine)

- **Spec.** Monthly variables: monthly GDP SA m/m (and optionally primary/non-primary), 10 to 20 flash series (mining/hydrocarbon/fishing volumes, cement, electricity, IGV, imports), surveys (levels), credit, fiscal, metal prices, ToT. Blocks: global, domestic-real, primary. Factor AR(2), idiosyncratic AR(1). Quarterly GDP enters either via Mariano-Murasawa (if modelled in q/q) or, simpler and exact for this target, the nowcast is the mean of the smoothed monthly YoY implied by the model's monthly GDP path.
- **Why it fits.** Arbitrary missing patterns, so the jagged edge and series with late starts (trade 2012, fiscal 2007) are handled; flash indicators enter as soon as they appear.
- **Expected gain [H].** Mostly at -142 to -61 vs today's 0.96 of RW, and at month 3. A falsifiable target: at least 0.80 of RW at -90/-75, and no worse than Q1 from -60.
- **Interpretability.** `results.news(previous_results)` gives impact per updated series, split into news and revisions, with parameters fixed. Re-estimation effect = nowcast(theta_new, data_new) minus nowcast(theta_old, data_new). This matches the NY Fed and GDPNow conventions.
- **Risks.** The earlier DFM-F failure; EM instability; factor loadings dominated by financial series. Mitigation: small curated panel, monthly GDP in every block, out-of-sample tuning only in the pre-2017 window.

### F2. Monthly BVAR with ragged-edge conditional forecasting

- **Spec.** 8 to 15 monthly variables in SA m/m or levels; Minnesota with GLP marginal-likelihood hyperparameters and sum-of-coefficients; Lenza-Primiceri COVID scaling. At each origin, take the posterior predictive conditional on every released cell (hard conditioning), then aggregate monthly GDP to quarterly YoY.
- **Value.** Full joint densities of months 1 to 3 (bands by construction), a scenario layer ("if December mining output repeats November"). It is the same family as S1, so the nowcast and h>=2 fan are coherent, and it gives a natural hand-off to the UC output-gap model.
- **Interpretability.** Exact linear news at posterior-mean parameters; across draws, contributions are averaged. Upgrade path: SV/outlier SV per Carriero-Clark-Marcellino-Mertens (2024) or Chan's samplers. MacroPy's `ThresholdVARSV` is not the right tool for this.

### F3. ADDP-style Bayesian DFM (phase 2)

Implement only if F1 earns its place on point accuracy, and the remaining defect is densities and intercept drift. It is L effort and needs a sampler. The payoff is calibrated bands with SV/t errors, robustness to outliers without ad hoc COVID masks, and a long-run growth estimate that can be cross-checked against (or merged with) the UC-SV-COVID trend.

### Q1. Flash-indicator monthly bridge (quick win)

Primary sectors (~a quarter of GDP; [M], figure to verify against INEI weights) are almost observed in the flash data (mining, hydrocarbons, fishing, primary manufacturing). Non-primary sectors are proxied by cement, electricity, IGV, imports, credit and surveys. Estimate sector bridges on the monthly target and aggregate with INEI weights; this is Flores et al.'s bottom-up lesson.

**Gate 0 (1 day; decides priorities):** on monthly data 2010 to 2019 plus 2022 onward, compare the RMSE of forecasting monthly GDP YoY for month m using (i) M-AR, (ii) M-AR plus the month-m flash, (iii) plus electricity. If (ii) does not cut month-m RMSE by at least 25%, the early and late-cycle gains above are not available and F1 and Q1 lose most of their rationale.

### Benchmarks

B1 RW stays (public, interpretable, the current denominator). B2 M-AR becomes the second reference and is reported as "identity-only". Any indicator model that does not beat B2 at a lead is adding nothing at that lead. Q-AR leaves the headline scoreboard (rel_RW 1.10 [E]).

## 4. ML on the website and how to make it interpretable

- **Show two:** ML1 sparse-group LASSO MIDAS (linear; contribution of group g = sum over its lags of coef x value, exact) and ML2 gradient-boosted trees (LightGBM or XGBoost, quantile variant for an ML band). Both are trained on the monthly target, with features in release-aligned form (value of series j for month m as known at the origin).
- **Explanation:** TreeSHAP (exact for trees) with a FIXED background set across vintages. Then Delta prediction = sum_j Delta phi_j exactly (efficiency holds per vintage with the same baseline). Map features to release groups and report Delta phi by group. Caveat: phi_j can move when x_j did not (interactions); report that part as "interaction/re-weighting", separate from news. Refit effects as for F1.
- **Framing:** label ML as "alternatives" with their live record, not as the headline, until the prospective record supports them. With ~230 monthly training points the trees are data-starved, and GCLSS (2022) locate ML gains in high-uncertainty episodes, which are few in 2017 to 2026 ex-COVID [J].

## 5. Evaluation protocol for picking "the best" honestly

1. **Real-time data.** Build first-release and subsequent vintages of monthly GDP and the flash indicators from the INEI archive (66 reports since 2003) and, if obtainable, the Winkelried-Cruz-Torres dataset. Store the bulletin publication dates as the observed calendar, replacing scalar lags (EMBIG and CPI are demonstrably optimistic [E]).
2. **Targets.** T1 = INEI first print of quarterly YoY (what the bulletin promises); T2 = latest vintage (what the output gap needs). Report both. Given predictable revisions, test a revision-adjustment layer (WCT 2026) as a separate member for T2.
3. **Origins and nodes.** Weekly origins from day 1 of the quarter (lead -142; the first three weeks are unevaluated today [E]). Score at the twice-monthly bulletin nodes (about 6 per quarter, aligned with release clusters: about day 8 after surveys and flash, about day 22 after monthly GDP and credit) and by structural state s.
4. **Samples.** Tune only on pre-2017 real-time data. Freeze specs, then score 2017Q1 to 2026Q3 ex-COVID (31 quarters) once. Run the public prospective record from 2027Q1 and show it on the website (credibility; the only clean holdout).
5. **Metrics.** RMSE and MAE relative to B1 and B2; CRPS and log score of the predictive densities; PIT histograms; coverage at 50/70/90 with Wilson CIs computed on the number of quarters, not origin rows. All functions exist in `core/evaluation.py` except CRPS (`scoringrules`/`properscoring` not installed [E]; closed forms for normal/TPN are easy).
6. **Tests.** DM with the HLN correction and fixed-smoothing asymptotics for small samples (Coroneo and Iacone 2020 [M]); Clark-West for models nesting B1/B2; a joint test across nodes (multi-horizon, Quaedvlieg 2021 [M]); a model confidence set (Hansen, Lunde and Nason 2011 [M]). Expect the MCS to retain several models; report that honestly.
7. **Decision rule (pre-registered).** Headline = the combination, unless a single model beats it at p < 0.10 on at least half the nodes in BOTH 2017-2019 and 2022-2026. With 31 quarters, power is low: a DM t of 2 requires a mean loss differential of about 0.36 of its standard deviation [arithmetic].
8. **Combination rule.** In each state s, inverse-MSE weights over the members AVAILABLE at the origin (fixes the `adaptive.py:159` defect), shrunk toward equal: w = lambda x invMSE + (1 - lambda) x equal, lambda = n_s / (n_s + kappa), kappa about 10 quarters [J]. Densities: a linear pool with the same weights, then recalibrate by state with a coverage-targeted scale or a beta-transformed pool (Gneiting and Ranjan 2013 [M]). Target 90% coverage of at least 0.88 (now 0.82 [E]).

## 6. "What moved the nowcast": contributions design

**Per member (parameters held fixed between vintages t0 and t1):**
- DFM (F1, F3): `news()` impacts by series (news) plus revision impacts.
- BVAR (F2): gain x surprise in state-space form (same code path).
- Linear bridges (Q1, incumbent Bridge, ML1): b' Delta xbar, where a newly released month enters as (actual minus the member's own forecast of that month) x b/3.
- ML2: Delta SHAP by release group plus an interaction residual.
- Each member: plus a re-estimation term.

**Ensemble (exact by construction):**

Delta yhat_E = sum_m w_m(t1) (yhat_m(t1) - yhat_m(t0)) + sum_m (w_m(t1) - w_m(t0)) yhat_m(t0).

The first sum splits into release-group contributions sum_m w_m(t1) c_(m,j) plus weighted re-estimation and revision terms. The second sum is a "model-mix shift" (for example, Bridge entering at -60). Everything adds up to the published change, and the bulletin shows the table.

**Peru-specific added value over GDPNow [J]:**
1. The **monthly path view**: Q4 = (Oct + Nov + Dec)/3, with each month marked released or estimated, and its density.
2. **Probability statements** from the pooled density (P(growth < 2%)).
3. **Primary vs non-primary** bottom-up contributions (mining strikes, anchoveta seasons and El Niño are legible there).
4. A **revision outlook** (first print vs expected final, per WCT 2026).
5. A **model-disagreement panel** (benchmarks, frontier, ML).

**Hand-off to the UC output-gap model [J]:** enter the nowcast as a noisy observation of the current quarter, with measurement variance = the evaluated MSE at that lead/state, not as data. Otherwise early-cycle nowcasts would be over-weighted in the potential-growth filter.

## 7. Implementation order (owner decisions in bold)

1. Gate 0 (S). 2. B2 + Q1 + structural-state combination + observed calendar (S to M). 3. F1 with news, and the bulletin contributions table (M). 4. **Target NSA vs SA; COVID masking in F1.** 5. F2 (S to M). 6. Real-time T1 evaluation from the INEI archive (M). 7. ML1/ML2 alternatives with SHAP (S to M). 8. F3 / SV-BVAR (L), only if densities remain miscalibrated after step 2's recalibration.

## 8. References

[W] = authors, year and venue confirmed by web search on 2026-12-04; [P] = partly confirmed (noted); [M] = from memory, NOT re-verified this session.

- Aastveit, K.A., Gerdrup, K.R., Jore, A.S., Thorsrud, L.A. (2014). Nowcasting GDP in real time: a density combination approach. *J. Business & Economic Statistics* 32(1), 48-68. [W]
- Antolin-Diaz, J., Drechsel, T., Petrella, I. (2017). Tracking the slowdown in long-run GDP growth. *Review of Economics and Statistics* 99(2), 343-356. [W]
- Antolin-Diaz, J., Drechsel, T., Petrella, I. (2024). Advances in nowcasting economic activity: the role of heterogeneous dynamics and fat tails. *J. Econometrics* 238(2), 105634. Earlier: CEPR DP15926 (2021), "...secular trends, large shocks and new data". [W]
- Babii, A., Ghysels, E., Striaukas, J. (2022). Machine learning time series regressions with an application to nowcasting. *JBES* 40(3), 1094-1106. [W]
- Banbura, M., Giannone, D., Lenza, M. (2015). Conditional forecasts and scenario analysis with vector autoregressions for large cross-sections. *Int. J. Forecasting* 31(3), 739-756. [M]
- Banbura, M., Giannone, D., Modugno, M., Reichlin, L. (2013). Now-casting and the real-time data flow. *Handbook of Economic Forecasting* vol. 2, 195-237, Elsevier. [W]
- Banbura, M., Modugno, M. (2014). Maximum likelihood estimation of factor models on datasets with arbitrary pattern of missing data. *J. Applied Econometrics* 29(1), 133-160; news derivation in ECB WP 1189 (2010). [W]
- Bell, V., Co, L.W., Stone, S., Wallis, G. (2014). Nowcasting UK GDP growth. *Bank of England Quarterly Bulletin* 54(1), 58-68. [W]
- Buckmann, M., Joseph, A. (2022). An interpretable machine learning workflow with an application to economic forecasting. BoE Staff WP 984. [W]
- Carriero, A., Clark, T.E., Marcellino, M. (2015). Realtime nowcasting with a Bayesian mixed frequency model with stochastic volatility. *JRSS Series A* 178(4), 837-862. [W]
- Carriero, A., Clark, T.E., Marcellino, M., Mertens, E. (2024). Addressing COVID-19 outliers in BVARs with stochastic volatility. *Review of Economics and Statistics* 106(5), 1403-1417. [W]
- Chan, J.C.C., Poon, A., Zhu, D. (2023). High-dimensional conditionally Gaussian state space models with missing data. *J. Econometrics* 236(1). [P: volume from the RePEc listing; year inferred from the volume]
- Chan, J.C.C., Poon, A., Zhu, D. (2025). Time-varying parameter MIDAS models: application to nowcasting US real GDP. *J. Econometrics*, doi 10.1016/j.jeconom.2025.106090. [W]
- Chan, J.C.C. (2023). BVARs and stochastic volatility. arXiv 2310.14438. [P: title and ID seen; author attribution not shown in the results]
- Cimadomo, J., Giannone, D., Lenza, M., Monti, F., Sokol, A. (2022). Nowcasting with large Bayesian vector autoregressions. *J. Econometrics* 231(2), 500-519. [W]
- Clark, T.E., West, K.D. (2007), *J. Econometrics* 138(1); Diebold, F.X., Mariano, R.S. (1995), *JBES* 13(3); Harvey, Leybourne, Newbold (1997), *IJF* 13(2); Coroneo, L., Iacone, F. (2020), *JAE* 35(4); Quaedvlieg, R. (2021), *JBES* 39(1); Hansen, Lunde, Nason (2011), *Econometrica* 79(2). [M]
- Delajara, M. et al. (2016). Nowcasting Mexico's short-term GDP growth in real-time: a factor model versus professional forecasters. *Economía* (LACEA). [P: co-authors and volume not confirmed]
- Flores, J., Gonzaga, B., Ruelas-Huanca, W., Tang, J. (2024). Nowcasting Peruvian GDP with machine learning methods. BCRP Working Paper 2024-019; also Graduate Institute HEIDWP01-2025. [W]
- Galeano-Ramírez, F.J., Martínez-Cortés, N., Rojas-Martínez, C.D. (2021). Nowcasting Colombian economic activity: DFM and Factor-MIDAS approaches. Banco de la República, Borradores de Economía 1168. [W]
- Gálvez-Soriano, O. (2020). Nowcasting Mexico's quarterly GDP (DFM, bridge and principal-components comparison). *Estudios Económicos* (El Colegio de México) 35(2), 213-265. [P: exact title not confirmed]
- Geweke, J., Amisano, G. (2011), *J. Econometrics* 164(1); Hall, S.G., Mitchell, J. (2007), *IJF* 23(1); Gneiting, T., Raftery, A. (2007), *JASA* 102; Gneiting, T., Ranjan, R. (2013), *Electronic J. Statistics* 7. [M]
- Giannone, D., Lenza, M., Primiceri, G. (2015). Prior selection for vector autoregressions. *REStat* 97(2). [M]
- Giannone, D., Reichlin, L., Small, D. (2008). Nowcasting: the real-time informational content of macroeconomic data. *J. Monetary Economics* 55(4), 665-676. [W]
- Goulet Coulombe, P., Leroux, M., Stevanovic, D., Surprenant, S. (2022). How is machine learning useful for macroeconomic forecasting? *J. Applied Econometrics* 37(5), 920-964. [W]
- Higgins, P. (2014). GDPNow: a model for GDP "nowcasting". FRB Atlanta WP 2014-7. [M]
- Joseph, A. (2019). Shapley regressions: a framework for statistical inference on machine learning models. BoE Staff WP 784. [W]
- Lenza, M., Primiceri, G. (2022). How to estimate a VAR after March 2020. *J. Applied Econometrics* 37(4). [M]
- Lundberg, S., Lee, S.-I. (2017), NeurIPS (SHAP); Lundberg et al. (2020), *Nature Machine Intelligence* (TreeSHAP). [M]
- Mariano, R., Murasawa, Y. (2003). A new coincident index of business cycles based on monthly and quarterly series. *JAE* 18(4). [M]
- Martínez, F.M., Quineche, R. (2014). Un indicador líder simple para el nowcasting del PBI de Perú. BCRP Encuentro de Economistas (slides). [P: title from slides; cited elsewhere as mimeo]
- Pérez, F., Ghurra, O., Grández, R. (2017). Leading indicator of real activity for Peru. BCRP DT 2017-001. [P: authors from search snippet; first names and exact title not confirmed]
- Revista Moneda 187 (2021), BCRP: mixed-frequency (weekly/monthly) BVAR with mobility data for GDP. [P: authors not confirmed]
- Schorfheide, F., Song, D. (2015). Real-time forecasting with a mixed-frequency VAR. *JBES* 33(3), 366-380. [W]
- Stock, J.H., Watson, M.W. (2016). Dynamic factor models, factor-augmented vector autoregressions, and structural vector autoregressions in macroeconomics. *Handbook of Macroeconomics* vol. 2, ch. 8, 415-525. [W]
- Stock, J.H., Watson, M.W. (2002). Macroeconomic forecasting using diffusion indexes. *JBES* 20(2), 147-162. [M]
- Tenorio, J., Pérez, W. (2025). Nowcasting del PBI mensual peruano con machine learning y datos no estructurados. *Apuntes* 52(99), doi 10.21678/apuntes.99.2189. [W]
- Winkelried, D., Cruz, J., Torres, J. (2026). Nowcasting GDP using data revisions in an emerging economy. BCRP Working Paper 2026-003. [W: abstract via RePEc; full text not read (403)]

Could not verify or not found: a BoE paper titled "Opening the black box" (likely a mis-recollection; Buckmann and Joseph 2022 is the closest); a Banco Central de Chile IMACEC nowcasting paper; full texts of BCRP DT 2026-003 and Moneda 187 (403 from bcrp.gob.pe).
