"""Scoreboard-only Peru GDP challengers built on monthly LEVELS (owner decision 2026-12-04).

* :class:`DFMmmNowcaster` ("DFM (m/m)"): Banbura-Modugno mixed-frequency DFM on
  m/m growth of real-time seasonally adjusted hard data plus survey levels
  (statsmodels ``DynamicFactorMQ``, global + hard + soft blocks, COVID months
  masked in EM from 2021-07 origins). Research: ``notebooks/peru/nowcast/eval_dfm_mm.py``,
  docs/status/2026-12-04_new_models.md section 14.
* :class:`MonthlyBVARNowcaster` ("BVAR (monthly)"): VAR(13) in log levels with a
  conjugate Normal-inverse-Wishart prior, GLP marginal-likelihood hyperparameters,
  Lenza-Primiceri COVID scaling from 2020-03, exact Gaussian conditional
  forecast of the ragged edge at posterior-mean parameters (MacroPy 0.1.11).
  Research: ``notebooks/peru/nowcast/eval_bvar.py``, docs/status/2026-12-04_bvar_monthly.md.
* :class:`LevelCarryNowcaster` ("Level carry"): unreleased months of SA monthly
  GDP grow at the median m/m of the last 60 released months (memory-family
  reference: what the level identity alone delivers).

All three map monthly to quarterly the same way: Peru quarterly GDP is the
average of the monthly levels, so the nowcast is 100 log(mean L_Q / mean L_{Q-4})
with the unreleased months of L_Q model output and L_{Q-4} released.

Shared machinery (:class:`_LevelChallenger`):

* REAL-TIME seasonal adjustment: the panel carries NSA levels; at every origin
  the model runs X13 (``core.preprocess._seasonally_adjust_series`` with MacroPy's
  bundled x13as, the project's own SA call) on the values released by then. On
  the full sample it reproduces the cached project SA (``monthly_sa_spec3``)
  exactly. Series SA at source (US IP) and survey indices are used as they are.
* Absent inputs: NaN with ``extra["absent_inputs"]`` (the panel block is fail-open).
* Plausibility guard: a non-finite nowcast, or one outside [min, max] of the
  released quarterly target widened by ``guard_pp`` (10pp), is NaN with
  ``extra["implausible"]`` and a warning (the DFM produced inf / -159 in 2020).
* Deterministic disk cache under ``output/cache/challengers/<model>/``: the key
  hashes the code version, model name and spec, target, target quarter, origin,
  and the values of every column the model reads (monthly inputs and the
  released quarterly target), so any data revision misses. ``cache_dir=None`` or
  ``NOWCAST_CHALLENGER_CACHE=off`` disables it.

``fit`` is lazy (it records nothing): all work happens in ``nowcast`` so a cache
hit skips the estimation entirely.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import warnings
from collections import OrderedDict
from dataclasses import dataclass, field, fields
from functools import lru_cache
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

from MIDAS.base import BaseNowcaster, InformationSet, NowcastResult

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CACHE = REPO_ROOT / "output" / "cache" / "challengers"
CODE_VERSION = "state_space/2026-12-04.1"   # bump when the numerics change: invalidates the cache


# =========================================================================== #
# real-time seasonal adjustment
# =========================================================================== #
@lru_cache(maxsize=1)
def _x13_binary():
    from core import preprocess as pp
    return pp.locate_x13_binary()


_SA_MEMO: "OrderedDict[tuple, pd.Series | None]" = OrderedDict()


def realtime_sa(s: pd.Series, min_obs: int = 36) -> pd.Series | None:
    """X13 SA of the released span of ``s`` (first to last valid value).

    The project's SA call (``core.preprocess._seasonally_adjust_series``), so on
    the full sample it reproduces ``input/peru/monthly_sa_spec3.parquet`` exactly.
    None if X13 cannot run (fewer than ``min_obs`` values, interior gaps,
    non-positive values, or an X13 failure). Memoized on the values.
    """

    v = pd.to_numeric(s, errors="coerce").astype(float)
    first, last = v.first_valid_index(), v.last_valid_index()
    if first is None:
        return None
    w = v.loc[first:last]
    if w.isna().any() or len(w) < min_obs or (w <= 0).any():
        return None
    key = (str(s.name), str(first), str(last), hashlib.sha1(w.to_numpy().tobytes()).hexdigest())
    if key in _SA_MEMO:
        _SA_MEMO.move_to_end(key)
        return _SA_MEMO[key]
    from core import preprocess as pp
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            out = pp._seasonally_adjust_series(w, freq="M", x13_path=_x13_binary())
        out = out.astype(float)
    except Exception:
        out = None
    _SA_MEMO[key] = out
    if len(_SA_MEMO) > 4096:
        _SA_MEMO.popitem(last=False)
    return out


# =========================================================================== #
# monthly levels -> quarterly YoY
# =========================================================================== #
def quarter_yoy_from_mm(sig: pd.Series, level: pd.Series, Q):
    """Anchor at the last released level, chain the m/m path ``sig`` (pp, PeriodIndex),
    average the quarter, YoY against the released Q-4 levels. Returns (yoy, levels of Q)."""

    Lp = level.copy()
    Lp.index = pd.PeriodIndex(Lp.index, freq="M")
    a = Lp.last_valid_index()
    qm = [pd.Period(pd.Timestamp(Q), "M") - k for k in (2, 1, 0)]
    logL, path = np.log(Lp[a]), {}
    t = a + 1
    while t <= qm[-1]:
        logL = logL + sig[t] / 100.0
        path[t] = logL
        t += 1
    with np.errstate(over="ignore", invalid="ignore"):
        LQ = np.array([np.exp(path[t]) if t > a else Lp[t] for t in qm])
        L4 = np.array([Lp[t - 12] for t in qm])
        yoy = 100.0 * (np.log(LQ.mean()) - np.log(L4.mean()))
    return float(yoy), LQ


# =========================================================================== #
# shared base: absent inputs, guard, disk cache
# =========================================================================== #
def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_jsonable(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return float(x)
    if isinstance(x, (np.integer, int)) and not isinstance(x, bool):
        return int(x)
    if isinstance(x, (pd.Timestamp, pd.Period)):
        return str(x)
    return x


@dataclass
class _LevelChallenger(BaseNowcaster):
    cache_dir: str | None = "default"
    guard_pp: float = 10.0

    # subclass API
    def inputs(self) -> list[str]:                    # monthly panel columns read
        raise NotImplementedError

    def _compute(self, info: InformationSet) -> tuple[float, float | None, dict]:
        raise NotImplementedError

    # fixed-parameter API (news decomposition, nowcast/news.py). Subclasses that
    # estimate parameters split ``_compute`` into ``_fit_state`` + ``_evaluate``;
    # ``_compute(info) == _evaluate(info, _fit_state(info))`` exactly.
    def _fit_state(self, info: InformationSet):
        return None

    def _evaluate(self, info: InformationSet, state) -> tuple[float, float | None, dict]:
        return self._compute(info)

    def fit_state(self, info: InformationSet):
        """The estimated parameters at ``info`` (no cache, raises on absent inputs)."""
        absent = [c for c in self.inputs() if c not in info.monthly.columns]
        if absent:
            raise ValueError(f"{self.name}: absent inputs {absent}")
        return self._fit_state(info)

    def evaluate_state(self, info: InformationSet, state) -> float:
        """The raw nowcast from the data in ``info`` at FIXED parameters ``state``."""
        return float(self._evaluate(info, state)[0])

    # contract
    def fit(self, info: InformationSet):
        return self                                   # lazy: see nowcast

    def _spec(self) -> dict:
        return {f.name: _jsonable(getattr(self, f.name)) for f in fields(self)
                if f.name not in ("cache_dir", "_name")}

    def _cache_path(self, info: InformationSet) -> Path | None:
        root = self.cache_dir
        env = os.environ.get("NOWCAST_CHALLENGER_CACHE")
        if env is not None:
            root = None if env.lower() in ("off", "0", "none", "") else env
        if root is None:
            return None
        root = DEFAULT_CACHE if root == "default" else Path(root)
        h = hashlib.sha256()
        h.update(json.dumps({"code": CODE_VERSION, "cls": type(self).__name__, "name": self.name,
                             "spec": self._spec(), "target": info.target,
                             "target_period": str(pd.Timestamp(info.target_period)),
                             "origin": str(pd.Timestamp(info.origin))}, sort_keys=True).encode())
        m = info.monthly[self.inputs()]
        h.update(np.asarray(m.index.asi8).tobytes())
        h.update(np.ascontiguousarray(m.to_numpy(dtype=float)).tobytes())
        q = info.quarterly[info.target]
        h.update(np.asarray(q.index.asi8).tobytes())
        h.update(np.ascontiguousarray(q.to_numpy(dtype=float)).tobytes())
        slug = "".join(ch if ch.isalnum() else "_" for ch in self.name).strip("_")
        key = h.hexdigest()
        return Path(root) / slug / key[:2] / f"{key}.json"

    def _guard(self, info, mean, std, extra) -> NowcastResult:
        y = info.quarterly[info.target].dropna()
        lo, hi = (float(y.min()) - self.guard_pp, float(y.max()) + self.guard_pp) if len(y) else (-np.inf, np.inf)
        if not np.isfinite(mean) or not (lo <= mean <= hi):
            if np.isfinite(mean) or not extra.get("error"):
                warnings.warn(f"{self.name}: implausible nowcast {mean!r} for {pd.Timestamp(info.target_period).date()} "
                              f"at {pd.Timestamp(info.origin).date()} (bounds [{lo:.1f}, {hi:.1f}]); reported as NaN",
                              RuntimeWarning, stacklevel=2)
                extra = {**extra, "implausible": float(mean) if mean is not None else None,
                         "bounds": [lo, hi]}
            return NowcastResult(mean=float("nan"), model=self.name, extra=extra)
        return NowcastResult(mean=float(mean), std=None if std is None else float(std),
                             model=self.name, extra=extra)

    def nowcast(self, info: InformationSet) -> NowcastResult:
        absent = [c for c in self.inputs() if c not in info.monthly.columns]
        if absent:
            return NowcastResult(mean=float("nan"), model=self.name, extra={"absent_inputs": absent})
        path = self._cache_path(info)
        if path is not None and path.exists():
            rec = json.loads(path.read_text())
            extra = {**rec.get("extra", {}), "cache": "hit"}
            return self._guard(info, float(rec["mean_raw"]), rec.get("std"), extra)
        t0 = time.time()
        try:
            mean, std, extra = self._compute(info)
        except Exception as exc:                       # never cached: may be transient
            return self._guard(info, float("nan"), None, {"error": f"{type(exc).__name__}: {exc}"})
        extra = {**_jsonable(extra), "seconds": round(time.time() - t0, 3)}
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps({"mean": None if not np.isfinite(mean) else float(mean),
                                       "mean_raw": repr(float(mean)), "std": std, "extra": extra}))
            os.replace(tmp, path)
        return self._guard(info, float(mean), std, extra)


# =========================================================================== #
# Level carry
# =========================================================================== #
@dataclass
class LevelCarryNowcaster(_LevelChallenger):
    """Unreleased months grow at the median m/m of the last ``window`` released months."""

    level: str = "nsa_pbim"          # NSA monthly GDP level (real-time SA inside)
    window: int = 60
    _name: str = "Level carry"

    def inputs(self):
        return [self.level]

    def _compute(self, info):
        sa = realtime_sa(info.monthly[self.level].rename(self.level))
        if sa is None:
            raise ValueError("X13 could not run on the released monthly GDP")
        Lp = sa.dropna()
        Lp.index = pd.PeriodIndex(Lp.index, freq="M")
        drift = float((100 * np.log(Lp).diff()).iloc[-self.window:].median())
        sig = pd.Series(drift, index=pd.period_range(Lp.index[0], pd.Period(pd.Timestamp(info.target_period), "M"), freq="M"))
        yoy, LQ = quarter_yoy_from_mm(sig, sa, info.target_period)
        return yoy, None, {"drift_mm": drift, "levels_q": LQ}


# =========================================================================== #
# DFM (m/m)
# =========================================================================== #
@dataclass
class DFMmmNowcaster(_LevelChallenger):
    """Banbura-Modugno DFM: m/m of real-time SA hard data + survey levels (spec B)."""

    hard: Sequence[str] = ("nsa_pbim", "nsa_inei_elec", "nsa_inei_cem", "nsa_imp_bk", "nsa_imp_ins",
                           "nsa_imp_bc", "lvl_us_indpro", "nsa_fis_fbk")
    sa_at_source: Sequence[str] = ("lvl_us_indpro",)
    surveys: Sequence[str] = ("exp_sec3m", "exp_eco3m", "exp_act", "exp_ord", "exp_ven")
    gdp_level: str = "nsa_pbim"
    blocks: bool = True               # spec B: global + hard + soft factors; False = one global factor
    factor_order: int = 2
    est_start: str = "2004-01"
    covid_mask: tuple[str, str] | None = ("2020-03", "2021-06")
    covid_from: str = "2021-07-01"
    maxiter: int = 2000
    tolerance: float = 1e-6
    min_obs: int = 24
    _name: str = "DFM (m/m)"

    def inputs(self):
        return list(dict.fromkeys([*self.hard, *self.surveys]))

    def _frame(self, info):
        m = info.monthly
        cols, gdp_sa = {}, None
        for c in self.hard:
            if c in self.sa_at_source:
                lv = pd.to_numeric(m[c], errors="coerce").where(lambda s: s > 0)
                cols["d_" + c] = 100.0 * np.log(lv).diff()
            else:
                sa = realtime_sa(m[c].rename(c))
                cols["d_" + c] = (np.nan if sa is None else (100.0 * np.log(sa).diff()).reindex(m.index))
                if c == self.gdp_level:
                    gdp_sa = sa
        for c in self.surveys:
            cols[c] = m[c]
        X = pd.DataFrame(cols, index=m.index)
        return X, gdp_sa

    def _factor_spec(self, columns):
        if not self.blocks:
            return dict(factors=1, factor_orders=self.factor_order)
        return dict(factors={c: (["global", "hard"] if c.startswith("d_") else ["global", "soft"]) for c in columns},
                    factor_orders={"global": self.factor_order, "hard": self.factor_order,
                                   "soft": self.factor_order})

    def _model(self, D, active, std):
        from statsmodels.tsa.statespace.dynamic_factor_mq import DynamicFactorMQ
        return DynamicFactorMQ(D[active], idiosyncratic_ar1=True, standardize=std, **self._factor_spec(active))

    def _window(self, info):
        """(D, gdp_sa): the model's monthly frame from ``est_start`` to max(last data, Q)."""
        Q = pd.Timestamp(info.target_period)
        X, gdp_sa = self._frame(info)
        if gdp_sa is None:
            raise ValueError("X13 could not run on the released monthly GDP")
        last = max(X.dropna(how="all").index.max(), Q)
        D = X.loc[self.est_start:last].reindex(pd.date_range(self.est_start, last, freq="MS"))
        D.index = pd.PeriodIndex(D.index, freq="M")
        return D, gdp_sa

    def _fit_state(self, info, window=None):
        origin = pd.Timestamp(info.origin)
        D, _ = self._window(info) if window is None else window
        E = D.copy()
        active = [c for c in D.columns if E[c].notna().sum() >= self.min_obs]
        E = E[active]
        if self.covid_mask is not None and origin >= pd.Timestamp(self.covid_from):
            E.loc[pd.Period(self.covid_mask[0], "M"):pd.Period(self.covid_mask[1], "M")] = np.nan
        E = E.loc[:E.dropna(how="all").index.max()]
        std = (E.mean(), E.std())
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = self._model(E, active, std).fit(disp=False, maxiter=self.maxiter, tolerance=self.tolerance)
        nit = int(len(res.mle_retvals["llf"])) if hasattr(res, "mle_retvals") else -1
        return {"params": res.params, "std": std, "active": active, "em_iters": nit}

    def _evaluate(self, info, state, window=None):
        D, gdp_sa = self._window(info) if window is None else window
        std, active = state["std"], state["active"]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            sm = self._model(D, active, std).smooth(state["params"])
        g = "d_" + self.gdp_level
        j = list(sm.model.endog_names).index(g)
        sig = pd.Series(sm.smoother_results.smoothed_forecasts[j] * std[1][g] + std[0][g],
                        index=pd.PeriodIndex(sm.model._index, freq="M"))
        yoy, LQ = quarter_yoy_from_mm(sig, gdp_sa, pd.Timestamp(info.target_period))
        nit = state["em_iters"]
        return yoy, None, {"em_iters": nit, "converged": bool(0 < nit < self.maxiter),
                           "active": active, "levels_q": LQ}

    def _compute(self, info):
        w = self._window(info)
        return self._evaluate(info, self._fit_state(info, w), w)


