"""M-AR (MonthlyYoYARNowcaster) and Bridge (INEI flash) (FlashBridgeNowcaster).

Deterministic, offline: synthetic monthly panels with a known AR / bridge
structure, quarters dated at the first day of their end month (MIDAS).
"""

import numpy as np
import pandas as pd
import pytest

from MIDAS.base import InformationSet
from nowcast.models import (
    FlashBridgeNowcaster, MonthlyYoYARNowcaster, fit_monthly_ar, quarter_months,
)

Q4 = pd.Timestamp("2019-12-01")          # 2019Q4, MIDAS stamp


def _ar_series(n=300, phi=(0.6, 0.2), c=0.8, seed=0, start="1995-01-01"):
    rng = np.random.default_rng(seed)
    y = np.zeros(n)
    y[:2] = c / (1 - sum(phi))
    for t in range(2, n):
        y[t] = c + phi[0] * y[t - 1] + phi[1] * y[t - 2] + 0.3 * rng.normal()
    return pd.Series(y, index=pd.date_range(start, periods=n, freq="MS"))


def _info(monthly, origin="2020-01-15", target_period=Q4):
    q_idx = pd.date_range("1995-03-01", target_period, freq="3MS")
    quarterly = pd.DataFrame({"tgt": np.nan}, index=q_idx)
    return InformationSet(monthly=monthly, quarterly=quarterly, target="tgt",
                          origin=pd.Timestamp(origin), target_period=pd.Timestamp(target_period))


def test_quarter_months_midas_stamp():
    assert quarter_months(Q4) == [pd.Timestamp("2019-10-01"), pd.Timestamp("2019-11-01"),
                                  pd.Timestamp("2019-12-01")]


def test_fit_monthly_ar_recovers_order_and_coefficients():
    y = _ar_series(n=400)
    beta, p = fit_monthly_ar(y, pmax=8, exclude=None)
    assert p == 2
    assert np.allclose(beta[1:], [0.6, 0.2], atol=0.08)


def test_covid_window_rows_are_excluded_from_estimation():
    y = _ar_series(n=400, start="1990-01-01")
    contaminated = y.copy()
    w = (y.index >= "2020-03-01") & (y.index <= "2021-12-01")
    contaminated[w] = contaminated[w] + np.linspace(-40, 50, w.sum())   # COVID-size swings
    clean, _ = fit_monthly_ar(y[y.index < "2020-03-01"], pmax=4, order=2, exclude=None)
    excl, _ = fit_monthly_ar(contaminated, pmax=4, order=2)            # default window
    incl, _ = fit_monthly_ar(contaminated, pmax=4, order=2, exclude=None)
    assert np.abs(excl[1:] - clean[1:]).max() < 0.1                    # post-window rows add little
    assert np.abs(incl[1:] - clean[1:]).max() > np.abs(excl[1:] - clean[1:]).max()


def test_m_ar_matches_manual_iteration_and_uses_released_months():
    y = _ar_series()
    m = pd.DataFrame({"g": y})
    m.loc[m.index > "2019-10-01", "g"] = np.nan                       # Oct released, Nov/Dec not
    model = MonthlyYoYARNowcaster(monthly_gdp="g", order=2, exclude=None).fit(_info(m))
    c, a1, a2 = model._beta
    oct_ = m.at[pd.Timestamp("2019-10-01"), "g"]
    sep_ = m.at[pd.Timestamp("2019-09-01"), "g"]
    nov = c + a1 * oct_ + a2 * sep_
    dec = c + a1 * nov + a2 * oct_
    res = model.nowcast(_info(m))
    assert res.mean == pytest.approx((oct_ + nov + dec) / 3)


def test_m_ar_refuses_without_history():
    m = pd.DataFrame({"g": _ar_series(n=40, start="2016-09-01")})
    m.loc[m.index > "2019-09-01", "g"] = np.nan
    res = MonthlyYoYARNowcaster(monthly_gdp="g", min_obs=60).fit(_info(m)).nowcast(_info(m))
    assert np.isnan(res.mean)


