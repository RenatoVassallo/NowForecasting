"""Draw-based fan for h = 0..H-1 from a quarterly BVAR anchored on the nowcast.

The model of the closed forecast lab (``docs/status/2026-12-04_forecast_var.md``,
"BVAR v1, recentred anchor"), as back-tested there:

- a quarterly VAR in a fixed recursive order (externals first, the target last),
  all in YoY %, estimated by MacroPy ``BayesianVAR`` (``prior_type=2``, Minnesota
  moments at MacroPy defaults; Lenza-Primiceri scaling once the sample reaches
  2020Q1);
- the h0 quarter is pinned per draw to ``anchor + e - median(pool)``, with ``e``
  resampled from the headline's real-time errors at today's information bin
  (the same pool the published nowcast bands use), so the fan starts at the
  published nowcast and as narrow as it is;
- every cell of the forecast window already observed at the origin is
  conditioned too (a published China quarter; the released months of the
  monthly variables, as their mean); every other cell is free (the
  unconditional product), exact Gaussian conditioning per parameter draw
  (``scenario.browser``);
- the fan is the exact quantile of the mixture over draws of each draw's
  conditional Gaussian (Rao-Blackwellised), from a long chain thinned by
  ``model["thin"]``.

Data interface: ``spec`` = {"order": [...], "target": name, "quarterly": {name:
(source, column)}, "monthly": {name: column}, "delay_q": {...}, "delay_m": {...},
"sample_start": "YYYY-MM-DD"} (``targets.peru_gdp.VAR_FAN``). Quarterly frames are
dated at the first day of the quarter's END month (MIDAS convention).
"""

from __future__ import annotations

import contextlib
import io

import numpy as np
import pandas as pd

from . import conditional as fc

QUANTILES = {"lo90": 0.05, "lo60": 0.20, "lo30": 0.35, "median": 0.50,
             "hi30": 0.65, "hi60": 0.80, "hi90": 0.95}


def _quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*a, **k)


def q_stamp(p: pd.Period) -> pd.Timestamp:
    return p.to_timestamp(how="end").to_period("M").to_timestamp()


def q_end(stamp: pd.Timestamp) -> pd.Timestamp:
    return pd.Period(stamp, freq="Q").end_time.normalize()


def vintage(q: pd.DataFrame, m: pd.DataFrame, origin, h0, spec: dict, horizon: int = 8):
    """The VAR rows and every forecast-window cell already observed at ``origin``.

    q: quarterly variables (columns = spec names), m: monthly variables. A
    quarter (month) is known when its end + its delay <= origin. Returns
    (hist, known):

    - hist: complete quarters from ``sample_start`` to the quarter before h0
      (raises if any is incomplete);
    - known: the observed cells of quarters h0 .. h0 + horizon - 1, as dicts
      {h, v, value, months}: a published quarterly value (months None), or the
      mean of a monthly variable's released months (months = 1..3; a partial
      quarter enters as the mean of what is out, the back-tested rule). The
      target is excluded: its h0 is the nowcast. These cells are hard
      conditions of every forecast and scenario.
    """
    origin, h0 = pd.Timestamp(origin), pd.Timestamp(h0)
    qq = q.copy()
    for v, d in spec["delay_q"].items():
        known = np.array([q_end(i) + pd.Timedelta(days=d) <= origin for i in qq.index])
        qq.loc[~known, v] = np.nan
    mm = m.copy()
    for v, d in spec["delay_m"].items():
        known = (mm.index + pd.offsets.MonthEnd(0) + pd.Timedelta(days=d)) <= origin
        mm.loc[~known, v] = np.nan
    per = pd.PeriodIndex(mm.index, freq="Q")
    mq, cnt = mm.groupby(per).mean(), mm.notna().groupby(per).sum()
    mq.index = cnt.index = pd.DatetimeIndex([q_stamp(p) for p in mq.index])
    full = pd.concat([qq[list(spec["delay_q"])], mq], axis=1)
    prev = q_stamp(pd.Period(h0, freq="Q") - 1)
    hist = full.loc[spec["sample_start"]:prev, spec["order"]]
    if hist.isna().any().any() or (cnt.loc[spec["sample_start"]:prev] < 3).any().any():
        bad = hist[hist.isna().any(axis=1)].index.tolist()[-3:]
        raise ValueError(f"incomplete VAR rows at origin {origin.date()}: {bad}")
    out = []
    for h in range(horizon):
        stamp = q_stamp(pd.Period(h0, freq="Q") + h)
        for v in spec["order"]:
            if v == spec["target"] or stamp not in full.index or pd.isna(full.loc[stamp, v]):
                continue
            months = int(cnt.loc[stamp, v]) if v in spec["delay_m"] else None
            if months == 0:
                continue
            out.append({"h": h, "v": v, "value": float(full.loc[stamp, v]), "months": months})
    return hist, out