# =========================================================================== #
# BVAR (monthly)
# =========================================================================== #
def _hyper_value(h: dict, k: str) -> float:
    """A selected hyperparameter under either MacroPy spelling (0.3 renamed lamda* to lambda*)."""
    return float(h[k] if k in h else h[k.replace("lamda", "lambda")])


def _bvar_fit(D: pd.DataFrame, origin, est_start, lags, covid_from, hyper0):
    """GLP marginal-likelihood hyperparameters + closed-form NIW posterior means (eval_bvar.fit)."""
    from MacroPy import BayesianVAR
    from MacroPy.priors import nw_conjugate_moments
    ok = D.loc[est_start:].notna().all(axis=1)
    Tb = ok[ok].index.max()
    E = D.loc[est_start:Tb]
    if E.isna().any().any():
        raise ValueError(f"interior gaps in the estimation sample: {E.columns[E.isna().any()].tolist()}")
    kw = {}
    if covid_from is not None and Tb >= pd.Timestamp(covid_from):
        kw = dict(covid_window=(pd.Timestamp(covid_from).strftime("%Y-%m"), Tb.strftime("%Y-%m")),
                  covid_mode="lenza-primiceri")
    hyper = dict(hyper0)
    rounds = 2 if kw else 1
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for _ in range(rounds):
            bv = BayesianVAR(E, lags=lags, constant=True, prior_type=2, prior_params=hyper,
                             post_draws=10, burnin=0.5, fhor=1, **kw)
            sel = bv.select_hyperparameters(select=("lamda1", "soc", "dio"), verbose=False)
            hyper = dict(bv.prior_params)
    n = bv.n_endo
    mom = nw_conjugate_moments(bv.yy, bv.XX, lags, n, bv.prior_params)
    Y, Xr = bv.yy_fit, bv.XX_fit
    iom = 1.0 / mom["omega_diag"]
    K = Xr.T @ Xr + np.diag(iom)
    rhs = Xr.T @ Y + mom["B0"] * iom[:, None]
    B = np.linalg.solve(K, rhs)
    S_T = mom["S0"] + Y.T @ Y + (mom["B0"] * iom[:, None]).T @ mom["B0"] - rhs.T @ B
    S_T = 0.5 * (S_T + S_T.T)
    nu_T = mom["nu0"] + Y.shape[0]
    Sigma = S_T / (nu_T - n - 1)
    A = [B[l * n:(l + 1) * n, :].T for l in range(lags)]
    return {"cols": list(D.columns), "n": n, "lags": lags, "A": A, "c": B[n * lags, :], "Sigma": Sigma,
            "hyper": {k: _hyper_value(hyper, k) for k in ("lamda1", "soc", "dio")}, "Tb": Tb,
            "ml_success": bool(sel["success"])}


