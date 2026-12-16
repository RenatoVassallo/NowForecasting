"""The social series: "Método" (pedagogy, one idea each) and "Laboratorio".

    python -m publish.pedagogy --site <path to the Hugo repo> --piece <name>
    python -m publish.pedagogy --site <path to the Hugo repo> --doc <name>
    python -m publish.pedagogy --site <path to the Hugo repo> --lab <name>

"Laboratorio" documents a pre-registered test, whether it works or not, from the
closed results in ``docs/status/`` (into ``output/social/laboratorio/``).

Each piece is a 1080 x 1350 image (4:5) in the working-paper style of the bulletin card
and of "Cómo leerlo" (publish/brand.py), drawn from the website's published data
(``data/nowcast/peru*.json``) or, where the site does not carry the figure, from the
methodology note, which the piece then cites. A piece is dated by the data it shows,
so it is written once, on request, into ``output/social/metodo/<nn>_<name>/``
(git-ignored), next to the post text, and never by the routine run.
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from publish.brand import FC, INK, NOW, RULE, SERIF, _serif, _wrap, explainer, symbol, wordmark  # noqa: E402
from publish.site_export import gap_level  # noqa: E402

GREY = "#8C8C8C"
MEMBERS = [("Ensemble", {"es": "Promedio de modelos", "en": "Model average"}),
           ("DFM (m/m)", {"es": "DFM (factores dinámicos)", "en": "DFM (dynamic factors)"}),
           ("BVAR (monthly)", {"es": "BVAR mensual", "en": "Monthly BVAR"}),
           ("Bridge (INEI flash, sectoral)", {"es": "Bridge (avance INEI)", "en": "Bridge (INEI flash)"}),
           ("M-AR", {"es": "AR mensual", "en": "Monthly AR"}),
           ("RW", {"es": "Caminata aleatoria", "en": "Random walk"})]
SERIES = "Método"


def _dec(lang):
    sep = "," if lang == "es" else "."
    return lambda v, k=2: f"{v:.{k}f}".replace(".", sep).replace("-", "\u2212")


def _style(ax, size=16):
    for k in ("top", "right"):
        ax.spines[k].set_visible(False)
    for k in ("left", "bottom"):
        ax.spines[k].set_linewidth(0.8)
        ax.spines[k].set_color(INK)
    ax.tick_params(direction="in", length=4, width=0.8, colors=INK, labelsize=size)


# ------------------------------------------------------------------ charts
def calendar_rows(data: dict) -> list[dict]:
    """The release clock's rows with INEI's true days (the 15th, the 1st) in place of the
    models' day counts; ``lag`` is the shortest of the quarter, in days."""
    import pandas as pd
    from publish.site_export import INEI_RELEASE_DAY, released_on
    months = pd.period_range(pd.Period(data["nowcast"]["quarter"], "Q").asfreq("M", "start"), periods=3)
    rows = []
    for r in data["clock"]["rows"]:
        cells = [dict(c) for c in r["cells"]]
        if r["series"] in INEI_RELEASE_DAY:
            for c, m in zip(cells, months):
                c["date"] = str(released_on(m, 0, r["series"]).date())
        lag = min(date.fromisoformat(c["date"]).toordinal() - m.end_time.date().toordinal()
                  for c, m in zip(cells, months))
        rows.append({**r, "cells": cells, "lag": lag})
    return sorted(rows, key=lambda r: r["lag"])


def draw_calendar(ax, data: dict, lang: str):
    """The jagged edge: when each month of the quarter arrives, per indicator, against
    the quarter's end and the GDP release."""
    rows = calendar_rows(data)
    q = data["nowcast"]["quarter"]
    pub = date.fromisoformat(data["nowcast"]["publication_date"]).toordinal()
    first = min(date.fromisoformat(c["date"]).toordinal() for r in rows for c in r["cells"])
    y0 = int(q[:4]), {"1": 1, "2": 4, "3": 7, "4": 10}[q[-1]]
    qs = date(y0[0], y0[1], 1).toordinal()
    qe = date(y0[0] + (y0[1] + 2) // 12, (y0[1] + 2) % 12 + 1, 1).toordinal() - 1
    ax.axvspan(qs, qe, color="#F2F2F2", zorder=0, lw=0)
    for i, r in enumerate(rows):
        yy = len(rows) - i
        for k, c in enumerate(r["cells"]):
            x = date.fromisoformat(c["date"]).toordinal()
            ax.plot(x, yy, "o", ms=11, color=NOW["light"], alpha=(0.45, 0.7, 1.0)[k], mec="white",
                    mew=1.0, zorder=3)
            ax.text(x, yy + 0.32, c["month"][:1].upper(), ha="center", va="bottom", color="#555555",
                    zorder=4, bbox=dict(boxstyle="square,pad=0.15", fc="white", ec="none"),
                    **_serif(11))
        ax.text(qs - 73, yy, f"{r['label']} ({r['lag']} d)", ha="left", va="center", color=INK,
                **_serif(15))
    ax.axvline(qe, color=INK, lw=0.8, ls=(0, (2, 3)), zorder=1)
    ax.axvline(pub, color=FC["light"], lw=1.4, zorder=1)
    T = {"es": (f"Fin de {q}", f"PBI de {q}"), "en": (f"End of {q}", f"{q} GDP")}[lang]
    top = len(rows) + 1.05
    ax.text(qe - 3, top, T[0], ha="right", va="bottom", color=INK, **_serif(14, style="italic"))
    ax.text(pub - 3, top, T[1], ha="right", va="bottom", color=FC["light"], **_serif(14, "bold"))
    ax.set_ylim(0.4, len(rows) + 1.6)
    ax.set_xlim(qs - 75, max(pub, first) + 8)
    ax.set_yticks([])
    months = []
    for k in range(0, 6):
        m = y0[1] + k
        months.append(date(y0[0] + (m - 1) // 12, (m - 1) % 12 + 1, 1).toordinal())
    from publish.brand import _date
    ax.set_xticks(months, [_date(date.fromordinal(t).isoformat(), lang, year=False, short=True)[2:]
                           for t in months])
    _style(ax, 15)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_bounds(qs, ax.get_xlim()[1])


def draw_rmse(ax, data: dict, lang: str, highlight: str):
    """The horse race: back-test RMSE by days before the GDP release, every model, one
    of them in red against the combination in blue; the rest recede."""
    acc = data["accuracy"]
    xs = [r["days_to_publication"] for r in acc]
    name = dict(MEMBERS)
    for key, _ in MEMBERS:
        ys = [r[key] for r in acc]
        bench = key in ("RW", "M-AR")
        if key == highlight:
            col, lw, z = FC["light"], 2.8, 5
        elif key == "Ensemble":
            col, lw, z = NOW["light"], 2.6, 4
        else:
            col, lw, z = "#B5B5B5", 1.3, 2
        ax.plot(xs, ys, color=col, lw=lw, ls=(0, (3, 2)) if bench else "-", zorder=z,
                solid_capstyle="round")
    L = {"es": ("Otros modelos del ensamble", "Referencias: caminata aleatoria y AR"),
         "en": ("Other ensemble members", "Benchmarks: random walk and AR")}[lang]
    ax.legend(handles=[Line2D([], [], color=FC["light"], lw=2.8, label=name[highlight][lang]),
                       Line2D([], [], color=NOW["light"], lw=2.6, label=name["Ensemble"][lang]),
                       Line2D([], [], color="#B5B5B5", lw=1.3, label=L[0]),
                       Line2D([], [], color="#B5B5B5", lw=1.3, ls=(0, (3, 2)), label=L[1])],
              loc="upper right", frameon=False, prop={"family": SERIF, "size": 16})
    ax.set_xlim(xs[0] + 3, xs[-1] - 3)
    ax.set_ylim(0, max(max(r[k] for k, _ in MEMBERS) for r in acc) * 1.08)
    ticks = [120, 90, 60, 30, 1]
    ax.set_xticks(ticks, [str(t) for t in ticks])
    f = _dec(lang)
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.5))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f(v, 1)))
    ax.set_xlabel({"es": "Días para la publicación del PBI", "en": "Days to the GDP release"}[lang],
                  family=SERIF, size=16, labelpad=8)
    ax.set_ylabel({"es": "RMSE, p.p.", "en": "RMSE, pp"}[lang], family=SERIF, size=16)
    _style(ax)


