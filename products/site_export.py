"""Export a promoted run to the website (renatovassallo.github.io): data, open API, bulletin.

    python -m products.site_export --site <path to the Hugo repo> [--run RUN_ID] [--uc UC_JSON]

Writes, inside the Hugo repo:

* ``data/nowcast/peru.json``: everything the /nowcast/ page renders at build time;
* ``static/data/nowcast/``: the open data API (stable URLs, no backend):
  ``latest.json``, ``nowcast_path.csv``, ``models.csv``, ``accuracy.csv``,
  ``gdp_quarterly.csv``, ``output_gap.csv`` and a frozen ``vintages/<as_of>.json``;
* ``content/nowcast/bulletins/<as_of>.md``: the bulletin, a snapshot whose numbers live
  in its own front matter so later runs never rewrite it.

Interpretability is computed, not narrated: every move of the headline (the Adaptive-IC
combination) between two dates is split EXACTLY into the data effect on each member
model (applied weight x change in the member's nowcast) and a weighting effect (members
entering as their data arrive, weights shifting with the information index), and each
move lists the releases of the leading indicators that fell inside it under the
pipeline's own release-delay rules.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from forecast.fan_mc import tpn_shortest_bands  # noqa: E402  (the pipeline's own bands)
from pipeline.config.metadata import PERU_LEADERS  # noqa: E402
from pipeline.config import metadata as META  # noqa: E402

RUNS = REPO / "output" / "runs"
GDP_DELAY_DAYS = 51          # registry lag of quarterly GDP (targets/peru_gdp.py)
LEVEL = 0.68                 # the headline band (readout, bulletin)
LEVELS = (0.50, 0.68)        # the shades of the path chart and its fan
GAP_SINCE = "2000Q1"         # first quarter of the output-gap and potential charts
COMBO = "Adaptive-IC"
MODEL_INFO = {
    "Adaptive-IC": ("Ensemble", "Combines the models with weights learned from their "
                    "past errors at the same point of the quarter."),
    "Bridge(leaders)": ("Bridge regression", "GDP on the quarter average of monthly GDP, "
                        "business expectations and cement. Fires once the first month of "
                        "monthly GDP is out."),
    "P-MIDAS(leaders)": ("Mixed-frequency (MIDAS)", "One mixed-data-sampling regression per "
                         "leading indicator, pooled. Uses every month as soon as it is out."),
    "Q-AR": ("Autoregression", "Quarterly GDP growth on its own past. Reference only."),
    "RW": ("Naive", "The last published quarter, carried forward."),
    "M-AR": ("Monthly autoregression", "Forecasts the missing months of monthly GDP from "
             "its own past and averages them to the quarter. No indicators: the bar any "
             "indicator has to clear."),
    "Bridge (INEI flash, sectoral)": ("Flash bridge, by sector", "Non-primary GDP from INEI's "
                                      "early electricity and cement readings, out about three "
                                      "weeks before monthly GDP; primary GDP from its own "
                                      "dynamics; recombined with sector shares. In 2026 the "
                                      "flash has run ahead of GDP: it over-predicted all three "
                                      "quarters, by 0.6 to 0.8 pp just before publication."),
    "DFM (m/m)": ("Dynamic factor model", "Three factors (global, hard data, surveys) behind "
                  "monthly GDP, the INEI flash, imports, public investment, US industry and "
                  "five business surveys, in month-on-month terms; monthly levels are averaged "
                  "to the quarter. Seasonal factors re-estimated with each release. Strongest "
                  "early in the quarter."),
    "BVAR (monthly)": ("Bayesian VAR", "Nine monthly series in levels with a Minnesota prior "
                       "and COVID volatility scaling; the missing months are forecast "
                       "conditional on everything already released. Reads the INEI flash "
                       "strongly. Seasonal factors re-estimated with each release."),
    "Level carry": ("Trend carry", "Monthly GDP's missing months grow at their median pace of "
                    "the last five years; the levels are averaged to the quarter. No model and "
                    "no indicators: the early-quarter bar."),
}
DISPLAY = {"Adaptive-IC": "Adaptive ensemble", "Bridge(leaders)": "Bridge (leaders)",
           "P-MIDAS(leaders)": "P-MIDAS (leaders)", "Q-AR": "AR(1), quarterly",
           "RW": "Random walk", "M-AR": "AR, monthly GDP"}
# the families' "pending" text shows only while a family has no model on the scoreboard
# model families: how a model reads the economy (the table is grouped by family;
# role, below, says what the model does on this page)
FAMILIES = [
    {"id": "blend", "name": "Blend", "tagline": "Combinations of the models below, weighted "
     "by how each has done at this point of past quarters."},
    {"id": "signals", "name": "Signals", "tagline": "Regressions on a few named indicators: "
     "every move traces back to a specific release."},
    {"id": "systems", "name": "Systems", "tagline": "Joint models of many series at once "
     "(factor models, Bayesian VARs), read through the news each release brings.",
     "pending": "In evaluation, not yet on the scoreboard: a dynamic factor model (failed its "
     "pre-registered entry test in December 2026; a re-specification is being tested) and "
     "a monthly Bayesian VAR."},
    {"id": "learners", "name": "Learners", "tagline": "Machine learning: flexible, "
     "regularised fits, explained feature by feature.",
     "pending": "Planned: penalised regressions and gradient boosting, with Shapley "
     "attributions of each move."},
    {"id": "memory", "name": "Memory", "tagline": "GDP's own past and nothing else: the "
     "bars every indicator has to clear."},
]
FAMILY = {"Adaptive-IC": "blend", "Bridge(leaders)": "signals", "P-MIDAS(leaders)": "signals",
          "Bridge (INEI flash, sectoral)": "signals", "Bridge (INEI flash)": "signals",
          "RW": "memory", "Q-AR": "memory", "M-AR": "memory", "Level carry": "memory",
          "DFM (m/m)": "systems", "BVAR (monthly)": "systems"}
FAMILY_ORDER = {f["id"]: k for k, f in enumerate(FAMILIES)}
# within a family: headline, its members, challengers, references
ROLE_ORDER = {"headline": 0, "member": 1, "challenger": 2, "reference": 3}
REFERENCE = {"Q-AR", "M-AR", "Level carry"}      # benchmarks: scored, never candidates for the headline
SHORT = {"g_pbim_yoy": "Monthly GDP", "exp_sec3m": "Sector outlook (3m)",
         "exp_eco3m": "Economy outlook (3m)", "cem": "Cement"}


def q_label(ts) -> str:
    return str(pd.Timestamp(ts).to_period("Q"))


def _r(x, k=3):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), k)


def band68(mode, sl, sr):
    lo, hi = tpn_shortest_bands(np.array([mode], float), np.array([sl], float),
                                np.array([sr], float), (LEVEL,))
    return float(lo[0, 0]), float(hi[0, 0])


def bands_at(mode, sl, sr) -> dict:
    """50% and 68% shortest bands of a two-piece normal; a zero-width TPN is a point."""
    if not (sl > 0 or sr > 0):
        return {"lo50": mode, "hi50": mode, "lo68": mode, "hi68": mode}
    lo, hi = tpn_shortest_bands(np.array([mode], float), np.array([max(sl, 1e-9)], float),
                                np.array([max(sr, 1e-9)], float), LEVELS)
    return {"lo50": float(lo[0, 0]), "hi50": float(hi[0, 0]),
            "lo68": float(lo[0, 1]), "hi68": float(hi[0, 1])}


def info_bin(info: float, n_bins: int) -> int:
    return int(np.clip(np.digitize([info], np.linspace(0, 1, n_bins + 1)[1:-1]), 0, n_bins - 1)[0])


def bin_sigmas(run: Path, off):
    """Two-piece-normal scales per information bin, exactly as the official artifact
    fits them (pipeline/lib/nowcast_artifact.py:official_from): the bin's newest
    real-time residual pool, MLE. Guarded against the published sigmas.

    Returns ``(now, for_quarter)``: the live quarter's scales by bin, and a function
    giving the scales a past quarter had in real time (its own pools)."""
    from forecast.fan_mc import fit_tpn_mle
    from nowcast.release_cycle import conditional_bands

    rc = pd.read_parquet(run / "domestic/peru_gdp/nowcasts.parquet")
    nb = META.ADAPTIVE["n_bins"]
    _, pools = conditional_bands(rc, COMBO, index_col="info_index", n_bins=nb,
                                 levels=META.BANDS["levels"],
                                 lookback_years=META.BANDS["lookback_years"],
                                 exclude_years=META.BANDS["exclude_years"],
                                 min_quarters=META.BANDS["min_quarters"], collect_pools=True)
    def for_quarter(quarter=None) -> dict:
        out = {}
        for b in range(nb):
            cands = [(q, v) for (q, bb), v in pools.items()
                     if bb == b and (quarter is None or q <= pd.Timestamp(quarter))]
            if not cands:
                continue
            pool = np.asarray(max(cands, key=lambda t: t[0])[1], float)
            fit = fit_tpn_mle(float(off["value"]) + pool)
            out[b] = ((float(fit["sigma_left"]), float(fit["sigma_right"])) if fit is not None
                      else (float(np.std(pool)),) * 2)
        return out

    out = for_quarter()
    b_now = int(off["information_bin"])
    sl, sr = out[b_now]
    if abs(sl - off["sigma_left"]) > 1e-3 or abs(sr - off["sigma_right"]) > 1e-3:
        raise SystemExit(f"bin {b_now} sigmas ({sl:.4f}, {sr:.4f}) do not reproduce the "
                         f"official ({off['sigma_left']}, {off['sigma_right']})")
    return out, for_quarter


def previous_quarter(nc: pd.DataFrame, ref, sig_for, nb: int) -> dict | None:
    """The last published quarter's whole cycle: the ensemble's real-time readings,
    their 50/68 bands with the calibration of that time, and the outcome."""
    q = pd.Timestamp(ref) - pd.DateOffset(months=3)
    a = nc[(nc.model == COMBO) & (nc.ref_quarter == q)].sort_values("origin_date")
    if a.empty or a.y_true.isna().all():
        return None
    sig = sig_for(q)
    per = pd.Period(q, freq="Q")
    pub = per.to_timestamp(how="end").normalize() + pd.Timedelta(days=GDP_DELAY_DAYS)
    path = []
    for _, r in a.iterrows():
        b = info_bin(float(r.info_index), nb)
        sl, sr = sig.get(b, sig[max(sig)])
        path.append({"date": str(pd.Timestamp(r.origin_date).date()),
                     "days_to_publication": int(r.days_to_publication),
                     "value": _r(r.y_hat), "info_index": _r(r.info_index),
                     "band": {k: _r(v) for k, v in bands_at(float(r.y_hat), sl, sr).items()}})
    return {"quarter": str(per), "publication_date": str(pub.date()),
            "outcome": _r(float(a.y_true.dropna().iloc[0]), 3), "path": path}


def lead_profile(nc: pd.DataFrame, as_of) -> tuple[np.ndarray, np.ndarray]:
    """Real-time RMSE of the ensemble by days to publication (production window:
    last 10 years, 2020-2021 out), made non-increasing toward publication; 0 at
    publication, when the nowcast becomes the outcome."""
    a = nc[(nc.model == COMBO) & nc.y_true.notna()].copy()
    yr = a.ref_quarter.dt.year
    a = a[(a.ref_quarter >= pd.Timestamp(as_of) - pd.DateOffset(years=META.BANDS["lookback_years"]))
          & ~yr.isin(META.BANDS["exclude_years"])]
    r = (a.assign(e2=(a.y_true - a.y_hat) ** 2).groupby("days_to_publication").e2.mean() ** 0.5)
    r = r.sort_index(ascending=False)          # -1, -15, ..., -120
    r = r.cummax().sort_index()                # a farther lead is never more precise
    leads = np.append(r.index.to_numpy(float), 0.0)
    return leads, np.append(r.to_numpy(float), 0.0)


def fan_ahead(off, as_of, pub, nc) -> list[dict]:
    """Where the nowcast itself can still go between today and publication.

    An efficient nowcast is a martingale: centred on today's value, the variance of
    its value on day d is Var_today(y) - Var_d(y), which GROWS to today's whole
    outcome variance at publication (the nowcast becomes the outcome). Each side of
    today's two-piece normal is scaled by sqrt(1 - (r(d) / r(today))^2), r being the
    real-time RMSE profile by days to publication."""
    leads, rmse = lead_profile(nc, as_of)
    r_now = float(np.interp(off["days_to_publication"], leads, rmse))
    t0 = pd.Timestamp(as_of)
    dates = list(pd.date_range(t0, pub, freq="D"))
    if dates[-1] != pub:
        dates.append(pub)
    out = []
    for d in dates:
        lead = (d - pub).days
        k = np.sqrt(max(0.0, 1.0 - (float(np.interp(lead, leads, rmse)) / r_now) ** 2))
        b = bands_at(float(off["value"]), k * off["sigma_left"], k * off["sigma_right"])
        out.append({"date": str(d.date()), "days_to_publication": int(lead),
                    "rmse_profile": _r(float(np.interp(lead, leads, rmse))), "scale": _r(k),
                    **{kk: _r(v) for kk, v in b.items()}})
    return out


def parse_pairs(s) -> dict:
    out = {}
    for part in str(s or "").split("|"):
        if ":" in part:
            k, v = part.rsplit(":", 1)
            try:
                out[k.strip()] = float(v)
            except ValueError:
                pass
    return out


# ----------------------------------------------------------------------------------
# release calendar of the leaders, under the pipeline's fixed-delay rule
# ----------------------------------------------------------------------------------
def leader_delays() -> dict:
    mm = pd.read_csv(REPO / "input/peru/metadata_map_spec3.csv")
    d = dict(zip(mm["column"], mm["publication_delay_days"]))
    out = {}
    for c in PERU_LEADERS:
        # derived columns (g_pbim_yoy) inherit the delay of their source (g_pbim)
        base = c if c in d else re.sub(r"_yoy$", "", c)
        if base not in d:
            raise KeyError(f"no publication delay for leader {c!r}")
        out[c] = int(d[base])
    return out


def released_on(month: pd.Period, delay: int) -> pd.Timestamp:
    return month.to_timestamp(how="end").normalize() + pd.Timedelta(days=delay)


def releases_between(t0, t1, delays) -> list[dict]:
    """Leader months and GDP quarters whose release date falls in (t0, t1]."""
    t0, t1 = pd.Timestamp(t0), pd.Timestamp(t1)
    out = []
    for col, d in delays.items():
        for m in pd.period_range(t0 - pd.DateOffset(months=4), t1, freq="M"):
            r = released_on(m, d)
            if t0 < r <= t1:
                out.append({"series": col, "label": SHORT.get(col, col),
                            "period": m.strftime("%b %Y"), "date": str(r.date())})
    for q in pd.period_range(t0 - pd.DateOffset(months=6), t1, freq="Q"):
        r = q.to_timestamp(how="end").normalize() + pd.Timedelta(days=GDP_DELAY_DAYS)
        if t0 < r <= t1:
            out.append({"series": "g_pbiq", "label": "Quarterly GDP", "period": str(q),
                        "date": str(r.date())})
    return sorted(out, key=lambda x: x["date"])


def information_clock(quarter: pd.Period, as_of, delays) -> dict:
    """For each leader, the quarter's three months: in hand, or the date they arrive."""
    as_of = pd.Timestamp(as_of)
    months = list(pd.period_range(quarter.asfreq("M", "s"), quarter.asfreq("M", "e"), freq="M"))
    rows = []
    for col, d in delays.items():
        cells = []
        for m in months:
            r = released_on(m, d)
            cells.append({"month": m.strftime("%b"), "in": bool(r <= as_of), "date": str(r.date())})
        rows.append({"series": col, "label": SHORT.get(col, col), "delay_days": d,
                     "cells": cells, "n_in": sum(c["in"] for c in cells)})
    upcoming = []
    for col, d in delays.items():
        for m in pd.period_range(as_of.to_period("M") - 3, as_of.to_period("M") + 4, freq="M"):
            r = released_on(m, d)
            if r > as_of:
                upcoming.append({"date": str(r.date()), "label": SHORT.get(col, col),
                                 "period": m.strftime("%b %Y")})
    pub = quarter.to_timestamp(how="end").normalize() + pd.Timedelta(days=GDP_DELAY_DAYS)
    upcoming.append({"date": str(pub.date()), "label": "Quarterly GDP", "period": str(quarter)})
    upcoming = sorted(upcoming, key=lambda x: x["date"])[:6]
    return {"months": [m.strftime("%b") for m in months], "rows": rows, "upcoming": upcoming}


