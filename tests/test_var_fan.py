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