COMBINATION = [  # methodology note, Section "Evaluation", Combination (RMSE over all origins, pp)
    ("ew3", 0.820, {"es": "Promedio simple, 3 modelos", "en": "Equal weights, 3 models"}),
    ("shr", 0.825, {"es": "Encogimiento hacia iguales", "en": "Shrinkage to equal"}),
    ("cls", 0.833, {"es": "Mínimos cuadrados restringidos", "en": "Constrained least squares"}),
    ("imse", 0.847, {"es": "Inverso del ECM", "en": "Inverse MSE"}),
    ("ew5", 0.849, {"es": "Promedio simple, 5 modelos", "en": "Equal weights, 5 models"}),
    ("dfm", 0.88, {"es": "Solo DFM", "en": "DFM alone"}),
    ("best", 0.942, {"es": "El mejor del pasado", "en": "Past best"}),
    ("bvar", 0.95, {"es": "Solo BVAR mensual", "en": "Monthly BVAR alone"}),
    ("bridge", 1.11, {"es": "Solo Bridge", "en": "Bridge alone"}),
]


def draw_combination(ax, data: dict, lang: str):
    f = _dec(lang)
    rows = COMBINATION[::-1]
    for i, (k, v, lab) in enumerate(rows):
        col = NOW["light"] if k == "ew3" else (GREY if k in ("dfm", "bvar", "bridge") else INK)
        ax.barh(i, v, height=0.62, color=col, alpha=1.0 if k == "ew3" else 0.85, lw=0)
        ax.text(v + 0.01, i, f(v, 3 if k in ("ew3", "shr", "cls", "imse", "ew5", "best") else 2), ha="left", va="center", color=INK, **_serif(15, "bold" if k == "ew3" else "normal"))
        ax.text(-0.02, i, lab[lang], ha="right", va="center", color=INK, **_serif(15, "bold" if k == "ew3" else "normal"))
    ax.set_xlim(-0.72, 1.2)
    ax.set_xticks([0, 0.5, 1.0], [f(t, 1) for t in (0, 0.5, 1.0)])
    ax.set_yticks([])
    ax.set_xlabel({"es": "RMSE, p.p. (menos es mejor)", "en": "RMSE, pp (lower is better)"}[lang],
                  family=SERIF, size=16, labelpad=8)
    _style(ax)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_bounds(0, 1.2)


def draw_coverage(ax, data: dict, lang: str):
    """Nominal against measured coverage of the nowcast bands (methodology note)."""
    nominal, measured = (30, 60, 90), (33, 64, 91)
    for i, (a, b) in enumerate(zip(nominal, measured)):
        ax.bar(i - 0.18, a, width=0.34, color=GREY, alpha=0.6, lw=0)
        ax.bar(i + 0.18, b, width=0.34, color=NOW["light"], lw=0)
        ax.text(i - 0.18, a + 2, f"{a}%", ha="center", va="bottom", color="#555555", **_serif(15))
        ax.text(i + 0.18, b + 2, f"{b}%", ha="center", va="bottom", color=NOW["light"], **_serif(15, "bold"))
    ax.set_xticks(range(3), [{"es": f"Banda al {a}%", "en": f"{a}% band"}[lang] for a in nominal])
    ax.set_ylim(0, 105)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.legend(handles=[Line2D([], [], color=GREY, alpha=0.6, lw=10, label={"es": "Prometida", "en": "Nominal"}[lang]),
                       Line2D([], [], color=NOW["light"], lw=10, label={"es": "Observada", "en": "Measured"}[lang])],
              loc="upper left", frameon=False, prop={"family": SERIF, "size": 15})
    _style(ax)


def draw_gap(ax, data: dict, lang: str, start: str = "2010Q1"):
    """Output gap: the UC model with its credible band against the HP filter."""
    gl = gap_level(data["gap"])
    h = [r for r in data["gap"]["history"] if r["quarter"] >= start]
    nc = data["gap"]["nowcast"]
    pts = h + [{"quarter": nc["quarter"], "gap": nc["gap"], "hp_gap": nc["hp_gap"]}]
    xs = list(range(len(pts)))
    ax.fill_between(xs, [r["gap"][f"lo{gl}"] for r in pts], [r["gap"][f"hi{gl}"] for r in pts], color=NOW["light"],
                    alpha=0.22, lw=0)
    ax.plot(xs, [r["gap"]["median"] for r in pts], color=NOW["light"], lw=2.0,
            label={"es": f"Componentes no observados (banda al {gl}%)", "en": f"Unobserved components ({gl}% band)"}[lang])
    hx = [i for i, r in enumerate(pts) if r.get("hp_gap") is not None]
    ax.plot(hx, [pts[i]["hp_gap"] for i in hx], color=INK, lw=1.2, ls=(0, (3, 2)),
            label={"es": "Filtro HP", "en": "HP filter"}[lang])
    ax.axhline(0, color=INK, lw=0.5)
    ticks = [i for i, r in enumerate(pts) if r["quarter"].endswith("Q1") and int(r["quarter"][:4]) % 4 == 2]
    ax.set_xticks(ticks, [pts[i]["quarter"][:4] for i in ticks])
    ax.set_ylim(-8, 6)
    ax.legend(loc="lower left", frameon=False, prop={"family": SERIF, "size": 14})
    ax.set_ylabel({"es": "% del PBI potencial", "en": "% of potential GDP"}[lang], family=SERIF, size=16)
    _style(ax)


# ------------------------------------------------------------------ pieces
def piece(out: Path, nn: int, name: str, title: str, chart: str, draw, points, note, lang,
          src: dict | None = None) -> Path:
    """src: the sources line, when the chart draws on more than BCRP and INEI."""
    from publish import brand
    old, old_src = brand.EXPL_SERIES[lang], brand.EXPL_SRC[lang]
    brand.EXPL_SERIES[lang] = SERIES if lang == "es" else "Method"
    if src:
        brand.EXPL_SRC[lang] = src[lang]
    try:
        return explainer(out, f"{nn:02d}_{name}", nn, title, chart, draw, points, note, lang)
    finally:
        brand.EXPL_SERIES[lang], brand.EXPL_SRC[lang] = old, old_src


def p_nowcasting(out, data, lang):
    acc = data["accuracy"]
    e = {r["days_to_publication"]: r["Ensemble"] for r in acc}
    f = _dec(lang)
    T = {"es": dict(
        title="Nowcasting: no solo importa qué se mide, sino cuándo llega",
        chart=f"Cuándo llega cada mes de {data['nowcast']['quarter']}, por indicador (rezago aproximado en días)",
        points=[f"El PBI trimestral llega entre 51 y 54 días después de cerrar el trimestre; las encuestas, a los 7.",
                "Cada dato que llega antes permite actualizar la estimación del trimestre en curso.",
                f"En pseudo tiempo real, el error (RMSE) baja de {f(e[120])} p.p. a 120 días del dato a "
                f"{f(e[15])} a 15 días, y a {f(e[1])} el día anterior, ya con el PBI de los tres meses."],
        note="Notas: la franja gris es el trimestre; cada punto, el día en que llega un mes (O, N, D) según su "
             "rezago habitual."),
        "en": dict(
        title="Nowcasting: it is not only what is measured but when it arrives",
        chart=f"When each month of {data['nowcast']['quarter']} arrives, by indicator (approximate lag in days)",
        points=["Quarterly GDP arrives 51 to 54 days after the quarter ends; business surveys after 7.",
                "Every earlier release lets the estimate of the current quarter be updated.",
                f"In pseudo real time, the error (RMSE) falls from {f(e[120])} pp 120 days before the release "
                f"to {f(e[15])} at 15 days, and {f(e[1])} the day before, with all three months of GDP out."],
        note="Notes: the grey span is the quarter; each dot is the day a month (O, N, D) arrives at its usual lag.")}[lang]
    # US industrial production comes from the Federal Reserve, via FRED
    src = {"es": "Fuentes: BCRP, INEI, Reserva Federal (FRED); estimaciones de NowForecasting.",
           "en": "Sources: BCRP, INEI, Federal Reserve (FRED); NowForecasting estimates."}
    return piece(out, 1, "nowcasting", T["title"], T["chart"], lambda ax: draw_calendar(ax, data, lang),
                 T["points"], T["note"], lang, src)