# ----------------------------------------------------------------------------------
# the quarter's path and the exact decomposition of every move
# ----------------------------------------------------------------------------------
def applied_weights(wtab: pd.DataFrame, ref, info, avail: dict) -> dict:
    """Learned bin weights renormalized over the members that have a value."""
    w = wtab[(wtab["ref_quarter"] == ref) & (wtab["info_lo"] <= info) & (info < wtab["info_hi"])]
    if w.empty:
        w = wtab[wtab["ref_quarter"] == ref].iloc[[-1]]
    w = w.iloc[0]
    raw = {m: float(w[m]) for m in avail if m in w.index and np.isfinite(avail[m])}
    tot = sum(raw.values())
    return {m: v / tot for m, v in raw.items()} if tot > 0 else {}


def quarter_path(nc: pd.DataFrame, wtab: pd.DataFrame, members: list[str]):
    ref = nc["ref_quarter"].max()
    cur = nc[nc["ref_quarter"] == ref]
    piv = cur.pivot_table(index="origin_date", columns="model", values="y_hat")
    info = cur.groupby("origin_date")["info_index"].first()
    path, check = [], 0.0
    for t, r in piv.iterrows():
        avail = {m: float(r[m]) for m in members if m in r.index and np.isfinite(r[m])}
        w = applied_weights(wtab, ref, float(info[t]), avail)
        recon = sum(w[m] * avail[m] for m in w)
        check = max(check, abs(recon - float(r[COMBO])))
        path.append({"date": str(pd.Timestamp(t).date()), "value": _r(r[COMBO]),
                     "info_index": _r(info[t]),
                     "members": {m: _r(r.get(m)) for m in list(MODEL_INFO) if m in r.index},
                     "weights": {m: _r(v) for m, v in w.items()}})
    return ref, path, check


