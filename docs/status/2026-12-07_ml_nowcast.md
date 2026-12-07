# Machine learning for the Peru nowcast: competitive member, no headline gain (2026-12-07)

Question: can a machine-learning (ML) model be a representative and competitive
part of the Peru GDP nowcast (`g_pbiq`, YoY, SA) next to the production
`Ensemble` (equal mean of DFM m/m, BVAR monthly, sectoral INEI flash bridge)?

**Update, same day (addendum below).** An NSA design (B3) is worse than B2-rt.
In crisis episodes ML does not do relatively better. Production's range guard
already contains the DFM blow-ups; no robust combination beat the mean.

**Verdict.** With the information a forecaster really had (real-time seasonal
adjustment), the best ML design is **competitive**: about as accurate as the
BVAR and better than the sectoral bridge over all leads. It is **16% worse than
the Ensemble** (DM p = 0.003). As a fourth member it **does not improve the
headline** (RMSE +1.5%, p = 0.22). Production is unchanged.

The apparent 9% win of the same design with final-vintage seasonal factors is
look-ahead. **Any ML model on m/m-type targets must use real-time SA.**

## Design

Lab script (git-ignored): `notebooks/peru/nowcast/eval_ml.py`. The
pre-registration, with addenda M8 to M10 each dated and written before its run,
is in the docstring. Outputs are in `notebooks/peru/nowcast/output/ml_2026-12-07/`.

**Data and evaluation**
- Grid: the production back-test, 2010Q1-2026Q3 x 9 leads, the same origins as
  the Ensemble members (real-time SA for DFM and BVAR).
- Features: the 57 monthly spec3 series plus the INEI flash. Growth series are
  converted to log YoY of the SA level; surveys, rates and spreads enter in
  levels.
- Each series enters with its last 3 available months, aligned: the same month
  offset is used for every training row (lead-consistent U-MIDAS). Availability
  follows the RealtimeEngine rule (period end plus delay).
- COVID: training rows with target months 2020-03..2021-06 are dropped.

**Families** (hyperparameters fixed in advance; only the Elastic Net chooses its
penalty, by inner time-series CV)
- Elastic Net (an sg-LASSO-MIDAS analogue, Babii, Ghysels and Striaukas 2022).
- Random Forest (Medeiros et al. 2021).
- LightGBM.
- A deep ensemble of 10 MLPs (32,16), the deep-learning representative.
  PyTorch is not installed; sequence architectures (LSTM, TFT, N-BEATS,
  transformers) were ruled out because training has about 200 monthly rows.

**Representative model:** `ML-avg`, the mean of the four families, fixed ex ante.

**Tracks**
- **A:** quarterly direct, about 20 to 75 training quarters.
- **B:** monthly direct per horizon h, target the YoY of monthly GDP. Missing
  months are predicted and aggregated by the monthly-to-quarterly level
  identity, the DFM's mapping (identity gap RMSE 0.087 pp).
- **B2 (addendum M9, after B failed):** B hides an exactly known term:
  YoY(t+h) = YoY(t) + g_h(t) - g_h(t-12). B2 targets the h-month SA level growth
  g_h(t) and anchors at the last released level, as the DFM does. It used
  final-vintage SA, flagged in advance as an advantage.
- **B2-rt (addendum M10):** B2 with the monthly GDP level re-adjusted by X13 at
  every release frontier (207 vintages; the last one reproduces the project SA
  exactly). This is the decision-relevant ML model.

**Rule (M7)**
- "Competitive": ML-avg all-lead RMSE at or below the worst Ensemble member.
- "Improves the headline": EW4 (Ensemble members plus ML-avg, equal weights)
  beats the Ensemble with DM p < 0.10, and is not worse by more than 2% in early
  or late leads.
- Both conditions must hold in 2010-2026 ex-COVID and in the last 10y ex-COVID.

## Results

RMSE (pp), 2010-2026 ex-COVID (59 quarters):