def _bridge_panel(seed=1):
    """y_t = 0.5 + 0.4 y_{t-1} + 0.3 x1_t + 0.2 x2_t + small noise."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("1998-01-01", "2019-12-01", freq="MS")
    x1 = rng.normal(3, 2, len(idx))
    x2 = rng.normal(2, 3, len(idx))
    y = np.zeros(len(idx))
    y[0] = 3.0
    for t in range(1, len(idx)):
        y[t] = 0.5 + 0.4 * y[t - 1] + 0.3 * x1[t] + 0.2 * x2[t] + 0.01 * rng.normal()
    return pd.DataFrame({"g": y, "x1": x1, "x2": x2}, index=idx)


def test_flash_bridge_uses_flash_month_then_ar():
    full = _bridge_panel()
    m = full.copy()
    m.loc[m.index >= "2019-10-01", "g"] = np.nan            # no GDP month of Q4 released
    m.loc[m.index >= "2019-11-01", ["x1", "x2"]] = np.nan   # October flash released only
    info = _info(m)
    model = FlashBridgeNowcaster(monthly_gdp="g", flash=["x1", "x2"], exclude=None).fit(info)
    eq = model._eqs[("x1", "x2")]["beta"]
    assert np.allclose(eq, [0.5, 0.4, 0.3, 0.2], atol=0.02)
    res = model.nowcast(info)
    assert res.extra["source"] == {pd.Timestamp("2019-10-01"): "flash",
                                   pd.Timestamp("2019-11-01"): "ar",
                                   pd.Timestamp("2019-12-01"): "ar"}
    assert res.extra["months"][pd.Timestamp("2019-10-01")] == pytest.approx(
        full.at[pd.Timestamp("2019-10-01"), "g"], abs=0.05)


def test_flash_bridge_equals_m_ar_without_new_flash():
    m = _bridge_panel()
    m.loc[m.index >= "2019-10-01", ["g", "x1", "x2"]] = np.nan   # flash no newer than GDP
    info = _info(m)
    b = FlashBridgeNowcaster(monthly_gdp="g", flash=["x1", "x2"], exclude=None).fit(info).nowcast(info)
    a = MonthlyYoYARNowcaster(monthly_gdp="g", exclude=None).fit(info).nowcast(info)
    assert b.mean == pytest.approx(a.mean)
    assert set(b.extra["source"].values()) == {"ar"}


def test_flash_bridge_partial_flash_uses_subset_equation():
    m = _bridge_panel()
    m.loc[m.index >= "2019-10-01", "g"] = np.nan
    m.loc[m.index >= "2019-10-01", "x2"] = np.nan             # only x1 out for October
    m.loc[m.index >= "2019-11-01", "x1"] = np.nan
    info = _info(m)
    model = FlashBridgeNowcaster(monthly_gdp="g", flash=["x1", "x2"], exclude=None).fit(info)
    assert ("x1",) in model._eqs
    res = model.nowcast(info)
    assert res.extra["source"][pd.Timestamp("2019-10-01")] == "flash"
    sep = m.at[pd.Timestamp("2019-09-01"), "g"]
    b = model._eqs[("x1",)]["beta"]
    expect = b[0] + b[1] * sep + b[2] * m.at[pd.Timestamp("2019-10-01"), "x1"]
    assert res.extra["months"][pd.Timestamp("2019-10-01")] == pytest.approx(expect)


def test_released_gdp_months_always_win():
    full = _bridge_panel()
    m = full.copy()
    m.loc[m.index >= "2019-12-01", "g"] = np.nan             # Oct, Nov released
    info = _info(m)
    res = FlashBridgeNowcaster(monthly_gdp="g", flash=["x1", "x2"], exclude=None).fit(info).nowcast(info)
    assert res.extra["source"][pd.Timestamp("2019-10-01")] == "actual"
    assert res.extra["source"][pd.Timestamp("2019-11-01")] == "actual"
    assert res.extra["source"][pd.Timestamp("2019-12-01")] == "flash"
    assert res.mean == pytest.approx(full.loc["2019-10-01":"2019-12-01", "g"].mean(), abs=0.05)


def test_intercept_correction_shifts_bridge_step_by_recent_mean_residual():
    m = _bridge_panel()
    m.loc["2018-10-01":"2019-09-01", "g"] += 1.5             # recent level shift vs the flash
    m.loc[m.index >= "2019-10-01", "g"] = np.nan
    m.loc[m.index >= "2019-11-01", ["x1", "x2"]] = np.nan
    info = _info(m)
    base = FlashBridgeNowcaster(monthly_gdp="g", flash=["x1", "x2"], exclude=None).fit(info)
    ic = FlashBridgeNowcaster(monthly_gdp="g", flash=["x1", "x2"], exclude=None,
                              intercept_correction=6).fit(info)
    oct_ = pd.Timestamp("2019-10-01")
    shift = ic._eqs[("x1", "x2")]["ic"]
    assert base._eqs[("x1", "x2")]["ic"] == 0.0
    assert shift > 0.3                                         # recent residuals are positive
    d = ic.nowcast(info).extra["months"][oct_] - base.nowcast(info).extra["months"][oct_]
    assert d == pytest.approx(shift)


# =========================================================================== #
from nowcast.models import SectoralFlashBridgeNowcaster  # noqa: E402


def _sector_panel(seed=3):
    """Levels of primary / non-primary; non-primary YoY follows a flash bridge."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("1998-01-01", "2019-12-01", freq="MS")
    n = len(idx)
    x = rng.normal(3, 2, n)
    gn = np.zeros(n); gn[0] = 3.0
    for t in range(1, n):
        gn[t] = 0.5 + 0.4 * gn[t - 1] + 0.3 * x[t] + 0.01 * rng.normal()
    gp = np.zeros(n); gp[0] = 2.0
    for t in range(1, n):
        gp[t] = 0.4 + 0.8 * gp[t - 1] + 0.5 * rng.normal()
    P = np.full(n, 100.0); N = np.full(n, 100.0)
    for t in range(12, n):
        P[t] = P[t - 12] * np.exp(gp[t] / 100); N[t] = N[t - 12] * np.exp(gn[t] / 100)
    wp, wn = 0.25, 0.75
    tot = wp * P + wn * N
    g = 100 * np.log(tot / np.r_[np.full(12, np.nan), tot[:-12]])
    return pd.DataFrame({"g": g, "P": P, "N": N, "x": x}, index=idx), (wp, wn)