def decompose(p0: dict, p1: dict) -> list[dict]:
    """Exact split of p1 - p0: data effect per member + weighting/entry residual."""
    parts, data_total = [], 0.0
    for m, w1 in p1["weights"].items():
        x0, x1 = p0["members"].get(m), p1["members"].get(m)
        if x0 is not None and x1 is not None and m in p0["weights"]:
            v = w1 * (x1 - x0)
            data_total += v
            if abs(v) >= 0.005:
                parts.append({"kind": "data", "model": m, "label": DISPLAY.get(m, m),
                              "value": _r(v), "member_from": _r(x0), "member_to": _r(x1),
                              "weight": _r(w1)})
    resid = (p1["value"] - p0["value"]) - data_total
    if abs(resid) >= 0.005:
        entered = [DISPLAY.get(m, m) for m in p1["weights"] if m not in p0["weights"]]
        parts.append({"kind": "weights", "label": "Weights and entering models",
                      "value": _r(resid), "entered": entered})
    return parts


def ledger(path: list[dict], delays) -> list[dict]:
    moves = []
    for p0, p1 in zip(path[:-1], path[1:]):
        d = p1["value"] - p0["value"]
        if abs(d) < 0.005:
            continue
        moves.append({"n": len(moves) + 1, "from": p0["date"], "to": p1["date"], "before": p0["value"],
                      "after": p1["value"], "delta": _r(d),
                      "parts": decompose(p0, p1),
                      "releases": releases_between(p0["date"], p1["date"], delays)})
    return moves