def p_bridge(out, data, lang):
    acc = data["accuracy"]
    b = {r["days_to_publication"]: r["Bridge (INEI flash, sectoral)"] for r in acc}
    f = _dec(lang)
    T = {"es": dict(
        title="El modelo Bridge: el más simple del ensamble",
        chart="Error del nowcast por días para la publicación (back-test, RMSE)",
        points=["Una regresión que traduce dos indicadores tempranos del INEI, electricidad y cemento, "
                "al crecimiento del PBI no primario.",
                f"Lejos de la publicación, sin avance disponible, es el peor miembro ({f(b[120])} p.p.).",
                f"Cuando llega el avance del INEI, alcanza a los demás ({f(b[15])} p.p. a 15 días) y su "
                "lectura es directa: si fue la electricidad o el cemento."],
        note="Notas: pseudo tiempo real, últimos diez años sin 2020 y 2021. En rojo, el Bridge; en azul, el promedio de modelos."),
        "en": dict(
        title="The bridge equation: the simplest model in the ensemble",
        chart="Nowcast error by days to the GDP release (back-test, RMSE)",
        points=["A regression that maps two early INEI indicators, electricity and cement, onto non-primary "
                "GDP growth.",
                f"Far from the release, with no flash yet, it is the weakest member ({f(b[120])} pp).",
                f"Once the INEI flash arrives it catches up ({f(b[15])} pp 15 days out) and reads directly: "
                "electricity or cement."],
        note="Notes: pseudo real time, last ten years without 2020 and 2021. Red: the bridge; blue: the combination.")}[lang]
    return piece(out, 2, "bridge", T["title"], T["chart"],
                 lambda ax: draw_rmse(ax, data, lang, "Bridge (INEI flash, sectoral)"), T["points"], T["note"], lang)


def p_dfm(out, data, lang):
    acc = data["accuracy"]
    d = {r["days_to_publication"]: r["DFM (m/m)"] for r in acc}
    f = _dec(lang)
    T = {"es": dict(
        title="El DFM: muchas series, pocas fuerzas comunes",
        chart="Error del nowcast por días para la publicación (back-test, RMSE)",
        points=["Resume trece indicadores mensuales en un factor global y uno por bloque (datos duros, encuestas).",
                "El filtro de Kalman maneja el borde irregular: cada serie entra cuando llega.",
                f"Es el mejor miembro lejos de la publicación ({f(d[120])} p.p. a 120 días)."],
        note="Notas: pseudo tiempo real, últimos diez años sin 2020 y 2021. En rojo, el DFM; en azul, el promedio de modelos."),
        "en": dict(
        title="The dynamic factor model: many series, few common forces",
        chart="Nowcast error by days to the GDP release (back-test, RMSE)",
        points=["It summarises thirteen monthly indicators in a global factor and one per block (hard data, surveys).",
                "The Kalman filter handles the jagged edge: each series enters when it arrives.",
                f"It is the best member far from the release ({f(d[120])} pp 120 days out)."],
        note="Notes: pseudo real time, last ten years without 2020 and 2021. Red: the factor model; blue: the combination.")}[lang]
    return piece(out, 3, "dfm", T["title"], T["chart"], lambda ax: draw_rmse(ax, data, lang, "DFM (m/m)"),
                 T["points"], T["note"], lang)


def p_bvar(out, data, lang):
    acc = data["accuracy"]
    v = {r["days_to_publication"]: r["BVAR (monthly)"] for r in acc}
    f = _dec(lang)
    T = {"es": dict(
        title="El VAR bayesiano mensual: disciplina estadística para muchos parámetros",
        chart="Error del nowcast por días para la publicación (back-test, RMSE)",
        points=["Un VAR con 13 rezagos y 9 variables tiene más de mil coeficientes; el prior de Minnesota los "
                "encoge hacia caminatas aleatorias.",
                "La fuerza del prior se elige con los datos, maximizando la verosimilitud marginal.",
                f"Los meses faltantes son su esperanza condicional: {f(v[60])} p.p. a 60 días de la publicación."],
        note="Notas: pseudo tiempo real, últimos diez años sin 2020 y 2021. En rojo, el BVAR; en azul, el promedio de modelos."),
        "en": dict(
        title="The monthly Bayesian VAR: statistical discipline for many parameters",
        chart="Nowcast error by days to the GDP release (back-test, RMSE)",
        points=["A VAR with 13 lags and 9 variables has over a thousand coefficients; the Minnesota prior shrinks "
                "them towards random walks.",
                "The prior's tightness is chosen by the data, maximising the marginal likelihood.",
                f"Missing months are its conditional expectation: {f(v[60])} pp 60 days before the release."],
        note="Notes: pseudo real time, last ten years without 2020 and 2021. Red: the BVAR; blue: the combination.")}[lang]
    return piece(out, 6, "bvar", T["title"], T["chart"], lambda ax: draw_rmse(ax, data, lang, "BVAR (monthly)"),
                 T["points"], T["note"], lang)


def p_combination(out, data, lang):
    T = {"es": dict(
        title="¿Por qué promediar tres modelos en lugar de elegir el mejor?",
        chart="Error del nowcast según la regla de combinación (back-test, RMSE)",
        points=["Ningún modelo es el mejor en todo el trimestre: el líder cambia según la información disponible.",
                "El promedio simple de los tres tiene menor error que cada uno, aunque frente al DFM la "
                "diferencia no es estadísticamente significativa.",
                "Los pesos estimados con errores pasados no mejoran al promedio simple: el «enigma de la "
                "combinación de pronósticos»."],
        note="Notas: pseudo tiempo real, 2017 a 2026 sin 2020 y 2021, todas las fechas de corte. Fuente: nota metodológica."),
        "en": dict(
        title="Why average three models instead of picking the best?",
        chart="Nowcast error by combination rule (back-test, RMSE)",
        points=["No model is best throughout the quarter: the leader changes with the information at hand.",
                "The simple average of the three has a lower error than each, though not significantly so against "
                "the factor model.",
                "Weights estimated from past errors do not beat the simple average: the forecast combination puzzle."],
        note="Notes: pseudo real time, 2017 to 2026 without 2020 and 2021, all origins. Source: methodology note.")}[lang]
    return piece(out, 7, "combinacion", T["title"], T["chart"], lambda ax: draw_combination(ax, data, lang),
                 T["points"], T["note"], lang)


def p_fan(out, data, lang):
    T = {"es": dict(
        title="Un fan chart honesto: ¿se cumplen las bandas que publicamos?",
        chart="Cobertura de las bandas del nowcast: prometida y observada",
        points=["El Banco de Inglaterra publicó su primer fan chart, de inflación, en febrero de 1996; el del PBI llegó en 1997.",
                "Nuestras bandas salen de los errores pasados del propio nowcast, con la misma información disponible.",
                "En el back-test, las bandas al 30, 60 y 90% contuvieron el dato en el 33, 64 y 91% de los casos."],
        note="Notas: 225 fechas de corte en 25 trimestres, 2018 a 2026 sin 2020 y 2021. Fuente: nota metodológica."),
        "en": dict(
        title="An honest fan: do our published bands hold?",
        chart="Coverage of the nowcast bands: nominal and measured",
        points=["The Bank of England published its first fan chart, for inflation, in February 1996; GDP followed in 1997.",
                "Our bands come from the nowcast's own past errors at the same information state.",
                "In the back-test the 30, 60 and 90% bands held the outcome in 33, 64 and 91% of cases."],
        note="Notes: 225 origins in 25 quarters, 2018 to 2026 without 2020 and 2021. Source: methodology note.")}[lang]
    return piece(out, 4, "fanchart", T["title"], T["chart"], lambda ax: draw_coverage(ax, data, lang),
                 T["points"], T["note"], lang)


