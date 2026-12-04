"""Nowcast-anchored output gap and potential growth for Peru (Bayesian UC placeholder).

Model: MacroPy.UCTrendCycle, a Bayesian unobserved-components model with an AR(1)
drift (trend growth), an AR(2) cycle and Lenza-Primiceri COVID variance scales
(covid_t0 = 2020Q1), estimated by Gibbs sampling on y = 100*log(SA real GDP).
It is a placeholder for the author's UC-SV-COVID model (MATLAB trend_cycle_toolbox,
to be ported to MacroPy); the Python port has no stochastic volatility.

Pieces (68% bands only):
* history: smoothed gap and potential growth (YoY % of the trend);
* nowcast quarter: the published nowcast enters as a hard restriction on y in the
  model's own conditional forecast; its uncertainty is integrated by pooling
  conditional draws over draws from the published two-piece normal
  (peru_nowcast_official.csv: value = mode, sigma_left, sigma_right). The
  "given state" gap anchors the past states, so it isolates nowcast uncertainty
  from trend-level uncertainty;
* real time: the model re-estimated on samples ending at each of the last N quarters,
  recording the end-point gap and potential growth (quasi-real-time: latest-vintage
  data, truncated, so it measures end-point revision, not data revision).

YoY -> level: seasonal factors cancel in four-quarter differences, so
y_SA(Q) = y_SA(Q-4) + 100*log(1 + g/100).

Environment: UCTrendCycle needs MacroPy >= 0.3.3, newer than the pinned wheel
(0.1.11 in .venv-macos). Until the pin moves, run against the local checkout:

    PYTHONPATH=../../MacroPy/src python3.11 -m products.uc_gap

Output: output/uc/<as_of>.json (git-ignored), read by products.site_export --uc.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
RUNS = REPO / "output" / "runs"
SA = REPO / "input" / "peru" / "quarterly_sa_spec3.parquet"
OUT = REPO / "output" / "uc"

LV = {"lo68": .16, "median": .5, "hi68": .84}


def bands(x, axis=0):
    x = np.asarray(x, float)
    return {k: np.quantile(x, q, axis=axis) for k, q in LV.items()}


def load_y(path):
    sa = pd.read_parquet(path)["pbiq"].dropna().astype(float)
    sa.index = pd.DatetimeIndex(sa.index)
    y = 100.0 * np.log(sa)
    y.index.freq = pd.infer_freq(y.index)
    return y


def fit(y, draws, seed=1):
    from MacroPy import UCTrendCycle          # MacroPy >= 0.3.3 (see module docstring)
    m = UCTrendCycle(y, drift="ar1", covid_t0="2020Q1",
                     post_draws=draws, burnin=0.5, seed=seed)
    m.sample_posterior()
    return m


def tpn_draws(mode, sl, sr, n, rng):
    """Two-piece normal: left half with sd sl, right half with sd sr, common mode."""
    left = rng.random(n) < sl / (sl + sr)
    z = np.abs(rng.standard_normal(n))
    return np.where(left, mode - sl * z, mode + sr * z)


def _b(x):
    return {k: float(v) for k, v in bands(x).items()}


def estimate(y, row, draws=10000, nowcast_draws=40, since="2000Q1", realtime=16, rt_draws=4000):
    per = y.index.to_period("Q")
    last = per[-1]
    mode, sl, sr = float(row["value"]), float(row["sigma_left"]), float(row["sigma_right"])
    Q = pd.Period(str(row["quarter"]), freq="Q")
    if Q != last + 1:
        raise SystemExit(f"nowcast quarter {Q} must follow the last published quarter {last}")
    base = float(y.iloc[list(per).index(Q - 4)])

    t0 = time.time()
    m = fit(y, draws)
    secs = time.time() - t0
    trend, cycle = np.asarray(m.draws["trend"]), np.asarray(m.draws["cycle"])   # (n, T)
    pot_yoy = trend[:, 4:] - trend[:, :-4]                                       # % YoY (log approx)

    # nowcast quarter: pool conditional draws over the nowcast density
    rng = np.random.default_rng(7)
    gap_q, pot_q, gap_anch = [], [], []
    for g in tpn_draws(mode, sl, sr, nowcast_draws, rng):
        cond = {str(Q): base + 100.0 * np.log1p(g / 100.0)}
        cf = m.conditional_forecast(fhor=1, conditions=cond)
        gap_q.append(cf["cycle"][:, 0])
        pot_q.append(cf["trend"][:, 0] - trend[:, -4])      # trend(Q) - trend(Q-4)
        ca = m.conditional_forecast(fhor=1, conditions=cond, anchor_states=True)
        gap_anch.append(ca["cycle"][:, 0])
    gap_q, pot_q, gap_anch = map(np.concatenate, (gap_q, pot_q, gap_anch))

    # history
    n_h = int((per >= pd.Period(since, freq="Q")).sum())
    hb_gap, hb_pot = bands(cycle[:, -n_h:]), bands(pot_yoy[:, -n_h:])
    pos = {ix: k for k, ix in enumerate(y.index)}
    hist_rows = []
    for j, ix in enumerate(y.index[-n_h:]):
        k = pos[ix]
        hist_rows.append({
            "quarter": str(ix.to_period("Q")),
            "gdp_yoy": float(y.iloc[k] - y.iloc[k - 4]) if k >= 4 else None,
            "gap": {kk: float(v[j]) for kk, v in hb_gap.items()},
            "potential_yoy": {kk: float(v[j]) for kk, v in hb_pot.items()},
        })

    # quasi-real-time end points
    rt = []
    t1 = time.time()
    for k in range(realtime, 0, -1):
        yk = y.iloc[:len(y) - k + 1]
        mk = fit(yk, rt_draws, seed=11)
        tk = np.asarray(mk.draws["trend"])
        rt.append({"quarter": str(yk.index[-1].to_period("Q")),
                   "gap": _b(np.asarray(mk.draws["cycle"])[:, -1]),
                   "potential_yoy": _b(tk[:, -1] - tk[:, -5])})
    rt_secs = time.time() - t1

    return {
        "model": "Bayesian unobserved components (AR(1) trend growth, AR(2) cycle) with "
                 "Lenza-Primiceri COVID variance scales; MacroPy.UCTrendCycle, Gibbs sampler",
        "placeholder_for": "UC-SV-COVID (author's MATLAB trend_cycle_toolbox)",
        "data": "100*log real GDP, BCRP PN02538AQ (S/ 2007), seasonally adjusted (X13)",
        "sample": [str(per[0]), str(last)],
        "draws": draws, "bands": [68],
        "last_published": str(last),
        "nowcast": {"quarter": str(Q), "mode": mode, "sigma_left": sl, "sigma_right": sr,
                    "as_of": str(row.get("as_of", "")),
                    "gap": _b(gap_q), "gap_given_state": _b(gap_anch),
                    "potential_yoy": _b(pot_q)},
        "history": hist_rows,
        "realtime": rt,
        "seconds": {"fit": round(secs, 1), "realtime": round(rt_secs, 1)},
    }


def _fmt(b):
    return f"{b['median']:+.2f}  [68% {b['lo68']:+.2f},{b['hi68']:+.2f}]"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--run", default="latest", help="run id under output/runs (default: latest)")
    p.add_argument("--sa", default=str(SA), help="quarterly SA parquet (column pbiq)")
    p.add_argument("--draws", type=int, default=10000)
    p.add_argument("--nowcast-draws", type=int, default=40)
    p.add_argument("--since", default="2000Q1", help="first quarter of the exported history")
    p.add_argument("--realtime", type=int, default=16, help="real-time end points")
    p.add_argument("--rt-draws", type=int, default=4000)
    p.add_argument("--out", default=None, help="default: output/uc/<as_of>.json")
    a = p.parse_args(argv)

    run = (RUNS / a.run).resolve()
    row = pd.read_csv(run / "peru_nowcast_official.csv").iloc[0]
    y = load_y(a.sa)
    out = estimate(y, row, a.draws, a.nowcast_draws, a.since, a.realtime, a.rt_draws)
    out["run_id"] = run.name

    path = Path(a.out) if a.out else OUT / f"{out['nowcast']['as_of'] or run.name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))

    n, h = out["nowcast"], out["history"][-1]
    print(f"run {run.name}; sample {out['sample'][0]}..{out['sample'][1]}, draws {a.draws}, "
          f"fit {out['seconds']['fit']:.0f}s, real-time {out['seconds']['realtime']:.0f}s")
    print(f"nowcast {n['quarter']}: mode {n['mode']:.2f}% (TPN sl {n['sigma_left']:.2f}, sr {n['sigma_right']:.2f})")
    print(f"  gap (full):         {_fmt(n['gap'])}")
    print(f"  gap (given state):  {_fmt(n['gap_given_state'])}")
    print(f"  potential growth:   {_fmt(n['potential_yoy'])}")
    print(f"  gap {h['quarter']} (smoothed): {_fmt(h['gap'])}")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