def change_since(path: list[dict], days: int, delays) -> dict:
    """Move of the headline over the last bulletin window (default two weeks)."""
    t1 = pd.Timestamp(path[-1]["date"])
    target = t1 - pd.Timedelta(days=days)
    before = [p for p in path if pd.Timestamp(p["date"]) <= target]
    p0 = before[-1] if before else path[0]
    return {"from": p0["date"], "to": path[-1]["date"], "before": p0["value"],
            "after": path[-1]["value"], "delta": _r(path[-1]["value"] - p0["value"]),
            "parts": decompose(p0, path[-1]),
            "releases": releases_between(p0["date"], path[-1]["date"], delays)}


# ----------------------------------------------------------------------------------
# accuracy, models, live record
# ----------------------------------------------------------------------------------
def accuracy_by_day(nc: pd.DataFrame, as_of, models) -> list[dict]:
    as_of = pd.Timestamp(as_of)
    bt = nc[nc["y_true"].notna()].copy()
    bt = bt[(bt["ref_quarter"] >= as_of - pd.DateOffset(years=10))
            & (~bt["ref_quarter"].dt.year.isin([2020, 2021]))]
    bt["day"] = -bt["days_to_publication"].astype(int)
    out = []
    for day, g in bt.groupby("day"):
        if day <= 0:
            continue
        row = {"days_to_publication": int(day)}
        for m in models:
            e = g[g["model"] == m]
            e = (e["y_hat"] - e["y_true"]).dropna()
            row[m] = _r(np.sqrt((e ** 2).mean())) if len(e) >= 6 else None
        out.append(row)
    return sorted(out, key=lambda r: -r["days_to_publication"])


def live_record(gdp: pd.Series) -> list[dict]:
    """Every nowcast actually published by a promoted run, against today's data."""
    rows = []
    for p in sorted(RUNS.glob("20*/peru_nowcast_official.csv")):
        man = p.parent / "manifest.json"
        if not man.exists() or json.loads(man.read_text()).get("status") != "success":
            continue
        r = pd.read_csv(p).iloc[0]
        q = pd.Period(str(r["quarter"]), freq="Q")
        ix = q.asfreq("M", "e").to_timestamp()
        out = float(gdp.loc[ix]) if ix in gdp.index else None
        rows.append({"run": p.parent.name, "as_of": str(r["as_of"])[:10], "quarter": str(q),
                     "days_to_publication": int(-r["days_to_publication"]),
                     "nowcast": _r(r["value"]), "outcome": _r(out),
                     "error": _r(None if out is None else out - float(r["value"]))})  # outcome - nowcast
    # one row per quarter: the last nowcast published before the outcome (runs sort by id)
    last = {}
    for row in rows:
        last[row["quarter"]] = row
    return sorted(last.values(), key=lambda x: x["quarter"])


# ----------------------------------------------------------------------------------
# chart shaping: Hugo only maps numbers to pixels (partial fig-series.html)
# ----------------------------------------------------------------------------------
TAG = {"g_pbim_yoy": "monthly GDP", "exp_sec3m": "surveys", "exp_eco3m": "surveys",
       "cem": "cement", "g_pbiq": "quarterly GDP"}


def segments(values) -> list[list]:
    """[[i, y], ...] runs without gaps, so a polyline never bridges a missing value."""
    out, cur = [], []
    for i, v in enumerate(values):
        if v is None or not np.isfinite(v):
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append([i, round(float(v), 3)])
    if cur:
        out.append(cur)
    return out


