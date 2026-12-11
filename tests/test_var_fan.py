"""forecast/var_fan.py: publication masking, the h0 error pool, and the fan's shape."""

import numpy as np
import pandas as pd
import pytest

from forecast import var_fan as vf

SPEC = {"order": ["x", "m", "y"], "target": "y",
        "delay_q": {"x": 18, "y": 51}, "delay_m": {"m": 40}, "sample_start": "2010-03-01"}


def _data(end_q="2026-12-01", end_m="2026-12-01"):
    qi = pd.date_range("2010-03-01", end_q, freq="3MS")
    mi = pd.date_range("2010-01-01", end_m, freq="MS")
    rng = np.random.default_rng(0)
    q = pd.DataFrame({"x": rng.normal(size=len(qi)), "y": rng.normal(size=len(qi))}, index=qi)
    m = pd.DataFrame({"m": rng.normal(size=len(mi))}, index=mi)
    return q, m


def test_vintage_masks_by_publication_delay():
    q, m = _data()
    hist, known = vf.vintage(q, m, "2026-12-04", pd.Timestamp("2026-12-01"), SPEC)
    assert hist.index[-1] == pd.Timestamp("2026-09-01")          # quarter before h0
    assert list(hist.columns) == SPEC["order"]
    # October (ends Oct 31) + 40 days = Dec 10 > Dec 4: nothing of h0 is out yet
    assert known == []
    _, known2 = vf.vintage(q, m, "2026-12-15", pd.Timestamp("2026-12-01"), SPEC)
    assert known2 == [{"h": 0, "v": "m", "value": pytest.approx(float(m.loc["2026-10-01", "m"])),
                       "months": 1}]


def test_vintage_returns_every_observed_cell_of_the_window():
    # Feb 10, 2027 with h0 = 2026Q4: x (delay 18) has 2026Q4 out (Dec 31 + 18 = Jan 18);
    # the monthly m (delay 40) has Oct, Nov, Dec of h0 (Dec 31 + 40 = Feb 9) and
    # nothing of 2027Q1 yet (Jan 31 + 40 = Mar 12); the target y is never "known"
    q, m = _data(end_q="2027-03-01", end_m="2027-03-01")
    _, known = vf.vintage(q, m, "2027-02-10", pd.Timestamp("2026-12-01"), SPEC)
    got = {(k["h"], k["v"]): k["months"] for k in known}
    assert got == {(0, "x"): None, (0, "m"): 3}
    x0 = next(k for k in known if k["v"] == "x")
    assert x0["value"] == pytest.approx(float(q.loc["2026-12-01", "x"]))
    # Mar 15: the first month of 2027Q1 is out too, as a partial quarter
    _, known = vf.vintage(q, m, "2027-03-15", pd.Timestamp("2026-12-01"), SPEC)
    assert {(k["h"], k["v"]): k["months"] for k in known}[(1, "m")] == 1


def test_vintage_refuses_an_incomplete_last_row():
    q, m = _data()
    # Q3 GDP (ends Sep 30) + 51 days = Nov 20: on Nov 10 the VAR's last row is unknown
    with pytest.raises(ValueError, match="incomplete VAR rows"):
        vf.vintage(q, m, "2026-11-10", pd.Timestamp("2026-12-01"), SPEC)


def test_anchor_pool_matches_the_nowcast_pool():
    off = pd.DataFrame({"value": [3.2], "quarter": ["2026Q4"], "information_bin": [2],
                        "pool_n": [3]})
    rq = pd.to_datetime(["2015-03-01", "2017-03-01", "2020-03-01", "2024-03-01",
                         "2025-03-01", "2026-12-01"])
    bands = pd.DataFrame({"model": "Ensemble", "ref_quarter": rq, "bin": 2,
                          "resid": [9.0, 0.1, 5.0, -0.2, 0.3, 7.0]})
    anchor, pool, h0 = vf.anchor_pool(off, bands, "Ensemble")
    # 2015 is older than 10 years, 2020 is COVID, 2026Q4 is h0 itself
    assert anchor == 3.2 and h0 == pd.Timestamp("2026-12-01")
    assert sorted(pool) == [-0.2, 0.1, 0.3]
    off["pool_n"] = 4
    with pytest.raises(ValueError, match="pool_n"):
        vf.anchor_pool(off, bands, "Ensemble")


