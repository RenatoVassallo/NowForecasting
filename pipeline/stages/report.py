"""Stage 5: the run log, ``report.md``, quoting exactly what the website publishes.

The product is the website edition (``publish/site_export.py``); this file is
the run's own record of it, so its Peru numbers follow the site's rules:

* the nowcast is the official artifact's value, with the shortest bands of its
  anchored two-piece normal at 30/60/90 (``peru_nowcast_official.csv``);
* GDP growth this year and next, with the bands of the fan's draws summed into
  the calendar year (``forecast.annual``);
* the forecast path is that nowcast at h=0 and the BVAR fan's quantiles from h=1
  (``peru_gdp_var_fan.csv``), the rows of the site's forecast table and CSV;
* the output gap and potential growth of the nowcast quarter, with their 60%
  bands (``cycle/peru_output_gap.json``).

Those are the site's four headline numbers. Everything else is operational: the
satellite, the data news, the stage log.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

LEVELS = (0.30, 0.60, 0.90)        # the site's bands (publish/site_export.py:LEVELS)
PCT = [int(round(100 * x)) for x in LEVELS]


def nowcast_bands(off) -> dict:
    """lo30/hi30 ... lo90/hi90 of the official density (shortest, mode inside)."""
    from forecast.fan_mc import tpn_shortest_bands

    lo, hi = tpn_shortest_bands(np.array([off["mode"]], float),
                                np.array([off["sigma_left"]], float),
                                np.array([off["sigma_right"]], float), LEVELS)
    out = {}
    for k, p in enumerate(PCT):
        out[f"lo{p}"], out[f"hi{p}"] = float(lo[0, k]), float(hi[0, k])
    return out


def published_path(root: Path) -> pd.DataFrame | None:
    """The site's forecast rows: h=0 the nowcast and its bands, h>=1 the BVAR fan."""
    root = Path(root)
    off = pd.read_csv(root / "peru_nowcast_official.csv").iloc[0]
    row0 = {"h": 0, "quarter": str(off["quarter"]), "central": float(off["value"]),
            **nowcast_bands(off)}
    f = root / "peru_gdp_var_fan.csv"
    if not f.exists():
        return None
    fan = pd.read_csv(f).sort_values("h")
    rows = [row0] + [{"h": int(r.h), "quarter": str(r.quarter), "central": float(r.median),
                      **{f"{s}{p}": float(getattr(r, f"{s}{p}"))
                         for p in PCT for s in ("lo", "hi")}}
                     for r in fan.itertuples() if r.h >= 1]
    return pd.DataFrame(rows)


def _rng(r, p) -> str:
    return f"[{r[f'lo{p}']:.2f}, {r[f'hi{p}']:.2f}]"


def peru_section(root: Path) -> list[str]:
    root = Path(root)
    off = pd.read_csv(root / "peru_nowcast_official.csv").iloc[0]
    b = nowcast_bands(off)
    members = " | ".join(m.replace(":", " ") for m in str(off["member_values"]).split("|"))
    pub = pd.Timestamp(off["as_of"]) + pd.Timedelta(days=abs(int(off["days_to_publication"])))
    out = ["## Peru real GDP, YoY % (the published numbers)", "",
           f"**Nowcast for {off['quarter']}: {off['value']:.2f}**, "
           + ", ".join(f"{p}% {_rng(b, p)}" for p in PCT) + "  ",
           f"_{off['adaptive_name']} (equal weights: {members}); information index "
           f"{off['information_index']:.2f}; GDP publishes about "
           f"{pub:%d %b %Y}._", ""]
    years = []
    try:
        from forecast.annual import from_run as annual_from_run

        years = annual_from_run(root)
    except Exception as exc:                                  # explanatory only
        out += [f"GDP growth by year: not computed ({type(exc).__name__}: {exc}).", ""]
    for an in years:
        b = an.get("band") or {}
        band = f", 60% [{b['lo60']:.2f}, {b['hi60']:.2f}]" if "lo60" in b else ""
        out.append(f"GDP growth {an['year']}: **{an['value']:.2f}%**{band}  ")
    if years:
        out.append("")
    path = published_path(root)
    if path is None:
        out += ["**No BVAR fan in this run: the edition check will stop the publication.**", ""]
    else:
        out += ["Forecast path (h=0 the nowcast, then the BVAR):", "",
                "| quarter | h | central | 60% | 90% |", "|---|---|---|---|---|"]
        out += [f"| {r.quarter} | {r.h} | {r.central:.2f} | {_rng(r._asdict(), 60)} | "
                f"{_rng(r._asdict(), 90)} |" for r in path.itertuples()]
        out.append("")
    summ = root / "domestic" / "peru_gdp" / "metrics" / "summary_last_10y_ex-COVID.csv"
    if summ.exists():
        s = pd.read_csv(summ, index_col=0)
        name = str(off["adaptive_name"])
        if name in s.index and "rel_RW" in s.columns:
            out += [f"Accuracy, last 10 years excluding 2020-2021 (pseudo real time): "
                    f"{name} RMSE {s.loc[name, 'rel_RW']:.2f} of the random walk's.", ""]
    return out


def cycle_section(root: Path) -> list[str]:
    f = Path(root) / "cycle" / "peru_output_gap.json"
    if not f.exists():
        return ["## Output gap and potential growth", "",
                "**Not produced in this run: the edition check will stop the publication.**", ""]
    import json

    d = json.loads(f.read_text())
    n, lv = d["nowcast"], int((d.get("bands") or [60])[0])

    def b(x):
        return f"{x['median']:+.2f}, {lv}% [{x[f'lo{lv}']:+.2f}, {x[f'hi{lv}']:+.2f}]"

    return ["## Output gap and potential growth (UC-SV, % of potential GDP; YoY %)", "",
            f"{n['quarter']}: output gap {b(n['gap'])}; potential growth "
            f"{b(n['potential_yoy'])}; potential growth, two-year average "
            f"{b(n['potential_2y'])}.", ""]


def china_section(root: Path) -> list[str]:
    f = Path(root) / "blocks" / "china_path_uncertainty.csv"
    if not f.exists():
        return ["## China satellite", "", "Not produced in this run.", ""]
    c = pd.read_csv(f).sort_values("h")
    first, last = c.iloc[0], c.iloc[-1]
    return ["## China satellite (input to the Peru BVAR fan)", "",
            f"Real GDP YoY %: {first['quarter']} {first['mode']:.2f}, "
            f"{last['quarter']} {last['mode']:.2f}; WEO round {first.get('weo_round', '-')}.", ""]


def disclosure() -> str:
    from core.evaluation import EVALUATION_REGIME

    return ("Errors, bands and tests are pseudo real time: the back-tests replay data "
            "availability on today's revised data, without vintages "
            f"({EVALUATION_REGIME}). The live track record of published editions starts "
            "in output/editions/.")


def run(store, params, whatsnew: str, lines: list[str], timings: dict) -> None:
    root = Path(store.root)
    run_id = getattr(store, "run_id", root.name)
    md = [f"# NowForecasting run {run_id}", ""] + peru_section(root) + cycle_section(root) + \
         china_section(root) + \
         ["## Disclosure", "", disclosure(), "",
          "## Stage log", ""] + lines + \
         ["", "## What's new in the data", "", whatsnew or "-", "", "## Timings", ""] + \
         [f"- {k}: {v:.0f}s" for k, v in timings.items()] + [""]
    (root / "report.md").write_text("\n".join(md))
    if hasattr(store, "_track"):
        store._track(root / "report.md", "report")
    if hasattr(store, "require"):
        store.require("report.md")