def band_segments(lo, hi) -> list[list]:
    out, cur = [], []
    for i, (a, b) in enumerate(zip(lo, hi)):
        if a is None or b is None or not (np.isfinite(a) and np.isfinite(b)):
            if cur:
                out.append(cur)
            cur = []
        else:
            cur.append([i, round(float(a), 3), round(float(b), 3)])
    if cur:
        out.append(cur)
    return out


def yrange(vals, pad=0.15, step=1.0):
    v = [float(x) for x in vals if x is not None and np.isfinite(x)]
    lo, hi = min(v), max(v)
    span = max(hi - lo, step)
    lo, hi = lo - pad * span, hi + pad * span
    return float(np.floor(lo / step) * step), float(np.ceil(hi / step) * step)


def move_label(move) -> str:
    tags = []
    for r in move["releases"]:
        t = TAG.get(r["series"], r["label"])
        p = r["period"].split(" ")[0] if " " in r["period"] else r["period"][-2:]
        lab = f"{t} {p}"
        if lab not in tags:
            tags.append(lab)
    return (", ".join(tags) if tags else "re-estimation") + " " + f"{move['delta']:+.2f}".replace("-", "\u2212")


def charts(data: dict) -> dict:
    out = {}
    # 1. the last two cycles in sequence: the last published quarter whole (greys,
    #    ending at its outcome), then the current one (colour: real-time 50/68 bands
    #    to today, then the fan of where the nowcast can still go). Each cycle spans
    #    120 days before its own publication; a short gap separates them, since in
    #    calendar time they overlap by about four weeks.
    path, fan, prev = data["path"], data["fan"], data.get("previous")
    D, GAP = 120, 14
    pub = pd.Timestamp(data["nowcast"]["publication_date"])
    off_cur = (D + 1 + GAP) if prev else 0
    n = off_cur + D + 1
    day = lambda d: (pd.Timestamp(d) - pub).days          # days to publication, <= 0
    ix = lambda dtp, off=off_cur: off + D + int(dtp)

    def dense(points, off, until=None):
        """Step-fill [(dtp, value)] onto the grid from the first point to ``until``."""
        out = [None] * n
        pts = sorted((ix(t, off), v) for t, v in points if t >= -D)
        if not pts:
            return out
        end = ix(until, off) if until is not None else pts[-1][0]
        k = 0
        for i in range(pts[0][0], end + 1):
            while k + 1 < len(pts) and pts[k + 1][0] <= i:
                k += 1
            out[i] = pts[k][1]
        return out

    x, tip = [""] * n, [""] * n
    qcur = data["nowcast"]["quarter"]
    for t in range(-D, 1):
        d = pub + pd.Timedelta(days=t)
        x[ix(t)] = f"{d:%-d %b}"
        tip[ix(t)] = f"{qcur} · {d:%-d %b %Y} · " + (f"{-t} days before GDP" if t else "GDP out")
    lines, bands, points, ticks, vlines = [], [], [], [], []
    if prev:
        ppub = pd.Timestamp(prev["publication_date"])
        for t in range(-D, 1):
            d = ppub + pd.Timedelta(days=t)
            x[ix(t, 0)] = f"{d:%-d %b}"
            tip[ix(t, 0)] = f"{prev['quarter']} · {d:%-d %b %Y} · " + \
                (f"{-t} days before GDP" if t else "GDP out")
        pp = prev["path"]
        pv = lambda f: dense([(p["days_to_publication"], f(p)) for p in pp], 0, until=-1)
        bands += [{"cls": "ch-band--prev68", "label": f"{prev['quarter']}: 68% band",
                   "step": True, "segments": band_segments(pv(lambda p: p["band"]["lo68"]),
                                                           pv(lambda p: p["band"]["hi68"]))},
                  {"cls": "ch-band--prev50", "label": f"{prev['quarter']}: 50% band",
                   "step": True, "segments": band_segments(pv(lambda p: p["band"]["lo50"]),
                                                           pv(lambda p: p["band"]["hi50"]))}]
        lines.append({"cls": "ch-line--prev", "label": f"{prev['quarter']} ensemble",
                      "segments": segments(pv(lambda p: p["value"]))})
        last = next(p["value"] for p in reversed(pp) if p["value"] is not None)
        points.append({"i": ix(0, 0), "y": prev["outcome"], "cls": "series__point--prev",
                       "lcls": "ch-label--prev",          # label on the side away from the line
                       "dy": 1.3 if last >= prev["outcome"] else -1.1,
                       "text": f"{prev['quarter']} out {prev['outcome']:.2f}"})
        ticks += [ix(-D, 0), ix(-60, 0), ix(0, 0)]
        vlines.append({"i": ix(0, 0), "text": f"{prev['quarter']} out"})
    now_dtp = day(path[-1]["date"])
    cur = lambda f: dense([(day(p["date"]), f(p)) for p in path], off_cur)
    bands += [{"cls": "ch-band--rt68", "label": "68% band", "segments": band_segments(
                  cur(lambda p: p["band"]["lo68"]), cur(lambda p: p["band"]["hi68"]))},
              {"cls": "ch-band--rt50", "label": "50% band", "segments": band_segments(
                  cur(lambda p: p["band"]["lo50"]), cur(lambda p: p["band"]["hi50"]))}]
    fz = {ix(f["days_to_publication"]): f for f in fan}
    fget = lambda k: [fz[i][k] if i in fz else None for i in range(n)]
    bands += [{"cls": "ch-band--fan68", "label": "68% range of the nowcast",
               "segments": band_segments(fget("lo68"), fget("hi68"))},
              {"cls": "ch-band--fan50", "label": "50% range of the nowcast",
               "segments": band_segments(fget("lo50"), fget("hi50"))}]
    for m, cls in (("P-MIDAS(leaders)", "ch-line--context"), ("Bridge(leaders)", "ch-line--ink"),
                   ("RW", "ch-line--muted")):
        seg = segments(dense([(day(p["date"]), p["members"].get(m)) for p in path
                              if p["members"].get(m) is not None], off_cur))
        if seg:                      # a silent model (no value yet) stays out of chart and legend
            lines.append({"cls": cls, "label": DISPLAY[m], "segments": seg})
    lines.append({"cls": "ch-line--accent", "label": f"{qcur} ensemble",
                  "segments": segments(cur(lambda p: p["value"]))})
    lines.append({"cls": "ch-line--proj", "label": "Today's nowcast, carried ahead",
                  "segments": segments([path[-1]["value"] if ix(now_dtp) <= i else None
                                        for i in range(n)])})
    notes = [{"i": ix(day(m["to"])), "y": m["after"], "n": m["n"], "text": move_label(m)}
             for m in data["ledger"] if day(m["to"]) >= -D]
    ticks += ([] if prev else [ix(-D)]) + [ix(-60), ix(0)]   # the gap is too narrow for two labels
    vlines += [{"i": ix(now_dtp), "text": "today"}, {"i": ix(0), "text": f"{qcur} out"}]
    allv = [v for ln in lines for sg in ln["segments"] for _, v in sg] + \
           [v for bd in bands for sg in bd["segments"] for _, lo_, hi_ in sg for v in (lo_, hi_)] + \
           [p["y"] for p in points]
    out["path"] = {"x": x, "xtip": tip, "xticks": ticks, "y": yrange(allv, step=0.5),
                   "lines": lines, "bands": bands, "notes": notes, "points": points,
                   "vlines": vlines, "unit": "%",
                   "aria": (f"The whole {prev['quarter']} nowcast cycle and its outcome, then "
                            if prev else "") + f"the {qcur} nowcast so far with real-time 50% "
                   "and 68% bands, member models and the range the nowcast can still move "
                   "through until GDP is published."}
    # 2. GDP growth: recent quarters and the nowcast with its 68% band
    hist = data["history"][-12:]
    n = data["nowcast"]
    xs = [h["quarter"] for h in hist] + [n["quarter"]]
    out["gdp"] = {"x": xs, "xticks": list(range(0, len(xs), 2)) + [len(xs) - 1],
                  "y": yrange([h["gdp_yoy"] for h in hist] + [n["lo68"], n["hi68"]], step=1.0),
                  "lines": [{"cls": "ch-line--ink", "label": "GDP growth",
                             "segments": segments([h["gdp_yoy"] for h in hist] + [None])}],
                  "points": [{"i": len(xs) - 1, "y": n["value"], "lo": n["lo68"], "hi": n["hi68"],
                              "text": f"nowcast {n['value']:.2f}"}],
                  "unit": "%", "aria": f"Real GDP growth, last {len(hist)} quarters, and the "
                  f"{n['quarter']} nowcast with its 68% band."}
    # 3-4. output gap and potential growth (UC), from 2000 to the nowcast quarter
    if "gap" in data:
        g = data["gap"]
        hist = [h for h in g["history"] if h["quarter"] >= GAP_SINCE]
        xs = [h["quarter"] for h in hist] + [g["nowcast"]["quarter"]]
        for key, field, now_field in (("gap", "gap", "gap"), ("potential", "potential_yoy",
                                                              "potential_yoy")):
            med = [h[field]["median"] for h in hist] + [None]
            lo = [h[field]["lo68"] for h in hist] + [None]
            hi = [h[field]["hi68"] for h in hist] + [None]
            nb = g["nowcast"][now_field]
            covid = [i for i, q in enumerate(xs) if q[:4] in ("2020", "2021")]
            visible = [v for i, v in enumerate(lo + hi + med) if v is not None
                       and (i % len(xs)) not in covid] + [nb["lo68"], nb["hi68"]]
            y0, y1 = yrange(visible, pad=0.05, step=1.0 if key == "potential" else 2.0)
            off = [i for i in covid if med[i] is not None and not (y0 <= med[i] <= y1)]
            out[key] = {"x": xs, "xticks": [i for i, q in enumerate(xs)
                                            if q.endswith("Q1") and int(q[:4]) % 4 == 0],
                        "y": [y0, y1], "clip": True,
                        "bands": [{"cls": "ch-band--inner", "segments": band_segments(lo, hi)}],
                        "lines": [{"cls": "ch-line--accent",
                                   "label": "Output gap" if key == "gap" else "Potential growth",
                                   "segments": segments(med)}],
                        "points": [{"i": len(xs) - 1, "y": nb["median"], "lo": nb["lo68"],
                                    "hi": nb["hi68"], "text": (f"{nb['median']:+.2f}"
                                    if key == "gap" else f"{nb['median']:.2f}").replace("-", "\u2212")}],
                        "offscale": [{"quarter": xs[i], "value": round(med[i], 1)} for i in off],
                        "unit": "%", "zero": key == "gap",
                        "aria": ("Output gap" if key == "gap" else "Potential growth")
                        + f" with a 68% credible band, {hist[0]['quarter'][:4]} to the nowcast quarter."}
    # 5. accuracy through the quarter
    acc = data["accuracy"]
    xs = [f"{a['days_to_publication']}" for a in acc]
    lines = []
    stroke = {"Adaptive-IC": "ch-line--accent", "Bridge(leaders)": "ch-line--ink",
              "P-MIDAS(leaders)": "ch-line--context", "RW": "ch-line--muted",
              "DFM (m/m)": "ch-line--alt2", "BVAR (monthly)": "ch-line--alt3",
              "Level carry": "ch-line--ref2"}
    shown = [m for m in data["models"] if m["id"] != "Q-AR"]          # Q-AR adds clutter, not news
    for m in sorted(shown, key=lambda m: m["id"] == COMBO):            # headline drawn last, on top
        seg = segments([a.get(m["id"]) for a in acc])
        if seg:
            cls = stroke.get(m["id"], "ch-line--ref" if m["role"] == "reference" else "ch-line--alt")
            lines.append({"cls": cls, "label": m["name"],
                          "segments": seg})
    out["accuracy"] = {"x": xs, "xticks": list(range(len(xs))), "zero": False,
                       "y": [0.0, yrange([a.get(m) for a in acc for m in MODEL_INFO], step=0.5)[1]],
                       "lines": lines, "unit": "", "aria": "Back-test RMSE by days before "
                       "publication, per model."}
    return out