def _path_moments(P, D, start, end):
    n, p = P["n"], P["lags"]
    hist = D.loc[:start, P["cols"]].iloc[-p:].to_numpy(float)
    if np.isnan(hist).any() or len(hist) < p:
        raise ValueError("history before the window is not complete")
    months = pd.date_range(start + pd.offsets.MonthBegin(1), end, freq="MS")
    H = len(months)
    buf = [r for r in hist]
    m = np.zeros((H, n))
    for h in range(H):
        x = P["c"].copy()
        for l in range(1, p + 1):
            x = x + P["A"][l - 1] @ buf[-l]
        m[h] = x
        buf.append(x)
    Psi = [np.eye(n)]
    for h in range(1, H):
        acc = np.zeros((n, n))
        for l in range(1, min(h, p) + 1):
            acc += P["A"][l - 1] @ Psi[h - l]
        Psi.append(acc)
    M = np.zeros((H * n, H * n))
    for h in range(H):
        for j in range(h + 1):
            M[h * n:(h + 1) * n, j * n:(j + 1) * n] = Psi[h - j]
    V = M @ np.kron(np.eye(H), P["Sigma"]) @ M.T
    obs = D.reindex(months)[P["cols"]].to_numpy(float).ravel()
    return months, m.ravel(), 0.5 * (V + V.T), obs


