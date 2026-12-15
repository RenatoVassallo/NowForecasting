"""Model metadata: the production model specs, hyperparameters and combination.

The single source of truth for WHAT the pipeline estimates (the app ``models.py``
files are for experimentation only). A spec is ``(MIDAS class name, kwargs)``; the
dict key is the model's name in every artifact. Add a model by adding a row; add a
target by adding a block.
"""

from __future__ import annotations

# --- indicator blocks (from the step-2 information analysis) ------------------
# INEI Avance Coyuntural flash (electricity, cement; 32-day lag), consumed ONLY by
# the scoreboard-only challenger below (docs/status/2026-12-04_new_models.md).
PERU_FLASH = ["inei_prod_electricidad", "inei_consumo_cemento"]
# hard monthly data of the DFM (m/m) challenger, in the research order: NSA levels
# (real-time X13 inside the model) except US IP, which is SA at source
PERU_LEVEL_HARD = ["nsa_pbim", "nsa_inei_elec", "nsa_inei_cem", "nsa_imp_bk", "nsa_imp_ins",
                   "nsa_imp_bc", "lvl_us_indpro", "nsa_fis_fbk"]
CHINA_ACTIVITY = ["ip_cum_yoy", "retail_sales_yoy", "electricity_output_yoy"]
CHINA_LEADERS = ["ip_cum_yoy", "m2_yoy", "property_sales_floor_cum_yoy"]

# --- model ladders (name -> (MIDAS class, kwargs)) ---------------------------
MODELS: dict[str, dict[str, tuple]] = {
    "china": {
        "RW":               ("RandomWalkNowcaster", {}),
        "Q-AR":             ("ARNowcaster", {"order": 1}),
        "Bridge(activity)": ("BridgeNowcaster", {"indicators": CHINA_ACTIVITY}),
        "P-MIDAS(leaders)": ("PooledMIDASNowcaster", {"monthly_vars": CHINA_LEADERS}),
    },
    "peru_gdp": {
        # Minimal set (owner decision 2026-12-04): three members of the headline
        # (DFM, BVAR, sectoral flash bridge) and two benchmarks (RW, M-AR). Q-AR,
        # Bridge(leaders), P-MIDAS(leaders) and Level carry left production: in the
        # real-time-SA comparison (docs/status/2026-12-04_ensemble.md) none of them
        # helps the equal-weight mean. Benchmarks are scored, never averaged.
        "RW":               ("RandomWalkNowcaster", {}),
        "M-AR":             ("MonthlyYoYARNowcaster", {"monthly_gdp": "g_pbim_yoy"}),
        # The flash challenger (owner decision 2026-12-04): non-primary GDP from
        # the INEI flash, primary GDP by AR, lagged 2007-base level shares; judged
        # prospectively on 2026Q4-2027Q2. The unsplit FlashBridgeNowcaster it nests
        # left production the same day (errors 0.92 correlated, never better on
        # 2017-2026 ex-COVID); it stays in nowcast/models.py as a research ablation.
        "Bridge (INEI flash, sectoral)": ("SectoralFlashBridgeNowcaster", {
            "monthly_gdp": "g_pbim_yoy", "primary_level": "pbim_prim_sa",
            "nonprimary_level": "pbim_noprim_sa", "flash": PERU_FLASH}),
        # Level-based members (headline since 2026-12-04, PROVISIONAL, judged
        # prospectively from 2026Q4). They read
        # NSA levels and seasonally adjust them IN REAL TIME at every origin
        # (nowcast/state_space.py); research: docs/status/2026-12-04_new_models.md
        # sections 14-15 and docs/status/2026-12-04_bvar_monthly.md.
        "DFM (m/m)": ("DFMmmNowcaster", {
            "hard": PERU_LEVEL_HARD, "sa_at_source": ["lvl_us_indpro"],
            "surveys": ["exp_sec3m", "exp_eco3m", "exp_act", "exp_ord", "exp_ven"],
            "gdp_level": "nsa_pbim"}),
        "BVAR (monthly)": ("MonthlyBVARNowcaster", {
            "gdp_level": "nsa_pbim", "flash_levels": ["nsa_inei_elec", "nsa_inei_cem"],
            "surveys": ["exp_sec3m", "exp_eco3m", "exp_ven", "exp_ord"],
            "sa_levels": ["lvl_us_indpro", "lvl_tdi"]}),
        #"DFM-F":            ("DFMNowcaster", {"factors": 3, "factor_orders": 2,
        #                                      "idiosyncratic_ar1": True, "maxiter": 200}),
    },
}