# ----------------------------------------------------------------------------------
def build(run: Path, uc_path: Path | None, window_days: int) -> dict:
    man = json.loads((run / "manifest.json").read_text())
    off = pd.read_csv(run / "peru_nowcast_official.csv").iloc[0]
    nc = pd.read_parquet(run / "domestic/peru_gdp/nowcasts.parquet")
    nc["ref_quarter"] = pd.to_datetime(nc["ref_quarter"])
    wtab = pd.read_parquet(run / "domestic/peru_gdp/weights.parquet")
    wtab["ref_quarter"] = pd.to_datetime(wtab["ref_quarter"])
    summ = pd.read_csv(run / "domestic/peru_gdp/metrics/summary_last_10y_ex-COVID.csv",
                       index_col=0)
    gdp = pd.read_parquet(run / "data/peru_gdp/quarterly.parquet")["g_pbiq"].dropna()
    gdp.index = pd.to_datetime(gdp.index)

    members = [m.strip() for m in str(off["members"]).split("+")]
    delays = leader_delays()
    quarter = pd.Period(str(off["quarter"]), freq="Q")
    as_of = str(off["as_of"])[:10]
    lo, hi = band68(off["value"], off["sigma_left"], off["sigma_right"])
    pub = quarter.to_timestamp(how="end").normalize() + pd.Timedelta(days=GDP_DELAY_DAYS)

    ref, path, recon_err = quarter_path(nc, wtab, members)
    if recon_err > 0.01:
        raise SystemExit(f"weight reconstruction off by {recon_err:.3f}pp: refusing to "
                         "publish a decomposition that does not add up")
    # real-time 50/68 bands along the path: each reading with its own bin's scales
    sig, sig_for = bin_sigmas(run, off)
    for p in path:
        sl, sr = sig[info_bin(p["info_index"], META.ADAPTIVE["n_bins"])]
        p["band"] = {k: _r(v) for k, v in bands_at(p["value"], sl, sr).items()}
    b_now = path[-1]["band"]
    if abs(b_now["lo68"] - lo) > 1e-2 or abs(b_now["hi68"] - hi) > 1e-2:
        raise SystemExit("path band at today does not match the official 68% band")
    fan = fan_ahead(off, as_of, pub, nc)
    prev = previous_quarter(nc, ref, sig_for, META.ADAPTIVE["n_bins"])

    weights_now = parse_pairs(off.get("weights_realized"))
    last = path[-1]["members"]
    # every model the run scored, with its role: the headline, the ensemble members,
    # challengers (scored, shown, not in the headline) and reference benchmarks
    ids = [COMBO] + [m for m in summ.index if m != COMBO]

    def role(m):
        if m == COMBO:
            return "headline"
        if m in members:
            return "member"
        return "reference" if m in REFERENCE else "challenger"

    models = []
    def family(m):
        if m not in FAMILY:
            raise SystemExit(f"model {m!r} has no family in products/site_export.py:FAMILY")
        return FAMILY[m]

    for m in sorted(ids, key=lambda m: (FAMILY_ORDER[family(m)], ROLE_ORDER[role(m)],
                                        ids.index(m))):
        s = summ.loc[m] if m in summ.index else None
        kind, desc = MODEL_INFO.get(m, ("Model", ""))
        models.append({
            "id": m, "name": DISPLAY.get(m, m), "type": kind, "description": desc,
            "role": role(m), "family": family(m),
            "nowcast": _r(off["value"] if m == COMBO else last.get(m)),
            "weight": _r(weights_now.get(m, 0.0)) if role(m) == "member" else None,
            "in_ensemble": role(m) in ("headline", "member"),
            "rmse": _r(s["rmse_common"]) if s is not None else None,
            "rel_rw": _r(s["rel_RW"]) if s is not None else None,
            "coverage": _r(s["finite"]) if s is not None else None,
            "best": m == COMBO})

    hist = gdp[gdp.index >= gdp.index.max() - pd.DateOffset(years=5)]
    out = {
        "as_of": as_of, "run_id": run.name, "code_version": man.get("code_version"),
        "evaluation": man.get("evaluation_regime"),
        "target": "Real GDP, year-on-year growth (%), seasonally adjusted (BCRP PN02538AQ)",
        "nowcast": {"quarter": str(quarter), "value": _r(off["value"], 2),
                    "lo68": _r(lo, 2), "hi68": _r(hi, 2),
                    "lo50": _r(b_now["lo50"], 2), "hi50": _r(b_now["hi50"], 2),
                    "skew": "upside" if off["sigma_right"] > off["sigma_left"] else "downside",
                    "days_to_publication": int(-off["days_to_publication"]),
                    "publication_date": str(pub.date()),
                    "information_index": _r(off["information_index"], 3),
                    "model": DISPLAY[COMBO]},
        "change": change_since(path, window_days, delays),
        "ledger": ledger(path, delays),
        "path": path,
        "fan": fan,
        "previous": prev,
        "clock": information_clock(quarter, as_of, delays),
        "models": models,
        "families": [dict(f, n=sum(m["family"] == f["id"] for m in models)) for f in FAMILIES],
        "accuracy": accuracy_by_day(nc, as_of, [m["id"] for m in models]),
        "record": live_record(gdp),
        "history": [{"quarter": q_label(ix), "gdp_yoy": _r(v, 2)} for ix, v in hist.items()],
    }
    if uc_path is not None:
        out["gap"] = json.loads(Path(uc_path).read_text())
    out["next_update"] = next_update(as_of)
    out["charts"] = charts(out)
    return out


