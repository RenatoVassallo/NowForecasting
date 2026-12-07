"""Exact news decomposition of the live nowcast path, model by model.

For two consecutive origins o0 < o1 of the live sweep (``release_cycle.live_grid``)
and a model m with parameters theta_t estimated at origin t, the move splits as

    f(theta1, I1) - f(theta0, I0)
        = sum over releases r in (o0, o1] of  news_r          (parameters fixed at theta0)
        + [f(theta0, I1) - f(theta0, H)]                       "other" (inputs outside the units)
        + [f(theta1, I1) - f(theta0, I1)]                      re-estimation

where H is I0 with every release unit's columns replaced by their values at o1.
Releases enter in calendar order (the engine's own masking at each day in
(o0, o1]); units released on the same day share that day's step by the exact
Shapley value. The sum is exact by construction (a telescoping sum), for any
model, linear or not: no linearization residual. For a linear-Gaussian model
with fixed parameters and one release per day this is the Banbura-Modugno news;
with real-time seasonal adjustment it also carries the release's revision of the
series' seasonal factors, which is part of what the new number tells the model.

Model protocol: ``fit_state(info)`` / ``evaluate_state(info, state)`` when the
model has them (``nowcast.state_space`` level models), else the fitted model is
the state and ``nowcast(info).mean`` the evaluation (the bridges re-estimate in
``fit``).

The headline (equal-weight mean of finite members) decomposes as the mean of
the members' parts; if the set of finite members changes between the two
origins, the difference goes to a ``(membership)`` term.
"""

from __future__ import annotations

import copy
import itertools
import math
import warnings

import numpy as np
import pandas as pd

from MIDAS.backtest import RealtimeEngine
from MIDAS.base import InformationSet

from . import release_cycle as rcyc

REEST, OTHER, MEMBERSHIP = "(re-estimation)", "(other)", "(membership)"


# --------------------------------------------------------------------------- #
# model protocol
# --------------------------------------------------------------------------- #
def fit_state(model, info: InformationSet):
    if hasattr(model, "fit_state"):
        return model.fit_state(info)
    m = copy.deepcopy(model)
    m.fit(info)
    return m


def evaluate(model, info: InformationSet, state) -> float:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if hasattr(model, "evaluate_state"):
            return float(model.evaluate_state(info, state))
        return float(state.nowcast(info).mean)


def model_inputs(model, kwargs: dict | None = None) -> set:
    """Panel columns a model reads: ``inputs()`` or its string / list kwargs."""
    if hasattr(model, "inputs"):
        return set(model.inputs())
    cols = set()
    for v in (kwargs or {}).values():
        cols |= {v} if isinstance(v, str) else set(v) if isinstance(v, (list, tuple)) else set()
    return cols


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def shapley(players: list, v) -> dict:
    """Exact Shapley values of the game ``v(frozenset) -> float``."""
    n = len(players)
    if n == 0:
        return {}
    vals = {}
    for k in range(n + 1):
        for S in itertools.combinations(players, k):
            vals[frozenset(S)] = v(frozenset(S))
    phi = {p: 0.0 for p in players}
    for p in players:
        rest = [q for q in players if q != p]
        for k in range(n):
            w = math.factorial(k) * math.factorial(n - k - 1) / math.factorial(n)
            for S in itertools.combinations(rest, k):
                S = frozenset(S)
                phi[p] += w * (vals[S | {p}] - vals[S])
    return phi


def _with_monthly(info: InformationSet, monthly: pd.DataFrame, quarterly=None) -> InformationSet:
    return InformationSet(monthly=monthly, quarterly=info.quarterly if quarterly is None else quarterly,
                          target=info.target, origin=info.origin,
                          target_period=info.target_period, metadata=info.metadata)


def _changed(a: pd.DataFrame, b: pd.DataFrame, cols) -> dict:
    """{column: newest month whose value differs between a and b} over ``cols``."""
    out = {}
    for c in cols:
        x, y = a[c], b[c]
        diff = ~((x == y) | (x.isna() & y.isna()))
        if diff.any():
            out[c] = diff[diff].index.max()
    return out


def _count(info) -> int:
    return int(info.monthly.notna().to_numpy().sum() + info.quarterly.notna().to_numpy().sum())