def fit_bvar(hist: pd.DataFrame, model: dict, seed: int):
    from MacroPy import BayesianVAR
    kw = dict(lags=model["lags"], prior_type=model["prior_type"],
              post_draws=model["post_draws"], burnin=model["burnin"],
              seed=seed, progress=False, fhor=model["horizon"])
    if hist.index[-1] >= pd.Timestamp(model["covid_from"]):
        kw.update(model["covid"])
    m = _quiet(BayesianVAR, hist, **kw)
    _quiet(m.sample_posterior)
    return m


def fan(hist: pd.DataFrame, known: list, anchor: float, pool: np.ndarray, model: dict,
        spec: dict, h0, seed: int) -> tuple[pd.DataFrame, dict]:
    """Quantiles of the target at h = 0..H-1 and the browser scenario payload.

    The published fan is computed by the scenario engine (``scenario.browser``)
    from the very payload the page receives (thinned, rounded), with only the
    h0 conditions on: the page's "all free" state reproduces it.
    """
    from scenario import browser

    order, H, P = spec["order"], model["horizon"], model["lags"]
    m = fit_bvar(hist, model, seed)
    system = fc.bvar_system(m.beta_draws, m.Sigma_draws, n_vars=len(order), n_lags=P,
                            history=hist.to_numpy()[::-1][:P], horizon=H)
    mm, M = fc.moving_average(system)
    thin = model.get("thin", 10)
    anchor_draws = balanced_anchors(anchor, pool, mm.shape[0], thin, seed)
    quarters = [str(pd.Period(h0, freq="Q") + h) for h in range(H)]
    pl = browser.payload(mm, M, anchor_draws, order=order, target=spec["target"],
                         quarters=quarters, fixed=known,
                         user_vars=[v for v in order if v != spec["target"]], seed=seed,
                         every=thin)
    eng = browser.Engine(pl)
    mu, sd, _ = eng.moments()
    qs = eng.quantiles(mu, sd, spec["target"], QUANTILES)
    t = pd.DataFrame({k: v for k, v in qs.items()})
    t.insert(0, "quarter", quarters)
    t.insert(0, "h", range(H))
    pl["fan"] = t.round(3).to_dict(orient="records")
    pl["presets"] = browser.presets(eng, mu, sd)
    pl["history"] = {"quarters": [str(pd.Period(i, freq="Q")) for i in hist.index[-12:]],
                     **{v: np.round(hist[v].to_numpy()[-12:], 3).tolist() for v in order}}
    return t, pl


def balanced_anchors(anchor: float, pool: np.ndarray, D: int, thin: int, seed: int) -> np.ndarray:
    """The h0 value of each of D draws: ``anchor + e - median(pool)``.

    Over the draws the payload keeps (every ``thin``-th) each pool error appears
    equally often (the remainder from the centre of the pool outward), in random
    order, so the h0 distribution is the pool itself and its median is the
    published nowcast. A random resample is not: with 1000 kept draws its median
    drifted 0.08 pp off the nowcast. Draws that are not kept get the anchor.
    """
    keep = np.arange(0, D, thin)
    pool = np.asarray(pool, dtype=float)
    centre = pool[np.argsort(np.abs(pool - np.median(pool)), kind="stable")]
    reps, rest = divmod(keep.size, pool.size)
    e = np.concatenate([np.tile(pool, reps), centre[:rest]])
    out = np.full(D, float(anchor))
    out[keep] = anchor + np.random.default_rng(seed).permutation(e) - np.median(pool)
    return out


def anchor_pool(official: pd.DataFrame, bands: pd.DataFrame, headline: str,
                exclude_years=(2020, 2021), lookback_years: int = 10) -> tuple[float, np.ndarray, pd.Timestamp]:
    """Today's published nowcast, its quarter (stamp) and the real-time error pool.

    The pool is the headline's per-quarter mean residual at today's information
    bin, published quarters before h0 within ``lookback_years``, COVID years
    out: the pool the nowcast bands were drawn from (its size is checked
    against the official artifact's ``pool_n``).
    """
    row = official.iloc[0]
    anchor = float(row["value"])
    h0 = q_stamp(pd.Period(str(row["quarter"]), freq="Q"))
    b = bands[bands["model"] == headline]
    per = b.groupby(["ref_quarter", "bin"], as_index=False)["resid"].mean()
    rq = pd.to_datetime(per["ref_quarter"])
    keep = ((rq < h0) & (per["bin"] == int(row["information_bin"]))
            & ~rq.dt.year.isin(exclude_years) & (rq >= h0 - pd.DateOffset(years=lookback_years)))
    pool = per.loc[keep, "resid"].dropna().to_numpy()
    if len(pool) != int(row["pool_n"]):
        raise ValueError(f"error pool {len(pool)} != the nowcast's pool_n {int(row['pool_n'])}")
    return anchor, pool, h0


__all__ = ["vintage", "fit_bvar", "fan", "anchor_pool", "balanced_anchors", "QUANTILES"]