# Bulletins go out on the 8th and the 22nd: the day after the business surveys (~7th)
# and the day after monthly GDP and cement (~21st), the two monthly information events
# that move the leading indicators (owner decision, 2026-12-04).
PUBLICATION_DAYS = (8, 22)


def next_update(as_of) -> str:
    d = pd.Timestamp(as_of).normalize()
    for k in range(1, 40):
        t = d + pd.Timedelta(days=k)
        if t.day in PUBLICATION_DAYS:
            return str(t.date())
    raise ValueError("no publication day within 40 days")


def write_site(data: dict, site: Path) -> list[Path]:
    written = []
    dd = site / "data" / "nowcast"
    api = site / "static" / "data" / "nowcast"
    (api / "vintages").mkdir(parents=True, exist_ok=True)
    dd.mkdir(parents=True, exist_ok=True)

    def dump(path: Path, obj):
        path.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
        written.append(path)

    dump(dd / "peru.json", data)
    dump(api / "latest.json", data)
    dump(api / "vintages" / f"{data['as_of']}.json", data)

    def csv(name, frame):
        p = api / name
        frame.to_csv(p, index=False)
        written.append(p)

    rows = []
    for p in data["path"]:
        rows.append({"origin_date": p["date"], "quarter": data["nowcast"]["quarter"],
                     "nowcast": p["value"], **p["band"], "information_index": p["info_index"],
                     **{f"member_{k}": v for k, v in p["members"].items()}})
    csv("nowcast_path.csv", pd.DataFrame(rows))
    csv("nowcast_fan.csv", pd.DataFrame(data["fan"]).assign(quarter=data["nowcast"]["quarter"]))
    csv("models.csv", pd.DataFrame(data["models"]).drop(columns=["description"]))
    csv("accuracy.csv", pd.DataFrame(data["accuracy"]))
    csv("gdp_quarterly.csv", pd.DataFrame(data["history"]))
    if "gap" in data:
        g = data["gap"]
        csv("output_gap.csv", pd.DataFrame([{
            "quarter": h["quarter"], "gdp_yoy": h["gdp_yoy"],
            "gap": h["gap"]["median"], "gap_lo68": h["gap"]["lo68"], "gap_hi68": h["gap"]["hi68"],
            "potential_yoy": h["potential_yoy"]["median"],
            "potential_lo68": h["potential_yoy"]["lo68"],
            "potential_hi68": h["potential_yoy"]["hi68"]} for h in g["history"]]))
    return written


