"""Nowcast-anchored output gap and potential growth for Peru (UC-SV[c]-COVID).

Model (owner decision, 2026-12-05): UC-SV[c]-COVID of the authors' trend-cycle
paper (MATLAB trend_cycle_toolbox), ported to ``cycle/ucsv.py``: local-linear
trend with an AR(1) mean-reverting drift, an AR(2) cycle with random-walk
stochastic volatility, and Lenza-Primiceri pandemic scales (three free factors
from 2020Q1, then geometric decay) on the cycle, trend-level and trend-growth
shocks. Priors follow the paper's universal rules (calibrate_priors.m;
ucsv.RULES); 50,000 Gibbs sweeps, 10,000 burn-in, thinning 10 (4,000 kept draws),
as in the paper. The port reproduces the published Peru 1994Q1-2025Q4 posterior
(notebooks/peru/ucsv_replication, git-ignored).

Sample: the project's seasonally adjusted panel, from 1994Q1 (the paper's headline
sample start); the exported history starts in 1995Q1, the first quarter with a
year-on-year potential growth (owner decision, 2026-12-05).

Augmentation: the parameters are estimated on the published sample; for each
posterior draw the sample is extended to T+8 with one GDP path of the published
BVAR fan (h0 = the published nowcast density; the run's scenario payload, paired
at random), the variance paths are continued (cycle log volatility by its random
walk, pandemic scales by their tail) and (tau, g) are redrawn from their exact
conditional given the extended sample (ucsv.states_given). Lab evidence for the
device (on the earlier homoskedastic UC, notebooks/peru/uc_augment/REPORT.md): it
lowers the RMSE of end-point revisions by 9% (pooled, p = 0.02) and of potential
growth by 17%, but leaves the end-point bias unchanged.

Pieces (60% bands, as the nowcast's headline band; owner, 2026-12-05): history and the nowcast quarter (gap; potential growth, the
YoY change of the trend; potential growth averaged over the two years to the
nowcast quarter); "given state", the nowcast's spread around the median trend
level of its quarter; the forecast quarters T+2..T+8 (exported, not published).

YoY -> level: seasonal factors cancel in four-quarter differences, so
y_SA(Q) = y_SA(Q-4) + g, because the published nowcast g is 100*(log Y_Q -
log Y_{Q-4}) (core.backtest.yoy_from_levels), not a percent change.

Production runs it as stage 4 of ``pipeline.main`` (``pipeline/stages/cycle.py``),
which writes ``cycle/peru_output_gap.json`` into the run; ``publish.site_export``
reads it from there. By hand, on a promoted run:

    .venv-macos/bin/python -m cycle.uc_gap --run <run_id> --out <file.json>
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from cycle import ucsv

REPO = Path(__file__).resolve().parents[1]
RUNS = REPO / "output" / "runs"
SA = REPO / "input" / "peru" / "quarterly_sa_spec3.parquet"

SAMPLE_START = "1994Q1"            # the paper's headline sample start
COVID_T0 = "2020Q1"                # first pandemic quarter
CHAIN = {"nloop": 50000, "burnin": 10000, "thin": 10, "seed": 12345}   # the paper's
GAP_LEVEL = 60                     # central credible band, % (the site's headline level)
LV = {f"lo{GAP_LEVEL}": (1 - GAP_LEVEL / 100) / 2, "median": .5,
      f"hi{GAP_LEVEL}": (1 + GAP_LEVEL / 100) / 2}


HP_LAMBDA = 1600.0                 # the quarterly convention (Hodrick and Prescott, 1997)


def hp_trend(y: np.ndarray, lam: float = HP_LAMBDA) -> np.ndarray:
    """Two-sided Hodrick-Prescott trend: argmin sum (y - t)^2 + lam sum (D2 t)^2,
    i.e. t = (I + lam D'D)^{-1} y with D the second-difference matrix."""
    y = np.asarray(y, float)
    n = y.size
    D = np.zeros((n - 2, n))
    for i in range(n - 2):
        D[i, i:i + 3] = (1.0, -2.0, 1.0)
    return np.linalg.solve(np.eye(n) + lam * D.T @ D, y)


def _b(x):
    x = np.asarray(x, float)
    return {k: float(np.quantile(x, q)) for k, q in LV.items()}


def load_y(path, start=SAMPLE_START):
    sa = pd.read_parquet(path)["pbiq"].dropna().astype(float)
    sa.index = pd.DatetimeIndex(sa.index)
    y = 100.0 * np.log(sa)
    return y[y.index.to_period("Q") >= pd.Period(start, freq="Q")]


def growth_to_levels(y_hist: np.ndarray, g: np.ndarray) -> np.ndarray:
    """Levels of 100*log GDP for T+1..T+H from year-on-year LOG growth paths:
    y(T+h) = y(T+h-4) + g_h, recursively. g: (D, H)."""
    g = np.atleast_2d(np.asarray(g, float))
    base = np.asarray(y_hist, float)[-4:]
    lv = np.empty_like(g)
    for h in range(g.shape[1]):
        lv[:, h] = (base[h] if h < 4 else lv[:, h - 4]) + g[:, h]
    return lv


def forecast_paths(payload: dict, quarter: str) -> np.ndarray:
    """(D, H) year-on-year GDP growth paths for the nowcast quarter and the next
    H-1: one simulated path per BVAR draw of the published scenario payload, with
    the always-on conditions only (h0 pinned to the published nowcast density,
    China's unpublished h0 to its satellite, observed data), i.e. the published
    fan's own joint distribution (forecast.scenario.Engine.solve)."""
    from forecast.scenario import Engine

    if payload["quarters"][0] != quarter:
        raise ValueError(f"scenario payload starts at {payload['quarters'][0]}, the nowcast "
                         f"is for {quarter}: run and payload disagree")
    Y, _ = Engine(payload).solve()
    return Y[:, :, payload["order"].index(payload["target"])]


def estimate(y, row, payload, since="1995Q1", chain=CHAIN, seed=7):
    """Gap and potential growth from UC-SV[c]-COVID on y extended with the nowcast
    and the forecast (module docstring)."""
    per = y.index.to_period("Q")
    last = per[-1]
    if "mode" not in row or pd.isna(row["mode"]):
        raise ValueError("the official nowcast has no fitted mode (old format): rerun the "
                         "nowcast stage")
    mode, sl, sr = float(row["mode"]), float(row["sigma_left"]), float(row["sigma_right"])
    Q = pd.Period(str(row["quarter"]), freq="Q")
    if Q != last + 1:
        raise ValueError(f"nowcast quarter {Q} must follow the last published quarter {last}")
    d0 = payload.get("h0_density", {}).get(payload["target"], {})
    if abs(float(d0.get("mode", np.nan)) - mode) > 1e-6:
        raise ValueError("the scenario payload's h0 density is not the official nowcast's")

    yv = y.to_numpy(float)
    T = len(yv)
    hit = np.flatnonzero(per == pd.Period(COVID_T0, freq="Q"))
    t0 = int(hit[0]) if hit.size else None
    t_start = time.time()
    f = ucsv.fit(yv, t0, verbose=False, **chain)
    secs = time.time() - t_start

    G = forecast_paths(payload, str(Q))                       # (Dv, H) log YoY %
    H = G.shape[1]
    L = growth_to_levels(yv, G)                               # (Dv, H) 100 log levels
    n = len(f.draws["loglik"])
    rng = np.random.default_rng(seed)
    pair = rng.permutation(np.resize(np.arange(G.shape[0]), n))
    Yx = np.concatenate([np.tile(yv, (n, 1)), L[pair]], axis=1)
    trend, _ = ucsv.states_given(f, Yx, np.arange(n), rng)
    cycle = Yx - trend
    pot = trend[:, 4:] - trend[:, :-4]                        # pot[:, k-4] = tau_k - tau_{k-4}
    aug_secs = time.time() - t_start - secs

    # benchmark: HP (lambda 1600) on the same sample, extended with the published
    # nowcast and forecast MEDIAN path (the usual end-point fix; one path, no draws)
    yhp = np.concatenate([yv, growth_to_levels(yv, np.median(G, axis=0))[0]])
    thp = hp_trend(yhp)
    hp_gap, hp_pot = yhp - thp, np.r_[[np.nan] * 4, thp[4:] - thp[:-4]]

    quarters = [str(p) for p in per] + [str(Q + h) for h in range(H)]
    gap_q, pot_q = cycle[:, T], pot[:, T - 4]
    gap_given = L[pair, 0] - np.median(trend[:, T])
    n_h = int((per >= pd.Period(since, freq="Q")).sum())
    hist_rows = [{"quarter": quarters[k],
                  "gdp_yoy": float(yv[k] - yv[k - 4]) if k >= 4 else None,
                  "gap": _b(cycle[:, k]),
                  "potential_yoy": _b(pot[:, k - 4]) if k >= 4 else None,
                  "hp_gap": float(hp_gap[k]),
                  "hp_potential_yoy": float(hp_pot[k]) if k >= 4 else None}
                 for k in range(T - n_h, T)]
    fc_rows = [{"quarter": quarters[k], "h": k - T,
                "gdp_yoy": _b(Yx[:, k] - Yx[:, k - 4]),
                "gap": _b(cycle[:, k]), "potential_yoy": _b(pot[:, k - 4])}
               for k in range(T + 1, T + H)]
    crit = ucsv.criteria(f)
    return {
        "model": "UC-SV[c]-COVID: local-linear trend with AR(1) drift, AR(2) cycle with "
                 "random-walk stochastic volatility, Lenza-Primiceri pandemic scales on "
                 "all three shocks; Gibbs sampler (cycle/ucsv.py, port of the authors' "
                 "MATLAB trend_cycle_toolbox)",
        "covid_t0": COVID_T0, "chain": chain,
        "priors": {k: float(v) for k, v in f.diag.items() if np.isscalar(v)},
        "parameters": ucsv.param_table(f),
        "criteria": {k: round(v, 3) for k, v in crit.items()},
        "augmentation": {"horizon": H, "paths": int(G.shape[0]), "source":
                         "published BVAR fan (scenario payload), h0 = the nowcast density",
                         "method": "per posterior draw: y extended with one forecast path, "
                                   "variance paths continued, states redrawn exactly"},
        "data": "100*log real GDP, BCRP PN02538AQ (S/ 2007), seasonally adjusted (X13)",
        "sample": [str(per[0]), str(last)],
        "draws": n, "bands": [GAP_LEVEL],
        "last_published": str(last),
        "nowcast": {"quarter": str(Q), "mode": mode, "sigma_left": sl, "sigma_right": sr,
                    "as_of": str(row.get("as_of", "")),
                    "gap": _b(gap_q), "gap_given_state": _b(gap_given),
                    "potential_yoy": _b(pot_q),
                    # medium-term potential growth: the average over the two years to
                    # the nowcast quarter, (tau_T - tau_{T-8}) / 2, per draw
                    "potential_2y": _b((trend[:, T] - trend[:, T - 8]) / 2.0),
                    "hp_gap": float(hp_gap[T]), "hp_potential_yoy": float(hp_pot[T])},
        "benchmark": {"name": "HP filter", "lambda": HP_LAMBDA,
                      "method": "two-sided Hodrick-Prescott trend of the same 100*log GDP, "
                                "sample extended with the published nowcast and forecast "
                                "median path"},
        "history": hist_rows,
        "forecast": fc_rows,
        "seconds": {"fit": round(secs, 1), "augment": round(aug_secs, 1)},
    }


def _fmt(b):
    lo, hi = (b[f"{s}{GAP_LEVEL}"] for s in ("lo", "hi"))
    return f"{b['median']:+.2f}  [{GAP_LEVEL}% {lo:+.2f},{hi:+.2f}]"


def from_run(run, sa=SA, since="1995Q1") -> dict:
    """The UC payload of a run directory: its official nowcast, its BVAR scenario
    payload and its data snapshot, with the quarterly SA levels of the same vintage
    (``input/peru/quarterly_sa_spec3.parquet``, pinned by the run)."""
    run = Path(run)
    row = pd.read_csv(run / "peru_nowcast_official.csv").iloc[0]
    payload = json.loads((run / "peru_gdp_scenario.json").read_text())
    y = load_y(sa)
    # the SA levels must be the run's vintage: their YoY is the run's target
    g = pd.read_parquet(run / "data" / "peru_gdp" / "quarterly.parquet")["g_pbiq"].dropna()
    yy = (y - y.shift(4)).dropna()
    common = yy.index.intersection(pd.DatetimeIndex(g.index))
    if len(common) == 0 or np.abs(yy[common] - g.reindex(common)).max() > 1e-6 \
            or yy.index[-1] != pd.DatetimeIndex(g.index)[-1]:
        raise ValueError(f"{sa} is not the vintage of run {run.name}")
    out = estimate(y, row, payload, since)
    out["run_id"] = run.name
    return out


def summary(out: dict) -> list[str]:
    """The console lines of a payload."""
    n, h, c = out["nowcast"], out["history"][-1], out["criteria"]
    return [f"run {out['run_id']}; sample {out['sample'][0]}..{out['sample'][1]}, "
            f"{out['draws']} draws, fit {out['seconds']['fit']:.0f}s; DIC {c['DIC']:.1f}, "
            f"WAIC {c['WAIC']:.1f}",
            "parameters: " + str({k: round(v[0], 3) for k, v in out["parameters"].items()}),
            f"nowcast {n['quarter']}: mode {n['mode']:.2f}% (TPN sl {n['sigma_left']:.2f}, "
            f"sr {n['sigma_right']:.2f})",
            f"  gap (full):         {_fmt(n['gap'])}",
            f"  gap (given state):  {_fmt(n['gap_given_state'])}",
            f"  potential growth:   {_fmt(n['potential_yoy'])}",
            f"  potential, 2y avg:  {_fmt(n['potential_2y'])}",
            f"  gap {h['quarter']} (smoothed): {_fmt(h['gap'])}"]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", default="latest", help="run id under output/runs, or a path")
    p.add_argument("--sa", default=str(SA), help="quarterly SA parquet (column pbiq)")
    p.add_argument("--since", default="1995Q1", help="first quarter of the exported history")
    p.add_argument("--out", required=True, help="the payload file to write")
    a = p.parse_args(argv)
    try:
        out = from_run((RUNS / a.run).resolve(), a.sa, a.since)
    except ValueError as exc:
        raise SystemExit(str(exc))
    path = Path(a.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    print("\n".join(summary(out)))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