```
lead               -120    -90    -60    -30     -1   early   late    all
Ensemble          1.171  1.095  0.803  0.467  0.386   1.128  0.654  0.842
DFM (m/m)         1.253  1.175  0.940  0.477  0.449   1.214  0.747  0.930
BVAR (monthly)    1.404  1.236  0.922  0.517  0.431   1.299  0.729  0.958
Sectoral bridge   1.579  1.362  0.925  0.509  0.419   1.466  0.779  1.058
ML-avg, track A   1.501  1.292  1.112  0.867  0.789   1.448  0.986  1.161
ML-avg, track B   1.483  1.345  0.974  0.595  0.559   1.438  0.844  1.079
ML-avg, B2 (*)    1.087  0.869  0.702  0.427  0.413   1.018  0.603  0.767
ML-avg, B2-rt     1.225  1.273  1.005  0.529  0.518   1.238  0.812  0.975
  RF alone, B2-rt 1.194  1.285  1.011  0.526  0.521   1.224  0.817  0.972
EW4 with B2-rt    1.159  1.113  0.838  0.478  0.411   1.128  0.678  0.855
(*) final-vintage SA: look-ahead, not a real-time result
```

RMSE (pp), last 10 years ex-COVID (2017Q1-2026Q3, 31 quarters):

```
lead               -120    -90    -60    -30     -1   early   late    all
Ensemble          1.165  1.096  0.759  0.448  0.341   1.125  0.613  0.820
DFM (m/m)         1.160  1.135  0.869  0.436  0.413   1.152  0.703  0.878
BVAR (monthly)    1.430  1.238  0.898  0.502  0.365   1.316  0.690  0.946
Sectoral bridge   1.779  1.419  0.948  0.519  0.372   1.579  0.775  1.110
ML-avg, track B   1.401  1.389  0.991  0.525  0.470   1.412  0.836  1.063
ML-avg, B2 (*)    1.098  0.821  0.641  0.442  0.424   1.007  0.572  0.746
ML-avg, B2-rt     1.202  1.226  0.982  0.491  0.470   1.208  0.778  0.944
EW4 with B2-rt    1.146  1.105  0.798  0.455  0.364   1.119  0.639  0.830
```

Rule M7 (DM on per-quarter mean squared error over all leads, NW(1), t(n-1)):

```
variant   window                 ML/Ens   ML p    competitive   EW4/Ens   EW4 p   verdict
B         2010-2026 ex-COVID     1.281    0.003   no            1.011     0.64    fail
B         last 10y ex-COVID      1.297    0.027   yes           1.021     0.49    fail
B2-rt     2010-2026 ex-COVID     1.158    0.003   yes           1.015     0.22    competitive only
B2-rt     last 10y ex-COVID      1.151    0.084   yes           1.013     0.52    competitive only
B2 (*)    2010-2026 ex-COVID     0.911    0.088   yes           0.935     0.000   look-ahead
B2 (*)    last 10y ex-COVID      0.909    0.193   yes           0.936     0.004   look-ahead
```

## Readings

1. **Hyperparameters do not matter (M8).** Less and more regularized trees and
   MLPs move ML-avg (track B) by about 1% (1.071 and 1.085 against 1.079,
   2010-2026 ex-COVID).
2. **Design matters a lot.** Giving the model the exactly known base-effect term
   and the level anchor (B to B2-rt) cuts RMSE by 10%. That is the same structure
   the DFM encodes by construction.
3. **Seasonal-adjustment look-ahead is huge for m/m ML.** B2 with final-vintage
   factors scores 0.767; the same model with real-time factors scores 0.975.
   That is 27% of the RMSE, and it turns a significant "win" over the Ensemble
   into a significant loss. The real-time m/m revision of monthly GDP has an RMSE
   of 0.58 against an m/m standard deviation of 1.16
   (`docs/status/2026-12-04_sa_lookahead.md`).
