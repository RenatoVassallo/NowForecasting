"""Project-local h = 0 nowcasters built on the monthly GDP identity (Peru).

Both classes implement the MIDAS ``BaseNowcaster`` contract, so the release-cycle
harness (``nowcast.release_cycle.run_horse_race`` / ``live_path``) drives them like
any packaged model. They live HERE rather than in MIDAS because MIDAS is an
external wheel: a later upstream release can absorb them.

The identity they exploit: Peru's quarterly YoY GDP (``g_pbiq``) is, up to SA and
chain-linking noise (RMSE 0.08pp since 2010 ex-COVID), the mean of the three
monthly YoY rates of the monthly GDP index (``g_pbim_yoy``). The nowcast problem
is therefore forecasting the missing months of ``g_pbim_yoy`` and averaging.

* :class:`MonthlyYoYARNowcaster` ("M-AR", benchmark B2): an AR(p) on
  ``g_pbim_yoy`` (p by BIC on a common sample, expanding window), iterated to the
  end of the target quarter. It is the "identity, no indicators" bar.
* :class:`FlashBridgeNowcaster` ("Bridge (INEI flash)", Q1): for each missing
  month of the path, a monthly bridge ``y_t = c + phi(L) y_{t-1} + b' x_t`` on the
  YoY of the timely INEI flash indicators when the month's flash is released,
  else the M-AR step. Released monthly GDP always wins.

Why not MIDAS ``MonthlyARNowcaster(monthly_gdp="g_pbim_yoy")``: its transform is
right for this target once the column is set (mean of monthly YoY = quarterly
YoY), but its order is FIXED (default 2, no information criterion) and it has no
estimation-exclusion window, so the COVID months (-40% then +50% YoY) enter the
OLS with full leverage. Both are needed here; the iteration logic is the same.

COVID: by default the months 2020-03..2021-12 are EXCLUDED from estimation (any
regression row whose left-hand side or any regressor date falls inside the
window is dropped). They are still used as data when they are the most recent
lags at an origin. This departs from the quarterly ladder convention (COVID kept
in estimation); pass ``exclude=None`` to keep them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations
from typing import Sequence

import numpy as np
import pandas as pd

from MIDAS.base import BaseNowcaster, InformationSet, NowcastResult

COVID_WINDOW: tuple[str, str] = ("2020-03", "2021-12")


# =========================================================================== #
# helpers
# =========================================================================== #
def quarter_months(target_period) -> list[pd.Timestamp]:
    """The three month-start stamps of the quarter containing ``target_period``."""

    q = pd.Period(pd.Timestamp(target_period), freq="Q")
    m0 = q.asfreq("M", how="start")
    return [(m0 + k).to_timestamp() for k in range(3)]


def _in_window(index: pd.DatetimeIndex, window: tuple[str, str] | None) -> np.ndarray:
    if window is None:
        return np.zeros(len(index), dtype=bool)
    p = index.to_period("M")
    return np.asarray((p >= pd.Period(window[0], "M")) & (p <= pd.Period(window[1], "M")))


def _contiguous(series: pd.Series) -> pd.Series:
    """``series`` on a gap-free month-start index from its first to last valid value."""

    s = series.dropna()
    if s.empty:
        return s
    idx = pd.date_range(s.index[0], s.index[-1], freq="MS")
    return series.reindex(idx)


def _lag_frame(y: pd.Series, p: int, window) -> pd.DataFrame:
    """[y_t, y_{t-1}, ..., y_{t-p}] with window-touching cells blanked (so rows drop)."""

    y = y.where(~_in_window(y.index, window))
    cols = {"y": y}
    for k in range(1, p + 1):
        cols[f"l{k}"] = y.shift(k)
    return pd.DataFrame(cols)


def _ols(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return beta


def _is_stationary(ar: np.ndarray, tol: float = 0.999) -> bool:
    p = len(ar)
    if p == 0:
        return True
    comp = np.zeros((p, p))
    comp[0, :] = ar
    if p > 1:
        comp[1:, :-1] = np.eye(p - 1)
    return float(np.max(np.abs(np.linalg.eigvals(comp)))) < tol


def fit_monthly_ar(y: pd.Series, *, pmax: int = 12, order: int | str = "bic",
                   exclude: tuple[str, str] | None = COVID_WINDOW,
                   min_obs: int = 60) -> tuple[np.ndarray, int] | None:
    """OLS AR(p) on a monthly series, p by BIC over 1..pmax on a COMMON sample.

    Every candidate order is scored on the rows valid for ``pmax`` lags, so a
    larger p cannot win by dropping early observations. The chosen order is then
    re-estimated on all rows valid for it and stepped down until the companion
    matrix is stationary (an explosive AR makes the iteration diverge). Returns
    ``(beta = [c, phi_1..phi_p], p)`` or ``None`` with too little history.
    """

    y = _contiguous(y)
    if y.notna().sum() < min_obs:
        return None
    if order == "bic":
        F = _lag_frame(y, pmax, exclude).dropna()
        if len(F) < max(min_obs, pmax + 5):
            return None
        best, best_bic = 1, np.inf
        n = len(F)
        for p in range(1, pmax + 1):
            X = np.column_stack([np.ones(n)] + [F[f"l{k}"].to_numpy() for k in range(1, p + 1)])
            b = _ols(X, F["y"].to_numpy())
            ssr = float(np.sum((F["y"].to_numpy() - X @ b) ** 2))
            bic = n * np.log(ssr / n + 1e-12) + (p + 1) * np.log(n)
            if bic < best_bic:
                best, best_bic = p, bic
        p = best
    else:
        p = int(order)
    while p >= 1:
        F = _lag_frame(y, p, exclude).dropna()
        if len(F) < min_obs:
            return None
        X = np.column_stack([np.ones(len(F))] + [F[f"l{k}"].to_numpy() for k in range(1, p + 1)])
        beta = _ols(X, F["y"].to_numpy())
        if _is_stationary(beta[1:]):
            return beta, p
        p -= 1
    return None


def _ar_step(path: pd.Series, t: pd.Timestamp, beta: np.ndarray, p: int) -> float:
    lags = [path.get(t - pd.DateOffset(months=k), np.nan) for k in range(1, p + 1)]
    if not np.all(np.isfinite(lags)):
        return np.nan
    return float(beta[0] + np.dot(beta[1:], lags))


# =========================================================================== #
# B2: M-AR on monthly GDP YoY
# =========================================================================== #
@dataclass
class MonthlyYoYARNowcaster(BaseNowcaster):
    """AR(p) on monthly GDP YoY, iterated to quarter end, averaged (BoE "M-AR").

    ``monthly_gdp`` must be on the TARGET's transform: for ``g_pbiq`` (quarterly
    YoY) that is ``g_pbim_yoy`` (monthly YoY), whose quarterly mean reproduces the
    target. Released months of the target quarter are used as they are.
    """

    monthly_gdp: str = "g_pbim_yoy"
    pmax: int = 12
    order: int | str = "bic"
    exclude: tuple[str, str] | None = COVID_WINDOW
    min_obs: int = 60
    _name: str = "M-AR"

    def fit(self, info: InformationSet) -> "MonthlyYoYARNowcaster":
        fitted = fit_monthly_ar(info.monthly[self.monthly_gdp], pmax=self.pmax,
                                order=self.order, exclude=self.exclude, min_obs=self.min_obs)
        self._beta, self._p = (None, 0) if fitted is None else fitted
        return self

    def extend(self, released: pd.Series, until: pd.Timestamp) -> pd.Series:
        """Released path extended by the AR recursion up to ``until``."""

        path = _contiguous(released)
        if path.dropna().empty or self._beta is None:
            return path
        last = released.dropna().index[-1]
        end = max(path.index[-1], pd.Timestamp(until))
        path = path.reindex(pd.date_range(path.index[0], end, freq="MS"))
        for t in path.index[path.index > last]:
            path[t] = _ar_step(path, t, self._beta, self._p)
        return path

    def nowcast(self, info: InformationSet) -> NowcastResult:
        months = quarter_months(info.target_period)
        released = info.monthly[self.monthly_gdp].dropna()
        if released.empty or self._beta is None:
            return NowcastResult(mean=float("nan"), model=self.name)
        path = self.extend(released, months[-1])
        vals = [path.get(m, np.nan) for m in months]
        if not np.all(np.isfinite(vals)):
            return NowcastResult(mean=float("nan"), model=self.name)
        return NowcastResult(mean=float(np.mean(vals)), model=self.name,
                             extra={"order": self._p, "months": dict(zip(months, vals))})


# =========================================================================== #
# Q1: bottom-up bridge on the INEI flash indicators
# =========================================================================== #
@dataclass
class FlashBridgeNowcaster(BaseNowcaster):
    """Monthly bridge of monthly GDP YoY on timely flash indicators + M-AR fallback.

    Estimation (expanding window, COVID rows excluded by default), one OLS per
    non-empty subset ``S`` of ``flash``::

        y_t = c + sum_{k=1..gdp_lags} phi_k y_{t-k} + sum_{j in S} b_j x_{j,t} + e_t

    so a month whose flash is only partly released still uses what is released.
    Nowcast, month by month from the first unreleased month of monthly GDP to the
    end of the target quarter: released monthly GDP if any; else the bridge for
    the subset of flash indicators released for that month (lags taken from the
    path, i.e. released or already filled months); else one M-AR step from the
    path. The three months of the target quarter are averaged.

    With no flash month beyond the last released monthly GDP month the model
    returns exactly the M-AR nowcast (same AR coefficients), so any difference to
    M-AR is the value of the flash data. If a ``flash`` COLUMN is absent from the
    panel (the INEI store failed to load) the nowcast is NaN, not M-AR in
    disguise; unreleased VALUES are the normal ragged edge and fall back to M-AR.

    ``intercept_correction = k > 0`` (default 0, off) adds the mean of the
    equation's last ``k`` in-sample residuals to every bridge step: a
    Clements-Hendry intercept correction against a recent level shift in the
    flash-to-GDP relation. Research option, not the evaluated default.
    """

    monthly_gdp: str = "g_pbim_yoy"
    flash: Sequence[str] = ()
    gdp_lags: int = 1
    pmax: int = 12
    exclude: tuple[str, str] | None = COVID_WINDOW
    min_obs: int = 60
    intercept_correction: int = 0
    _name: str = "Bridge (INEI flash)"
    _eqs: dict = field(default_factory=dict, init=False, repr=False)

    def fit(self, info: InformationSet) -> "FlashBridgeNowcaster":
        self._ar = MonthlyYoYARNowcaster(monthly_gdp=self.monthly_gdp, pmax=self.pmax,
                                         exclude=self.exclude, min_obs=self.min_obs).fit(info)
        y = _contiguous(info.monthly[self.monthly_gdp])
        self._eqs = {}
        if y.dropna().empty:
            return self
        flash = [c for c in self.flash if c in info.monthly.columns]
        lagf = _lag_frame(y, self.gdp_lags, self.exclude)
        X_all = info.monthly[flash].reindex(lagf.index)
        X_all[_in_window(X_all.index, self.exclude)] = np.nan
        for k in range(len(flash), 0, -1):
            for S in combinations(flash, k):
                D = pd.concat([lagf, X_all[list(S)]], axis=1).dropna()
                if len(D) < self.min_obs:
                    continue
                cols = [f"l{j}" for j in range(1, self.gdp_lags + 1)] + list(S)
                X = np.column_stack([np.ones(len(D))] + [D[c].to_numpy() for c in cols])
                beta = _ols(X, D["y"].to_numpy())
                resid = D["y"].to_numpy() - X @ beta
                k_ic = int(self.intercept_correction)
                self._eqs[S] = {"beta": beta, "n": len(D),
                                "rmse": float(np.sqrt(np.mean(resid ** 2))),
                                "ic": float(np.mean(resid[-k_ic:])) if k_ic > 0 else 0.0}
        return self

    def _bridge_step(self, path: pd.Series, t: pd.Timestamp, x: dict) -> float:
        S = tuple(c for c in self.flash if np.isfinite(x.get(c, np.nan)))
        eq = self._eqs.get(S)
        if not S or eq is None:
            return np.nan
        lags = [path.get(t - pd.DateOffset(months=k), np.nan) for k in range(1, self.gdp_lags + 1)]
        if not np.all(np.isfinite(lags)):
            return np.nan
        return float(eq["beta"][0] + eq["ic"] + np.dot(eq["beta"][1:], lags + [x[c] for c in S]))

    def nowcast(self, info: InformationSet) -> NowcastResult:
        months = quarter_months(info.target_period)
        absent = [c for c in self.flash if c not in info.monthly.columns]
        if absent:          # the flash block failed to load: no value, never a silent M-AR
            return NowcastResult(mean=float("nan"), model=self.name,
                                 extra={"absent_flash": absent})
        released = info.monthly[self.monthly_gdp].dropna()
        if released.empty or self._ar._beta is None:
            return NowcastResult(mean=float("nan"), model=self.name)
        last = released.index[-1]
        path = _contiguous(released)
        path = path.reindex(pd.date_range(path.index[0], max(last, months[-1]), freq="MS"))
        flash = [c for c in self.flash if c in info.monthly.columns]
        source = {}
        for t in path.index[path.index > last]:
            x = {c: info.monthly[c].get(t, np.nan) for c in flash}
            v = self._bridge_step(path, t, x)
            if np.isfinite(v):
                source[t] = "flash"
            else:
                v = _ar_step(path, t, self._ar._beta, self._ar._p)
                source[t] = "ar"
            path[t] = v
        vals = [path.get(m, np.nan) for m in months]
        if not np.all(np.isfinite(vals)):
            return NowcastResult(mean=float("nan"), model=self.name)
        src = {m: source.get(m, "actual") for m in months}
        return NowcastResult(mean=float(np.mean(vals)), model=self.name,
                             extra={"months": dict(zip(months, vals)), "source": src,
                                    "n_flash_months": sum(v == "flash" for v in src.values())})


# =========================================================================== #
# Sectoral variant: primary GDP by M-AR, non-primary GDP by the flash bridge
# =========================================================================== #
# Fixed 2007-base weights of primary / non-primary in the monthly GDP index
# (PN01770AM = w_p PN01771AM + w_n PN01772AM; exact to 1e-14 on the raw levels).
PERU_SECTOR_WEIGHTS: tuple[float, float] = (0.25394061, 0.74605939)


def _log_yoy(level: pd.Series) -> pd.Series:
    s = pd.to_numeric(level, errors="coerce").where(lambda v: v > 0)
    return 100.0 * (np.log(s) - np.log(s.shift(12)))


@dataclass
class SectoralFlashBridgeNowcaster(BaseNowcaster):
    """Bottom-up flash bridge: non-primary GDP from the flash, primary GDP by AR.

    Panel inputs (all masked by their own release lags): the SA LEVELS of
    primary and non-primary monthly GDP (``primary_level`` / ``nonprimary_level``,
    51-day lag like total GDP), the flash columns, and total ``monthly_gdp``
    (YoY). Per unreleased month of the path: non-primary YoY from a
    :class:`FlashBridgeNowcaster` on non-primary YoY (flash if released, else
    its M-AR step); primary YoY from a :class:`MonthlyYoYARNowcaster` (no timely
    primary indicator exists in the panel: mining is absent from the flash).
    The total is the share-weighted aggregate with LAGGED level shares
    ``s_t = w_p P_{t-12} / (w_p P_{t-12} + w_n N_{t-12})``::

        total_t = 100 log(1 + s_t (exp(g_p/100) - 1) + (1 - s_t)(exp(g_n/100) - 1))

    Released total monthly GDP always wins (components and total share the
    same release). The aggregate reproduces ``g_pbim_yoy`` with RMSE 0.15pp
    per month and 0.13pp per quarter (2010+ ex-COVID, unbiased): SA of the
    total is not the weighted sum of SA components.
    """

    monthly_gdp: str = "g_pbim_yoy"
    primary_level: str = "pbim_prim_sa"
    nonprimary_level: str = "pbim_noprim_sa"
    weights: tuple[float, float] = PERU_SECTOR_WEIGHTS
    flash: Sequence[str] = ()
    primary_flash: Sequence[str] = ()       # research option: bridge primary GDP too
    gdp_lags: int = 1
    pmax: int = 12
    exclude: tuple[str, str] | None = COVID_WINDOW
    min_obs: int = 60
    _name: str = "Bridge (INEI flash, sectoral)"

    def _component_info(self, info: InformationSet) -> InformationSet:
        m = info.monthly
        cols = {"_p_yoy": _log_yoy(m[self.primary_level]),
                "_n_yoy": _log_yoy(m[self.nonprimary_level])}
        for c in [*self.flash, *self.primary_flash]:
            if c in m.columns:
                cols[c] = m[c]
        return InformationSet(monthly=pd.DataFrame(cols, index=m.index),
                              quarterly=info.quarterly, target=info.target,
                              origin=info.origin, target_period=info.target_period,
                              metadata=info.metadata)

    def fit(self, info: InformationSet) -> "SectoralFlashBridgeNowcaster":
        self._prim = self._nonp = None
        if any(c not in info.monthly.columns for c in (self.primary_level, self.nonprimary_level)):
            return self                       # nowcast reports NaN with the absent inputs
        ci = self._component_info(info)
        if self.primary_flash:
            self._prim = FlashBridgeNowcaster(monthly_gdp="_p_yoy", flash=list(self.primary_flash),
                                              gdp_lags=self.gdp_lags, pmax=self.pmax,
                                              exclude=self.exclude, min_obs=self.min_obs).fit(ci)
        else:
            self._prim = MonthlyYoYARNowcaster(monthly_gdp="_p_yoy", pmax=self.pmax,
                                               exclude=self.exclude, min_obs=self.min_obs).fit(ci)
        self._nonp = FlashBridgeNowcaster(monthly_gdp="_n_yoy", flash=list(self.flash),
                                          gdp_lags=self.gdp_lags, pmax=self.pmax,
                                          exclude=self.exclude, min_obs=self.min_obs).fit(ci)
        return self

    def nowcast(self, info: InformationSet) -> NowcastResult:
        months = quarter_months(info.target_period)
        nan = NowcastResult(mean=float("nan"), model=self.name)
        absent = [c for c in [*self.flash, *self.primary_flash, self.primary_level,
                              self.nonprimary_level] if c not in info.monthly.columns]
        if absent:
            return NowcastResult(mean=float("nan"), model=self.name,
                                 extra={"absent_inputs": absent})
        ci = self._component_info(info)
        rp, rn = self._prim.nowcast(ci), self._nonp.nowcast(ci)
        if not (np.isfinite(rp.mean) and np.isfinite(rn.mean)):
            return nan
        total = info.monthly[self.monthly_gdp]
        P, N = info.monthly[self.primary_level], info.monthly[self.nonprimary_level]
        wp, wn = self.weights
        vals, src, contrib = [], {}, {}
        for t in months:
            if np.isfinite(total.get(t, np.nan)):
                vals.append(float(total[t])); src[t] = "actual"
                continue
            t12 = t - pd.DateOffset(months=12)
            p12, n12 = P.get(t12, np.nan), N.get(t12, np.nan)
            if not (np.isfinite(p12) and np.isfinite(n12)):
                return nan
            sh = wp * p12 / (wp * p12 + wn * n12)
            gp, gn = rp.extra["months"][t], rn.extra["months"][t]
            cp, cn = sh * (np.exp(gp / 100) - 1), (1 - sh) * (np.exp(gn / 100) - 1)
            vals.append(float(100 * np.log1p(cp + cn)))
            src[t] = ("nonprimary:" + rn.extra["source"].get(t, "actual") + "+primary:"
                      + (rp.extra["source"].get(t, "actual") if self.primary_flash else "ar"))
            contrib[t] = (round(100 * cp, 3), round(100 * cn, 3))
        return NowcastResult(mean=float(np.mean(vals)), model=self.name,
                             extra={"months": dict(zip(months, vals)), "source": src,
                                    "contrib_primary_nonprimary": contrib})


__all__ = ["COVID_WINDOW", "PERU_SECTOR_WEIGHTS", "quarter_months", "fit_monthly_ar",
           "MonthlyYoYARNowcaster", "FlashBridgeNowcaster", "SectoralFlashBridgeNowcaster"]