# --- Adaptive-IC combination (the headline product) --------------------------
ADAPTIVE_MEMBERS: dict[str, list[str]] = {
    "china":    ["P-MIDAS(leaders)", "Bridge(activity)"],
    "peru_gdp": ["DFM (m/m)", "BVAR (monthly)", "Bridge (INEI flash, sectoral)"],
}
ADAPTIVE = {"name": "Adaptive-IC", "n_bins": 4, "min_train": 6,
            "method": "inv_mse", "window_months": 6}
# Per-target overrides. Peru: the plain mean of its three members. In the
# pseudo-real-time comparison 2017-2026 ex-COVID, inverse-MSE and constrained
# least-squares weights did not beat equal weights (the forecast-combination
# puzzle), so none are estimated. n_bins still sets the band calibration bins.
# outlier_pp (2026-12-07, nowcast.release_cycle.outlier_members): with three finite
# members, one more than 9 pp from their median is left out of the mean. Never
# fires 2010-2026 ex-COVID; insurance against absurd finite DFM forecasts the
# level guard no longer catches (docs/status/2026-12-07_ensemble_outlier_rule.md).
COMBINE: dict[str, dict] = {"peru_gdp": {"name": "Ensemble", "method": "equal",
                                         "outlier_pp": 9.0}}


def combo(target: str) -> dict:
    """The headline combination spec of ``target`` (ADAPTIVE + its overrides)."""
    return {**ADAPTIVE, **COMBINE.get(target, {})}

# --- uncertainty bands --------------------------------------------------------
# Production calibration is DYNAMIC: the empirical error bands use only the last
# ``lookback_years`` of real-time errors (rolling), unlike the fixed academic
# subperiods used in the research notebooks. COVID years never enter.
BANDS = {"levels": (0.50, 0.70, 0.90), "lookback_years": 10,
         "exclude_years": (2020, 2021), "min_quarters": 6}
# Peru: INEI's third monthly GDP comes out 6 days before the quarter's national
# accounts, so a reading in that last week already knows the quarter. It stays out of
# the bands' calibration (nowcast.release_cycle.conditional_bands, max_lead).
BANDS_MAX_LEAD = {"peru_gdp": -7}

# --- backtest grid ------------------------------------------------------------
BACKTEST = {"days_before": 120, "step_days": 15}

# --- live sweep of the current, unpublished quarter ---------------------------
# The published path of the Peru nowcast reads on the bulletin calendar, so each
# reading matches a publication (owner, 2026-12-05). Since 2027 the 2nd and the 16th:
# the day after INEI's flash and the day after its monthly GDP (owner, 2026-12-15);
# before, the 8th and the 22nd, and the extraordinary edition of 15 December 2026.
# Entries are (first date, days of the month): add one, never edit a past one.
# "step_days" is the weekly grid of sweeps without a calendar (the China satellite).
LIVE = {"step_days": 7, "calendar_days": (("2010-01-01", (8, 22)),
                                          ("2026-12-15", (15,)),
                                          ("2027-01-01", (2, 16)))}

# --- dynamic evaluation window for the production report ----------------------
METRICS_LOOKBACK_YEARS = 10      # adds a rolling "last 10y ex-COVID" scoreboard