def p_gap(out, data, lang):
    g = data["gap"]["nowcast"]["gap"]
    gl = gap_level(data["gap"])
    lo, hi = g[f"lo{gl}"], g[f"hi{gl}"]
    f = _dec(lang)
    q = data["nowcast"]["quarter"]
    T = {"es": dict(
        title="¿Está la economía por encima o por debajo de su potencial?",
        chart="Brecha del producto del Perú, % del PBI potencial",
        points=["La brecha no se observa: se estima, y la estimación del último dato es la más frágil.",
                "El filtro HP es simple pero arrastra el problema del final de la muestra.",
                f"Nuestro modelo la ubica en {f(g['median'], 1)}% en {q}, con una banda al {gl}% de "
                f"{f(lo, 1)} a {f(hi, 1)}: en la práctica, cerrada."],
        note="Notas: modelo de componentes no observados con volatilidad estocástica (UC-SV); HP con lambda 1600. 2020 sale de la escala."),
        "en": dict(
        title="Is the economy above or below its potential?",
        chart="Peru's output gap, % of potential GDP",
        points=["The gap is not observed but estimated, and the latest estimate is the most fragile.",
                "The HP filter is simple but carries the end-of-sample problem.",
                f"Our model puts it at {f(g['median'], 1)}% in {q}, with a {gl}% band of "
                f"{f(lo, 1)} to {f(hi, 1)}: in practice, closed."],
        note="Notes: unobserved-components model with stochastic volatility (UC-SV); HP with lambda 1600. 2020 is off the scale.")}[lang]
    return piece(out, 10, "brecha", T["title"], T["chart"], lambda ax: draw_gap(ax, data, lang),
                 T["points"], T["note"], lang)


# ------------------------------------------------------------------ carousels
# A model post is a short PDF document (LinkedIn shows it as a swipeable carousel): one
# idea per page, same frame as the single pieces. Blocks stack from the top:
#   ("text", [paragraph, ...])        ("eq", r"$...$")
#   ("defs", [(symbol, meaning), ...]) ("steps", [step, ...])
#   ("chart", draw, height_px)        ("gap", px)
plt.rcParams["mathtext.fontset"] = "stix"


def _page(n: int, k: int, total: int, heading: str | None, blocks: list, note: str = "",
          cover: tuple | None = None, series: str = SERIES):
    W, H, M = 1080, 1350, 64
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    fig.patch.set_facecolor("white")
    X = lambda px: px / W                                                   # noqa: E731
    Y = lambda px: px / H                                                   # noqa: E731
    rule = lambda y, lw, c=RULE, a=M, b=W - M: fig.add_artist(  # noqa: E731
        plt.Line2D([X(a), X(b)], [Y(y), Y(y)], color=c, lw=lw))
    fig.text(X(M), Y(1268), f"{series}  \u00b7  {n}", ha="left", va="baseline", color="#444444",
             **_serif(23, style="italic"))
    fig.text(X(W - M), Y(1268), f"{k} / {total}", ha="right", va="baseline", color="#444444",
             **_serif(21))
    if cover:
        # the cover is the feed thumbnail: it states the result, like an abstract.
        # (title, subtitle) or (title, subtitle, (key number, what it means))
        title, sub, finding = (*cover, None)[:3]
        y = 1040 if finding else 860
        for ln in _wrap(title, 22):
            fig.text(X(M), Y(y), ln, ha="left", va="baseline", color=INK, **_serif(66, "bold"))
            y -= 84
        rule(y + 30, 3.0, NOW["light"], M, M + 300)
        rule(y + 30, 3.0, FC["light"], M + 300, M + 420)
        y -= 40
        for ln in _wrap(sub, 46):
            fig.text(X(M), Y(y), ln, ha="left", va="baseline", color="#333333", **_serif(32, style="italic"))
            y -= 46
        if finding:
            big, what = finding
            y -= 150
            fig.text(X(M), Y(y), big, ha="left", va="baseline", color=NOW["light"], **_serif(132, "bold"))
            y -= 105                       # room for descenders (p.p.)
            for ln in _wrap(what, 44):
                fig.text(X(M), Y(y), ln, ha="left", va="baseline", color=INK, **_serif(34))
                y -= 48
    else:
        y = 1198
        for ln in _wrap(heading, 34):
            fig.text(X(M), Y(y), ln, ha="left", va="baseline", color=INK, **_serif(40, "bold"))
            y -= 56
        y += 56 - 34
        rule(y, 1.1)
        y -= 40
        for kind, *arg in blocks:
            if kind == "gap":
                y -= arg[0]
            elif kind == "text":
                for para in arg[0]:
                    y -= 46
                    for ln in _wrap(para, 47):
                        fig.text(X(M), Y(y), ln, ha="left", va="baseline", color=INK, **_serif(34))
                        y -= 48
                    y -= 8
            elif kind == "eq":
                y -= 90
                fig.text(0.5, Y(y), arg[0], ha="center", va="center", color=INK, size=44)
                y -= 80
            elif kind == "defs":
                for sym, mean in arg[0]:
                    y -= 44
                    fig.text(X(M + 10), Y(y), sym, ha="left", va="baseline", color=NOW["light"], size=32)
                    for ln in _wrap(mean, 38):
                        fig.text(X(M + 250), Y(y), ln, ha="left", va="baseline", color=INK, **_serif(30))
                        y -= 42
                    y -= 6
            elif kind == "steps":
                for i, st in enumerate(arg[0], 1):
                    y -= 46
                    fig.text(X(M), Y(y), f"{i}.", ha="left", va="baseline", color=NOW["light"], **_serif(34, "bold"))
                    for ln in _wrap(st, 44):
                        fig.text(X(M + 52), Y(y), ln, ha="left", va="baseline", color=INK, **_serif(34))
                        y -= 48
                    y -= 18
            elif kind == "chart":
                draw, h = arg
                y -= 20
                ax = fig.add_axes([X(118), Y(y - h), X(W - 118 - M), Y(h)])
                draw(ax)
                ax.tick_params(labelsize=17)
                for lab in ax.get_xticklabels() + ax.get_yticklabels():
                    lab.set_family(SERIF)
                y -= h + 90
    rule(92, 0.5)
    if note:
        fig.text(X(M), Y(64), note, ha="left", va="baseline", color="#333333", **_serif(15))
    over = fig.add_axes([0, 0, 1, 1], facecolor="none")
    over.set_xlim(0, W)
    over.set_ylim(0, H)
    over.axis("off")
    symbol(over, W - M - 206, 33, 22, "light")
    wordmark(over, W - M - 178, 38, 15, "light")
    return fig


def carousel(out: Path, nn: int, name: str, pages: list[dict], lang: str = "es",
             series: str = SERIES) -> Path:
    """Write the pages as PNGs and as one PDF (the file LinkedIn takes as a document)."""
    from matplotlib.backends.backend_pdf import PdfPages
    d = out / f"{nn:02d}_{name}"
    d.mkdir(parents=True, exist_ok=True)
    pdf_path = d / f"documento.{lang}.pdf"
    with PdfPages(pdf_path) as pdf:
        for k, pg in enumerate(pages, 1):
            fig = _page(nn, k, len(pages), pg.get("heading"), pg.get("blocks", []), pg.get("note", ""),
                        pg.get("cover"), series)
            fig.savefig(d / f"pagina_{k:02d}.{lang}.png", dpi=100, facecolor="white")
            pdf.savefig(fig, facecolor="white")
            plt.close(fig)
    return pdf_path


def draw_ensemble_error(ax, data: dict, lang: str = "es"):
    """The combination's back-test RMSE by days to the release, the random walk behind."""
    acc = data["accuracy"]
    xs = [r["days_to_publication"] for r in acc]
    ax.plot(xs, [r["RW"] for r in acc], color="#B5B5B5", lw=1.4, ls=(0, (3, 2)),
            label={"es": "Referencia: caminata aleatoria", "en": "Benchmark: random walk"}[lang])
    ax.plot(xs, [r["Ensemble"] for r in acc], color=NOW["light"], lw=2.8, marker="o", ms=6,
            label={"es": "NowForecasting (promedio de modelos)", "en": "NowForecasting (model average)"}[lang])
    ax.legend(loc="upper right", frameon=False, prop={"family": SERIF, "size": 16})
    ax.set_xlim(xs[0] + 3, xs[-1] - 3)
    ax.set_ylim(0, max(max(r["RW"], r["Ensemble"]) for r in acc) * 1.12)
    ticks = [120, 90, 60, 30, 1]
    ax.set_xticks(ticks, [str(t) for t in ticks])
    f = _dec(lang)
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(0.5))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f(v, 1)))
    ax.set_xlabel({"es": "Días para la publicación del PBI", "en": "Days to the GDP release"}[lang],
                  family=SERIF, size=16, labelpad=8)
    ax.set_ylabel({"es": "RMSE, p.p.", "en": "RMSE, pp"}[lang], family=SERIF, size=16)
    _style(ax)