4. **Why ML does not add to the headline.**
   - ML-avg errors correlate 0.88 with the Ensemble's and 0.91 with the DFM's.
     The families correlate 0.96 with each other (RF vs GBM), so averaging them
     buys little.
   - With about 200 rows and about 180 features, ML must learn what the members
     encode: sector weights of the flash, the aggregation identity, and filtering
     of the end-point SA noise.
   - B2-rt is worse at -90/-75 than at -120 because it anchors on the concurrent
     SA estimate of the newest month; the DFM's filter does not have that problem.
   - Exploratory, not a test: replacing the sectoral bridge by ML-avg (B2-rt)
     makes the Ensemble 7.5% worse (p = 0.05). The bridge contributes
     diversification.
5. **Where ML is relatively good.** At the earliest leads (-120, -105), over
   2010-2026 ex-COVID, ML-avg B2-rt (1.225 and 1.217) matches the DFM (1.253 and
   1.214) and beats the BVAR and the bridge. Over the last 10 years the DFM is
   better there (1.160). It still loses to the Ensemble mean.

## Addendum (same day): B3 without seasonal adjustment, and crisis episodes

Both were pre-registered as M11 and M12 in the `eval_ml.py` docstring before any
code ran. Outputs: `predictions_b3_crisis.parquet`, `rule_b3.csv` and
`crisis.csv`. The members' 2008-2009 re-runs are in
`output/crisis_2026-12-07/`, produced by `eval_crisis_members.py`.

### B3 (NSA): rejected

B3 targets the change in the NSA YoY rate, z_h(t) = yN(t+h) - yN(t). It needs no
seasonal adjustment at all. Its floor, the RMSE with a perfect NSA path, is
0.14 pp.

```
RMSE, all leads        2010-2026 ex-COVID   last 10y ex-COVID   2022-2026
Ensemble                    0.842                0.820             0.649
ML-avg B2-rt                0.975                0.944             0.715
ML-avg B3                   1.212                1.159             1.066
  B3, Elastic Net           1.117                1.067             0.984
EW4 with B3                 0.876 (p=0.02)       0.854 (p=0.11)    0.698
```

- B3 is not competitive: it is worse than the worst member in both M7 windows.
  As a fourth member it makes the headline worse (+4.1%, p = 0.02).
- The real-time wedge correction does nothing (B3 against B3-pure: 1.212 and
  1.213).
- B3's errors are more diverse (correlation with the Ensemble 0.72, against
  0.88 for B2-rt), but too large to help.
- Reading: seasonal adjustment was not only a source of look-ahead. It extracts
  the recent momentum (SA m/m), which is the main predictor at short horizons.
  Without it, the only momentum signal left is the 12-month difference of m/m,
  which is much noisier. **B2-rt remains the best real-time ML design.**

### Crisis episodes: the nonlinearity hypothesis is not supported

**Validation.** The three members reproduce their stored back-tests exactly on
two control quarters (2010Q2, 2016Q3): maximum deviation 0. The 17:13 data
snapshot of 2026-12-04 had been deleted, so the 23:11 run of the same day was
used.

**Coverage.** In 2008Q1-Q2 the BVAR cannot be estimated at 6 origins: the INEI
flash series is shorter than X13 needs. There the Ensemble averages the members
that are available.

**The pre-registered Ensemble mean is useless as a benchmark in these windows.**
The DFM blows up:
- with the short 2004-2008 sample: -104.7 pp error for 2009Q1 at lead -120, and
  -40.3 pp for 2008Q4 at lead -1 (finite values);
- in 2020: five infinite forecasts.

So the comparison below also uses the median of the three members and the mean
of BVAR and sectoral bridge. These two benchmarks were chosen ex post.

```
RMSE (pp), all leads   GFC 2008-09   COVID 2020-21   COVID ex 20Q2/21Q2   2010-2019   2022-2026
Ensemble (mean)           24.40          10.72             6.59              0.92        0.65
Ensemble median            1.15           8.41             6.14              0.98        0.67
mean BVAR + bridge         1.03           9.67             7.33              0.92        0.79
DFM (m/m)                 73.39          19.21             3.75              1.03        0.66
BVAR (monthly)             1.81           8.73             7.06              0.98        0.90
Sectoral bridge            1.41          12.75             9.92              1.05        1.07
RW                         2.71          22.00            16.84              1.70        1.40
ML-avg B2-rt               1.55           9.86             7.20              1.08        0.72
ML-avg B3                  1.44          12.95             9.33              1.28        1.07
  B3, Elastic Net          1.62          11.44             7.87              1.18        0.98
  B3, Random Forest        1.68          13.28             9.21              1.34        1.07
  B3, MLP ensemble         1.46          16.45            13.46              1.36        1.21
B3-cov (COVID in training)    .          42.46            44.48                 .        1.75
  B3-cov, Elastic Net         .         145.76           155.04                 .        2.96
```

