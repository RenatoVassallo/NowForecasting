"""News decomposition (nowcast/news.py) and the fixed-parameter model API.

* The Shapley split of a same-day release is exact (efficiency) for a
  non-linear game and symmetric players share equally.
* The BVAR estimation runs uncached under the installed MacroPy (0.3 renamed
  the stored hyperparameters lamda* -> lambda*; the read must accept both).
* ``_compute == _evaluate(_fit_state)`` for the BVAR (the split the news uses).
* Every headline-member input has a release unit.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import pytest

from nowcast import news


def test_shapley_is_exact_for_a_nonlinear_game():
    w = {"a": 0.7, "b": -0.2, "c": 0.4}
    v = lambda S: np.exp(sum(w[p] for p in S)) + 0.3 * ("a" in S and "c" in S)
    phi = news.shapley(list(w), v)
    assert sum(phi.values()) == pytest.approx(v(frozenset(w)) - v(frozenset()), abs=1e-12)


def test_shapley_symmetric_players_share_equally():
    v = lambda S: float(len(S) == 2)
    phi = news.shapley(["x", "y"], v)
    assert phi["x"] == pytest.approx(0.5) and phi["y"] == pytest.approx(0.5)


def test_hyper_value_reads_both_macropy_spellings():
    from nowcast.state_space import _hyper_value

    assert _hyper_value({"lamda1": 0.3}, "lamda1") == 0.3
    assert _hyper_value({"lambda1": 0.4}, "lamda1") == 0.4
    assert _hyper_value({"soc": 1.2}, "soc") == 1.2


def _var_frame(n_months: int = 240, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2005-01-01", periods=n_months, freq="MS")
    x = np.zeros((n_months, 3))
    for t in range(1, n_months):
        x[t] = x[t - 1] * np.array([0.98, 0.9, 0.95]) + rng.normal(0, 1, 3)
    D = pd.DataFrame(100 + x, index=idx, columns=["g", "s", "u"])
    D.iloc[-2:, 0] = np.nan                       # ragged edge: GDP two months behind
    return D


def test_bvar_estimation_runs_uncached():
    from nowcast.state_space import _bvar_fit

    D = _var_frame()
    hyper0 = {"mn_mean": 1, "lamda1": 0.2, "lamda2": 0.5, "lamda3": 1.0, "lamda4": 1e5,
              "soc": 1.0, "dio": 1.0}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        P = _bvar_fit(D, D.index[-1], D.index[0], 2, None, hyper0)
    assert set(P["hyper"]) == {"lamda1", "soc", "dio"}
    assert all(np.isfinite(v) and v > 0 for v in P["hyper"].values())
    assert P["Tb"] == D.index[-3]
    assert np.isfinite(P["Sigma"]).all()


def test_bvar_compute_equals_evaluate_at_its_own_state(monkeypatch):
    from MIDAS.base import InformationSet
    from nowcast.state_space import MonthlyBVARNowcaster

    D = _var_frame()
    m = MonthlyBVARNowcaster(gdp_level="g", flash_levels=(), surveys=("s", "u"), sa_levels=(),
                             lags=2, est_start="2005-01-01", covid_from=None, cache_dir=None)
    monkeypatch.setattr(MonthlyBVARNowcaster, "_frame", lambda self, info: D)
    Q = D.index[-1]
    info = InformationSet(monthly=D, quarterly=pd.DataFrame({"y": [1.0]}, index=[D.index[-4]]),
                          target="y", origin=Q, target_period=Q)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        y = m._compute(info)[0]
        st = m.fit_state(info)
        assert m.evaluate_state(info, st) == y


def test_every_member_input_has_a_release_unit():
    from pipeline.config import metadata
    from pipeline.lib import models as modelset
    from data.targets import peru_gdp as tgt

    members = metadata.ADAPTIVE_MEMBERS["peru_gdp"]
    specs = {m: metadata.MODELS["peru_gdp"][m] for m in members}
    built = modelset.build(specs)
    for m, obj in built.items():
        missing = news.model_inputs(obj, specs[m][1]) - set(tgt.NEWS_UNITS)
        assert not missing, (m, sorted(missing))