def d_nowcasting(out, data, lang="es"):
    """No. 1 as a document: the launch post (cover, the jagged edge, the error path,
    what the Page publishes)."""
    acc = {r["days_to_publication"]: r for r in data["accuracy"]}
    f = _dec("es")
    q = data["nowcast"]["quarter"]
    pages = [
        dict(cover=("¿Cuánto crece la economía peruana este trimestre?",
                    "El PBI llega tarde. Mientras tanto, llegan otros datos",
                    ("51 días", f"o más tarda en publicarse el PBI de un trimestre. NowForecasting lo "
                                "estima con cada dato que llega antes"))),
        dict(heading="No solo importa qué se mide, sino cuándo llega",
             blocks=[("chart", lambda ax: draw_calendar(ax, data, "es"), 600),
                     ("text", ["Las encuestas a empresas llegan a los 7 días; el PBI mensual, a "
                               "los 45. Cada dato que llega antes actualiza la estimación."])],
             note=f"Notas: la franja gris es {q}; cada punto, el día en que llega un mes según su rezago habitual."),
        dict(heading="Cuánto se gana",
             blocks=[("chart", lambda ax: draw_ensemble_error(ax, data, "es"), 560),
                     ("text", [f"En la evaluación retrospectiva con cifras revisadas, el error cae de "
                               f"{f(acc[120]['Ensemble'])} p.p. a 120 días de la publicación a "
                               f"{f(acc[1]['Ensemble'])} p.p. el día anterior."])],
             note="Notas: RMSE en pseudo tiempo real, últimos diez años sin 2020 y 2021."),
        dict(heading="Qué publicaremos, unas dos veces al mes",
             blocks=[("steps", [
                 "El nowcast del trimestre, siempre con su banda de incertidumbre.",
                 "Qué dato lo movió en cada actualización.",
                 "El crecimiento del año y del siguiente, y la brecha del producto, con sus bandas.",
                 "Cuando salga el dato oficial, la comparación con lo estimado, se haya acertado o no."]),
                     ("text", ["La primera estimación: martes 8 de diciembre."])],
             note="Proyecto académico independiente: estimaciones estadísticas, no proyecciones oficiales."),
    ]
    return carousel(out, 1, "nowcasting", pages, "es")


def draw_bands_now(ax, data: dict, lang: str = "es"):
    """Today's nowcast with its 30/60/90% bands, one row each, bounds at the ends."""
    n = data["nowcast"]
    f = _dec(lang)
    for y, (lv, a) in enumerate(((90, 0.30), (60, 0.55), (30, 0.95))):
        lo, hi = n[f"lo{lv}"], n[f"hi{lv}"]
        ax.barh(y, hi - lo, left=lo, height=0.52, color=NOW["light"], alpha=a, lw=0)
        ax.text(lo - 0.06, y, f(lo), ha="right", va="center", color=INK, **_serif(19))
        ax.text(hi + 0.06, y, f(hi), ha="left", va="center", color=INK, **_serif(19))
        ax.text(n["lo90"] - 0.75, y, {"es": f"Banda al {lv}%", "en": f"{lv}% band"}[lang], ha="right",
                va="center", color=NOW["light"], **_serif(19, "bold"))
    ax.vlines(n["value"], -0.45, 2.45, color=INK, lw=1.6)
    ax.text(n["value"], 2.55, f"{f(n['value'])}%", ha="center", va="bottom", color=INK,
            **_serif(24, "bold"))
    ax.set_ylim(-0.6, 3.2)
    ax.set_xlim(n["lo90"] - 2.4, n["hi90"] + 0.7)
    ax.axis("off")


# methodology note, section "Evaluation", Bands: the published construction over
# 225 back-test origins in 25 quarters (2018Q3-2026Q3, without 2020-2021)
BAND_EVAL = {"origins": 225, "quarters": 25, "fallback": 126, "pool": (6, 30), "pit": 0.44,
             "pit_p": 0.08}


def d_fanchart(out, data, lang="es"):
    """No. 4: do our bands hold? Construction: docs/methodology/sec_nowcast.tex
    (Uncertainty); evaluation: sec_eval.tex (Bands; Forecast)."""
    f = _dec("es")
    n = data["nowcast"]
    E = BAND_EVAL
    dn, up = n["value"] - n["lo60"], n["hi60"] - n["value"]
    pages = [
        dict(cover=("El fan chart",
                    "¿Se cumplen las bandas que publicamos?",
                    ("64%", f"de los datos cayeron dentro de la banda al 60% del nowcast, en "
                            f"{E['origins']} fechas de evaluación"))),
        dict(heading="Un número solo no basta",
             blocks=[("text", [
                 f"Hoy estimamos {f(n['value'])}% para {n['quarter']}. Si el dato sale "
                 f"{f(n['value'] - 0.6, 1)}%, ¿es una sorpresa? El número solo no lo dice.",
                 "La banda sí: dice qué tan lejos suele caer el dato de lo que estimamos en un "
                 "momento comparable del trimestre.",
                 "Una banda al 60% debería contener el dato 6 de cada 10 veces. Ni más, ni menos: "
                 "si lo contiene siempre, es demasiado ancha y no informa."])]),
        dict(heading="De dónde viene",
             blocks=[("text", [
                 "El Banco de Inglaterra publicó su primer fan chart, de inflación, en febrero de "
                 "1996; el del PBI llegó en 1997.",
                 "Su forma es una normal de dos piezas (Britton, Fisher y Whitley, 1998; Wallis, "
                 "1999): un lado puede ser más ancho que el otro, para mostrar hacia dónde están "
                 "los riesgos.",
                 "Hoy la usan muchos bancos centrales, entre ellos el BCRP en su Reporte de "
                 "Inflación."])],
             note="Referencias completas en el texto de la publicación."),
        dict(heading="Cómo se construyen las nuestras",
             blocks=[("steps", [
                 "Se toman los errores pasados del propio nowcast, en pseudo tiempo real, de los "
                 "últimos diez años sin 2020 y 2021.",
                 "Solo los de fechas con información comparable: tantos datos publicados del "
                 "trimestre como hoy.",
                 "Se ajusta una normal de dos piezas cuya moda es el nowcast publicado.",
                 "Si el modelo erró más hacia un lado, la banda se abre más hacia ese lado.",
                 "Se publican las bandas más estrechas que contienen el 30, el 60 y el 90%."])]),
        dict(heading=f"Cómo leer la de {n['quarter']}",
             blocks=[("chart", lambda ax: draw_bands_now(ax, data, "es"), 340),
                     ("text", [
                         f"Con la información de esta edición, la banda al 60% va de {f(n['lo60'])} a "
                         f"{f(n['hi60'])}%.",
                         f"Es asimétrica: baja {f(dn)} p.p. y sube {f(up)}. En fechas comparables, los "
                         "errores con el dato por debajo de lo estimado pesaron más que los de arriba."])],
             note="Notas: estimación de la edición indicada; las bandas cambian con cada dato."),
        dict(heading="¿Se cumplen?",
             blocks=[("chart", lambda ax: draw_coverage(ax, data, "es"), 500),
                     ("text", [f"En {E['origins']} fechas de evaluación de {E['quarters']} trimestres, "
                               "las bandas al 30, 60 y 90% contuvieron el dato en el 33, 64 y 91% "
                               "de los casos."])],
             note="Notas: pseudo tiempo real, 2018 a 2026 sin 2020 y 2021. Fuente: nota metodológica."),
        dict(heading="Lo que todavía no está bien",
             blocks=[("text", [
                 f"El dato cae algo por debajo del centro con más frecuencia de lo debido: la "
                 f"posición promedio del dato en la distribución es {f(E['pit'])}, no 0,50; la "
                 f"diferencia tiene un valor p de {f(E['pit_p'])}. La asimetría corrige solo parte "
                 "de ese sesgo.",
                 f"La historia es corta: cada banda se apoya en {E['pool'][0]} a {E['pool'][1]} "
                 f"trimestres. En {E['fallback']} de las {E['origins']} fechas no alcanzaban para "
                 "la forma asimétrica y se usó una normal.",
                 "Son errores con cifras revisadas, no con las de cada fecha. El historial "
                 "en tiempo real empieza con las ediciones publicadas."])]),
        dict(heading="Y más allá del trimestre",
             blocks=[("text", [
                 "El pronóstico a siete trimestres tiene su propio abanico, del BVAR. Sus bandas al "
                 "30, 60 y 90% contuvieron el dato en el 32, 65 y 96% de los casos.",
                 "Antes de 2020, su mediana sobrestimó el crecimiento hasta en 2,1 p.p. a siete "
                 "trimestres; desde 2022 erró a lo sumo 0,3 p.p.",
                 "Próximo: el pronóstico y los escenarios. ¿Qué tendría que pasar para crecer 3%?"])],
             note="Fuentes: BCRP, INEI; nota metodológica de NowForecasting."),
    ]
    pdf = carousel(out, 4, "fanchart", pages, "es")
    post = "\n\n".join([
        "Publicamos cada nowcast con bandas al 30, 60 y 90%. ¿Se cumplen? En "
        f"{E['origins']} fechas de evaluación, contuvieron el dato en el 33, 64 y 91% de los casos.",
        f"Para quien sigue la coyuntura, la banda dice si un dato es sorpresa. Hoy, para "
        f"{n['quarter']}: {f(n['value'])}%, con banda al 60% de {f(n['lo60'])} a {f(n['hi60'])}%, "
        "más abierta hacia abajo porque, en el pasado, los errores hacia abajo pesaron más.",
        "Las bandas salen de los errores pasados del propio nowcast en momentos comparables del "
        "trimestre (pseudo tiempo real, sin 2020 y 2021). El documento también muestra lo que "
        "todavía no está bien.",
        "Monitor, metodología y datos: https://renatovassallo.github.io/es/nowcast/\n\n"
        "#PBI #Perú #Nowcasting",
    ])
    (pdf.parent / "post.es.txt").write_text(post + "\n")
    return pdf