def test_tpn_anchors_reproduce_the_published_density_on_the_kept_draws():
    from forecast.scenario import tpn_quantile
    mode, sl, sr = 3.01, 1.0, 0.93
    a = vf.tpn_anchors(mode, sl, sr, D=10000, thin=10, seed=1)
    kept = a[::10]
    assert kept.size == 1000 and np.all(a[1::10] == mode)       # not kept: the mode
    for p in (0.05, 0.35, 0.5, 0.65, 0.95):
        assert np.quantile(kept, p) == pytest.approx(tpn_quantile(p, mode, sl, sr), abs=0.01)
    assert not np.all(np.diff(kept) > 0)                        # shuffled, not sorted
    assert np.allclose(vf.tpn_ppf([0.2, 0.7], 0.0, 1.0, 1.0), [-0.8416212, 0.5244005])


def test_official_density_requires_the_fitted_mode():
    off = pd.DataFrame([{"value": 3.19, "sigma_left": 1.0, "sigma_right": 0.9}])
    with pytest.raises(ValueError):
        vf.official_density(off)
    off["mode"] = 3.01
    assert vf.official_density(off) == (3.01, 1.0, 0.9)



def test_to_yoy_is_the_four_step_difference_of_the_level_path():
    """The level path rewritten in differences is still m + M eta, block Toeplitz,
    and equals differencing simulated level paths by hand."""
    from forecast import conditional as fc
    from forecast import scenario as sb
    from tests.test_scenario import _system

    D, H, n, j = 6, 8, 3, 2
    mm, M = fc.moving_average(_system(D, H, n))
    past = np.array([10.0, 10.5, 11.0, 11.2])
    m2, M2 = vf.to_yoy(mm, M, past, j)
    sb.theta_blocks(M2, H, n)                                    # raises if not Toeplitz
    eta = np.random.default_rng(0).standard_normal((D, H * n))
    lev = (mm.reshape(D, -1) + np.einsum("dij,dj->di", M, eta)).reshape(D, H, n)
    yoy = (m2.reshape(D, -1) + np.einsum("dij,dj->di", M2, eta)).reshape(D, H, n)
    full = np.column_stack([np.tile(past, (D, 1)), lev[:, :, j]])
    assert np.allclose(yoy[:, :, j], full[:, 4:] - full[:, :-4])
    assert np.allclose(yoy[:, :, :j], lev[:, :, :j])             # the others untouched


def _record(k_true, lead, n_base=40, seed=0):
    """Forecasts N(0, 1) as quantiles; outcomes N(0, k_true^2): the factor is k_true."""
    from scipy.stats import norm
    rng = np.random.default_rng(seed)
    qn = norm.ppf((np.arange(199) + 0.5) / 199)
    rows = []
    for b in pd.date_range("2012-03-01", periods=n_base, freq="3MS"):
        for h in range(1, 8):
            c = rng.normal()
            rows.append({"base": b, "lead": lead, "h": h, "target": b + pd.DateOffset(months=3 * h),
                         "y": c + rng.normal(scale=k_true),
                         **{f"q{i:03d}": c + v for i, v in enumerate(qn)}})
    return pd.DataFrame(rows)


CFG = {"groups": {"h1-3": (1, 2, 3), "h4-7": (4, 5, 6, 7)}, "grid": (0.40, 1.20, 0.05),
       "min_cells": 30}


def test_spread_factors_recover_the_overdispersion_and_interpolate_in_the_lead():
    rec = pd.concat([_record(0.6, -90), _record(0.9, -45, seed=1)])
    h0 = pd.Timestamp("2026-12-01")
    pub = pd.Timestamp("2026-12-31") + pd.Timedelta(days=51)
    f = vf.spread_factors(rec, pub + pd.Timedelta(days=-90), h0, 51, CFG)
    assert f["lead"] == -90 and f["path"][0] == 1.0 and len(f["path"]) == 8
    assert abs(f["by_lead"][-90]["h1-3"]["k"] - 0.6) <= 0.1
    assert abs(f["by_lead"][-45]["h4-7"]["k"] - 0.9) <= 0.1
    assert f["k"]["h1-3"] == f["by_lead"][-90]["h1-3"]["k"]      # at a record lead: its own
    # over the steps: 1 at h0, each group's factor at its centre, linear between
    k1, k2 = f["k"]["h1-3"], f["k"]["h4-7"]
    assert f["path"] == pytest.approx(np.interp(range(8), [0, 2, 5.5], [1, k1, k2]), abs=1e-4)
    assert f["path"][2] == pytest.approx(k1) and f["path"][6] == f["path"][7] == pytest.approx(k2)
    assert f["path"][1] == pytest.approx((1 + k1) / 2, abs=1e-4)
    mid = vf.spread_factors(rec, pub + pd.Timedelta(days=-60), h0, 51, CFG)
    lo, hi = (mid["by_lead"][x]["h1-3"]["k"] for x in (-90, -45))
    assert mid["k"]["h1-3"] == pytest.approx(lo + (hi - lo) * 30 / 45, abs=1e-3)
    late = vf.spread_factors(rec, pub + pd.Timedelta(days=-5), h0, 51, CFG)
    assert late["k"]["h1-3"] == late["by_lead"][-45]["h1-3"]["k"]  # held outside the leads