def _condition(mean, V, obs, O):
    if not O.any():
        return mean.copy(), V.copy()
    Voo = V[np.ix_(O, O)]
    G = np.linalg.solve(Voo, V[O, :]).T
    mu = mean + G @ (obs[O] - mean[O])
    C = V - G @ V[O, :]
    return mu, 0.5 * (C + C.T)


def _qyoy(xq, xb):
    lse = lambda x: np.log(np.mean(np.exp((np.asarray(x) - np.max(x)) / 100.0))) + np.max(x) / 100.0
    return 100.0 * (lse(xq) - lse(xb))


def _qgrad(xq):
    w = np.exp((np.asarray(xq) - np.max(xq)) / 100.0)
    return w / w.sum()


@dataclass
class MonthlyBVARNowcaster(_LevelChallenger):
    """VAR(13) in log levels, GLP hyperparameters, LP COVID scaling, conditional forecast."""

    gdp_level: str = "nsa_pbim"                                    # NSA -> real-time SA
    flash_levels: Sequence[str] = ("nsa_inei_elec", "nsa_inei_cem")  # NSA -> real-time SA
    surveys: Sequence[str] = ("exp_sec3m", "exp_eco3m", "exp_ven", "exp_ord")
    sa_levels: Sequence[str] = ("lvl_us_indpro", "lvl_tdi")        # SA at source / no seasonality
    lags: int = 13
    est_start: str = "2005-01-01"
    covid_from: str | None = "2020-03-01"
    lamda1: float = 0.2
    lamda2: float = 0.5
    lamda3: float = 1.0
    lamda4: float = 1e5
    soc: float = 1.0
    dio: float = 1.0
    _name: str = "BVAR (monthly)"

    def inputs(self):
        return [self.gdp_level, *self.flash_levels, *self.surveys, *self.sa_levels]

    def _frame(self, info):
        """Variables in the research order: GDP, flash, surveys, SA levels (100 log for levels)."""
        m = info.monthly
        cols = {}
        for c in [self.gdp_level, *self.flash_levels]:
            s = pd.to_numeric(m[c], errors="coerce").where(lambda v: v > 0).rename(c)
            sa = realtime_sa(s)
            if sa is None:
                raise ValueError(f"X13 could not run on {c}")
            cols[c] = (100.0 * np.log(sa)).reindex(m.index)
        for c in self.surveys:
            cols[c] = pd.to_numeric(m[c], errors="coerce")
        for c in self.sa_levels:
            cols[c] = 100.0 * np.log(pd.to_numeric(m[c], errors="coerce"))
        return pd.DataFrame(cols, index=m.index)

    def _fit_state(self, info, D=None):
        D = self._frame(info) if D is None else D
        hyper0 = {"mn_mean": 1, "lamda1": self.lamda1, "lamda2": self.lamda2, "lamda3": self.lamda3,
                  "lamda4": self.lamda4, "soc": self.soc, "dio": self.dio}
        return _bvar_fit(D, info.origin, pd.Timestamp(self.est_start), self.lags, self.covid_from, hyper0)

    def _compute(self, info):
        D = self._frame(info)
        return self._evaluate(info, self._fit_state(info, D), D)

    def _evaluate(self, info, P, D=None):
        Q = pd.Timestamp(info.target_period)
        D = self._frame(info) if D is None else D
        Tb = P["Tb"]
        end = max(Q, D.dropna(how="all").index.max())
        months, mean, V, obs = _path_moments(P, D, Tb, end)
        mu, C = _condition(mean, V, obs, np.isfinite(obs))
        n, j = P["n"], P["cols"].index(self.gdp_level)
        qm = [Q - pd.DateOffset(months=k) for k in (2, 1, 0)]
        xq, idx = [], []
        for mth in qm:
            if mth <= Tb:
                xq.append(float(D.loc[mth, self.gdp_level])); idx.append(None)
            else:
                k = months.get_loc(mth) * n + j
                xq.append(float(mu[k])); idx.append(k)
        xb = [float(D.loc[mth - pd.DateOffset(months=12), self.gdp_level]) for mth in qm]
        y = _qyoy(xq, xb)
        g = _qgrad(xq)
        kk = [(i, k) for i, k in enumerate(idx) if k is not None]
        var = sum(g[a] * g[b] * C[ka, kb] for a, ka in kk for b, kb in kk)
        return float(y), float(np.sqrt(max(var, 0.0))), {
            "months_yoy": [xq[i] - xb[i] for i in range(3)], "Tb": str(Tb.date()),
            "hyper": P["hyper"], "ml_success": P["ml_success"]}


__all__ = ["realtime_sa", "quarter_yoy_from_mm", "LevelCarryNowcaster", "DFMmmNowcaster",
           "MonthlyBVARNowcaster", "DEFAULT_CACHE", "CODE_VERSION"]