# --- forecast stage (h = 1..8) ------------------------------------------------
# Lean production ladder per target: the US block is deliberately NOT in China's
# spec (tested in notebooks/china/04: it worsens every horizon); the US external
# consensus is still vintaged every run and feeds the commodity/scenario stages.
HORIZONS = tuple(range(1, 9))
FORECAST: dict[str, dict] = {
    "china": {
        # Member evidence (notebooks/china/04 + the BVAR eval): AR(1) mean-reverts
        # to the pre-2012 boom and is OUT of the Combo (kept as a scoreboard
        # reference); the MacroPy BVAR (Minnesota prior shrinks toward RW,
        # Lenza-Primiceri COVID scaling) is best at h=4 alone and lifts the
        # Combo at h=8; biases roughly halve without AR.
        "models": {
            "RW":             ("RandomWalkNowcaster", {}),
            "AR(1)":          ("ARNowcaster", {"order": 1}),
            "D-ARX(leaders)": ("DirectARXNowcaster", {"indicators": CHINA_LEADERS,
                                                      "min_train": 24}),
            "BVAR":           ("BVARNowcaster", {"variables": ["ip_cum_yoy", "m2_yoy"],
                                                 "lags": 2, "post_draws": 800}),
        },
        "members": ["RW", "D-ARX(leaders)", "BVAR"],
        "benchmark": "RW",
    },
    "copper": {
        # Notebook findings (commodities/01): AR beats RW everywhere in YoY space
        # (mean reversion); the CHINA demand block wins h>=3; the dollar HURTS.
        "models": {
            "RW":           ("RandomWalkNowcaster", {}),
            "AR(1)":        ("ARNowcaster", {"order": 1}),
            "D-ARX(china)": ("DirectARXNowcaster", {"indicators": ["ip_cum_yoy", "m2_yoy"],
                                                    "min_train": 24}),
        },
        "members": ["AR(1)", "D-ARX(china)"],   # RW stays as the benchmark only
        "benchmark": "RW",
    },
}
FORECAST_COMBO = "Combo"
FORECAST_LOOKBACK_YEARS = 12     # backtest window feeding weights/fans
FAN = {"level": 0.90, "lookback_years": 10, "exclude_years": (2020, 2021)}

# Peru h = 0..7 draw-based fan (forecast/var_fan.py; data spec data.targets.peru_gdp.VAR_FAN):
# the BVAR of the forecast lab with GDP in log levels and a recalibrated spread
# (C1 of docs/status/2026-12-11_forecast_phase0.md to phase2.md; in production
# since docs/status/2026-12-11_forecast_production.md), published on the site as
# the model's own fan. "target_level": the target enters as 100 log of its SA
# level, YoY by identity. "spread": the factor on the target's dispersion per
# horizon group, from the frozen back-test record (calibration asset
# "peru_fan_level_backtest"), interpolated in the origin's lead. Explanatory: a
# failure never blocks the run. 20000 sweeps, half burn-in, every tenth kept: 1000 draws for
# the published fan and the browser scenario tool, whose quantiles are exact
# mixtures of each draw's conditional Gaussian (forecast/scenario.py). Across
# five independent chains the 90% band edges moved by up to 0.77 pp with the
# lab's 4000 sweeps and 1000 simulated paths, 0.22 pp with 5000 simulated, and
# 0.09 pp with this setting (sd 0.02 pp). ~17 s per run, payload ~340 KB gzip.
VAR_FAN = {"peru_gdp": {
    "lags": 5, "prior_type": 2, "post_draws": 20000, "burnin": 0.5, "thin": 10, "horizon": 8,
    "covid_from": "2020-03-01",
    "covid": {"covid_window": ("2020Q1", "2021Q4"), "covid_mode": "lenza-primiceri",
              "covid_n_free": 8},
    "exclude_years": (2020, 2021), "lookback_years": 10,
    "target_level": True,
    "spread": {"asset": "peru_fan_level_backtest",
               "groups": {"h1-3": (1, 2, 3), "h4-7": (4, 5, 6, 7)},
               "knots": {"h1-3": 2.0, "h4-7": 5.5},     # group centres; 1 at h0 (phase 3)
               "grid": (0.40, 1.20, 0.05), "min_cells": 30},
}}
