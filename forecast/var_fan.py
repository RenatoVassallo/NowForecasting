"""Draw-based fan for h = 0..H-1 from a quarterly BVAR anchored on the nowcast.

The model of the forecast lab (``docs/status/2026-12-04_forecast_var.md`` and
``2026-12-11_forecast_phase0.md`` to ``phase2.md``: C1, the level BVAR with a
recalibrated spread), as back-tested there:

- a quarterly VAR in a fixed recursive order (externals first, the target last),
  estimated by MacroPy ``BayesianVAR`` (``prior_type=2``, Minnesota moments at
  MacroPy defaults; Lenza-Primiceri scaling once the sample reaches 2020Q1);
- the externals in YoY %, the target as 100 log of its seasonally adjusted
  LEVEL (``level``); its YoY growth is recovered by identity, ``level(h) -
  level(h-4)``, a linear and time-invariant map of the path, so the payload
  stays in YoY % (:func:`to_yoy`);
- the target's spread around the median is multiplied by a factor that falls
  with the step, interpolated between 1 at h0 and one factor per horizon group,
  the one that minimised the CRPS of the model's own past forecasts
  (:func:`spread_factors`; the model in levels overstates its dispersion);
- the h0 quarter is pinned per draw to stratified quantiles of the PUBLISHED
  nowcast density (the official two-piece normal: fitted mode, sigma_left,
  sigma_right), so the fan starts exactly where the published nowcast bands
  are, measured real-time bias included;
- other h0 cells can be pinned the same way (``anchors``): an unpublished China
  quarter takes the China satellite's nowcast density, not the VAR's own
  forecast (which over-predicts China);
- every cell of the forecast window already observed at the origin is
  conditioned too (a published China quarter; the released months of the
  monthly variables, as their mean); every other cell is free (the
  unconditional product), exact Gaussian conditioning per parameter draw
  (``forecast.scenario``);
- the fan is the exact quantile of the mixture over draws of each draw's
  conditional Gaussian (Rao-Blackwellised), from a long chain thinned by
  ``model["thin"]``.

Data interface: ``spec`` = {"order": [...], "target": name, "quarterly": {name:
(source, column)}, "monthly": {name: column}, "delay_q": {...}, "delay_m": {...},
"sample_start": "YYYY-MM-DD"} (``data.targets.peru_gdp.VAR_FAN``). Quarterly frames are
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


def to_yoy(mm: np.ndarray, M: np.ndarray, past: np.ndarray, j: int):
    """The stacked path with variable ``j`` in levels, rewritten with ``j`` as its
    four-step difference: ``y_h - y_{h-4}``, the earlier level read from ``past``
    (the four values before the window, oldest first) when ``h < 4``.

    mm (D, H, n) no-shock paths, M (D, Hn, Hn) their shock loadings. The map is
    linear and time-invariant, so the result is still ``m + M eta`` with ``M``
    block lower Toeplitz (blocks ``Theta_k - e e' Theta_{k-4}``): the scenario
    engine reads it unchanged, and a condition on the difference is the same
    condition on the level.
    """
    D, H, n = mm.shape
    m2, M2 = mm.copy(), M.copy()
    for h in range(H):
        if h >= 4:
            m2[:, h, j] = mm[:, h, j] - mm[:, h - 4, j]
            M2[:, h * n + j, :] = M[:, h * n + j, :] - M[:, (h - 4) * n + j, :]
        else:
            m2[:, h, j] = mm[:, h, j] - past[h]
    return m2, M2


def spread_factors(record: pd.DataFrame, origin, h0, delay_days: int, cfg: dict,
                   exclude_years=(2020, 2021)) -> dict:
    """The target's spread factor per horizon group, from the model's own record.

    ``record``: the frozen back-test of the model (one row per base quarter, lead
    and step h: ``base``, ``lead``, ``h``, ``target``, ``y`` the outcome, and the
    forecast as quantile columns ``q000`` ...). For each of the record's leads
    (days from the origin to the publication of the h0 quarter) and each group of
    ``cfg["groups"]``, the factor on ``cfg["grid"]`` that minimises the mean CRPS
    of ``med + k (x - med)`` over the forecasts of that lead made before ``h0``
    whose target was published by ``origin`` (``exclude_years`` out at both
    ends); 1 when fewer than ``cfg["min_cells"]``. The factor of this origin is
    interpolated linearly in its own lead between the record's leads and held
    constant outside them.

    Over the steps the factor has no jump: it is interpolated linearly between
    1 at h0 (the nowcast density is not rescaled) and each group's factor at the
    group's centre (``cfg["knots"]``, default the mean of its steps), constant
    after the last knot. Two factors per step group, as scored, would make the
    band narrow where one group ends (phase 3 of the lab).

    Returns {"lead", "by_lead": {lead: {group: {"k", "n"}}}, "k": {group: k},
    "path": [k per step 0..H-1]} (1 at h0).
    """
    origin, h0 = pd.Timestamp(origin), pd.Timestamp(h0)
    lo, hi, step = cfg["grid"]
    grid = np.round(np.arange(lo, hi + step / 2, step), 2)
    qcols = [c for c in record.columns if c.startswith("q") and c[1:].isdigit()]
    base, target = pd.to_datetime(record["base"]), pd.to_datetime(record["target"])
    pub = pd.DatetimeIndex([q_end(t) for t in target]) + pd.Timedelta(days=delay_days)
    ok = ((base < h0).to_numpy() & (pub <= origin)
          & ~base.dt.year.isin(exclude_years).to_numpy()
          & ~target.dt.year.isin(exclude_years).to_numpy())
    by_lead = {}
    for lead in sorted(int(x) for x in record["lead"].unique()):
        by_lead[lead] = {}
        for g, hs in cfg["groups"].items():
            r = record[ok & (record["lead"] == lead).to_numpy() & record["h"].isin(hs).to_numpy()]
            k = 1.0
            if len(r) >= cfg["min_cells"]:
                X, y = r[qcols].to_numpy(dtype=float), r["y"].to_numpy(dtype=float)
                med = np.median(X, axis=1, keepdims=True)
                loss = [float(np.mean(fc.crps_draws(med + kk * (X - med), y))) for kk in grid]
                k = float(grid[int(np.argmin(loss))])
            by_lead[lead][g] = {"k": k, "n": int(len(r))}
    lead = int((origin - (q_end(h0) + pd.Timedelta(days=delay_days))).days)
    leads = sorted(by_lead)
    k = {g: round(float(np.interp(lead, leads, [by_lead[x][g]["k"] for x in leads])), 3)
         for g in cfg["groups"]}
    H = 1 + max(h for hs in cfg["groups"].values() for h in hs)
    knots = cfg.get("knots") or {g: float(np.mean(hs)) for g, hs in cfg["groups"].items()}
    order = sorted(cfg["groups"], key=lambda g: knots[g])
    path = np.interp(np.arange(H), [0.0] + [knots[g] for g in order],
                     [1.0] + [k[g] for g in order])
    return {"lead": lead, "by_lead": by_lead, "k": k, "path": [round(float(x), 4) for x in path]}


def fan(hist: pd.DataFrame, known: list, anchors: dict, model: dict,
        spec: dict, h0, seed: int, level: pd.Series | None = None,
        spread: list | None = None) -> tuple[pd.DataFrame, dict]:
    """Quantiles of the target at h = 0..H-1 and the browser scenario payload.

    ``anchors``: {variable: (mode, sigma_left, sigma_right)}, the two-piece
    normal each h0 cell is pinned to per draw; the target is required, and a
    variable already observed at h0 (in ``known``) cannot be anchored.

    ``hist`` carries the target in YoY %. ``level``: 100 log of its level, on
    ``hist``'s index (its four-quarter difference must be ``hist``'s target);
    when given, the VAR is estimated with the level and the path is mapped back
    to YoY (:func:`to_yoy`), so everything returned is in YoY %. ``spread``: the
    target's factor per step (:func:`spread_factors`), carried by the payload.

    The published fan is computed by the scenario engine (``forecast.scenario``)
    from the very payload the page receives (thinned, rounded), with only the
    h0 conditions on: the page's "all free" state reproduces it.
    """
    from forecast import scenario as browser

    order, H, P = spec["order"], model["horizon"], model["lags"]
    tgt = spec["target"]
    est = hist
    if level is not None:
        lv = level.reindex(hist.index)
        gap = (lv - lv.shift(4) - hist[tgt]).iloc[4:]
        if lv.isna().any() or float(gap.abs().max()) > 1e-6:
            raise ValueError("the level is not the vintage of the target's YoY series")
        est = hist.assign(**{tgt: lv.to_numpy()})
    m = fit_bvar(est, model, seed)
    system = fc.bvar_system(m.beta_draws, m.Sigma_draws, n_vars=len(order), n_lags=P,
                            history=est.to_numpy()[::-1][:P], horizon=H)
    mm, M = fc.moving_average(system)
    if level is not None:
        mm, M = to_yoy(mm, M, est[tgt].to_numpy()[-4:], order.index(tgt))
    thin = model.get("thin", 10)
    if tgt not in anchors:
        raise ValueError("the target's h0 density is required")
    clash = {k["v"] for k in known if k["h"] == 0} & set(anchors)
    if clash:
        raise ValueError(f"h0 of {sorted(clash)} is observed data; it cannot be anchored")
    draws = {v: tpn_anchors(*anchors[v], mm.shape[0], thin, seed + order.index(v))
             for v in anchors}
    quarters = [str(pd.Period(h0, freq="Q") + h) for h in range(H)]
    pl = browser.payload(mm, M, draws[tgt], order=order, target=tgt,
                         quarters=quarters, fixed=known,
                         user_vars=[v for v in order if v != tgt], seed=seed, every=thin,
                         anchor_cells={v: a for v, a in draws.items() if v != tgt},
                         meta={"target_units": "log_level" if level is not None else "yoy",
                               **({"spread": [round(float(k), 3) for k in spread]}
                                  if spread is not None else {})})
    pl["h0_density"] = {v: dict(zip(("mode", "sigma_left", "sigma_right"),
                                    map(float, anchors[v]))) for v in anchors}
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


def tpn_ppf(p, mode: float, s_left: float, s_right: float) -> np.ndarray:
    """Vectorised two-piece-normal quantile (``forecast.scenario.tpn_quantile``)."""
    from scipy.stats import norm

    p = np.asarray(p, dtype=float)
    w = s_left / (s_left + s_right)                      # P(X <= mode)
    return np.where(p <= w, mode + s_left * norm.ppf(np.minimum(p, w) / (2.0 * w)),
                    mode + s_right * norm.ppf(0.5 + (np.maximum(p, w) - w) / (2.0 * (1.0 - w))))


def tpn_anchors(mode: float, s_left: float, s_right: float, D: int, thin: int,
                seed: int) -> np.ndarray:
    """The h0 value of each of D draws, from a two-piece normal.

    The draws the payload keeps (every ``thin``-th, n of them) take the
    stratified quantiles ``(i + 1/2) / n`` in random order, so the kept h0
    distribution reproduces the density (its median to the published one) with
    no sampling noise; a random sample of 1000 drifts by about 0.04 pp. Draws
    that are not kept get the mode.
    """
    keep = np.arange(0, D, thin)
    vals = tpn_ppf((np.arange(keep.size) + 0.5) / keep.size, mode, s_left, s_right)
    out = np.full(D, float(mode))
    out[keep] = np.random.default_rng(seed).permutation(vals)
    return out


def official_density(official: pd.DataFrame) -> tuple[float, float, float]:
    """(mode, sigma_left, sigma_right) of the published nowcast density."""
    row = official.iloc[0]
    if "mode" not in row or pd.isna(row["mode"]):
        raise ValueError("the official nowcast artifact has no fitted mode (pre-2026-12 "
                         "format): rebuild it with pipeline.lib.nowcast_artifact")
    return float(row["mode"]), float(row["sigma_left"]), float(row["sigma_right"])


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


__all__ = ["vintage", "fit_bvar", "fan", "to_yoy", "spread_factors", "anchor_pool",
           "tpn_ppf", "tpn_anchors", "official_density", "QUANTILES"]