def d_bridge(out, data, lang="es"):
    acc = {r["days_to_publication"]: r for r in data["accuracy"]}
    f = _dec("es")
    B = "Bridge (INEI flash, sectoral)"
    pages = [
        dict(cover=("El modelo Bridge",
                    "El modelo más simple del ensamble, y por qué sigue en él",
                    (f"{f(acc[15][B])} p.p.",
                     "de error a 15 días del PBI, a la par del BVAR, con solo dos "
                     "indicadores del INEI"))),
        dict(heading="El problema: el PBI llega tarde",
             blocks=[("text", [
                 "El PBI de un trimestre se publica entre 51 y 54 días después de que termina. Para "
                 "entonces, ya se sabe bastante de lo que pasó.",
                 "El INEI publica la producción de electricidad y el consumo de cemento de cada mes "
                 "unas dos semanas antes que el PBI mensual de ese mes.",
                 "La pregunta es cómo traducir esos dos indicadores en una estimación del PBI. La "
                 "respuesta más directa es una regresión que tiende un puente (de ahí «bridge») "
                 "entre el indicador temprano y la variable que llega tarde."])]),
        dict(heading="De dónde viene",
             blocks=[("text", [
                 "Klein y Sojo (1989) ya combinaban datos mensuales y trimestrales en modelos "
                 "macroeconométricos.",
                 "El Tesoro de EE.UU. seguía el PBI en tiempo real con un sistema de muchas "
                 "ecuaciones bridge (Kitchen y Monaco, 2003). En la zona euro, Baffigi, Golinelli y "
                 "Parigi (2004) mostraron que superaban a los modelos de referencia.",
                 "El GDPNow de la Fed de Atlanta, público desde 2014, combina ecuaciones bridge con "
                 "un modelo de factores.",
                 "En el BCRP, Winkelried (2012) estudió cómo predecir agregados trimestrales con "
                 "indicadores mensuales."])],
             note="Referencias completas en el texto de la publicación."),
        dict(heading="La ecuación",
             blocks=[("text", ["Para cada mes sin PBI publicado:"]),
                     ("eq", r"$g^{n}_{t}=c_S+\phi_S\,g^{n}_{t-1}+\sum_{j\in S}b_{S,j}\,x_{jt}+e_t$"),
                     ("defs", [(r"$g^{n}_{t}$", "crecimiento interanual del PBI no primario en el mes t"),
                               (r"$x_{jt}$", "crecimiento de la electricidad o del cemento según el avance del INEI"),
                               (r"$S$", "los indicadores ya publicados para ese mes: uno, otro o ambos"),
                               (r"$c_S,\phi_S,b_{S,j}$", "coeficientes estimados por mínimos cuadrados, una "
                                                          "regresión para cada combinación posible")])],
             note="Notas: el PBI primario (minería, pesca) no tiene avance oportuno y sigue un AR con orden elegido por BIC."),
        dict(heading="Del mes al trimestre",
             blocks=[("steps", [
                 "El avance del INEI da el crecimiento del PBI no primario de cada mes que falta.",
                 "El PBI primario sigue su propia autorregresión.",
                 "Los dos se combinan con sus pesos en el PBI (base 2007).",
                 "Los meses con PBI ya publicado reemplazan a la estimación.",
                 "El trimestre es el promedio de sus tres meses."])]),
        dict(heading="¿Qué tan bien funciona?",
             blocks=[("chart", lambda ax: draw_rmse(ax, data, "es", B), 560),
                     ("text", [f"Sin avance, es el peor de los tres ({f(acc[120][B])} p.p. a 120 días). "
                               f"Con el avance, empata con el BVAR ({f(acc[15][B])} p.p. a 15 días)."])],
             note="Notas: RMSE en pseudo tiempo real, últimos diez años sin 2020 y 2021."),
        dict(heading="Por qué lo mantenemos",
             blocks=[("text", [
                 "Cada coeficiente se lee directamente: cuánto se mueve el PBI no primario por cada "
                 "punto de crecimiento de la electricidad o del cemento.",
                 "Cuando la estimación cambia, se sabe qué indicador la movió.",
                 "Solo no es el mejor, pero el promedio de los tres modelos tiene menor error que "
                 "cualquiera de ellos por separado.",
                 "Próximo: el DFM, el modelo de factores dinámicos."])],
             note="Fuentes: BCRP, INEI; nota metodológica de NowForecasting."),
    ]
    return carousel(out, 2, "bridge", pages, "es")


