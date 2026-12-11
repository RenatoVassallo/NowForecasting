"""publish/site_export.py:annual_band, the calendar-year band from the fan's draws."""

import numpy as np
import pandas as pd
import pytest

from forecast import conditional as fc
from publish import site_export as se
from forecast import scenario as sb
from tests.test_scenario import _system


def _setup(tmp_path, D=30, H=9, spread=None):
    m, M = fc.moving_average(_system(D, H, 3))
    m = m + 2.5                                       # growth around 2.5% YoY
    qs = [str(pd.Period("2026Q4", freq="Q") + h) for h in range(H)]
    p = sb.payload(m, M, m[:, 0, 2] + 0.2, order=["a", "b", "y"], target="y", quarters=qs,
                   fixed=[], user_vars=["a", "b"], seed=5, every=1,
                   meta={"spread": spread} if spread else None)
    idx = pd.period_range("2023Q1", "2026Q3", freq="Q")
    lv = pd.DataFrame({"pbiq": 100.0 * (1 + 0.03 * np.arange(len(idx)) / 4)
                       * (1 + 0.05 * np.tile([-1, 0, 1, 0], 4)[:len(idx)])},
                      index=idx.to_timestamp())
    raw = tmp_path / "raw.parquet"
    lv.to_parquet(raw)
    lv.index = idx
    return p, raw, lv["pbiq"]


def _simulated(p, lv, year, R=1500):
    eng = sb.Engine(p)
    qs = [pd.Period(q, freq="Q") for q in p["quarters"]]
    rng = np.random.default_rng(11)
    out = []
    for _ in range(R):
        Y, _ = eng.solve(z=rng.standard_normal((eng.D, eng.H * eng.n)))
        L = {q: np.full(eng.D, v) for q, v in lv.items()}
        for h, q in enumerate(qs):
            L[q] = L[q - 4] * np.exp(Y[:, h, 2] / 100.0)
        yr = [pd.Period(f"{year}Q{i}", freq="Q") for i in range(1, 5)]
        out.append(100 * (sum(L[q] for q in yr) / sum(L[q - 4] for q in yr) - 1))
    return np.concatenate(out)


@pytest.mark.parametrize("spread", [None, [1.0, 0.8, 0.8, 0.8, 0.6, 0.6, 0.6, 0.6, 0.6]])
def test_annual_band_matches_simulated_paths(tmp_path, spread):
    """With a spread factor the band is that of the published (rescaled) paths."""
    p, raw, lv = _setup(tmp_path, spread=spread)
    for year in (2026, 2027, 2028):        # h0 only; four free quarters; free bases too
        band = se.annual_band(p, year, raw=raw)
        x = _simulated(p, lv, year)
        for k, q in se.ANNUAL_Q.items():
            assert abs(band[k] - np.quantile(x, q)) < 0.05, (year, k)
        assert band["lo90"] <= band["lo60"] <= band["median"] <= band["hi60"] <= band["hi90"]


def test_annual_band_refuses_a_year_beyond_the_horizon(tmp_path):
    p, raw, _ = _setup(tmp_path, H=6)                # 2026Q4 .. 2028Q1
    assert se.annual_band(p, 2028, raw=raw) is None
    assert se.annual_band(p, 2027, raw=raw) is not None


def test_next_quarter_only_between_quarter_end_and_release():
    rows = [{"h": 0, "quarter": "2026Q4", "median": 3.19, "lo60": 2.3, "hi60": 3.9},
            {"h": 1, "quarter": "2027Q1", "median": 2.79, "lo60": 1.6, "hi60": 3.9}]
    q = pd.Period("2026Q4", freq="Q")
    assert se.next_quarter(rows, q, "2026-12-04", "2027-02-20") is None
    assert se.next_quarter(rows, q, "2026-12-31", "2027-02-20") is None
    nq = se.next_quarter(rows, q, "2027-01-08", "2027-02-20")
    assert nq["quarter"] == "2027Q1" and nq["after"] == "2026Q4" and nq["after_date"] == "2027-02-20"
    assert nq[f"lo{se.HEAD}"] == 1.6
    assert se.next_quarter(rows[:1], q, "2027-01-08", "2027-02-20") is None