def headline_members(values: dict, outlier_pp: float | None = None) -> list:
    """Members inside the headline at one origin: finite, not left out by the
    combine's outlier rule (``release_cycle.outlier_members``); in ``values`` order."""
    out = set(rcyc.outlier_members(values, outlier_pp))
    return [m for m, v in values.items() if np.isfinite(v) and m not in out]


# --------------------------------------------------------------------------- #
# the decomposition
# --------------------------------------------------------------------------- #
def live_news(panel, spec, models: dict, members: list, units: dict, *,
              specs: dict | None = None, step_days: int = 7, days_before: int = 120,
              min_train: int = 20, today=None, live: pd.DataFrame | None = None,
              headline: str = "Ensemble", calendar_days=None,
              outlier_pp: float | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """News of every move of the live path, by member and for the headline.

    ``units``: column -> (unit, group) (``targets.<t>.NEWS_UNITS``); every input
    of every member must be covered. ``live``: the live rows of the nowcast job
    (model, origin_date, y_hat), used to check that the fixed-parameter
    evaluation reproduces the published member values and to decide which
    members are finite at each origin. ``outlier_pp``: the headline's outlier
    rule (``rcyc.outlier_members``); a member it leaves out at either end of a
    move is out of the headline's parts there, like a non-finite one, and the
    change of membership goes to the MEMBERSHIP row.

    Returns (news, checks). ``news`` rows: from, to, model, unit, group,
    release_date, period, value. ``checks`` rows: from, to, model, f00, f11,
    f01, live0, live1, recon_error (sum of parts minus the move).
    """

    p2, Q, pub, _, origins = rcyc.live_grid(panel, spec, step_days=step_days,
                                            days_before=days_before, today=today,
                                            calendar_days=calendar_days)
    engine = RealtimeEngine(p2)
    target = spec.target
    infos = {}
    for o in origins:
        info = engine.information_set(o, target, target_period=Q)
        if info.observed_quarters().size >= min_train:
            infos[o] = info
    origins = list(infos)
    unit_of = {c: u for c, (u, _) in units.items()}
    group_of = {u: g for _, (u, g) in units.items()}
    cols_of_unit = {}
    for c, u in unit_of.items():
        cols_of_unit.setdefault(u, []).append(c)
    inputs = {m: model_inputs(models[m], (specs or {}).get(m)) for m in members}
    for m, cs in inputs.items():
        orphans = sorted(cs - set(unit_of))
        if orphans:
            raise ValueError(f"{m}: inputs without a release unit in NEWS_UNITS: {orphans}")
    all_cols = sorted(set(unit_of) & set(p2.monthly.columns))

    # live values: which members are finite where, and the published numbers
    lv = {}
    if live is not None and len(live):
        L = live[live["model"].isin(members)]
        lv = {(pd.Timestamp(o), m): float(y) for o, m, y in zip(L.origin_date, L.model, L.y_hat)}

    rows, checks = [], []
    states, last_count = {}, None
    prev = grid_prev = None
    for o in origins:
        info = infos[o]
        cnt = _count(info)
        if cnt == last_count:
            grid_prev = o
            continue                                   # no new information: no move
        last_count = cnt
        st = {}
        for m in members:
            try:
                st[m] = fit_state(models[m], info)
            except Exception:
                st[m] = None
        states[o] = st
        if prev is None:
            prev = grid_prev = o
            continue
        # the move is reported from the previous GRID origin (the path's own step):
        # between the last change and it nothing was released, so the values agree
        o0, o1, lab0 = prev, o, grid_prev
        I0, I1 = infos[o0], infos[o1]
        # the releases of (o0, o1], day by day, under the engine's own masking
        events, before = [], I0.monthly
        for d in pd.date_range(o0 + pd.Timedelta(days=1), o1, freq="D"):
            Md = engine.information_set(d, target, target_period=Q).monthly
            ch = _changed(before, Md, all_cols)
            if ch:
                us = sorted({unit_of[c] for c in ch})
                per = {u: max(ch[c] for c in ch if unit_of[c] == u) for u in us}
                events.append((d, us, per, Md))
                before = Md
        moves = {}
        for m in members:
            s0, s1 = states[o0].get(m), states[o1].get(m)
            if s0 is None or s1 is None:
                continue
            mod = models[m]
            f00, f11, f01 = evaluate(mod, I0, s0), evaluate(mod, I1, s1), evaluate(mod, I1, s0)
            H = I0.monthly.copy()
            parts = []
            for d, us, per, Md in events:
                mine = [u for u in us if set(cols_of_unit[u]) & inputs[m]]
                if mine:
                    def v(S, H=H, Md=Md):
                        X = H.copy()
                        for u in S:
                            cs = [c for c in cols_of_unit[u] if c in X.columns]
                            X[cs] = Md[cs]
                        return evaluate(mod, _with_monthly(I0, X), s0)
                    for u, val in shapley(mine, v).items():
                        parts.append({"unit": u, "group": group_of[u], "release_date": d,
                                      "period": per[u], "value": val})
                for u in us:
                    cs = [c for c in cols_of_unit[u] if c in H.columns]
                    H[cs] = Md[cs]
            fH = evaluate(mod, _with_monthly(I0, H), s0)
            parts.append({"unit": OTHER, "group": OTHER, "release_date": pd.NaT, "period": pd.NaT,
                          "value": f01 - fH})
            parts.append({"unit": REEST, "group": REEST, "release_date": pd.NaT, "period": pd.NaT,
                          "value": f11 - f01})
            recon = sum(p["value"] for p in parts) - (f11 - f00)
            checks.append({"from": lab0, "to": o1, "model": m, "f00": f00, "f11": f11, "f01": f01,
                           "live0": lv.get((o0, m), np.nan), "live1": lv.get((o1, m), np.nan),
                           "recon_error": recon})
            rows += [{"from": lab0, "to": o1, "model": m, **p} for p in parts]
            moves[m] = (f00, f11)
        # headline: mean of the finite, non-outlier members at each end
        v0 = {m: lv.get((o0, m), moves.get(m, (np.nan,))[0]) for m in members}
        v1 = {m: lv.get((o1, m), moves.get(m, (np.nan, np.nan))[1]) for m in members}
        fin0, fin1 = headline_members(v0, outlier_pp), headline_members(v1, outlier_pp)
        if fin1 and fin0:
            e0 = np.mean([lv.get((o0, m), moves.get(m, (np.nan,))[0]) for m in fin0])
            e1 = np.mean([lv.get((o1, m), moves.get(m, (np.nan, np.nan))[1]) for m in fin1])
            both = [m for m in fin1 if m in fin0 and m in moves]
            k = len(fin1)
            agg = {}
            for r in rows:
                if r["from"] == lab0 and r["to"] == o1 and r["model"] in both:
                    key = (r["unit"], r["group"], r["release_date"], r["period"])
                    agg[key] = agg.get(key, 0.0) + r["value"] / k
            tot = sum(agg.values())
            for (u, g, d, per), val in agg.items():
                rows.append({"from": lab0, "to": o1, "model": headline, "unit": u, "group": g,
                             "release_date": d, "period": per, "value": val})
            memb = (e1 - e0) - tot
            if set(fin0) != set(fin1) or set(both) != set(fin1) or abs(memb) > 1e-9:
                rows.append({"from": lab0, "to": o1, "model": headline, "unit": MEMBERSHIP,
                             "group": MEMBERSHIP, "release_date": pd.NaT, "period": pd.NaT,
                             "value": memb})
            checks.append({"from": lab0, "to": o1, "model": headline, "f00": e0, "f11": e1,
                           "f01": np.nan, "live0": np.nan, "live1": np.nan,
                           "recon_error": (tot + (memb if abs(memb) > 1e-9 else 0.0)) - (e1 - e0)})
        prev = grid_prev = o
    news = pd.DataFrame(rows, columns=["from", "to", "model", "unit", "group", "release_date",
                                       "period", "value"])
    if len(news):
        # a single release unit can enter twice in one move (two releases): merge by date
        news = (news.groupby(["from", "to", "model", "unit", "group", "release_date", "period"],
                             dropna=False, sort=False)["value"].sum().reset_index())
    news.insert(0, "ref_quarter", Q)
    news.insert(0, "target", target)
    return news, pd.DataFrame(checks)


__all__ = ["live_news", "headline_members", "shapley", "fit_state", "evaluate", "model_inputs",
           "REEST", "OTHER", "MEMBERSHIP"]
