"""The "Dato contra nowcast" piece: what was published for a quarter against its GDP.

    python -m publish.accountability --quarter 2026Q4 [--outcome 3.04] [--out DIR]

One 1080 x 1350 image (4:5) in the working-paper style of ``publish.brand`` plus the
post text, into ``output/social/dato/<quarter>/`` (git-ignored). Published four times
a year, the day the quarter's GDP comes out, whether the estimate was right or not.

Real time only. Every point is an edition as it was published, read from the archive
(``output/editions/<as_of>/manifest.json``, written by ``publish.edition.archive``):
nothing is recomputed. The site's ``previous`` path is a pseudo-real-time
reconstruction on revised data and is NOT used here. Editions logged ``live`` in
``output/editions/ledger.csv`` are used; if a quarter has none (``--live`` was never
recorded), the committed editions are used and the script says so.

The outcome is, in order: ``--outcome`` (typed from the release, for the day itself),
the first release recorded in ``output/editions/outcomes.csv``, or the quarter's value
in the newest run. It is the project's target (real GDP, seasonally adjusted, YoY %),
not the INEI headline (unadjusted): the image says which.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402

from publish import brand  # noqa: E402
from publish.brand import INK, NOW, SERIF, explainer  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
EDITIONS = REPO / "output" / "editions"
RUNS = REPO / "output" / "runs"
OUT = REPO / "output" / "social" / "dato"
SERIES = "Dato contra nowcast"
SRC = "Fuentes: BCRP, INEI; estimaciones publicadas de NowForecasting."
MONTHS = "ene feb mar abr may jun jul ago set oct nov dic".split()
LEVELS = (30, 60, 90)


def _f(v: float, k: int = 2) -> str:
    return f"{v:.{k}f}".replace(".", ",").replace("-", "−")


def _day(d: dt.date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}"


def _ledger_events(root: Path) -> dict[str, set]:
    f = root / "ledger.csv"
    ev: dict[str, set] = {}
    if f.exists():
        with open(f, newline="") as fh:
            for r in csv.DictReader(fh):
                ev.setdefault(r["as_of"], set()).add(r["event"])
    return ev


def published(quarter: str, root: Path = EDITIONS) -> tuple[list[dict], bool]:
    """The editions published for ``quarter``, oldest first, and whether they are the
    ones confirmed live (False: committed editions, no live record for the quarter)."""
    rows = []
    for man in sorted(root.glob("20*/manifest.json")):
        m = json.loads(man.read_text())
        h = m.get("headline") or {}
        if h.get("quarter") != quarter or h.get("value") is None:
            continue
        site = man.parent / "data" / "nowcast" / "peru.es.json"
        page = json.loads(site.read_text()) if site.exists() else {}
        n = page.get("nowcast") or {}
        rows.append({"as_of": m["as_of"], "run_id": m["run_id"], **{k: h.get(k) for k in brand_keys()},
                     "publication_date": n.get("publication_date"),
                     "days_to_publication": n.get("days_to_publication"),
                     "accuracy": page.get("accuracy") or []})
    ev = _ledger_events(root)
    live = [r for r in rows if "live" in ev.get(r["as_of"], set())]
    return (live, True) if live else (rows, False)


def brand_keys() -> tuple[str, ...]:
    return ("value", "lo30", "hi30", "lo60", "hi60", "lo90", "hi90")


def outcome(quarter: str, given: float | None = None, root: Path = EDITIONS,
            runs: Path = RUNS) -> tuple[float, str]:
    """The quarter's GDP and where it came from."""
    if given is not None:
        return float(given), "dato ingresado a mano el día de la publicación"
    f = root / "outcomes.csv"
    if f.exists():
        with open(f, newline="") as fh:
            for r in csv.DictReader(fh):
                if r["quarter"] == quarter:
                    return float(r["first_release"]), f"primera publicación (edición {r['first_seen_as_of']})"
    import pandas as pd
    for run in sorted(runs.glob("20*"), reverse=True):
        p = run / "data" / "peru_gdp" / "quarterly.parquet"
        if p.exists():
            g = pd.read_parquet(p)["g_pbiq"].dropna()
            ix = pd.Period(quarter, freq="Q").asfreq("M", "e").to_timestamp()
            if ix in g.index:
                return float(g.loc[ix]), f"corrida {run.name} (puede incluir revisiones)"
    raise SystemExit(f"no GDP for {quarter} yet: pass --outcome")


def band_verdict(y: float, e: dict) -> str:
    for lv in LEVELS:
        if e[f"lo{lv}"] <= y <= e[f"hi{lv}"]:
            return (f"dentro de la banda al {lv}%" if lv == 30
                    else f"dentro de la banda al {lv}%, fuera de la de {lv - 30 if lv == 60 else 60}%")
    return "fuera de la banda al 90%"


def typical_rmse(accuracy: list[dict], days: int | None) -> tuple[float, int] | None:
    rows = [r for r in accuracy if r.get("Ensemble") is not None]
    if not rows or days is None:
        return None
    r = min(rows, key=lambda r: abs(int(r["days_to_publication"]) - int(days)))
    return float(r["Ensemble"]), int(r["days_to_publication"])


