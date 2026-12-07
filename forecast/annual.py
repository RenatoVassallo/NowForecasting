"""Calendar-year GDP growth from the published path: the number and its band.

The site's "GDP growth this year | next" and the run's report quote these, so
both compute them here: the year's growth as officially measured (the ratio of
summed NSA quarterly levels), the nowcast quarter and later quarters from the
published nowcast and BVAR fan medians, and the central 30/60/90% bands from the
fan's own draws (the scenario payload).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]


def _r(x, k=3):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), k)


RAW_Q = REPO / "input" / "peru" / "quarterly_raw_spec3.parquet"   # NSA levels, S/ 2007


def annual_growth(gdp: pd.Series, quarter: pd.Period, value: float,
                  vfan: pd.DataFrame | None, raw: Path = RAW_Q,
                  year: int | None = None) -> dict | None:
    """Growth of real GDP in the nowcast quarter's calendar year, %, as officially
    measured: the ratio of the year's summed NSA quarterly levels to the previous
    year's. Published quarters enter as data; the nowcast quarter and any later
    quarter of the year are the level four quarters earlier times exp(g/100), with g
    the headline nowcast and the BVAR fan medians (both log YoY %, seasonally
    adjusted: applying them to NSA levels is the approximation). None if the levels
    are not this run's vintage or a needed fan quarter is missing."""
    if not raw.exists():
        print(f"  [warn] {raw.name} absent: no annual growth")
        return None
    lv = pd.read_parquet(raw)["pbiq"].dropna().astype(float)
    lv.index = pd.PeriodIndex(pd.to_datetime(lv.index), freq="Q")
    last = pd.Period(gdp.index.max(), freq="Q")
    if lv.index.max() != last or quarter != last + 1:
        print(f"  [warn] {raw.name} ends {lv.index.max()}, the run's GDP {last}: "
              "no annual growth")
        return None
    g = {quarter: float(value)}
    if vfan is not None:
        g.update({pd.Period(str(r.quarter), freq="Q"): float(r.median)
                  for r in vfan.itertuples() if r.h >= 1})
    year = year or quarter.year            # a later year: every quarter to its Q4 from the fan
    lv = lv.to_dict()
    for q in pd.period_range(quarter, pd.Period(f"{year}Q4", freq="Q")):
        if q not in g:
            print(f"  [warn] no forecast for {q}: no annual growth")
            return None
        lv[q] = lv[q - 4] * np.exp(g[q] / 100.0)
    cur = [pd.Period(f"{year}Q{i}", freq="Q") for i in range(1, 5)]
    s1, s0 = sum(lv[q] for q in cur), sum(lv[q - 4] for q in cur)
    return {"year": year, "value": _r(100.0 * (s1 / s0 - 1.0), 2),
            "published": sum(q <= last for q in cur), "nowcast": str(quarter),
            "forecast": sum(q > quarter for q in cur)}


ANNUAL_Q = {"lo90": 0.05, "lo60": 0.20, "lo30": 0.35, "median": 0.50,
            "hi30": 0.65, "hi60": 0.80, "hi90": 0.95}     # central, as the forecast fan


def annual_band(payload: dict, year: int, raw: Path = RAW_Q) -> dict | None:
    """Central 30/60/90% bands of the year's GDP growth (as :func:`annual_growth`
    measures it) from the scenario payload: the same thinned BVAR draws, h0 anchors
    and observed cells as the published fan, so the bands are that fan's, summed
    into the calendar year with the correlation across quarters.

    Per draw, the year's growth is linearised in the free quarterly cells around
    their conditional means: Gaussian with mean A(mu) and sd sqrt(a'Sa - b'K^-1 b)
    (:meth:`forecast.scenario.Engine.combination_sd`); the bands are quantiles of the
    mixture over draws, as the fan's. The h0 quarter enters at each draw's anchor.
    None if the year needs a quarter beyond the payload's horizon or a level before
    the published data."""
    from forecast import scenario as browser

    if not raw.exists():
        return None
    lv = pd.read_parquet(raw)["pbiq"].dropna().astype(float)
    lv.index = pd.PeriodIndex(pd.to_datetime(lv.index), freq="Q")
    eng = browser.Engine(payload)
    mu, _, _ = eng.moments()
    qs = [pd.Period(q, freq="Q") for q in payload["quarters"]]
    h0, tgt, D = qs[0], payload["target"], eng.D
    yr = [pd.Period(f"{year}Q{i}", freq="Q") for i in range(1, 5)]
    if yr[-1] > qs[-1] or h0 - 1 != lv.index.max():
        return None
    lvl = {q: np.full(D, v) for q, v in lv.items()}
    lvl[h0] = lvl[h0 - 4] * np.exp(eng.anchor / 100.0)
    free = {}                                       # quarter -> flat cell of the target
    for h, q in enumerate(qs[1:], 1):
        free[q] = eng.cell(h, tgt)
        lvl[q] = lvl[q - 4] * np.exp(mu[:, free[q]] / 100.0)
    s1 = sum(lvl[q] for q in yr)
    s0 = sum(lvl[q - 4] for q in yr)
    m = 100.0 * (s1 / s0 - 1.0)
    # d level_q / d g_r = level_q / 100 when r is q or an earlier free quarter of the
    # same chain (q - 4, q - 8, ...): the derivative of the ratio in pp per pp
    a = np.zeros((D, eng.H * eng.n))
    for r, c in free.items():
        d1 = sum(lvl[q] for q in yr if q >= r and (q - r).n % 4 == 0) / 100.0
        d0 = sum(lvl[q - 4] for q in yr if q - 4 >= r and (q - 4 - r).n % 4 == 0) / 100.0
        a[:, c] = 100.0 * (d1 / s0 - s1 * d0 / s0 ** 2)
    sd = eng.combination_sd(a)
    return {k: _r(browser.mix_quantile(m, sd, q), 2) for k, q in ANNUAL_Q.items()}




def from_run(root) -> list[dict]:
    """This year's and next year's growth of a run directory, each with its band
    (the rows the site's headline grid shows); [] when a piece is missing."""
    import json

    root = Path(root)
    off = pd.read_csv(root / "peru_nowcast_official.csv").iloc[0]
    q = pd.read_parquet(root / "data" / "peru_gdp" / "quarterly.parquet")["g_pbiq"].dropna()
    q.index = pd.DatetimeIndex(q.index)
    quarter = pd.Period(str(off["quarter"]), freq="Q")
    fan = root / "peru_gdp_var_fan.csv"
    vfan = pd.read_csv(fan) if fan.exists() else None
    spath = root / "peru_gdp_scenario.json"
    payload = json.loads(spath.read_text()) if spath.exists() else None
    out = []
    for year in (quarter.year, quarter.year + 1):
        an = annual_growth(q, quarter, float(off["value"]), vfan, year=year)
        if an is None:
            continue
        if payload is not None:
            band = annual_band(payload, an["year"])
            if band is not None:
                an["band"] = band
        out.append(an)
    return out