def d_dfm(out, data, lang="es"):
    """No. 3: the dynamic factor model. Spec: nowcast/state_space.py:DFMmmNowcaster;
    lags: the site's release clock; combination RMSEs: COMBINATION (methodology note)."""
    acc = {r["days_to_publication"]: r for r in data["accuracy"]}
    f = _dec("es")
    D, BV, BR = "DFM (m/m)", "BVAR (monthly)", "Bridge (INEI flash, sectoral)"
    comb = {k: v for k, v, _ in COMBINATION}
    pages = [
        dict(cover=("El DFM",
                    "Trece indicadores, tres fuerzas comunes: el modelo de factores dinámicos",
                    (f"{f(acc[120][D])} p.p.",
                     "de error a 120 días del PBI, cuando aún no hay datos del trimestre: "
                     "el mejor de los tres modelos"))),
        dict(heading="El problema: muchas series, poca historia",
             blocks=[("text", [
                 "Hay muchos indicadores mensuales de la economía: encuestas, importaciones, "
                 "inversión pública, el avance del INEI. Cada uno mide una parte, con ruido.",
                 "Meterlos todos en una regresión del PBI no funciona: con unos veinte años de "
                 "datos, el modelo se ajusta al ruido.",
                 "La idea del DFM: esas series se mueven juntas porque responden a pocas fuerzas "
                 "comunes. Basta con estimar esas fuerzas."])]),
        dict(heading="De dónde viene",
             blocks=[("text", [
                 "Stock y Watson (2002) mostraron que unos pocos factores extraídos de muchas "
                 "series predicen mejor que las series por separado.",
                 "Giannone, Reichlin y Small (2008) lo llevaron al nowcasting del PBI de EE.UU.: "
                 "el filtro de Kalman incorpora cada dato el día en que se publica.",
                 "Bańbura y Modugno (2014) resolvieron la estimación con datos faltantes y "
                 "calendarios distintos por serie.",
                 "El Staff Nowcast de la Fed de Nueva York, público desde 2016, es un modelo de "
                 "este tipo (Bok y otros, 2018)."])],
             note="Referencias completas en el texto de la publicación."),
        dict(heading="Las trece series",
             blocks=[("text", ["Ocho datos duros: PBI mensual (45 días), electricidad y cemento del "
                               "INEI (31), importaciones de bienes de capital, insumos y consumo (40), "
                               "inversión pública (17) y producción industrial de EE.UU. (15).",
                               "Cinco encuestas del BCRP a empresas (7 días): expectativas del sector "
                               "y de la economía a tres meses, situación actual, órdenes de compra y "
                               "ventas.",
                               "El Perú tiene PBI mensual, y es una de las trece series. El modelo "
                               "trabaja en una sola frecuencia: el trimestre sale después, por "
                               "identidad contable."])],
             note="Notas: entre paréntesis, días desde el fin del mes hasta la publicación."),
        dict(heading="La ecuación",
             blocks=[("eq", r"$x_{it}=\lambda^{g}_{i}\,f^{g}_{t}+\lambda^{b}_{i}\,f^{b}_{t}+e_{it}$"),
                     ("eq", r"$f_{t}=A_{1}f_{t-1}+A_{2}f_{t-2}+u_{t}$"),
                     ("defs", [(r"$x_{it}$", "la serie i en el mes t, estandarizada"),
                               (r"$f^{g}_{t}$", "factor global: lo que mueve a las trece a la vez"),
                               (r"$f^{b}_{t}$", "factor de bloque: lo común solo a los datos duros, "
                                                "o solo a las encuestas"),
                               (r"$\lambda_{i}$", "cargas: cuánto responde cada serie a cada factor"),
                               (r"$e_{it}$", "lo propio de cada serie, con persistencia AR(1)")])],
             note="Notas: datos duros en variación mensual desestacionalizada; encuestas en nivel. "
                  "Los factores siguen un VAR(2)."),
        dict(heading="Del dato al trimestre",
             blocks=[("steps", [
                 "En cada fecha, desestacionaliza las series con X13 usando solo lo publicado "
                 "hasta ese día.",
                 "Estima el modelo con el algoritmo EM, que admite datos faltantes.",
                 "El filtro de Kalman completa cada mes que falta en cada serie, incluido el PBI "
                 "mensual.",
                 "Con esas variaciones reconstruye el nivel del PBI de cada mes.",
                 "El trimestre es el promedio de sus tres meses; la tasa se mide contra el mismo "
                 "trimestre del año anterior."])],
             note="Notas: muestra desde 2004. Desde julio de 2021, sin los meses de marzo de 2020 a junio de 2021."),
        dict(heading="¿Qué tan bien funciona?",
             blocks=[("chart", lambda ax: draw_rmse(ax, data, "es", D), 540),
                     ("text", [f"Lejos del dato es el mejor de los tres: {f(acc[120][D])} p.p. a 120 "
                               f"días, frente a {f(acc[120][BV])} del BVAR y {f(acc[120][BR])} del "
                               f"Bridge. Al final queda tercero ({f(acc[1][D])} frente a "
                               f"{f(acc[1][BR])}). Una lectura: el DFM reparte el peso entre trece "
                               "series; el Bridge se lo da entero al avance del INEI."])],
             note="Notas: RMSE en pseudo tiempo real, últimos diez años sin 2020 y 2021."),
        dict(heading="Sus límites, y por qué lo mantenemos",
             blocks=[("text", [
                 "Con la pandemia dentro de la muestra, la estimación puede volverse explosiva: "
                 "en 2020 dio valores absurdos. Un filtro los descarta y, desde diciembre de 2026, "
                 "un modelo a más de 9 p.p. de los otros dos sale del promedio.",
                 f"Solo, su error es {f(comb['dfm'])} p.p.; promediado con el BVAR y el Bridge, "
                 f"{f(comb['ew3'])}. Y es el mejor de los tres cuando aún no hay datos del "
                 "trimestre.",
                 "Próximo: el fan chart. ¿Se cumplen nuestras bandas?"])],
             note="Fuentes: BCRP, INEI, Reserva Federal (FRED); nota metodológica de NowForecasting."),
    ]
    pdf = carousel(out, 3, "dfm", pages, "es")
    # the post (four lines, docs/comms/estrategia.md): from the same numbers as the pages
    post = "\n\n".join([
        f"A 120 días de que se publique el PBI, cuando aún no hay datos del trimestre, el modelo de "
        f"factores dinámicos (DFM) se equivoca en {f(acc[120][D])} p.p.: menos que el BVAR "
        f"({f(acc[120][BV])}) y que el Bridge ({f(acc[120][BR])}).",
        "Es el más preciso de los tres en el primer tramo del trimestre, cuando solo hay encuestas "
        "y algunos datos parciales. Al final, cuando llega el avance del INEI, el Bridge lo "
        f"supera ({f(acc[1][BR])} frente a {f(acc[1][D])} p.p. el día anterior).",
        "Resume trece indicadores mensuales en tres factores comunes y, con el filtro de Kalman, "
        "incorpora cada dato el día en que se publica. Errores en pseudo tiempo real, últimos diez "
        "años sin 2020 y 2021; el documento explica la ecuación, los datos y sus límites.",
        "Monitor, metodología y datos: https://renatovassallo.github.io/es/nowcast/\n\n"
        "#PBI #Perú #Nowcasting",
    ])
    (pdf.parent / "post.es.txt").write_text(post + "\n")
    return pdf


# ------------------------------------------------------------- "Laboratorio"
# A hypothesis put to a pre-registered test, published whether it works or not.
# Numbers are the closed results in docs/status/<date>_*.md (the lab outputs are
# git-ignored notebooks, never read from here).
LAB = "Laboratorio"
# docs/status/2026-12-07_forecast_var_v3.md: WEO real GDP growth for Peru, year Y+5 of
# each round (release, value); the live round is the October 2026 WEO
WEO_TAU = [("2008-04", 5.5), ("2008-10", 6.5), ("2009-04", 5.5), ("2009-10", 5.5),
           ("2010-04", 5.76), ("2010-10", 5.72), ("2011-04", 5.72), ("2012-04", 6.02),
           ("2012-10", 6.02), ("2013-04", 6.03), ("2013-10", 5.77), ("2014-04", 5.80),
           ("2014-10", 5.47), ("2015-04", 4.51), ("2015-10", 4.01), ("2016-04", 3.51),
           ("2016-10", 3.51), ("2017-04", 3.50), ("2017-10", 3.75), ("2018-04", 3.80),
           ("2018-10", 3.99), ("2019-04", 3.76), ("2019-10", 3.76), ("2020-10", 3.80),
           ("2021-04", 3.25), ("2021-10", 3.17), ("2022-04", 3.01), ("2022-10", 3.00),
           ("2023-04", 3.00), ("2023-10", 3.00), ("2024-04", 2.30), ("2024-10", 2.32),
           ("2025-04", 2.50), ("2026-10", 3.00)]
# same document, "Bias of the median" (outcome minus median), h = 1..7
WEO_BIAS = {("v1", "pre"): [-0.31, -0.48, -0.75, -1.05, -1.43, -1.78, -2.08],
            ("v3", "pre"): [0.02, 0.14, 0.02, -0.20, -0.59, -1.01, -1.40],
            ("v1", "post"): [0.26, 0.21, 0.07, -0.08, -0.14, -0.10, 0.01],
            ("v3", "post"): [0.56, 0.81, 0.94, 0.98, 1.03, 1.14, 1.30]}