def test_spread_factors_use_only_what_was_published_and_skip_covid():
    rec = _record(0.6, -90)
    # an early origin: few targets published, so the factor is 1 (too few cells)
    early = vf.spread_factors(rec, "2013-06-01", pd.Timestamp("2013-06-01"), 51, CFG)
    assert early["by_lead"][-90]["h4-7"] == {"k": 1.0, "n": 1}   # base 2012Q1, h = 4 only
    assert 0 < early["by_lead"][-90]["h1-3"]["n"] < CFG["min_cells"]
    assert early["k"] == {"h1-3": 1.0, "h4-7": 1.0}
    f = vf.spread_factors(rec, "2027-03-01", pd.Timestamp("2026-12-01"), 51, CFG)
    r = rec[rec["h"].isin((1, 2, 3))]
    ok = ~(r["base"].dt.year.isin((2020, 2021)) | r["target"].dt.year.isin((2020, 2021)))
    assert f["by_lead"][-90]["h1-3"]["n"] == int(ok.sum()) < len(r)


def test_the_level_must_be_the_run_vintage(tmp_path):
    from pipeline.stages.forecast import sa_log_level
    idx = pd.date_range("2015-03-01", periods=24, freq="3MS")
    lv = pd.DataFrame({"pbiq": 100 * np.exp(0.01 * np.arange(24))}, index=idx)
    f = tmp_path / "sa.parquet"
    lv.to_parquet(f)
    g = (100 * np.log(lv["pbiq"])).diff(4).dropna()
    out = sa_log_level(g, f)
    assert np.allclose((out - out.shift(4)).dropna(), g)
    with pytest.raises(ValueError, match="not the vintage"):
        sa_log_level(g + 0.01, f)
    with pytest.raises(ValueError, match="not the vintage"):
        sa_log_level(g.iloc[:-1], f)                             # the level runs a quarter ahead


def test_production_spec_declares_the_level_and_the_spread_record():
    from pipeline.config import metadata
    from pipeline.lib.run import ASSETS
    m = metadata.VAR_FAN["peru_gdp"]
    assert m["target_level"] is True and m["spread"]["asset"] in ASSETS
    hs = sorted(h for g in m["spread"]["groups"].values() for h in g)
    assert hs == list(range(1, m["horizon"]))                    # every step after h0, once
    assert m["spread"]["knots"] == {g: float(np.mean(h)) for g, h in m["spread"]["groups"].items()}


def test_the_frozen_record_is_well_formed_and_gives_factors():
    """The calibration asset (local, not in git): one forecast per base, lead and
    step, monotone quantiles, and factors on the grid for a recent origin."""
    from pipeline.config import metadata
    from pipeline.lib.run import ASSETS, ROOT, asset_path
    m = metadata.VAR_FAN["peru_gdp"]
    if not (ROOT / ASSETS[m["spread"]["asset"]]).exists():
        pytest.skip("calibration binary not on this machine")
    rec = pd.read_parquet(asset_path(m["spread"]["asset"]))
    assert not rec.duplicated(["base", "lead", "h"]).any()
    assert sorted(rec["lead"].unique()) == [-90, -45] and set(rec["h"]) == set(range(1, 8))
    q = rec[[c for c in rec.columns if c.startswith("q")]].to_numpy()
    assert q.shape[1] == 199 and (np.diff(q, axis=1) >= 0).all() and rec["y"].notna().all()
    last = pd.Timestamp(rec["target"].max())
    f = vf.spread_factors(rec, last + pd.DateOffset(months=6), last + pd.DateOffset(months=6),
                          51, m["spread"], exclude_years=m["exclude_years"])
    for lead in (-90, -45):
        for g in m["spread"]["groups"]:
            c = f["by_lead"][lead][g]
            assert c["n"] >= m["spread"]["min_cells"] and 0.40 <= c["k"] <= 1.20
    assert len(f["path"]) == m["horizon"] and f["path"][0] == 1.0