def _signed(x: float) -> str:
    return f"{x:+.2f}".replace("-", "\u2212")


def write_bulletin(data: dict, site: Path) -> Path:
    """A snapshot post: numbers frozen in front matter, prose generated from them."""
    n, c = data["nowcast"], data["change"]
    d = pd.Timestamp(data["as_of"])
    verb = ("unchanged" if abs(c["delta"] or 0) < 0.005 else
            ("up" if c["delta"] > 0 else "down") + f" {abs(c['delta']):.2f} pp")
    title = f"Peru GDP nowcast, {d:%-d %B %Y}"
    lines = [f"The nowcast of Peru's real GDP growth in {n['quarter']} stands at "
             f"**{n['value']:.2f}%** year on year (68% band {n['lo68']:.2f} to "
             f"{n['hi68']:.2f}), {verb} since {pd.Timestamp(c['from']):%-d %B}."]
    if c["parts"]:
        for p in c["parts"]:
            if p["kind"] == "data":
                lines.append(f"- {p['label']}: {_signed(p['value'])} pp (model moved from "
                             f"{p['member_from']:.2f} to {p['member_to']:.2f}, weight {p['weight']:.2f})")
            else:
                extra = f" ({', '.join(p['entered'])} entered)" if p.get("entered") else ""
                lines.append(f"- {p['label']}: {_signed(p['value'])} pp{extra}")
    if c["releases"]:
        rel = "; ".join(f"{r['label']} ({r['period']})" for r in c["releases"])
        lines.append(f"\nReleases that reached the models in the window: {rel}.")
    nxt = data["clock"]["upcoming"][:3]
    if nxt:
        lines.append("\nNext on the calendar: " + "; ".join(
            f"{r['label']} {r['period']} on {pd.Timestamp(r['date']):%-d %b}" for r in nxt) + ".")
    if "gap" in data:
        g = data["gap"]["nowcast"]
        lines.append(f"\nAt this nowcast, the output gap in {n['quarter']} is "
                     f"{_signed(g['gap']['median'])}% of potential and potential growth "
                     f"{g['potential_yoy']['median']:.2f}% (Bayesian UC model, preliminary).")
    fm = {
        "title": title, "date": data["as_of"], "draft": False,
        "description": f"{n['quarter']} nowcast {n['value']:.2f}%, {verb}.",
        "nowcast": {k: n[k] for k in ("quarter", "value", "lo68", "hi68",
                                      "days_to_publication", "information_index")},
        "change": {k: c[k] for k in ("from", "to", "before", "after", "delta")},
        "parts": c["parts"], "releases": c["releases"], "run_id": data["run_id"],
    }
    path = site / "content" / "nowcast" / "bulletins" / f"{data['as_of']}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(lines) + "\n"
    path.write_text("---\n" + json.dumps(fm, indent=1, ensure_ascii=False) + "\n---\n\n" + body)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True, type=Path)
    ap.add_argument("--run", default="latest")
    ap.add_argument("--uc", type=Path, default=None)
    ap.add_argument("--window-days", type=int, default=14)
    ap.add_argument("--no-bulletin", action="store_true")
    a = ap.parse_args(argv)
    run = (RUNS / a.run).resolve()
    data = build(run, a.uc, a.window_days)
    files = write_site(data, a.site)
    if not a.no_bulletin:
        files.append(write_bulletin(data, a.site))
    n = data["nowcast"]
    print(f"[site] {run.name}: {n['quarter']} = {n['value']:.2f}% "
          f"[68% {n['lo68']:.2f}, {n['hi68']:.2f}] | {len(data['ledger'])} moves | "
          f"{len(files)} files -> {a.site}")
    for f in files:
        print("   ", f.relative_to(a.site))


if __name__ == "__main__":
    main()