def draw_weo_tau(ax):
    import pandas as pd
    x = [pd.Timestamp(f"{r}-15") for r, _ in WEO_TAU] + [pd.Timestamp("2026-12-07")]
    y = [v for _, v in WEO_TAU] + [WEO_TAU[-1][1]]
    ax.step(x, y, where="post", color=FC["light"], lw=2.4)
    ax.annotate("abr 2014: 5,8% para 2019", (pd.Timestamp("2014-04-15"), 5.80),
                xytext=(pd.Timestamp("2016-06-01"), 5.9), fontsize=17, family=SERIF, color=INK,
                arrowprops=dict(arrowstyle="-", color=GREY, lw=0.8))
    ax.annotate("2024: 2,3%", (pd.Timestamp("2024-04-15"), 2.30),
                xytext=(pd.Timestamp("2019-09-01"), 2.2), fontsize=17, family=SERIF, color=INK,
                arrowprops=dict(arrowstyle="-", color=GREY, lw=0.8))
    ax.set_ylim(1.5, 7.0)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
        lambda v, _: f"{v:.0f}%"))
    _style(ax, 17)


def draw_weo_bias(ax):
    h = range(1, 8)
    names = {("v1", "pre"): "BVAR publicado, bases antes de 2020",
             ("v3", "pre"): "Con ancla del FMI, bases antes de 2020",
             ("v1", "post"): "BVAR publicado, bases desde 2022",
             ("v3", "post"): "Con ancla del FMI, bases desde 2022"}
    for (m, per), vals in WEO_BIAS.items():
        ax.plot(h, vals, color=FC["light"] if m == "v3" else INK,
                ls="-" if per == "pre" else (0, (4, 3)), lw=2.4, marker="o", ms=5,
                label=names[(m, per)])
    ax.axhline(0, color=GREY, lw=0.8)
    leg = ax.legend(loc="lower left", frameon=False, prop={"family": SERIF, "size": 16},
                    handlelength=2.6)
    for t in leg.get_texts():
        t.set_color(INK)
    ax.set_xticks(list(h))
    ax.set_xlabel("Trimestres hacia adelante", fontsize=17, family=SERIF)
    ax.set_ylim(-3.6, 1.6)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
        lambda v, _: f"{v:.1f}".replace(".", ",").replace("-", "\u2212")))
    _style(ax, 17)


def d_lab_weo(out, data=None, lang="es"):
    pages = [
        dict(cover=("¿Anclar el pronóstico al FMI?",
                    "Una hipótesis preregistrada, puesta a prueba en pseudo tiempo real, 2011-2026",
                    ("0,1%", "de mejora en el CRPS frente a nuestro BVAR: ninguna diferencia "
                             "detectable (p = 0,74)"))),
        dict(heading="El problema",
             blocks=[("text", [
                 "Nuestro pronóstico a siete trimestres sale de un BVAR estimado desde 2002. Al "
                 "alejarse del presente, vuelve hacia el promedio de su muestra, y esa muestra "
                 "incluye el boom de 2002 a 2013.",
                 "Antes de 2020, la mediana sobrestimó el crecimiento en 1,05 p.p. a cuatro "
                 "trimestres y en 2,08 p.p. a siete.",
                 "Un modelo que vuelve al promedio del boom sobrestima en una desaceleración."])],
             note="Notas: sesgo de la mediana, bases 2011-2019, pseudo tiempo real."),
        dict(heading="La hipótesis",
             blocks=[("text", [
                 "Que el largo plazo del modelo se mueva con una referencia conocida en cada "
                 "momento: la proyección del FMI para el Perú a cinco años, ronda por ronda del "
                 "World Economic Outlook.",
                 "¿Por qué no nuestro propio crecimiento potencial? Se estima con el mismo "
                 "pronóstico y con toda la muestra: sería circular y miraría al futuro.",
                 "La regla de decisión se fijó antes de calcular un solo pronóstico: adoptarlo "
                 "solo si mejora de forma significativa (p ≤ 0,10) y no empeora en ningún "
                 "horizonte."])],
             note="Preregistro: 7 dic 2026, 10:05, en el repositorio del proyecto."),
        dict(heading="El ancla: lo que el FMI esperaba a cinco años",
             blocks=[("chart", draw_weo_tau, 520),
                     ("text", ["Pasó de cerca de 6% en 2013 a 2,3% en 2024. El FMI también "
                               "tardó en ver la desaceleración."])],
             note="Notas: crecimiento real proyectado para el año t+5 en cada ronda.  "
                  "Fuente: FMI, World Economic Outlook."),
        dict(heading="Resultado: el sesgo cambia de signo",
             blocks=[("chart", draw_weo_bias, 560),
                     ("text", ["Antes de 2020, el ancla reduce la sobrestimación en 0,7 a 0,9 "
                               "p.p. Desde 2022 subestima cerca de 1 p.p.: el FMI proyectaba "
                               "2,3% a 2,5% cuando el Perú crecía alrededor de 3,3%."])],
             note="Notas: dato menos mediana, p.p.; negativo = el pronóstico sobrestimó."),
        dict(heading="Veredicto",
             blocks=[("text", [
                 "CRPS de 0,968 con el ancla y 0,969 sin ella, en 602 pronósticos. La diferencia "
                 "no se distingue del ruido (p = 0,74).",
                 "El mecanismo funcionó: el largo plazo del modelo siguió al FMI. Pero el ancla "
                 "no acierta más que el promedio de la muestra. Adoptarla sería cambiar el error "
                 "del modelo por el del FMI.",
                 "Por regla, el pronóstico publicado no cambia. Una ventana móvil de diez años, "
                 "probada como control, fue peor."])],
             note="Notas: CRPS promedio, horizontes 1 a 7, sin 2020-2021; prueba de Diebold-Mariano con corrección HLN."),
        dict(heading="Lo que nos llevamos",
             blocks=[("steps", [
                 "A uno o dos años vista manda la persistencia desde el dato reciente, no el "
                 "largo plazo: hoy las dos trayectorias difieren en 0,3 p.p. como máximo.",
                 "Un ancla externa vale lo que valga quien la produce.",
                 "Publicamos lo que no funcionó con la misma visibilidad que lo que sí."])],
             note="Fuentes: BCRP, INEI, FMI; estimaciones de NowForecasting."),
    ]
    return carousel(out, 1, "weo", pages, "es", series=LAB)


LABS = {"weo": d_lab_weo}

DOCS = {"nowcasting": d_nowcasting, "bridge": d_bridge, "dfm": d_dfm, "fanchart": d_fanchart}


PIECES = {"nowcasting": p_nowcasting, "bridge": p_bridge, "dfm": p_dfm, "bvar": p_bvar,
          "combinacion": p_combination, "fanchart": p_fan, "brecha": p_gap}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True, type=Path)
    ap.add_argument("--piece", choices=sorted(PIECES) + ["all"])
    ap.add_argument("--doc", choices=sorted(DOCS) + ["all"])
    ap.add_argument("--lab", choices=sorted(LABS) + ["all"])
    ap.add_argument("--out", type=Path, default=Path("output/social/metodo"))
    ap.add_argument("--lab-out", type=Path, default=Path("output/social/laboratorio"))
    a = ap.parse_args(argv)
    data = {lang: json.loads((a.site / "data" / "nowcast" / name).read_text())
            for lang, name in (("es", "peru.es.json"), ("en", "peru.json"))}
    a.out.mkdir(parents=True, exist_ok=True)
    for name in (sorted(PIECES) if a.piece == "all" else [a.piece] if a.piece else []):
        for lang in ("es", "en"):
            print("  piece", PIECES[name](a.out, data[lang], lang))
    for name in (sorted(DOCS) if a.doc == "all" else [a.doc] if a.doc else []):
        print("  document", DOCS[name](a.out, data["es"]))
    for name in (sorted(LABS) if a.lab == "all" else [a.lab] if a.lab else []):
        print("  laboratorio", LABS[name](a.lab_out, data["es"]))


if __name__ == "__main__":
    main()
