# Google Trends for the Peru nowcast: rejected (2026-12-06)

Question: does Google Trends (GT) improve the Peru GDP nowcast (`g_pbiq`, YoY,
SA) over the production headline `Ensemble` (equal mean of DFM m/m, BVAR monthly,
sectoral INEI flash bridge)?

**Verdict: no, at no lead.** The pre-registered rule fails in every variant: GT
never lowers the early-lead RMSE of the Ensemble significantly, and in the full
ex-COVID window it raises it. Production is unchanged. GT should not enter
`pipeline/config`.

## Design

Lab scripts (git-ignored): `notebooks/peru/nowcast/gt_download.py`,
`eval_gt.py` (pre-registration in its docstring, written before any score),
`eval_gt_noise.py`; outputs in `notebooks/peru/nowcast/output/gt_2026-12-06/`.

- Data: 13 GT categories, geo PE, monthly 2004-01..2026-11 via `pytrends` 4.9.2:
  Jobs, Welfare & Unemployment, Vehicle Shopping, Autos & Vehicles, Home
  Appliances, Real Estate Listings, Credit & Lending, Building Materials,
  Travel, Hotels, Air Travel, Shopping, Restaurants. Transform 100 x log YoY
  (cancels each request's 0-100 scale). Available 3 days after month end,
  complete months only.
- Factor: PC1 of the 13 standardized YoY series, re-estimated at every origin;
  quarterly feature = mean of the factor over the last 3 available months, with
  the same month offset applied to every training quarter.
- Models, all estimated at each origin on quarters already published, 2020-2021
  out of estimation: `GT bridge` (y on last published y and the factor, GT
  alone), `AR bridge` (same without GT), `EW4` (Ensemble members plus GT bridge),
  `Ens+GT` (Ensemble plus an OLS correction of its past errors at the same lead
  on the factor), `Ens+bias` (the same correction with an intercept only).
- Grid: the production back-test, 2010Q1-2026Q3 x 9 leads (-120..-1), members
  with real-time SA. Early leads = -120, -105, -90 (no survey, INEI flash or
  monthly GDP of the quarter yet; GT has the quarter's first month only from
  -105). DM on per-quarter mean squared error over a lead set, Newey-West (1 lag)
  variance, t(n-1); Clark-West for the nested pairs.
- Variant `brk` (registered after seeing the raw levels, before any score):
  Google's announced collection changes of 2016-01 and 2022-01 shift several
  categories by 30-60% at once; YoY of 2016 and 2022 is set to missing.

## Results

RMSE (pp), last 10 years ex-COVID (2017Q1-2026Q3, 31 quarters):

```
lead        -120   -105    -90    -75    -60    -45    -30    -15     -1   early  late   all
Ensemble   1.165  1.112  1.096  0.951  0.759  0.585  0.448  0.341  0.341  1.125  0.613  0.820
Ens+GT     1.163  1.108  1.088  0.912  0.705  0.568  0.474  0.381  0.380  1.120  0.601  0.812
EW4        1.140  1.132  1.100  0.966  0.746  0.571  0.381  0.353  0.351  1.124  0.607  0.816
Ens+bias   1.162  1.129  1.091  0.943  0.730  0.585  0.480  0.385  0.383  1.128  0.618  0.824
GT bridge  1.877  1.880  1.239  1.247  1.247  1.246  1.246  1.252  1.252  1.692  1.248  1.412
AR bridge  1.707  1.707  1.213  1.213  1.213  1.213  1.213  1.213  1.213  1.560  1.213  1.339
```

RMSE (pp), 2010-2026 ex-COVID (59 quarters):

```
lead        -120   -105    -90    -75    -60    -45    -30    -15     -1   early  late   all
Ensemble   1.171  1.116  1.095  0.987  0.803  0.657  0.467  0.387  0.386  1.128  0.654  0.842
Ens+GT     1.202  1.141  1.116  0.980  0.786  0.658  0.487  0.409  0.408  1.154  0.656  0.855
EW4        1.238  1.226  1.094  0.987  0.811  0.702  0.528  0.502  0.500  1.188  0.696  0.891
GT bridge  2.470  2.836  1.454  1.379  1.379  1.427  1.427  1.464  1.464  2.328  1.424  1.777
AR bridge  1.853  1.853  1.286  1.286  1.286  1.286  1.286  1.286  1.286  1.685  1.286  1.431
```

DM against the Ensemble, early leads (t > 0 means the GT model is better):

```
window               model    t (p), primary     t (p), brk
2010-2026 ex-COVID   EW4      -0.94 (0.35)       -1.00 (0.32)
2010-2026 ex-COVID   Ens+GT   -1.29 (0.20)       -1.20 (0.23)
last 10y ex-COVID    EW4       0.01 (0.99)       -0.15 (0.88)
last 10y ex-COVID    Ens+GT    0.34 (0.74)        0.59 (0.56)
```

Readings:

1. **No early-lead gain.** In the window where GT should help most (before hard
   data, Ferrara and Simoni 2022), the best GT variant gains 0.4% over the last
   10 years and loses 2-5% over 2010-2026.
2. **GT alone has no signal.** The GT bridge is worse than the same bridge without
   GT in every window (Clark-West t between -0.7 and -3.8). Its slope is unstable:
   +3 when fitted on 2005-2010 (the 2008-09 episode), -0.2 to -0.4 afterwards.
   The contemporaneous correlation of the quarterly PC1 with GDP growth is -0.02
   over 2005-2019.
3. **A post-2017 hint at lead -60, not actionable.** Conditional on a bias
   correction, the GT slope is informative after 2017 (CW Ens+GT vs Ens+bias,
   all leads: t = 2.08, p = 0.047; brk 2.48, p = 0.02), but negative over
   2010-2019. Against the Ensemble itself the best cell is lead -60:
   RMSE ratio 0.93 (p = 0.11) over the last 10 years, 0.81 (p = 0.09) over
   2022-2026, 1.01 over 2010-2019. That is one cell of many (9 leads x 4 windows
   x 2 variants x 2 models), at a lead where the monthly GDP of the quarter's
   first month is already out. Read it as noise or as a post-COVID regime, not
   as evidence.

## The real-time caveat, quantified

- GT has no vintages. Same-day requests with shifted windows returned IDENTICAL
  samples (Google caches a query's sample), so cross-draw noise could not be
  measured on one day.
- Integer rounding noise in the YoY: 0.6-2.9 pp against a YoY standard
  deviation of 13-34 pp per category.
- Monte Carlo (`eval_gt_noise.py`): multiplicative i.i.d. noise of 2%, 5% and
  10% on every monthly level, 10 replications each. Ens+GT/Ensemble RMSE ratio,
  last 10y ex-COVID: early leads 0.996 without noise, 0.997 (range 0.987-1.002)
  at 10%; leads -75/-60 0.947, 0.947 (0.929-0.959) at 10%. Noise of this kind is
  not what limits GT here: the signal is absent before noise.
- Not quantifiable from a single snapshot, all making the back-test optimistic:
  persistent day-to-day shifts of Google's sample (not i.i.d.), Google's current
  classifier applied retroactively to past searches, and the 2016/2022 breaks
  as they would have looked in real time.

## Not tested (gated or out of scope)

- A DFM m/m with a GT block: the pre-registration ran it only if the cheap
  variants passed. They did not.
- Weekly GT. With complete months GT has nothing of the quarter at lead -120;
  weekly series (Woloszko 2020) would give about three weeks. This is the only
  design that could plausibly change the early-lead answer.
- Keyword or topic level series instead of categories.

## Provenance

`weekly_activity/README.md` already rules out `pytrends` and scraping for any
product because they have no provenance; the official GT API is alpha and gated.
Any revisit should use archived official snapshots, building a prospective
vintage record, before it is scored again.