**Readings**
1. **Relative to a sane benchmark, ML does worse in crises, not better.**
   ML-avg B2-rt against the Ensemble median:
   - normal times: 1.10 (2010-2019) and 1.07 (2022-2026);
   - crises: 1.35 (GFC), 1.17 (COVID), 1.17 (COVID ex 20Q2/21Q2).

   The apparent ML "wins" against the pre-registered mean (GFC ratio 0.06,
   COVID 0.92) come from the DFM blowing up, not from ML. The BVAR alone beats
   ML-avg in COVID. With 8 quarters per window, every test has little power.
2. **The trees are not the better crisis models.**
   - RF is worse than the Elastic Net in both crises.
   - The MLP ensemble is the worst family in COVID.
   - Nobody foresaw 2020Q2 at lead -120 (origin 22 April 2020): every model is
     off by +37 to +40 pp.
   - At lead -60 the Elastic Net is closest (-6.4 pp; RF -13.8, Ensemble -14.8).
     Where ML transports the shock, the anchor yN(M0) does it (the identity),
     not the nonlinearity.
   - My prior (trees miss 2020Q2 far more than EN and the Ensemble at early
     leads) is only partly right: at -120 all miss alike.
3. **Letting ML learn from the COVID rows is harmful (B3-cov).**
   - The Elastic Net fits huge coefficients on the extreme rows and explodes in
     2021 (+194 pp for 2021Q3 at lead -120).
   - The trees gain nothing.
   - This confirms the M4 convention of dropping the COVID rows.
4. **Correction (follow-up in a separate session, same day): the 24.4 pp of the
   Ensemble mean is a lab artefact.** Production already applies a range guard to
   member forecasts: values outside the bounds of the time become NaN. Its replica
   reproduces exactly which rows production marks. With that guard, the
   production mean scores 1.10 pp in 2008-2009: the absurd DFM values (-607,
   -102, -46, -34) fall outside the bounds of the time, about [-15, 20].
   Median and filtered means were then compared under a rule fixed before
   scoring (`notebooks/peru/nowcast/eval_combo_robust.py` in worktree
   competent-bhabha-1194b7). No candidate passed:
   - the median costs 6% in normal times (DM p = 0.03) and is worse in 2008-2009;
   - the filters never act in normal rows and do not help significantly in
     crises.

   **Remaining caveat:** with 2020Q2/2021Q2 in the history, today's bounds are
   about [-45, 45]. They would let the 2008Q4 DFM value (-34) through: the mean
   becomes 1.89 pp, against 1.19 for the median and 1.03 for a 10 pp filter
   (the filter was chosen ex post).

   This does not change the ML reading in point 1. Against the guarded mean,
   ML-avg B2-rt (1.55 pp) is still worse in 2008-2009.

## Next steps worth trying (not run)

- **Time-series foundation models** (Chronos-Bolt, TimesFM with covariates,
  Moirai). They are zero-shot, so they sidestep the small-n problem. They need
  PyTorch and model weights of a few hundred MB.
- **Hybrid stacking:** ML on DFM residuals or on the members' forecasts. Low
  prior given the 0.9 error correlation.

## Side finding (pre-existing)

The lab back-test `dfm_mm_2026-12-04/bt_dfm_mm_rtsa.parquet` has 5 infinite DFM
forecasts in 2020 (2020Q1 at -1, 2020Q2 at -90 and -15, 2020Q3 at -120 and
-105). Every scored window excludes 2020, so no reported score is affected.
But an equal-weight mean would be infinite if the live DFM ever diverged like
this; it is worth a guard in `nowcast/state_space.py` or in the combination.