def test_sectoral_bridge_aggregates_components_with_lagged_shares():
    full, w = _sector_panel()
    m = full.copy()
    m.loc[m.index >= "2019-10-01", ["g", "P", "N"]] = np.nan
    m.loc[m.index >= "2019-11-01", "x"] = np.nan
    info = _info(m)
    mod = SectoralFlashBridgeNowcaster(monthly_gdp="g", primary_level="P", nonprimary_level="N",
                                       weights=w, flash=["x"], exclude=None).fit(info)
    res = mod.nowcast(info)
    oct_ = pd.Timestamp("2019-10-01")
    assert res.extra["source"][oct_] == "nonprimary:flash+primary:ar"
    # the October aggregate equals the formula on the sub-model months
    ci = mod._component_info(info)
    gp = mod._prim.nowcast(ci).extra["months"][oct_]
    gn = mod._nonp.nowcast(ci).extra["months"][oct_]
    p12, n12 = full.at[pd.Timestamp("2018-10-01"), "P"], full.at[pd.Timestamp("2018-10-01"), "N"]
    sh = w[0] * p12 / (w[0] * p12 + w[1] * n12)
    expect = 100 * np.log1p(sh * (np.exp(gp / 100) - 1) + (1 - sh) * (np.exp(gn / 100) - 1))
    assert res.extra["months"][oct_] == pytest.approx(expect)
    # the non-primary flash month is recovered closely
    assert gn == pytest.approx(100 * np.log(full.at[oct_, "N"] / n12), abs=0.05)


def test_sectoral_bridge_released_total_wins_and_absent_flash_is_nan():
    full, w = _sector_panel()
    m = full.copy()
    m.loc[m.index >= "2019-12-01", ["g", "P", "N"]] = np.nan
    info = _info(m)
    kw = dict(monthly_gdp="g", primary_level="P", nonprimary_level="N", weights=w, exclude=None)
    res = SectoralFlashBridgeNowcaster(flash=["x"], **kw).fit(info).nowcast(info)
    assert res.extra["source"][pd.Timestamp("2019-10-01")] == "actual"
    assert res.extra["months"][pd.Timestamp("2019-11-01")] == pytest.approx(full.at[pd.Timestamp("2019-11-01"), "g"])
    gone = SectoralFlashBridgeNowcaster(flash=["x", "missing_col"], **kw).fit(info).nowcast(info)
    assert np.isnan(gone.mean) and gone.extra["absent_inputs"] == ["missing_col"]