def draw(ax, eds: list[dict], y: float, release: dt.date | None):
    xs = [dt.date.fromisoformat(e["as_of"]) for e in eds]
    for x, e in zip(xs, eds):
        ax.vlines(x, e["lo90"], e["hi90"], color=NOW["light"], lw=1.4, alpha=0.55)
        ax.vlines(x, e["lo60"], e["hi60"], color=NOW["light"], lw=6, alpha=0.85)
    ax.plot(xs, [e["value"] for e in eds], color=NOW["light"], lw=1.0, marker="o", ms=9,
            mfc="white", mec=NOW["light"], mew=2, zorder=3)
    end = release or xs[-1] + dt.timedelta(days=14)
    ax.axhline(y, color=INK, lw=1.0, ls=(0, (4, 3)))
    ax.plot([end], [y], marker="D", ms=11, color=INK, zorder=4)
    ax.annotate(f"Dato: {_f(y)}%", (end, y), xytext=(0, 16), textcoords="offset points",
                ha="center", fontsize=18, family=SERIF, color=INK)
    lo = min(min(e["lo90"] for e in eds), y) - 0.4
    hi = max(max(e["hi90"] for e in eds), y) + 0.6
    ax.set_ylim(lo, hi)
    if release:                         # the release day, up to the outcome (clear of its label)
        ax.vlines(release, lo, y, color=INK, lw=0.8, ls=":")
    ax.set_xlim(xs[0] - dt.timedelta(days=10), end + dt.timedelta(days=12))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
        lambda v, _: MONTHS[mdates.num2date(v).month - 1]))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{_f(v, 0)}%"))


def make(quarter: str, given: float | None = None, out: Path = OUT, root: Path = EDITIONS,
         runs: Path = RUNS, link: str = "https://renatovassallo.github.io/es/nowcast/") -> dict:
    eds, confirmed = published(quarter, root)
    if not eds:
        raise SystemExit(f"no archived edition for {quarter} in {root}")
    y, source = outcome(quarter, given, root, runs)
    last = eds[-1]
    x = float(last["value"])
    err = y - x
    verdict = band_verdict(y, last)
    release = (dt.date.fromisoformat(last["publication_date"])
               if last.get("publication_date") else None)
    d_last = (release - dt.date.fromisoformat(last["as_of"])).days if release else last.get("days_to_publication")
    typ = typical_rmse(last["accuracy"], d_last)
    points = [
        f"Última estimación publicada ({_day(dt.date.fromisoformat(last['as_of']))}"
        + (f", {d_last} días antes del dato" if d_last is not None else "")
        + f"): {_f(x)}%, con banda al 60% de {_f(last['lo60'])} a {_f(last['hi60'])}.",
        f"Dato: {_f(y)}%. Error (dato menos estimación): {_f(err)} p.p., {verdict}.",
    ]
    if typ:
        rmse, d = typ
        points.append(f"En la evaluación retrospectiva con cifras revisadas, el error típico (RMSE) a "
                      f"{d} días es {_f(rmse)} p.p.: este error fue "
                      f"{'menor' if abs(err) <= rmse else 'mayor'} que el típico.")
    title = f"{quarter}: estimamos {_f(x, 1)}%; el dato fue {_f(y, 1)}%"
    chart = "Cada estimación publicada del trimestre, con su banda, y el dato"
    note = ("Notas: estimaciones publicadas en su fecha, banda al 60% (gruesa) y 90% (fina). "
            "PBI desestacionalizado, var. % a/a.")
    old, old_src = brand.EXPL_SERIES["es"], brand.EXPL_SRC["es"]
    brand.EXPL_SERIES["es"], brand.EXPL_SRC["es"] = SERIES, SRC
    try:
        img = explainer(out, quarter, quarter, title, chart,
                        lambda ax: draw(ax, eds, y, release), points, note, "es")
    finally:
        brand.EXPL_SERIES["es"], brand.EXPL_SRC["es"] = old, old_src
    post = "\n".join([
        f"Estimamos {_f(x, 1)}% para el PBI de {quarter}. El dato fue {_f(y, 1)}%.",
        f"Error: {_f(err)} p.p., {verdict}. Lo publicamos igual si acertamos o si no.",
        f"Los {len(eds)} puntos del gráfico son las estimaciones publicadas del trimestre, "
        "tal como salieron en su fecha; nada se recalculó después.",
        f"Monitor y datos: {link}",
        "#PBI #Perú #Nowcasting",
    ])
    (img.parent / "texto.es.txt").write_text(post + "\n")
    info = {"quarter": quarter, "editions": [e["as_of"] for e in eds], "confirmed_live": confirmed,
            "estimate": x, "outcome": y, "outcome_source": source, "error": round(err, 4),
            "verdict": verdict, "image": str(img)}
    (img.parent / "fuente.json").write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n")
    return info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--quarter", required=True, help="e.g. 2026Q4")
    ap.add_argument("--outcome", type=float, help="the released GDP growth, if not yet archived")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    info = make(a.quarter, a.outcome, a.out)
    if not info["confirmed_live"]:
        print("WARNING: no edition of this quarter is logged 'live' in ledger.csv; the "
              "committed editions were used. Run `python -m publish.edition --live` after "
              "each promotion.")
    print(json.dumps(info, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
