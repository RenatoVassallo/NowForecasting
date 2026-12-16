"""Export a promoted run to the website (renatovassallo.github.io): data, open API, bulletin.

    python -m publish.site_export --site <path to the Hugo repo> [--run RUN_ID]

Writes, inside the Hugo repo:

* ``data/nowcast/peru.json``: everything the /nowcast/ page renders at build time;
* ``static/data/nowcast/``: the public downloads, all named ``nowforecasting_peru_*``
  (the nowcast and seven-quarter forecast with 30/60/90% bands, the monthly and
  quarterly data the models read, and their dictionary), and the scenario payload
  the page's tool fetches (publication policy, see ``OPEN``);
* ``content/nowcast/bulletins/<as_of>.md``: the bulletin, a snapshot whose numbers live
  in its own front matter so later runs never rewrite it.

Bilingual (English and Spanish) in one run: the numbers are computed once and every
display string comes from the per-language packs below (TEXT, MODEL_INFO, DISPLAY,
SHORT, TAG, MONTHS). English keeps the names above; Spanish adds
``data/nowcast/peru.es.json`` and ``content/nowcast/bulletins/<as_of>.es.md`` (a Hugo
translation by filename). The public file is one English set, shared.

Interpretability is computed, not narrated: every move of the headline (the production
combination) between two dates is split EXACTLY into the data effect on each member
model (applied weight x change in the member's nowcast) and a weighting effect (members
entering as their data arrive, weights shifting with the information index), and each
move lists the releases of the leading indicators that fell inside it under the
pipeline's own release-delay rules.
"""
from __future__ import annotations

import argparse
import csv
import shutil
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from forecast.fan_mc import tpn_shortest_bands  # noqa: E402  (the pipeline's own bands)
from pipeline.config import metadata as META  # noqa: E402
from nowcast.release_cycle import outlier_members  # noqa: E402

RUNS = REPO / "output" / "runs"
GDP_DELAY_DAYS = 51          # registry lag of quarterly GDP (data/targets/peru_gdp.py)
LEVELS = (0.30, 0.60, 0.90)  # the nowcast bands: the shades of the path chart and its fan
LEVEL = 0.60                 # the headline band (readout, bulletin, GDP-chart whiskers)
PCT = [int(round(100 * x)) for x in LEVELS]           # 30, 60, 90: band keys lo30/hi30/...
HEAD = int(round(100 * LEVEL))                         # 60
assert HEAD in PCT, "the headline band must be one of the chart's bands"


def gap_level(uc: dict) -> int:
    """The UC payload's band level, % (cycle.uc_gap.GAP_LEVEL; 68 in payloads
    written before 2026-12-05, which carry lo68/hi68)."""
    return int((uc.get("bands") or [68])[0])


GAP_SINCE = "1995Q1"         # first quarter of the output-gap and potential charts
GAP_PRESETS = [20, 10]       # their window buttons, in years (besides "All")
COMBO = "Adaptive-IC"        # reset per run from the official artifact (adaptive_name)
LANGS = ("en", "es")          # English first: it names the shared files and the open data

# ----------------------------------------------------------------------------------
# language packs: EVERY display string the export generates, one entry per language.
# Keys must match across languages (tests/test_site_i18n.py). Never the machine
# locale: month names come from MONTHS, the decimal separator from TEXT.
# ----------------------------------------------------------------------------------
MONTHS = {
    "en": (("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
           ("January", "February", "March", "April", "May", "June", "July", "August",
            "September", "October", "November", "December")),
    # Peruvian usage (BCRP, INEI): "setiembre"
    "es": (("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "set", "oct", "nov", "dic"),
           ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
            "setiembre", "octubre", "noviembre", "diciembre")),
}
TEXT = {
    "en": {
        "decimal": ".",
        # dates: d day, b short month, B long month, y year
        "fmt_day": "{d} {b}", "fmt_date": "{d} {b} {y}", "fmt_long": "{d} {B} {y}",
        "fmt_day_long": "{d} {B}", "fmt_month": "{b} {y}", "fmt_mon": "{b}",
        "target": "Real GDP, year-on-year growth (%), seasonally adjusted (BCRP PN02538AQ)",
        "model_default": "Model",
        "gdp_quarterly": "Quarterly GDP",
        "weights_part": "Weights and entering models",
        "re_estimation": "re-estimation",
        "news_reest": "Re-estimation of the models",
        "news_other": "Other inputs",
        "news_membership": "Members entering or leaving",
        "news_smaller": "Smaller effects ({n})",
        "strip_label": "Change between readings, by release (pp)",
        "news_total": "Change in the nowcast",
        "aria_news": "Each change of the {q} nowcast between readings, in percentage points, split "
                     "into the data releases that caused it and the re-estimation of the "
                     "models, by day before publication.",
        # charts
        "tip_before": "{q} · {date} · {n} days before GDP",
        "tip_out": "{q} · {date} · GDP out",
        "prev_band": "{q}: {p}% band",
        "ensemble_q": "{q} model average",
        "prev_out": "{q} out {v}",
        "vline_out": "{q} release", "vline_today": "{date}",
        "band": "{p}% band",
        "carried": "Latest nowcast, carried ahead",
        "aria_path_prev": "The whole {q} nowcast cycle and its outcome, then ",
        "aria_path": "the {q} nowcast to {date} with pseudo-real-time 30%, 60% and 90% bands, and "
                     "that value carried ahead until GDP is published.",
        "gdp_growth": "GDP growth",
        "nowcast_point": "nowcast {v}",
        "aria_gdp": "Real GDP growth, last {n} quarters, and the {q} nowcast with its {p}% band.",
        "output_gap": "Output gap", "potential_growth": "Potential growth",
        "aria_gap": "{name} with a {p}% credible band, {y0} to the nowcast quarter.",
        "aria_accuracy": "Back-test RMSE by days before publication, per model.",
        "fc_median": "Forecast median",
        "fc_end_median": "Median", "fc_hist": "History", "fc_fore": "Forecast",
        "hp_bench": "HP filter",
        "nowcast_q": "Nowcast {q}",
        "tip_last": "{q} · last published",
        "tip_fc": "{q} · forecast h{h}",
        "tip_fc0": "{q} · nowcast",
        "aria_fc": "Real GDP growth, last {n} quarters; the {q0} nowcast; then the forecast "
                   "to {q}: the median and the 30%, 60% and 90% bands of the BVAR's draws, "
                   "opening from the last published quarter.",
        # bulletin
        "b_title": "Peru GDP nowcast, {date}",
        "b_unchanged": "unchanged", "b_up": "up {x} pp", "b_down": "down {x} pp",
        "b_lead": "**Peru's GDP would grow {v}% year on year in {q}**, according to the "
                  "NowForecasting nowcast ({p}% band: {lo} to {hi}). {move}",
        "b_move_up": "That is {x} pp more than on {date}.",
        "b_move_down": "That is {x} pp less than on {date}.",
        "b_move_same": "Unchanged since {date}.",
        "b_moved_h": "What moved it",
        "b_release": "{label} for {period}, released {date}.",
        "b_change": "In all, the nowcast moved {x} pp. The table shows how much each model added.",
        "b_gdp_m": "Monthly GDP grew {v}% year on year in {period}: primary sectors {p}%, "
                   "non-primary sectors {n}% (BCRP weights; unadjusted figures).",
        "b_norelease": "No new data arrived; the change comes from re-estimating the models.",
        "b_outlook_h": "Outlook",
        "b_annual": "GDP would grow {a}% in {y} and {b}% in {y2} (model forecast).",
        "b_annual_band": "GDP would grow {a}% in {y} and {b}% in {y2}. The {y2} figure is a model "
                         "forecast, with a 60% band of {lo} to {hi}.",
        "b_fc_item": "{which} ({q}): {v}%, with a 60% band of {lo} to {hi}.",
        "b_fc_next": "Next quarter", "b_fc_four": "Four quarters ahead",
        "b_gap_h": "Output gap",
        "b_gap": "The economy would be {gap}% {pos} its potential in {q}{band}.",
        "b_gap_at": "The economy would be about at its potential in {q}{band}.",
        "b_gap_band": " ({lvl}% band: {lo} to {hi})",
        "b_gap_above": "above", "b_gap_below": "below",
        "b_gap_zero": " The band includes zero: the economy cannot be told apart from one at its potential.",
        "b_pot": "Its potential growth is estimated at {pot}% ({pot2}% on average over the last two years).",
        "b_next_h": "Next data",
        "b_next_item": "{label} for {period}: {date}.",
        "b_next_late": "{label} for {period}: late (usually out ~{date}), not yet in the data.",
        "b_description": "{q} nowcast {v}%, {verb}.",
    },
    "es": {
        "decimal": ",",
        "fmt_day": "{d} {b}", "fmt_date": "{d} {b} {y}", "fmt_long": "{d} de {B} de {y}",
        "fmt_day_long": "{d} de {B}", "fmt_month": "{b} {y}", "fmt_mon": "{b}",
        "target": "PBI real, variación porcentual interanual, desestacionalizado "
                  "(BCRP PN02538AQ)",
        "model_default": "Modelo",
        "gdp_quarterly": "PBI trimestral",
        "weights_part": "Pesos y modelos que ingresan",
        "re_estimation": "reestimación",
        "news_reest": "Reestimación de los modelos",
        "news_other": "Otros insumos",
        "news_membership": "Modelos que entran o salen",
        "news_smaller": "Efectos menores ({n})",
        "strip_label": "Cambio entre lecturas, por publicación (p.p.)",
        "news_total": "Cambio del nowcast",
        "aria_news": "Cada cambio del nowcast de {q} entre lecturas, en puntos porcentuales, "
                     "descompuesto en las publicaciones de datos que lo causaron y la "
                     "reestimación de los modelos, por día antes de la publicación.",
        "tip_before": "{q} · {date} · {n} días antes del PBI",
        "tip_out": "{q} · {date} · publicación del PBI",
        "prev_band": "{q}: banda al {p}%",
        "ensemble_q": "Promedio de modelos {q}",
        "prev_out": "{q} observado {v}",
        "vline_out": "Publicación {q}", "vline_today": "{date}",
        "band": "Banda al {p}%",
        "carried": "Último nowcast, mantenido hacia adelante",
        "aria_path_prev": "El ciclo completo del nowcast de {q} y su resultado; luego, ",
        "aria_path": "el nowcast de {q} hasta el {date}, con bandas al 30%, 60% y 90% en pseudo tiempo real, "
                     "y ese valor mantenido hasta la publicación del PBI.",
        "gdp_growth": "Crecimiento del PBI",
        "nowcast_point": "nowcast {v}",
        "aria_gdp": "Crecimiento del PBI real, últimos {n} trimestres, y el nowcast de {q} "
                    "con su banda al {p}%.",
        "output_gap": "Brecha del producto", "potential_growth": "Crecimiento potencial",
        "aria_gap": "{name} con banda de credibilidad al {p}%, de {y0} al trimestre del nowcast.",
        "aria_accuracy": "RMSE de la evaluación retrospectiva según días antes de la "
                         "publicación, por modelo.",
        "fc_median": "Mediana del pronóstico",
        "fc_end_median": "Mediana", "fc_hist": "Historia", "fc_fore": "Pronóstico",
        "hp_bench": "Filtro HP",
        "nowcast_q": "Nowcast {q}",
        "tip_last": "{q} · último publicado",
        "tip_fc": "{q} · pronóstico h{h}",
        "tip_fc0": "{q} · nowcast",
        "aria_fc": "Crecimiento del PBI real, últimos {n} trimestres; el nowcast de {q0}; "
                   "luego el pronóstico hasta {q}: la mediana y las bandas al 30%, 60% y 90% "
                   "de las simulaciones del BVAR, que se abren desde el último trimestre publicado.",
        "b_title": "Nowcast del PBI de Perú, {date}",
        "b_unchanged": "sin cambios", "b_up": "con un alza de {x} p.p.",
        "b_down": "con una baja de {x} p.p.",
        "b_lead": "**El PBI de Perú crecería {v}% interanual en {q}**, según el nowcast de "
                  "NowForecasting (banda al {p}%: {lo} a {hi}). {move}",
        "b_move_up": "Son {x} p.p. más que el {date}.",
        "b_move_down": "Son {x} p.p. menos que el {date}.",
        "b_move_same": "Sin cambios desde el {date}.",
        "b_moved_h": "Qué lo movió",
        "b_release": "{label} de {period}, publicado el {date}.",
        "b_change": "En total, el nowcast cambió {x} p.p. El cuadro muestra cuánto aportó cada modelo.",
        "b_gdp_m": "El PBI mensual creció {v}% interanual en {period}: sectores primarios {p}%, "
                   "no primarios {n}% (ponderaciones del BCRP; cifras sin desestacionalizar).",
        "b_norelease": "No llegó ningún dato nuevo; el cambio se debe a que los modelos se volvieron "
                       "a estimar.",
        "b_outlook_h": "Perspectivas",
        "b_annual": "El PBI crecería {a}% en {y} y {b}% en {y2} (pronóstico del modelo).",
        "b_annual_band": "El PBI crecería {a}% en {y} y {b}% en {y2}. La cifra de {y2} es un "
                         "pronóstico del modelo, con banda al 60% de {lo} a {hi}.",
        "b_fc_item": "{which} ({q}): {v}%, con banda al 60% de {lo} a {hi}.",
        "b_fc_next": "Próximo trimestre", "b_fc_four": "Dentro de cuatro trimestres",
        "b_gap_h": "Brecha del producto",
        "b_gap": "La economía estaría {gap}% {pos} de su potencial en {q}{band}.",
        "b_gap_at": "La economía estaría en torno a su potencial en {q}{band}.",
        "b_gap_band": " (banda al {lvl}%: {lo} a {hi})",
        "b_gap_above": "por encima", "b_gap_below": "por debajo",
        "b_gap_zero": " La banda incluye el cero: no se distingue de una economía en su potencial.",
        "b_pot": "Su crecimiento potencial se estima en {pot}% ({pot2}% en promedio en los últimos dos años).",
        "b_next_h": "Próximos datos",
        "b_next_item": "{label} de {period}: {date}.",
        "b_next_late": "{label} de {period}: con retraso (suele salir ~{date}); aún no está en los datos.",
        "b_description": "Nowcast de {q}: {v}%, {verb}.",
    },
}
# per model: (type, description); the key order is the order of the path's members
MODEL_INFO = {
    "en": {
        "Adaptive-IC": ("Ensemble", "Combines the models with weights learned from their "
                        "past errors at the same point of the quarter."),
        "Ensemble": ("Equal-weight average", "Equal-weight mean of the dynamic factor model, the "
                     "monthly Bayesian VAR and the sectoral flash bridge."),
        "Bridge(leaders)": ("Bridge regression", "GDP on the quarter average of monthly GDP, "
                            "business expectations and cement. Fires once the first month of "
                            "monthly GDP is out."),
        "P-MIDAS(leaders)": ("Mixed-frequency (MIDAS)", "One mixed-data-sampling regression "
                             "per leading indicator, pooled. Uses every month as soon as it "
                             "is out."),
        "Q-AR": ("Autoregression", "Quarterly GDP growth on its own past. Reference only."),
        "RW": ("Naive", "The last published quarter, carried forward."),
        "M-AR": ("Monthly autoregression", "Forecasts the missing months of monthly GDP from "
                 "its own past and averages them to the quarter. Benchmark without "
                 "indicators."),
        "Bridge (INEI flash, sectoral)": ("Flash bridge, by sector", "Non-primary GDP from "
                                          "INEI's early electricity and cement readings, out "
                                          "about two weeks before monthly GDP; primary GDP "
                                          "from its own dynamics; recombined with sector "
                                          "shares."),
        "DFM (m/m)": ("Dynamic factor model", "Three factors (global, hard data, surveys) "
                      "behind monthly GDP, the INEI flash, imports, public investment, US "
                      "industry and five business surveys, in month-on-month terms; monthly "
                      "levels are averaged to the quarter. Seasonal factors re-estimated with "
                      "each release. Strongest early in the quarter."),
        "BVAR (monthly)": ("Bayesian VAR", "Nine monthly series in levels with a Minnesota "
                           "prior and COVID volatility scaling; the missing months are "
                           "forecast conditional on everything already released. Reads the "
                           "INEI flash strongly. Seasonal factors re-estimated with each "
                           "release."),
        "Level carry": ("Trend carry", "Monthly GDP's missing months grow at their median pace "
                        "of the last five years; the levels are averaged to the quarter. No "
                        "model and no indicators: the early-quarter bar."),
    },
    "es": {
        "Adaptive-IC": ("Combinación", "Combina los modelos con pesos aprendidos de sus "
                        "errores pasados en el mismo punto del trimestre."),
        "Ensemble": ("Promedio simple", "Media simple del modelo de factores dinámicos, el "
                     "VAR bayesiano mensual y la ecuación Bridge sectorial con el flash del INEI."),
        "Bridge(leaders)": ("Ecuación Bridge", "PBI sobre el promedio trimestral del PBI "
                            "mensual, las expectativas empresariales y el cemento. Opera desde "
                            "que se publica el primer mes del PBI mensual."),
        "P-MIDAS(leaders)": ("Frecuencia mixta (MIDAS)", "Una regresión de muestreo de datos "
                             "mixtos por cada indicador adelantado, combinadas. Usa cada mes "
                             "apenas se publica."),
        "Q-AR": ("Autorregresivo", "El crecimiento trimestral del PBI sobre su propio pasado. "
                 "Solo como referencia."),
        "RW": ("Ingenuo", "El último trimestre publicado, mantenido hacia adelante."),
        "M-AR": ("Autorregresivo mensual", "Proyecta los meses faltantes del PBI mensual a "
                 "partir de su propio pasado y los promedia al trimestre. Referencia sin "
                 "indicadores."),
        "Bridge (INEI flash, sectoral)": ("Bridge con flash, por sectores", "PBI no primario a "
                                          "partir de las lecturas tempranas de electricidad y "
                                          "cemento del INEI, disponibles unas dos semanas "
                                          "antes del PBI mensual; PBI primario a partir de su "
                                          "propia dinámica; ambos se recombinan con las "
                                          "participaciones sectoriales."),
        "DFM (m/m)": ("Modelo de factores dinámicos", "Tres factores (global, datos duros, "
                      "encuestas) detrás del PBI mensual, el flash del INEI, las importaciones, "
                      "la inversión pública, la industria de EE. UU. y cinco encuestas "
                      "empresariales, en variaciones mensuales; los niveles mensuales se "
                      "promedian al trimestre. Los factores estacionales se reestiman con cada "
                      "publicación. Es más preciso al inicio del trimestre."),
        "BVAR (monthly)": ("VAR bayesiano", "Nueve series mensuales en niveles, con una "
                           "distribución a priori de Minnesota y un escalamiento de la "
                           "volatilidad por la COVID; los meses faltantes se proyectan "
                           "condicionados a todo lo ya publicado. Responde con fuerza al flash "
                           "del INEI. Los factores estacionales se reestiman con cada "
                           "publicación."),
        "Level carry": ("Arrastre de tendencia", "Los meses faltantes del PBI mensual crecen a "
                        "su ritmo mediano de los últimos cinco años; los niveles se promedian "
                        "al trimestre. Sin modelo ni indicadores: la referencia de inicio del "
                        "trimestre."),
    },
}
# display names; every model with a description has one in every language
DISPLAY = {
    "en": {"Adaptive-IC": "Adaptive ensemble", "Ensemble": "Model average",
           "Bridge(leaders)": "Bridge (leaders)", "P-MIDAS(leaders)": "P-MIDAS (leaders)",
           "Q-AR": "AR(1), quarterly", "RW": "Random walk", "M-AR": "AR, monthly GDP",
           "Bridge (INEI flash, sectoral)": "Bridge (INEI flash, sectoral)",
           "Bridge (INEI flash)": "Bridge (INEI flash)", "DFM (m/m)": "DFM (m/m)",
           "BVAR (monthly)": "BVAR (monthly)", "Level carry": "Level carry"},
    "es": {"Adaptive-IC": "Combinación adaptativa", "Ensemble": "Promedio de modelos",
           "Bridge(leaders)": "Bridge (adelantados)", "P-MIDAS(leaders)": "P-MIDAS (adelantados)",
           "Q-AR": "AR(1), trimestral", "RW": "Caminata aleatoria", "M-AR": "AR, PBI mensual",
           "Bridge (INEI flash, sectoral)": "Bridge (flash INEI, sectorial)",
           "Bridge (INEI flash)": "Bridge (flash INEI)", "DFM (m/m)": "DFM (m/m)",
           "BVAR (monthly)": "BVAR (mensual)", "Level carry": "Arrastre de tendencia"},
}
# table order: the headline, its members, challengers, references
ROLE_ORDER = {"headline": 0, "member": 1, "challenger": 2, "reference": 3}
REFERENCE = {"RW", "Q-AR", "M-AR", "Level carry"}      # benchmarks: scored, never candidates for the headline
# one stroke per model in the accuracy chart
STROKE = {"Bridge(leaders)": "ch-line--ink", "P-MIDAS(leaders)": "ch-line--context",
          "RW": "ch-line--muted", "DFM (m/m)": "ch-line--alt2", "BVAR (monthly)": "ch-line--alt3",
          "Bridge (INEI flash, sectoral)": "ch-line--ink", "Level carry": "ch-line--ref2"}
# leading indicators: table and calendar names (SHORT), chart move tags (TAG)
# The headline members' inputs, grouped into the series a reader recognises. Every
# column a member reads must belong to exactly one group (leader_delays fails
# otherwise), and a group's columns must share one publication delay.
# (built from data.targets.peru_gdp.NEWS_UNITS, the release units of the news decomposition)
def _series_groups() -> dict:
    from data.targets import peru_gdp as tgt

    out: dict[str, tuple] = {}
    for c, (_, g) in tgt.NEWS_UNITS.items():
        out[g] = out.get(g, ()) + (c,)
    return out


SERIES_GROUPS = _series_groups()
MONTHLY_GDP_GROUP = "gdp_m"
# INEI publishes on fixed days of month m+2; the models' lags are day counts that never
# read a month early on an edition day (tests/test_release_lags.py), not these dates
INEI_RELEASE_DAY = {MONTHLY_GDP_GROUP: 15, "inei_flash": 1}
SHORT = {
    "en": {"gdp_m": "Monthly GDP", "inei_flash": "INEI flash",
           "surveys": "Business surveys", "imports": "Imports",
           "pub_inv": "Public investment", "us_ip": "US industrial production",
           "tot": "Terms of trade"},
    "es": {"gdp_m": "PBI mensual", "inei_flash": "Avance INEI",
           "surveys": "Encuestas empresariales", "imports": "Importaciones",
           "pub_inv": "Inversión pública", "us_ip": "Producción industrial de EE.UU.",
           "tot": "Términos de intercambio"},
}
TAG = {
    "en": {"gdp_m": "monthly GDP", "inei_flash": "INEI flash", "surveys": "surveys",
           "imports": "imports", "pub_inv": "public investment", "us_ip": "US industry",
           "tot": "terms of trade", "g_pbiq": "quarterly GDP"},
    "es": {"gdp_m": "PBI mensual", "inei_flash": "avance INEI", "surveys": "encuestas",
           "imports": "importaciones", "pub_inv": "inversión pública", "us_ip": "industria EE.UU.",
           "tot": "términos de intercambio", "g_pbiq": "PBI trimestral"},
}

# news decomposition (nowcast/news.py): one label per release unit (data.targets.peru_gdp.NEWS_UNITS)
UNIT = {
    "en": {"gdp_m": "Monthly GDP", "electricity": "Electricity output (INEI flash)",
           "cement": "Cement consumption (INEI flash)",
           "exp_sec3m": "Sector expectations, 3 months",
           "exp_eco3m": "Economy expectations, 3 months",
           "exp_act": "Current business conditions", "exp_ord": "Purchase orders",
           "exp_ven": "Sales", "imp_bk": "Capital goods imports",
           "imp_ins": "Intermediate goods imports", "imp_bc": "Consumer goods imports",
           "pub_inv": "Public investment", "us_ip": "US industrial production",
           "tot": "Terms of trade"},
    "es": {"gdp_m": "PBI mensual", "electricity": "Producción de electricidad (avance INEI)",
           "cement": "Consumo de cemento (avance INEI)",
           "exp_sec3m": "Expectativas del sector a 3 meses",
           "exp_eco3m": "Expectativas de la economía a 3 meses",
           "exp_act": "Situación actual del negocio", "exp_ord": "Órdenes de compra",
           "exp_ven": "Ventas", "imp_bk": "Importaciones de bienes de capital",
           "imp_ins": "Importaciones de insumos", "imp_bc": "Importaciones de bienes de consumo",
           "pub_inv": "Inversión pública", "us_ip": "Producción industrial de EE.UU.",
           "tot": "Términos de intercambio"},
}
# the strip's five stacks: release groups folded into what a reader can tell apart
STRIP_KEYS = ("gdp_m", "inei_flash", "surveys", "other", "reest")
STRIP_OF = {"gdp_m": "gdp_m", "inei_flash": "inei_flash", "surveys": "surveys",
            "imports": "other", "pub_inv": "other", "us_ip": "other", "tot": "other",
            "(re-estimation)": "reest", "(other)": "reest", "(membership)": "reest"}
STRIP_NAME = {
    "en": {"gdp_m": "Monthly GDP", "inei_flash": "INEI flash", "surveys": "Business surveys",
           "other": "Other indicators", "reest": "Re-estimation"},
    "es": {"gdp_m": "PBI mensual", "inei_flash": "Avance INEI", "surveys": "Encuestas empresariales",
           "other": "Otros indicadores", "reest": "Reestimación"},
}
NEWS_MIN = 0.01        # card rows below this (pp) fold into one "smaller releases" row


def tx(lang: str, key: str, **kw) -> str:
    """The language pack's string ``key``, formatted."""
    s = TEXT[lang][key]
    return s.format(**kw) if kw else s


def num(x, lang: str, nd: int = 2, sign: bool = False, minus: bool = False) -> str:
    """A number for display: ``nd`` decimals, optional sign and U+2212 minus, and the
    language's decimal separator (data files keep the decimal point)."""
    s = f"{float(x):+.{nd}f}" if sign else f"{float(x):.{nd}f}"
    if minus:
        s = s.replace("-", "−")
    return s.replace(".", TEXT[lang]["decimal"])


def fdate(ts, lang: str, fmt: str = "date") -> str:
    """A date from the language's month tables: fmt in day, date, long, day_long,
    month, mon (e.g. "20 nov", "20 nov 2026", "20 de noviembre de 2026")."""
    t = pd.Timestamp(ts.to_timestamp() if isinstance(ts, pd.Period) else ts)
    short, long_ = MONTHS[lang]
    return TEXT[lang][f"fmt_{fmt}"].format(d=t.day, b=short[t.month - 1],
                                           B=long_[t.month - 1], y=t.year)


def q_label(ts) -> str:
    return str(pd.Timestamp(ts).to_period("Q"))


def _r(x, k=3):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), k)


def headline_band(mode, sl, sr):
    """The headline (LEVEL) shortest band of today's two-piece normal."""
    lo, hi = tpn_shortest_bands(np.array([mode], float), np.array([sl], float),
                                np.array([sr], float), (LEVEL,))
    return float(lo[0, 0]), float(hi[0, 0])


def bands_at(mode, sl, sr) -> dict:
    """Shortest bands of a two-piece normal at every level in LEVELS, keyed lo30/hi30,
    lo60/hi60, lo90/hi90; a zero-width TPN is a point."""
    if not (sl > 0 or sr > 0):
        return {f"{s}{p}": mode for p in PCT for s in ("lo", "hi")}
    lo, hi = tpn_shortest_bands(np.array([mode], float), np.array([max(sl, 1e-9)], float),
                                np.array([max(sr, 1e-9)], float), LEVELS)
    out = {}
    for k, p in enumerate(PCT):
        out[f"lo{p}"], out[f"hi{p}"] = float(lo[0, k]), float(hi[0, k])
    return out


def info_bin(info: float, n_bins: int) -> int:
    return int(np.clip(np.digitize([info], np.linspace(0, 1, n_bins + 1)[1:-1]), 0, n_bins - 1)[0])


def bin_sigmas(run: Path, off):
    """Two-piece-normal fits per information bin, exactly as the official artifact
    fits them (pipeline/lib/nowcast_artifact.py:official_from): the bin's newest
    real-time residual pool, MLE with the mode anchored at the point nowcast.
    Guarded against the published mode and sigmas.

    Returns ``(now, for_quarter)``: the live quarter's (sigma_left, sigma_right,
    shift) by bin, shift = mode minus the point nowcast, zero under the anchor
    (kept so the band code stays general; the anchored MLE is translation-
    equivariant, so the scales hold for any reading of that bin), and a
    function giving the fits a past quarter had in real time (its own pools)."""
    from forecast.fan_mc import fit_tpn_anchored
    from nowcast.release_cycle import conditional_bands

    rc = pd.read_parquet(run / "domestic/peru_gdp/nowcasts.parquet")
    nb = META.ADAPTIVE["n_bins"]
    _, pools = conditional_bands(rc, COMBO, index_col="info_index", n_bins=nb,
                                 levels=META.BANDS["levels"],
                                 lookback_years=META.BANDS["lookback_years"],
                                 exclude_years=META.BANDS["exclude_years"],
                                 min_quarters=META.BANDS["min_quarters"],
                                 max_lead=META.BANDS_MAX_LEAD.get("peru_gdp"), collect_pools=True)
    def for_quarter(quarter=None) -> dict:
        out = {}
        for b in range(nb):
            cands = [(q, v) for (q, bb), v in pools.items()
                     if bb == b and (quarter is None or q <= pd.Timestamp(quarter))]
            if not cands:
                continue
            pool = np.asarray(max(cands, key=lambda t: t[0])[1], float)
            fit = fit_tpn_anchored(float(off["value"]) + pool, float(off["value"]))
            rms = float(np.sqrt(np.mean(pool ** 2)))
            out[b] = ((float(fit["sigma_left"]), float(fit["sigma_right"]),
                       float(fit["mode"]) - float(off["value"])) if fit is not None
                      else (rms, rms, 0.0))
        return out

    out = for_quarter()
    b_now = int(off["information_bin"])
    sl, sr, sh = out[b_now]
    mode = float(off["value"]) + sh
    if (abs(sl - off["sigma_left"]) > 1e-3 or abs(sr - off["sigma_right"]) > 1e-3
            or abs(mode - off["mode"]) > 1e-3):
        raise SystemExit(f"bin {b_now} fit ({mode:.4f}, {sl:.4f}, {sr:.4f}) does not "
                         f"reproduce the official ({off['mode']}, {off['sigma_left']}, "
                         f"{off['sigma_right']})")
    return out, for_quarter


def previous_quarter(nc: pd.DataFrame, ref, sig_for, nb: int) -> dict | None:
    """The last published quarter's whole cycle: the ensemble's real-time readings,
    their 30/60/90 bands with the calibration of that time, and the outcome."""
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
        sl, sr, sh = sig.get(b, sig[max(sig)])
        path.append({"date": str(pd.Timestamp(r.origin_date).date()),
                     "days_to_publication": int(r.days_to_publication),
                     "value": _r(r.y_hat), "info_index": _r(r.info_index),
                     "band": {k: _r(v) for k, v in bands_at(float(r.y_hat) + sh, sl, sr).items()}})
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

    For an efficient nowcast the variance of its value on day d is Var_today(y) -
    Var_d(y), which GROWS to today's whole outcome variance at publication (the
    nowcast becomes the outcome). Each side of today's two-piece normal is scaled by
    k(d) = sqrt(1 - (r(d) / r(today))^2), r being the real-time RMSE profile by days
    to publication; the centre moves from today's value to the mode in
    proportion to the resolved variance share k(d)^2 (a no-op under the anchored
    density, mode == value), so the fan ends on the published density."""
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
        centre = float(off["value"]) + k * k * (float(off["mode"]) - float(off["value"]))
        b = bands_at(centre, k * off["sigma_left"], k * off["sigma_right"])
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
def member_inputs(members: list[str]) -> set:
    """Panel columns the headline members read (from the production specs)."""
    from pipeline.lib import models as modelset

    specs = {m: META.MODELS["peru_gdp"][m] for m in members}
    built = modelset.build(specs)
    cols = set()
    for m, obj in built.items():
        if hasattr(obj, "inputs"):
            cols |= set(obj.inputs())
            continue
        for v in specs[m][1].values():          # models without inputs(): their kwargs
            cols |= {v} if isinstance(v, str) else set(v) if isinstance(v, (list, tuple)) else set()
    return cols


def column_delay(c: str) -> int:
    """Publication delay of a panel column under the pipeline's own rules."""
    from data.targets import peru_gdp as tgt

    if c in tgt.NSA_LEVELS:                     # raw level: the delay of its g_ transform
        return int(tgt.DELAYS[f"g_{tgt.NSA_LEVELS[c]}"])
    if c in tgt.INEI_NSA_LEVELS or c.startswith("inei_"):
        return int(tgt.INEI_FLASH_DELAY_DAYS)
    if c in ("g_pbim_yoy",) or c in tgt.SECTOR_LEVELS:
        return int(tgt.MONTHLY_GDP_DELAY_DAYS)
    return int(tgt.DELAYS[c])


def leader_delays(members: list[str]) -> dict:
    """{series group: delay} over everything the headline members read."""
    cols = member_inputs(members)
    where = {c: g for g, cs in SERIES_GROUPS.items() for c in cs}
    orphans = sorted(cols - set(where))
    if orphans:
        raise SystemExit(f"member inputs without a series group in site_export.SERIES_GROUPS: {orphans}")
    out = {}
    for g in SERIES_GROUPS:
        ds = {column_delay(c) for c in cols if where[c] == g}
        if len(ds) > 1:
            raise SystemExit(f"series group {g!r} mixes publication delays {sorted(ds)}")
        if ds:
            out[g] = ds.pop()
    return out


# {series group: last month the run's panel holds for EVERY member column of the group},
# set per run by build(): a release the calendar rule says is out but the data does
# not hold yet (a late source) is neither "in hand" nor something that moved the
# nowcast. Empty: the calendar rule alone (tests, older runs).
THROUGH: dict[str, pd.Period] = {}


def data_through(run: Path, members: list[str]) -> dict[str, pd.Period]:
    f = run / "data" / "peru_gdp" / "monthly.parquet"
    if not f.exists():
        return {}
    m = pd.read_parquet(f)
    m.index = pd.to_datetime(m.index)
    cols = member_inputs(members) & set(m.columns)
    where = {c: g for g, cs in SERIES_GROUPS.items() for c in cs}
    out: dict[str, pd.Period] = {}
    for c in cols:
        s = m[c].dropna()
        if s.empty or c not in where:
            continue
        last = s.index.max().to_period("M")
        g = where[c]
        out[g] = min(out.get(g, last), last)
    return out


def in_data(group: str, month: pd.Period) -> bool:
    return group not in THROUGH or month <= THROUGH[group]


def released_on(month: pd.Period, delay: int, group: str | None = None) -> pd.Timestamp:
    if group in INEI_RELEASE_DAY:                   # INEI's fixed days, not a day count
        return (month + 2).to_timestamp() + pd.Timedelta(days=INEI_RELEASE_DAY[group] - 1)
    return month.to_timestamp(how="end").normalize() + pd.Timedelta(days=delay)


def releases_between(t0, t1, delays, lang: str = "en") -> list[dict]:
    """Leader months and GDP quarters whose release date falls in (t0, t1]."""
    t0, t1 = pd.Timestamp(t0), pd.Timestamp(t1)
    out = []
    for col, d in delays.items():
        for m in pd.period_range(t0 - pd.DateOffset(months=4), t1, freq="M"):
            r = released_on(m, d, col)
            if t0 < r <= t1 and in_data(col, m):
                out.append({"series": col, "label": SHORT[lang].get(col, col),
                            "period": fdate(m, lang, "month"), "date": str(r.date())})
    for q in pd.period_range(t0 - pd.DateOffset(months=6), t1, freq="Q"):
        r = q.to_timestamp(how="end").normalize() + pd.Timedelta(days=GDP_DELAY_DAYS)
        if t0 < r <= t1:
            out.append({"series": "g_pbiq", "label": tx(lang, "gdp_quarterly"), "period": str(q),
                        "date": str(r.date())})
    return sorted(out, key=lambda x: x["date"])


def information_clock(quarter: pd.Period, as_of, delays, lang: str = "en") -> dict:
    """For each leader, the quarter's three months: in hand, or the date they arrive."""
    as_of = pd.Timestamp(as_of)
    months = list(pd.period_range(quarter.asfreq("M", "s"), quarter.asfreq("M", "e"), freq="M"))
    rows = []
    for col, d in delays.items():
        cells = []
        for m in months:
            r = released_on(m, d, col)
            cells.append({"month": fdate(m, lang, "mon"), "in": bool(r <= as_of and in_data(col, m)),
                          "date": str(r.date())})
        rows.append({"series": col, "label": SHORT[lang].get(col, col), "delay_days": d,
                     "cells": cells, "n_in": sum(c["in"] for c in cells)})
    upcoming = []
    for col, d in delays.items():
        for m in pd.period_range(as_of.to_period("M") - 3, as_of.to_period("M") + 4, freq="M"):
            r = released_on(m, d, col)
            if r > as_of or not in_data(col, m):      # due, or due and late
                upcoming.append({"date": str(r.date()), "label": SHORT[lang].get(col, col),
                                 "period": fdate(m, lang, "month"), "group": col,
                                 "late": bool(r < as_of)})     # due today is not late
    pub = quarter.to_timestamp(how="end").normalize() + pd.Timedelta(days=GDP_DELAY_DAYS)
    upcoming.append({"date": str(pub.date()), "label": tx(lang, "gdp_quarterly"),
                     "period": str(quarter), "group": "g_pbiq"})
    upcoming = sorted(upcoming, key=lambda x: x["date"])[:6]
    return {"months": [fdate(m, lang, "mon") for m in months], "rows": rows,
            "upcoming": upcoming}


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
        for m in outlier_members(avail, META.combo("peru_gdp").get("outlier_pp")):
            avail.pop(m)                           # the combine's outlier rule
        w = applied_weights(wtab, ref, float(info[t]), avail)
        recon = sum(w[m] * avail[m] for m in w)
        check = max(check, abs(recon - float(r[COMBO])))
        path.append({"date": str(pd.Timestamp(t).date()), "value": _r(r[COMBO]),
                     "info_index": _r(info[t]),
                     "members": {m: _r(r.get(m)) for m in list(MODEL_INFO["en"]) if m in r.index},
                     "weights": {m: _r(v) for m, v in w.items()}})
    return ref, path, check


def decompose(p0: dict, p1: dict, lang: str = "en") -> list[dict]:
    """Exact split of p1 - p0: data effect per member + weighting/entry residual."""
    parts, data_total = [], 0.0
    for m, w1 in p1["weights"].items():
        x0, x1 = p0["members"].get(m), p1["members"].get(m)
        if x0 is not None and x1 is not None and m in p0["weights"]:
            v = w1 * (x1 - x0)
            data_total += v
            if abs(v) >= 0.005:
                parts.append({"kind": "data", "model": m, "label": DISPLAY[lang].get(m, m),
                              "value": _r(v), "member_from": _r(x0), "member_to": _r(x1),
                              "weight": _r(w1)})
    resid = (p1["value"] - p0["value"]) - data_total
    if abs(resid) >= 0.005:
        entered = [DISPLAY[lang].get(m, m) for m in p1["weights"] if m not in p0["weights"]]
        parts.append({"kind": "weights", "label": tx(lang, "weights_part"),
                      "value": _r(resid), "entered": entered})
    return parts


def load_news(run: Path) -> pd.DataFrame | None:
    """The run's news decomposition (pipeline/stages/nowcast.py:_write_news), headline rows only."""
    f = run / "domestic/peru_gdp/news.parquet"
    if not f.exists():
        print(f"  [warn] {f.name} absent in {run.name}: moves split by model only")
        return None
    n = pd.read_parquet(f)
    n = n[n["model"] == COMBO].copy()
    for c in ("from", "to", "release_date", "period"):
        n[c] = pd.to_datetime(n[c])
    return n


def load_var_fan(run: Path, as_of: str, quarter: str, value: float) -> pd.DataFrame | None:
    """The run's h = 0..7 BVAR fan (pipeline/stages/forecast.py:var_fan), or None.

    It must belong to this run's nowcast: same origin, h0 = the nowcast quarter, h0
    median = the median of the published nowcast density (the anchor draws are its
    stratified quantiles)."""
    f = run / "peru_gdp_var_fan.csv"
    if not f.exists():
        print(f"  [warn] {f.name} absent in {run.name}: no forecast fan")
        return None
    t = pd.read_csv(f).sort_values("h")
    first = t.iloc[0]
    if (str(first["origin"]) != as_of or str(first["quarter"]) != quarter
            or abs(float(first["median"]) - float(value)) > 0.01):
        print(f"  [warn] {f.name} does not match the nowcast ({first['origin']}, "
              f"{first['quarter']}, {first['median']:.3f}): no forecast fan")
        return None
    return t


from forecast.annual import ANNUAL_Q, RAW_Q, annual_band, annual_growth  # noqa: E402,F401


SCENARIO = None                                  # set by build(): the scenario payload
FAN_HISTORY = 20                                 # published quarters drawn before the fan,
FAN_SINCE = "2022Q1"                             # never 2020-2021 (their scale flattens the fan)
SCENARIO_ENGINE = Path(__file__).resolve().parent / "web" / "scenario_engine.js"


def load_scenario(run: Path, vfan: pd.DataFrame | None) -> dict | None:
    """The browser scenario payload (forecast/scenario.py), checked against the fan.

    Its "fan" was computed by the reference engine from the payload itself; it must
    be the run's published fan, else the page's scenario tool would disagree with
    the static chart."""
    f = run / "peru_gdp_scenario.json"
    if vfan is None or not f.exists():
        if vfan is not None:
            print(f"  [warn] {f.name} absent in {run.name}: no scenario tool")
        return None
    p = json.loads(f.read_text())
    fan = pd.DataFrame(p.get("fan", []))
    cols = ["lo90", "lo60", "lo30", "median", "hi30", "hi60", "hi90"]
    if len(fan) != len(vfan) or np.abs(fan[cols].to_numpy() - vfan[cols].to_numpy()).max() > 2e-3:
        print(f"  [warn] {f.name} does not reproduce {run.name}'s fan: no scenario tool")
        return None
    return p


def news_parts(news: pd.DataFrame | None, p0: dict, p1: dict, lang: str = "en") -> list[dict] | None:
    """Exact split of the headline move p0 -> p1 by release (None without news).

    Rows by |value|; rows below NEWS_MIN fold into one "smaller releases" row, so
    the rows always sum to the move."""
    if news is None:
        return None
    sel = news[(news["from"] == pd.Timestamp(p0["date"])) & (news["to"] == pd.Timestamp(p1["date"]))]
    if sel.empty:
        return None
    move = p1["value"] - p0["value"]
    if abs(float(sel["value"].sum()) - move) > 2e-3:      # path values carry 3 decimals
        raise SystemExit(f"news of {p0['date']} -> {p1['date']} sums to {sel['value'].sum():.4f}, "
                         f"the move is {move:.4f}: refusing to publish it")
    special = {"(re-estimation)": "news_reest", "(other)": "news_other",
               "(membership)": "news_membership"}
    rows = []
    for r in sel.itertuples():
        if abs(r.value) < 1e-9:
            continue
        rel = r.unit not in special
        rows.append({"kind": "release" if rel else "model", "unit": r.unit, "group": r.group,
                     "key": STRIP_OF.get(r.group, "reest"),
                     "label": UNIT[lang].get(r.unit, r.unit) if rel else tx(lang, special[r.unit]),
                     "period": fdate(r.period, lang, "month") if rel and pd.notna(r.period) else None,
                     "date": (str(released_on(r.period.to_period("M"), 0, r.group).date())
                              if rel and r.group in INEI_RELEASE_DAY and pd.notna(r.period) else
                              str(r.release_date.date()) if rel and pd.notna(r.release_date) else None),
                     "value": float(r.value)})
    rows.sort(key=lambda x: -abs(x["value"]))
    big = [x for x in rows if abs(x["value"]) >= NEWS_MIN]
    small = [x for x in rows if x not in big]
    rest = sum(x["value"] for x in small)
    if len(small) == 1 and abs(rest) >= 0.005:
        big += small
    elif small and abs(rest) >= 0.005:      # a row that would read 0.00 is noise, not news
        big.append({"kind": "smaller", "unit": "smaller", "key": "other",
                    "label": tx(lang, "news_smaller", n=len(small)), "period": None, "date": None,
                    "value": rest,
                    "items": [{"label": x["label"], "value": _r(x["value"])} for x in small]})
    big.sort(key=lambda x: (x["kind"] in ("model", "smaller"), -abs(x["value"])))
    top = max(abs(x["value"]) for x in big) if big else 1.0
    for x in big:
        x["w"] = round(100 * abs(x["value"]) / top, 1) if top > 0 else 0.0   # bar length, % of the largest
        x["value"] = _r(x["value"])
    return big


def ledger(path: list[dict], delays, lang: str = "en", news: pd.DataFrame | None = None) -> list[dict]:
    moves = []
    for p0, p1 in zip(path[:-1], path[1:]):
        d = p1["value"] - p0["value"]
        if abs(d) < 0.005:
            continue
        moves.append({"n": len(moves) + 1, "from": p0["date"], "to": p1["date"], "before": p0["value"],
                      "after": p1["value"], "delta": _r(d),
                      "parts": decompose(p0, p1, lang),
                      "news": news_parts(news, p0, p1, lang),
                      "releases": releases_between(p0["date"], p1["date"], delays, lang)})
    return moves


def change_since(path: list[dict], days: int, delays, lang: str = "en",
                 since: str | None = None) -> dict:
    """Move of the headline since the last published edition (``since``); without one,
    over ``days`` (two weeks)."""
    t1 = pd.Timestamp(path[-1]["date"])
    target = pd.Timestamp(since) if since else t1 - pd.Timedelta(days=days)
    before = [p for p in path if pd.Timestamp(p["date"]) <= target]
    p0 = before[-1] if before else path[0]
    return {"from": p0["date"], "to": path[-1]["date"], "before": p0["value"],
            "after": path[-1]["value"], "delta": _r(path[-1]["value"] - p0["value"]),
            "parts": decompose(p0, path[-1], lang),
            "releases": releases_between(p0["date"], path[-1]["date"], delays, lang)}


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


def gdp_month(as_of) -> dict | None:
    """Year-on-year growth of the latest month of GDP, total, primary and non-primary
    (BCRP index levels, unadjusted; INEI's bulletin until BCRPData has the month)."""
    from data.targets import peru_gdp as tgt
    cols = {"total": "pbim", "primary": "pbim_prim", "nonprimary": "pbim_noprim"}
    f = tgt.PROCESSED_DIR / "monthly_raw_spec3.parquet"
    if not f.exists():
        return None
    g = (pd.read_parquet(f)[list(cols.values())].dropna().pct_change(12, fill_method=None) * 100)
    g = g[g.index <= pd.Timestamp(as_of)].dropna()
    if g.empty:
        return None
    return {"month": str(g.index[-1].date()), **{k: _r(g[c].iloc[-1]) for k, c in cols.items()}}


EDITIONS = REPO / "output" / "editions"   # publish/edition.py: the archive of what was published


def live_editions(root: Path = EDITIONS) -> set[str]:
    """The as-of dates the public site served: editions with a ``live`` event."""
    f = Path(root) / "ledger.csv"
    if not f.exists():
        return set()
    with open(f, newline="") as fh:
        return {r["as_of"] for r in csv.DictReader(fh) if r.get("event") == "live"}


def first_releases(root: Path = EDITIONS) -> dict[str, float]:
    f = Path(root) / "outcomes.csv"
    if not f.exists():
        return {}
    with open(f, newline="") as fh:
        return {r["quarter"]: float(r["first_release"]) for r in csv.DictReader(fh)}


def edition_record(current: dict, gdp: pd.Series, root: Path = EDITIONS) -> list[dict]:
    """Every published edition's nowcast against its quarter's FIRST release.

    Published: the archived editions with a ``live`` event, plus the edition being
    exported (``current``: as_of, quarter, days_to_publication, nowcast). The outcome is
    the quarter's first release (output/editions/outcomes.csv); a quarter this run is
    the first to see (newer than the archive's last_published_quarter.txt, i.e. not yet
    logged because the archive runs after the export) takes this run's value, which is
    that first release. Never today's revised figure of an older release."""
    root = Path(root)
    live = live_editions(root)
    rows = []
    for man in sorted(root.glob("20*/manifest.json")):
        m = json.loads(man.read_text())
        a = m["as_of"]
        if a == current["as_of"]:
            continue
        if a not in live:
            print(f"  [warn] edition {a} was committed but has no live record: left out of "
                  "the track record (python -m publish.edition --live, once it is served)")
            continue
        h = m.get("headline") or {}
        page = man.parent / "data" / "nowcast" / data_name(LANGS[0])
        n = (json.loads(page.read_text()).get("nowcast") or {}) if page.exists() else {}
        rows.append({"run": m["run_id"], "as_of": a, "quarter": h.get("quarter"),
                     "days_to_publication": n.get("days_to_publication"),
                     "nowcast": h.get("value")})
    rows.append(current)
    first = first_releases(root)
    state = root / "last_published_quarter.txt"
    seen = state.read_text().strip() if state.exists() else None
    for r in rows:
        y = first.get(r["quarter"])
        if y is None and seen is not None and r["quarter"] > seen:
            ix = pd.Period(r["quarter"], freq="Q").asfreq("M", "e").to_timestamp()
            y = float(gdp.loc[ix]) if ix in gdp.index else None
        r["outcome"] = _r(y)
        r["error"] = _r(None if y is None else y - float(r["nowcast"]))   # outcome - nowcast
    return sorted(rows, key=lambda x: x["as_of"])


# ----------------------------------------------------------------------------------
# chart shaping: Hugo only maps numbers to pixels (partial fig-series.html)
# ----------------------------------------------------------------------------------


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


def move_label(move, lang: str = "en") -> str:
    tags = []
    for r in move["releases"]:
        t = TAG[lang].get(r["series"], r["label"])
        p = r["period"].split(" ")[0] if " " in r["period"] else r["period"][-2:]
        lab = f"{t} {p}"
        if lab not in tags:
            tags.append(lab)
    return ((", ".join(tags) if tags else tx(lang, "re_estimation")) + " "
            + num(move["delta"], lang, sign=True, minus=True))


def charts(data: dict, lang: str = "en") -> dict:
    out = {}
    # 1. the last two cycles in sequence: the last published quarter whole (greys,
    #    ending at its outcome), then the current one (colour: the headline and its
    #    real-time 30/60/90 bands to today, then today's value carried to publication).
    #    Only the headline is drawn: no member lines and no fan (the fan stays in the
    #    open data, nowcast_fan.csv). Each cycle spans 120 days before its own
    #    publication; a short gap separates them, since in calendar time they overlap
    #    by about four weeks.
    path, prev = data["path"], data.get("previous")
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
        x[ix(t)] = fdate(d, lang, "day")
        tip[ix(t)] = (tx(lang, "tip_before", q=qcur, date=fdate(d, lang), n=-t) if t
                      else tx(lang, "tip_out", q=qcur, date=fdate(d, lang)))
    lines, bands, points, ticks, vlines = [], [], [], [], []
    if prev:
        ppub = pd.Timestamp(prev["publication_date"])
        for t in range(-D, 1):
            d = ppub + pd.Timedelta(days=t)
            x[ix(t, 0)] = fdate(d, lang, "day")
            tip[ix(t, 0)] = (tx(lang, "tip_before", q=prev["quarter"], date=fdate(d, lang), n=-t)
                             if t else tx(lang, "tip_out", q=prev["quarter"], date=fdate(d, lang)))
        pp = prev["path"]
        pv = lambda f: dense([(p["days_to_publication"], f(p)) for p in pp], 0, until=-1)
        bands += [{"cls": f"ch-band--prev{c}", "label": tx(lang, "prev_band", q=prev["quarter"], p=c),
                   "step": True, "edge": "dash" if c == PCT[-1] else "solid",
                   "segments": band_segments(pv(lambda p, c=c: p["band"][f"lo{c}"]),
                                             pv(lambda p, c=c: p["band"][f"hi{c}"]))}
                  for c in reversed(PCT)]              # widest first: narrower shades on top
        lines.append({"cls": "ch-line--prev", "label": tx(lang, "ensemble_q", q=prev["quarter"]),
                      "segments": segments(pv(lambda p: p["value"]))})
        last = next(p["value"] for p in reversed(pp) if p["value"] is not None)
        points.append({"i": ix(0, 0), "y": prev["outcome"], "cls": "series__point--prev",
                       "lcls": "ch-label--prev",          # label on the side away from the line
                       "dy": 1.3 if last >= prev["outcome"] else -1.1,
                       "text": tx(lang, "prev_out", q=prev["quarter"], v=num(prev["outcome"], lang))})
        ticks += [ix(-D, 0), ix(-60, 0), ix(0, 0)]
        vlines.append({"i": ix(0, 0), "text": tx(lang, "vline_out", q=prev["quarter"])})
    now_dtp = day(path[-1]["date"])
    cur = lambda f: dense([(day(p["date"]), f(p)) for p in path], off_cur)
    bands += [{"cls": f"ch-band--rt{c}", "label": tx(lang, "band", p=c),
               "edge": "dash" if c == PCT[-1] else "solid", "segments": band_segments(
                  cur(lambda p, c=c: p["band"][f"lo{c}"]), cur(lambda p, c=c: p["band"][f"hi{c}"]))}
              for c in reversed(PCT)]
    lines.append({"cls": "ch-line--now", "label": tx(lang, "ensemble_q", q=qcur),
                  "segments": segments(cur(lambda p: p["value"]))})
    lines.append({"cls": "ch-line--proj", "label": tx(lang, "carried"),
                  "segments": segments([path[-1]["value"] if ix(now_dtp) <= i else None
                                        for i in range(n)])})
    notes = [{"i": ix(day(m["to"])), "y": m["after"], "n": m["n"], "text": move_label(m, lang)}
             for m in data["ledger"] if day(m["to"]) >= -D]
    ticks += ([] if prev else [ix(-D)]) + [ix(-60), ix(0)]   # the gap is too narrow for two labels
    vlines += [{"i": ix(now_dtp), "text": tx(lang, "vline_today", date=fdate(data["as_of"], lang, "day"))},
               {"i": ix(0), "text": tx(lang, "vline_out", q=qcur)}]
    allv = [v for ln in lines for sg in ln["segments"] for _, v in sg] + \
           [v for bd in bands for sg in bd["segments"] for _, lo_, hi_ in sg for v in (lo_, hi_)] + \
           [p["y"] for p in points]
    out["path"] = {"x": x, "xtip": tip, "xticks": ticks, "y": yrange(allv, step=0.5),
                   "lines": lines, "bands": bands, "notes": notes, "points": points,
                   "vlines": vlines, "unit": "%",
                   "region": {"i": ix(now_dtp)},          # not yet published: today onward
                   "aria": (tx(lang, "aria_path_prev", q=prev["quarter"]) if prev else "")
                   + tx(lang, "aria_path", q=qcur, date=fdate(data["as_of"], lang, "day_long"))}
    # 1b. the news chart, its own figure under the path (owner request, 2026-12-04):
    #     every weekly change of the current cycle, stacked by release group
    #     (nowcast/news.py; the parts sum to the change exactly), on the current
    #     cycle's own day axis (120 days to publication) with a zero line
    bars = []
    for m in data["ledger"]:
        if not m.get("news") or day(m["to"]) < -D:
            continue
        agg = {k: 0.0 for k in STRIP_KEYS}
        for it in m["news"]:
            agg[it["key"]] += it["value"]
        bars.append({"i": D + day(m["to"]), "n": m["n"], "total": m["delta"],
                     "parts": [{"key": k, "v": round(v, 3)} for k, v in agg.items() if abs(v) >= 5e-4],
                     "items": [{"label": it["label"], "v": it["value"], "key": it["key"]}
                               for it in m["news"]]})
    if bars:
        reach = max(max(sum(q["v"] for q in b["parts"] if q["v"] > 0),
                        -sum(q["v"] for q in b["parts"] if q["v"] < 0)) for b in bars)
        stp = 0.25 if reach <= 1.5 else 0.5 if reach <= 3 else 1.0
        lim = stp * max(1, int(np.ceil(reach / stp - 1e-9)))
        k = int(round(lim / stp))
        used = {q["key"] for b in bars for q in b["parts"]}
        nx = D + 1
        out["news"] = {
            "x": x[off_cur:off_cur + nx], "xtip": tip[off_cur:off_cur + nx],
            "xticks": [0, D - 60, D], "y": [-lim, lim], "unit": "",
            "bars": {"lim": lim, "ticks": [round(j * stp, 4) for j in range(k, -k - 1, -1)],
                     "label": tx(lang, "strip_label"),
                     "total_label": tx(lang, "news_total"),
                     "keys": [{"key": kk, "label": STRIP_NAME[lang][kk]}
                              for kk in STRIP_KEYS if kk in used],
                     "bars": bars},
            "vlines": [{"i": D + now_dtp, "text": tx(lang, "vline_today", date=fdate(data["as_of"], lang, "day"))},
                       {"i": D, "text": tx(lang, "vline_out", q=qcur)}],
            "aria": tx(lang, "aria_news", q=qcur)}
    # 2. GDP growth: recent quarters and the nowcast with its headline band
    hist = data["history"][-12:]
    n = data["nowcast"]
    xs = [h["quarter"] for h in hist] + [n["quarter"]]
    out["gdp"] = {"x": xs, "xticks": list(range(0, len(xs), 2)) + [len(xs) - 1],
                  "y": yrange([h["gdp_yoy"] for h in hist] + [n[f"lo{HEAD}"], n[f"hi{HEAD}"]],
                              step=1.0),
                  "lines": [{"cls": "ch-line--ink", "label": tx(lang, "gdp_growth"),
                             "segments": segments([h["gdp_yoy"] for h in hist] + [None])}],
                  "points": [{"i": len(xs) - 1, "y": n["value"], "lo": n[f"lo{HEAD}"],
                              "hi": n[f"hi{HEAD}"], "band": tx(lang, "band", p=HEAD),
                              "text": tx(lang, "nowcast_point", v=num(n["value"], lang))}],
                  "unit": "%", "aria": tx(lang, "aria_gdp", n=len(hist), q=n["quarter"], p=HEAD)}
    # 2b. nowcast and forecast in one chart: recent quarters (ink), the nowcast
    #     segment from the last outcome to h0 (accent, the nowcast's colour), then the
    #     BVAR's median (forecast colour). The 30/60/90 bands start closed at the
    #     last outcome, hold the nowcast's bands at h0 and open with the horizon.
    if "forecast" in data:
        hist = [h for h in data["history"][-FAN_HISTORY:] if h["quarter"] >= FAN_SINCE]
        rows = data["forecast"]["rows"]
        k, last = len(hist), hist[-1]["gdp_yoy"]
        xs = [h["quarter"] for h in hist] + [r["quarter"] for r in rows]
        tip = [h["quarter"] for h in hist[:-1]] + [tx(lang, "tip_last", q=hist[-1]["quarter"])] + [
            tx(lang, "tip_fc0", q=r["quarter"]) if r["h"] == 0
            else tx(lang, "tip_fc", q=r["quarter"], h=r["h"]) for r in rows]
        pad = [None] * (k - 1)
        # drawn in the style of the site's illustrative fan (partials/fig-fan.html):
        # shaded forecast region from the last outcome, accent fan with drawn edges
        # (outer dashed) and end labels; the nowcast in its own colour
        bands = [{"cls": f"ch-band--fc{c}", "label": tx(lang, "band", p=c),
                  "edge": "dash" if c == PCT[-1] else "solid", "endlabel": f"{c}%",
                  "segments": band_segments(pad + [last] + [r[f"lo{c}"] for r in rows],
                                            pad + [last] + [r[f"hi{c}"] for r in rows])}
                 for c in reversed(PCT)]
        h0 = rows[0]
        out["forecast"] = {
            "x": xs, "xtip": tip,
            "xticks": [i for i, q in enumerate(xs) if q.endswith("Q1")],
            "y": yrange([h["gdp_yoy"] for h in hist] + [r[f"lo{PCT[-1]}"] for r in rows]
                        + [r[f"hi{PCT[-1]}"] for r in rows], pad=0.05, step=1.0),
            "lines": [{"cls": "ch-line--ink", "label": tx(lang, "gdp_growth"),
                       "segments": segments([h["gdp_yoy"] for h in hist] + [None] * len(rows))},
                      # the nowcast: drawn as a segment, read through its point
                      {"cls": "ch-line--now", "label": tx(lang, "nowcast_q", q=h0["quarter"]),
                       "notip": True, "segments": [[[k - 1, last], [k, h0["median"]]]]},
                      {"cls": "ch-line--fc", "label": tx(lang, "fc_median"), "tipfrom": k + 1,
                       "endlabel": tx(lang, "fc_end_median"),
                       "segments": segments([None] * k + [r["median"] for r in rows])}],
            "bands": bands,
            "region": {"i": k - 1, "before": tx(lang, "fc_hist"), "after": tx(lang, "fc_fore")},
            "right": 4.8,
            "points": [{"i": k, "y": h0["median"], "label": tx(lang, "nowcast_q", q=h0["quarter"]),
                        "dy": -1.3, "cls": "series__point--now",
                        "tipband": "rt",          # tooltip: the bands at this quarter are the nowcast's (blue)
                        "lcls": "ch-label--now ch-label--strong",
                        "text": tx(lang, "nowcast_point", v=num(h0["median"], lang))}],
            "unit": "%", "zero": True,
            "aria": tx(lang, "aria_fc", n=k, q=rows[-1]["quarter"], q0=h0["quarter"])}
    # 3-4. output gap and potential growth (UC), from 1995 to the nowcast quarter
    if "gap" in data:
        g = data["gap"]
        gl = gap_level(g)
        L, U = f"lo{gl}", f"hi{gl}"
        hist = [h for h in g["history"] if h["quarter"] >= GAP_SINCE]
        xs = [h["quarter"] for h in hist] + [g["nowcast"]["quarter"]]
        for key, field, now_field in (("gap", "gap", "gap"), ("potential", "potential_yoy",
                                                              "potential_yoy")):
            name = tx(lang, "output_gap" if key == "gap" else "potential_growth")
            med = [h[field]["median"] for h in hist] + [None]
            lo = [h[field][L] for h in hist] + [None]
            hi = [h[field][U] for h in hist] + [None]
            nb = g["nowcast"][now_field]
            # benchmark: HP (lambda 1600) on the same extended sample, through the
            # nowcast quarter (cycle/uc_gap.py); absent in older UC payloads
            hp = ([h.get(f"hp_{field}") for h in hist] + [g["nowcast"].get(f"hp_{now_field}")]
                  if "benchmark" in g else [None] * len(xs))
            covid = [i for i, q in enumerate(xs) if q[:4] in ("2020", "2021")]
            visible = [v for i, v in enumerate(lo + hi + med) if v is not None
                       and (i % len(xs)) not in covid] + [nb[L], nb[U]] + \
                      [v for i, v in enumerate(hp) if v is not None and i not in covid]
            y0, y1 = yrange(visible, pad=0.05, step=1.0 if key == "potential" else 2.0)
            # COVID quarters flagged off scale against the range of the shortest
            # preset window without them, so zoomed windows are not flattened by 2020
            k0 = max(0, len(xs) - 4 * min(GAP_PRESETS) - 1)
            near = [v for i in range(k0, len(xs)) if i not in covid
                    for v in (lo[i], hi[i], med[i], hp[i]) if v is not None] + [nb[L], nb[U]]
            n0, n1 = yrange(near, pad=0.05, step=1.0 if key == "potential" else 2.0)
            off = [i for i in covid if med[i] is not None and not (n0 <= med[i] <= n1)]
            out[key] = {"x": xs, "xticks": [i for i, q in enumerate(xs)
                                            if q.endswith("Q1") and int(q[:4]) % 5 == 0],
                        "presets": GAP_PRESETS,
                        "y": [y0, y1], "clip": True,
                        "bands": [{"cls": "ch-band--inner", "edge": "solid",
                                   "label": tx(lang, "band", p=gl),
                                   "segments": band_segments(lo, hi)}],
                        "region": {"i": len(xs) - 2},     # the nowcast quarter, unpublished
                        "lines": ([{"cls": "ch-line--context", "label": tx(lang, "hp_bench"),
                                    "segments": segments(hp)}] if any(v is not None for v in hp)
                                  else []) +
                                 [{"cls": "ch-line--accent",
                                   "label": name,
                                   "segments": segments(med)}],
                        "points": [{"i": len(xs) - 1, "y": nb["median"], "lo": nb[L],
                                    "hi": nb[U], "band": tx(lang, "band", p=gl),
                                    "text": num(nb["median"], lang,
                                                                  sign=key == "gap", minus=True)}],
                        "offscale": [{"quarter": xs[i], "value": round(med[i], 1)} for i in off],
                        "unit": "%", "zero": key == "gap",
                        "aria": tx(lang, "aria_gap", name=name, p=gl, y0=hist[0]["quarter"][:4])}
    # 5. accuracy through the quarter
    acc = data["accuracy"]
    xs = [f"{a['days_to_publication']}" for a in acc]
    lines = []
    stroke = {COMBO: "ch-line--now", **STROKE}
    shown = [m for m in data["models"] if m["id"] != "Q-AR"]          # Q-AR adds clutter, not news
    for m in sorted(shown, key=lambda m: m["id"] == COMBO):            # headline drawn last, on top
        seg = segments([a.get(m["id"]) for a in acc])
        if seg:
            cls = stroke.get(m["id"], "ch-line--ref" if m["role"] == "reference" else "ch-line--alt")
            lines.append({"cls": cls, "label": m["name"],
                          "segments": seg})
    out["accuracy"] = {"x": xs, "xticks": list(range(len(xs))), "zero": False,
                       "y": [0.0, yrange([a.get(m) for a in acc for m in MODEL_INFO["en"]], step=0.5)[1]],
                       "lines": lines, "unit": "", "aria": tx(lang, "aria_accuracy")}
    return out


# ----------------------------------------------------------------------------------
def build(run: Path, uc_path: Path | None, window_days: int,
          langs: tuple[str, ...] = LANGS) -> dict[str, dict]:
    """The page data of a run, by language: ``{lang: data}``. The numbers are computed
    once and shared; only display strings differ."""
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

    global COMBO
    COMBO = str(off["adaptive_name"])
    news = load_news(run)
    from forecast.scenario import tpn_quantile
    vfan = load_var_fan(run, str(off["as_of"])[:10], str(off["quarter"]),
                        tpn_quantile(0.5, off["mode"], off["sigma_left"], off["sigma_right"]))
    global SCENARIO
    SCENARIO = load_scenario(run, vfan)
    members = [m.strip() for m in str(off["members"]).split("+")]
    delays = leader_delays(members)
    global THROUGH
    THROUGH = data_through(run, members)
    quarter = pd.Period(str(off["quarter"]), freq="Q")
    as_of = str(off["as_of"])[:10]
    lo, hi = headline_band(off["mode"], off["sigma_left"], off["sigma_right"])
    pub = quarter.to_timestamp(how="end").normalize() + pd.Timedelta(days=GDP_DELAY_DAYS)

    ref, path, recon_err = quarter_path(nc, wtab, members)
    sectors = gdp_month(as_of)
    if recon_err > 0.01:
        raise SystemExit(f"weight reconstruction off by {recon_err:.3f}pp: refusing to "
                         "publish a decomposition that does not add up")
    # real-time 30/60/90 bands along the path: each reading with its own bin's scales
    sig, sig_for = bin_sigmas(run, off)
    for p in path:
        sl, sr, sh = sig[info_bin(p["info_index"], META.ADAPTIVE["n_bins"])]
        p["band"] = {k: _r(v) for k, v in bands_at(p["value"] + sh, sl, sr).items()}
    b_now = path[-1]["band"]
    if abs(b_now[f"lo{HEAD}"] - lo) > 1e-2 or abs(b_now[f"hi{HEAD}"] - hi) > 1e-2:
        raise SystemExit(f"path band at today does not match the official {HEAD}% band")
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

    order = sorted(ids, key=lambda m: (ROLE_ORDER[role(m)], ids.index(m)))
    accuracy = accuracy_by_day(nc, as_of, order)
    record = edition_record({"run": run.name, "as_of": as_of, "quarter": str(quarter),
                             "days_to_publication": int(-off["days_to_publication"]),
                             "nowcast": _r(off["value"], 2)}, gdp)
    hist = gdp[gdp.index >= gdp.index.max() - pd.DateOffset(years=5)]
    history = [{"quarter": q_label(ix), "gdp_yoy": _r(v, 2)} for ix, v in hist.items()]
    gap = json.loads(Path(uc_path).read_text()) if uc_path is not None else None
    annual = annual_growth(gdp, quarter, float(off["value"]), vfan)
    annual_next = annual_growth(gdp, quarter, float(off["value"]), vfan, year=quarter.year + 1)
    # both years carry the band of the fan's draws summed into the year: the target
    # year's from the nowcast (and any forecast quarter), the next year's from the forecast
    for an in (annual, annual_next):
        if an is not None and SCENARIO is not None:
            band = annual_band(SCENARIO, an["year"])
            if band is not None:
                an["band"] = band

    # the reference projections of the page's two years (publish/references.py)
    from publish import references
    years = tuple(a["year"] for a in (annual, annual_next) if a is not None)
    refs = references.build(as_of, years, langs) if years else {}

    def localized(lang: str) -> dict:
        """The page data in one language: same numbers, the language's strings."""
        models = []
        for m in order:
            s = summ.loc[m] if m in summ.index else None
            kind, desc = MODEL_INFO[lang].get(m, (tx(lang, "model_default"), ""))
            models.append({
                "id": m, "name": DISPLAY[lang].get(m, m), "type": kind, "description": desc,
                "role": role(m),
                "nowcast": _r(off["value"] if m == COMBO else last.get(m)),
                "weight": _r(weights_now.get(m, 0.0)) if role(m) == "member" else None,
                "in_ensemble": role(m) in ("headline", "member"),
                "rmse": _r(s["rmse_common"]) if s is not None else None,
                "rel_rw": _r(s["rel_RW"]) if s is not None else None,
                "coverage": _r(s["finite"]) if s is not None else None,
                "best": m == COMBO})
        out = {
            "as_of": as_of, "run_id": run.name, "code_version": man.get("code_version"),
            "evaluation": man.get("evaluation_regime"),
            "target": tx(lang, "target"),
            "nowcast": {"quarter": str(quarter), "value": _r(off["value"], 2),
                        "level": HEAD,         # the headline band, % (readout, bulletin)
                        **{k: _r(b_now[k], 2) for p in PCT for k in (f"lo{p}", f"hi{p}")},
                        # a code, translated by the templates (i18n nc_skew_*)
                        "skew": "upside" if off["sigma_right"] > off["sigma_left"] else "downside",
                        "days_to_publication": int(-off["days_to_publication"]),
                        "publication_date": str(pub.date()),
                        "information_index": _r(off["information_index"], 3),
                        "model": DISPLAY[lang].get(COMBO, COMBO)},
            "change": change_since(path, window_days, delays, lang,
                                   max((a for a in live_editions() if a < as_of), default=None)),
            "gdp_month": sectors,
            "ledger": ledger(path, delays, lang, news),
            "path": path,
            "fan": fan,
            "previous": prev,
            "clock": information_clock(quarter, as_of, delays, lang),
            "models": models,
            "accuracy": accuracy,
            "record": record,
            # the record holds every published edition against its quarter's first release
            "record_basis": "first_release",
            "history": history,
        }
        if annual is not None:
            out["annual"] = annual
        if annual_next is not None:
            out["annual_next"] = annual_next
        if refs.get(lang):
            out["references"] = refs[lang]
        if gap is not None:
            out["gap"] = gap
        if vfan is not None:
            # h0 is the published nowcast with its bands (the BVAR's h0 median equals
            # it by construction; its h0 spread is the same error pool, resampled);
            # from h1 on, quantiles of the BVAR's draws
            rows = [{"h": 0, "quarter": str(quarter), "median": _r(off["value"], 2),
                     **{k: _r(b_now[k], 2) for p in PCT for k in (f"lo{p}", f"hi{p}")}}]
            rows += [{"h": int(r.h), "quarter": r.quarter, "median": _r(r.median, 2),
                      **{k: _r(getattr(r, k), 2) for p in PCT for k in (f"lo{p}", f"hi{p}")}}
                     for r in vfan.itertuples() if r.h >= 1]
            out["forecast"] = {"model": "BVAR", "origin": as_of, "rows": rows}
            nq = next_quarter(rows, quarter, as_of, pub)
            if nq is not None:
                out["next_quarter"] = nq
            if SCENARIO is not None:
                # the page's scenario tool: payload URL, engine version, observed cells
                out["forecast"]["scenario"] = {
                    "url": "data/nowcast/scenario.json", "version": SCENARIO["version"],
                    "observed": SCENARIO["fixed"], "preset_source": SCENARIO["preset_source"]}
        out["next_update"] = next_update(as_of)
        out["charts"] = charts(out, lang)
        return out

    return {lang: localized(lang) for lang in langs}


# Bulletins go out on the 2nd and the 16th: the day after INEI's flash (~1st) and the
# day after its monthly GDP (the 15th), the two monthly events that move the nowcast
# most (owner decision, 2026-12-15). The bulletin days are the path's.
PUBLICATION_CALENDAR = META.LIVE["calendar_days"]
PUBLICATION_DAYS = tuple(PUBLICATION_CALENDAR[-1][1])  # the days in force


def next_quarter(rows: list[dict], quarter: pd.Period, as_of, publication) -> dict | None:
    """The quarter after the target, shown as a FORECAST while the target is over but
    not yet published (between its end and the GDP release): the h = 1 row of the
    BVAR fan with its headline band, and when it becomes the nowcast. None before the
    target quarter ends (the next quarter has not started) or without a fan."""
    if pd.Timestamp(as_of).normalize() <= quarter.end_time.normalize():
        return None
    r = next((r for r in rows if r["h"] == 1), None)
    if r is None:
        return None
    return {"quarter": r["quarter"], "median": r["median"], "level": HEAD,
            f"lo{HEAD}": r[f"lo{HEAD}"], f"hi{HEAD}": r[f"hi{HEAD}"],
            "after": str(quarter), "after_date": str(pd.Timestamp(publication).date())}


def next_update(as_of) -> str:
    from nowcast.release_cycle import calendar_origins
    d = pd.Timestamp(as_of).normalize()
    nxt = calendar_origins(d + pd.Timedelta(days=1), d + pd.Timedelta(days=40), PUBLICATION_CALENDAR)
    if not nxt:
        raise ValueError("no publication day within 40 days")
    return str(nxt[0].date())


def data_name(lang: str) -> str:
    """The Hugo data file of a language: peru.json (English), peru.<lang>.json."""
    return "peru.json" if lang == LANGS[0] else f"peru.{lang}.json"


def bulletin_name(as_of: str, lang: str) -> str:
    """A bulletin and its translations share the stem (Hugo links them by filename)."""
    return f"{as_of}.md" if lang == LANGS[0] else f"{as_of}.{lang}.md"


# Publication policy (owner decisions, 2026-12-05): the public downloads are the
# nowcast + forecast path with its 30/60/90% bands, the monthly and quarterly data the
# models read, their dictionary and the methodology note (served by the site itself).
# Every public file carries the project's name: nowforecasting_<country>_<content>.
OPEN = {"forecast": "nowforecasting_peru_forecast.csv",
        "monthly": "nowforecasting_peru_monthly.csv",
        "quarterly": "nowforecasting_peru_quarterly.csv",
        "dictionary": "nowforecasting_peru_dictionary.csv"}
PUBLIC_FILE = OPEN["forecast"]
RETIRED = ("latest.json", "nowcast_path.csv", "nowcast_fan.csv", "models.csv",
           "accuracy.csv", "gdp_quarterly.csv", "output_gap.csv", "forecast_fan.csv",
           "nowcast_forecast.csv")
# third-party series the models read but the site may not redistribute
OPEN_EXCLUDED = {
    "vix": "Cboe Volatility Index (FRED VIXCLS): Cboe copyright, redistribution not permitted",
    "embig_per": "J.P. Morgan EMBIG spread, Peru: proprietary index (disseminated by BCRP)",
    "embig_lac": "J.P. Morgan EMBIG spread, Latin America: proprietary index (disseminated by BCRP)",
}
TRANSFORM_TEXT = {"yoy": "year-on-year log growth, %", "mom_ann": "month-on-month log growth, annualised, %",
                  "qoq_ann": "quarter-on-quarter log growth, annualised, %", "none": "as published"}


def open_data(run: Path, as_of: str) -> dict[str, pd.DataFrame]:
    """The monthly and quarterly panels of a run as the models read them (the
    run's own snapshot, data/peru_gdp/), minus OPEN_EXCLUDED, and their dictionary."""
    from data.targets import peru_gdp as tgt

    m = pd.read_parquet(run / "data/peru_gdp/monthly.parquet")
    m.index = pd.to_datetime(m.index)
    q = pd.read_parquet(run / "data/peru_gdp/quarterly.parquet")[["g_pbiq"]]
    q.index = pd.to_datetime(q.index)
    sa = pd.read_parquet(tgt.PROCESSED_DIR / "quarterly_sa_spec3.parquet")[["pbiq"]]
    sa.index = pd.to_datetime(sa.index)
    q = sa.rename(columns={"pbiq": "gdp_sa"}).join(q.rename(columns={"g_pbiq": "gdp_yoy"}), how="outer")
    q = q.loc[q.index >= m.index.min()].dropna(how="all")
    mm = pd.read_csv(tgt.PROCESSED_DIR / "metadata_map_spec3.csv").set_index("column")
    by_src = mm.reset_index().set_index("source_variable")
    rows = []
    for c in m.columns:
        if c in OPEN_EXCLUDED:
            continue
        if c in mm.index:
            r = mm.loc[c]
            sa_txt = "seasonally adjusted (X-13ARIMA-SEATS), " if int(r["need_sa"]) else ""
            rows.append({"column": c, "frequency": "M", "label": r["label"], "source": r["source"],
                         "source_unit": r["unit"], "values": sa_txt + TRANSFORM_TEXT.get(r["transform"], r["transform"]),
                         "release_lag_days": int(r["publication_delay_days"]), "group": r["group"]})
            continue
        base = {**tgt.NSA_LEVELS, **tgt.SECTOR_LEVELS}.get(c)
        if c in tgt.INEI_NSA_LEVELS or c.startswith("inei_"):
            what = "electricity production" if "elec" in c else "domestic cement consumption"
            rows.append({"column": c, "frequency": "M", "label": f"INEI flash: {what}",
                         "source": "INEI", "source_unit": "GWh" if "elec" in c else "Thousands of tons",
                         "values": ("level, not seasonally adjusted" if c.startswith("nsa_")
                                    else "year-on-year growth, %"),
                         "release_lag_days": tgt.INEI_FLASH_DELAY_DAYS, "group": "Sectoral activity"})
        elif base is not None and base in by_src.index:
            r = by_src.loc[base]
            vals = ("level, seasonally adjusted (X-13ARIMA-SEATS)" if c.endswith("_sa")
                    else "level as published" if c.startswith("lvl_")
                    else "level, not seasonally adjusted")
            rows.append({"column": c, "frequency": "M", "label": r["label"], "source": r["source"],
                         "source_unit": r["unit"], "values": vals,
                         "release_lag_days": int(r["publication_delay_days"]), "group": r["group"]})
        elif c == "g_pbim_yoy":
            r = by_src.loc["pbim"]
            rows.append({"column": c, "frequency": "M", "label": r["label"], "source": r["source"],
                         "source_unit": r["unit"], "values": "year-on-year log growth, %",
                         "release_lag_days": int(r["publication_delay_days"]), "group": r["group"]})
        else:
            raise SystemExit(f"open data: no dictionary entry for monthly column {c!r}")
    rq = mm.loc["g_pbiq"]
    rows += [{"column": "gdp_sa", "frequency": "Q", "label": "Real GDP", "source": rq["source"],
              "source_unit": rq["unit"], "values": "level, seasonally adjusted (X-13ARIMA-SEATS)",
              "release_lag_days": int(rq["publication_delay_days"]), "group": rq["group"]},
             {"column": "gdp_yoy", "frequency": "Q", "label": "Real GDP growth (the nowcast target)",
              "source": rq["source"], "source_unit": "%", "values": "year-on-year log growth of gdp_sa, %",
              "release_lag_days": int(rq["publication_delay_days"]), "group": rq["group"]}]
    cols = [c for c in m.columns if c not in OPEN_EXCLUDED]
    monthly = m[cols].copy()
    monthly.index = monthly.index.strftime("%Y-%m")
    monthly.index.name = "month"
    quarterly = q.copy()
    quarterly.index = quarterly.index.to_period("Q").astype(str)
    quarterly.index.name = "quarter"
    dic = pd.DataFrame(rows).assign(as_of=as_of)
    return {"monthly": monthly.round(4), "quarterly": quarterly.round(4), "dictionary": dic}


def write_site(datas: dict[str, dict], site: Path, run: Path | None = None) -> list[Path]:
    """Page data per language; the public files (``OPEN``: the forecast from English,
    and, given the run, its monthly and quarterly data with their dictionary); the
    scenario payload the page's tool fetches."""
    written = []
    data = datas[LANGS[0]]
    dd = site / "data" / "nowcast"
    api = site / "static" / "data" / "nowcast"
    api.mkdir(parents=True, exist_ok=True)
    dd.mkdir(parents=True, exist_ok=True)

    def dump(path: Path, obj):
        path.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
        written.append(path)

    for lang, d in datas.items():
        dump(dd / data_name(lang), d)
    # files of the former open-data API are withdrawn, not left stale
    for name in RETIRED:
        (api / name).unlink(missing_ok=True)
    shutil.rmtree(api / "vintages", ignore_errors=True)

    if "forecast" in data:
        # ``central``: at h = 0 the nowcast, the MODE of its anchored density (its
        # bands are highest-density intervals around it); from h = 1 the median of
        # the BVAR draws (central bands). Not "median" throughout: under the
        # anchored two-piece normal the nowcast's median lies below its mode.
        cols = ["quarter", "h", "kind", "central"] + [k for p in PCT for k in (f"lo{p}", f"hi{p}")]
        frame = pd.DataFrame(data["forecast"]["rows"]).rename(columns={"median": "central"})
        frame["kind"] = np.where(frame["h"] == 0, "nowcast", "forecast")
        frame = frame[cols].assign(origin=data["as_of"])
        p = api / PUBLIC_FILE
        frame.to_csv(p, index=False)
        written.append(p)
    else:       # never leave the last edition's forecast next to this edition's page
        (api / PUBLIC_FILE).unlink(missing_ok=True)
    if run is not None:
        for key, frame in open_data(run, data["as_of"]).items():
            p = api / OPEN[key]
            frame.to_csv(p, index=key != "dictionary")
            written.append(p)
    if SCENARIO is not None:
        p = api / "scenario.json"                  # fetched by the page on demand
        p.write_text(json.dumps(SCENARIO, separators=(",", ":")))
        written.append(p)
        js = site / "assets" / "js" / "scenario-engine.js"   # the engine that reads it
        js.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SCENARIO_ENGINE, js)
        written.append(js)
    else:       # no stale scenario: the edition check (publish/edition.py) then stops
        (api / "scenario.json").unlink(missing_ok=True)
    return written


def write_bulletin(data: dict, site: Path, lang: str = "en") -> Path:
    """A snapshot post for the media: numbers frozen in front matter (headline, annual
    growth, the forecast table, the gap, the frozen forecast chart, the share card),
    prose generated from them."""
    from publish import messages
    n, c = data["nowcast"], data["change"]
    if abs(c["delta"] or 0) < 0.005:
        verb = tx(lang, "b_unchanged")
    else:
        verb = tx(lang, "b_up" if c["delta"] > 0 else "b_down", x=num(abs(c["delta"]), lang))
    title = tx(lang, "b_title", date=fdate(data["as_of"], lang, "long"))
    m1 = lambda x: num(x, lang, nd=1, minus=True)                   # noqa: E731
    since = fdate(c["from"], lang, "day_long")
    d = c["delta"] or 0.0
    move = (tx(lang, "b_move_same", date=since) if abs(d) < 0.005 else
            tx(lang, "b_move_up" if d > 0 else "b_move_down", x=num(abs(d), lang), date=since))
    lead = tx(lang, "b_lead", q=n["quarter"], v=num(n["value"], lang),
              p=n["level"], lo=m1(n[f"lo{n['level']}"]), hi=m1(n[f"hi{n['level']}"]), move=move)
    an, an2 = data.get("annual"), data.get("annual_next")
    # sections in reading order; the template puts the parts table after "moved", the
    # frozen chart and forecast table after "outlook" (layouts/nowcast/single.html)
    moved = [tx(lang, "b_release", label=r["label"], period=r["period"],
                date=fdate(r["date"], lang, "day_long")) for r in c["releases"]]
    sectors = data.get("gdp_month")
    if sectors and any(r["series"] == MONTHLY_GDP_GROUP for r in c["releases"]):
        moved.append(tx(lang, "b_gdp_m", period=fdate(sectors["month"], lang, "month"),
                        v=m1(sectors["total"]), p=m1(sectors["primary"]),
                        n=m1(sectors["nonprimary"])))
    moved.append(tx(lang, "b_change", x=num(c["delta"] or 0.0, lang, sign=True, minus=True))
                 if c["releases"] else tx(lang, "b_norelease"))
    sections = [{"id": "moved", "h": tx(lang, "b_moved_h"), "items": moved}]
    fc_rows = (data.get("forecast") or {}).get("rows", [])
    fwd = [r for r in fc_rows if r["h"] >= 1]
    outlook = []
    if an and an2 and an2.get("band") and not an.get("forecast"):
        outlook.append(tx(lang, "b_annual_band", a=m1(an["value"]), y=an["year"],
                          b=m1(an2["value"]), y2=an2["year"],
                          lo=m1(an2["band"][f"lo{HEAD}"]), hi=m1(an2["band"][f"hi{HEAD}"])))
    elif an and an2:
        outlook.append(tx(lang, "b_annual", a=m1(an["value"]), y=an["year"],
                          b=m1(an2["value"]), y2=an2["year"]))
    for which, r in (("b_fc_next", fwd[0] if fwd else None),
                     ("b_fc_four", fwd[3] if len(fwd) >= 4 else None)):
        if r:
            outlook.append(tx(lang, "b_fc_item", which=tx(lang, which), q=r["quarter"],
                              v=m1(r["median"]), lo=m1(r["lo60"]), hi=m1(r["hi60"])))
    outlook += messages.method_notes(data["as_of"], lang)
    if outlook or fc_rows:                      # the chart and table hang off this section
        sections.append({"id": "outlook", "h": tx(lang, "b_outlook_h"), "items": outlook})
    g = data["gap"]["nowcast"] if "gap" in data else None
    if g:
        sg = lambda x: num(x, lang, nd=1, sign=True, minus=True)      # noqa: E731
        gb = g["gap"]
        gl = gap_level(data["gap"])
        L, U = f"lo{gl}", f"hi{gl}"
        banded = gb.get(L) is not None and gb.get(U) is not None
        band = tx(lang, "b_gap_band", lvl=gl, lo=sg(gb[L]), hi=sg(gb[U])) if banded else ""
        gap = [(tx(lang, "b_gap_at", q=n["quarter"], band=band) if abs(gb["median"]) < 0.05 else
                tx(lang, "b_gap", q=n["quarter"], gap=m1(abs(gb["median"])),
                   pos=tx(lang, "b_gap_above" if gb["median"] >= 0 else "b_gap_below"), band=band))
               + (tx(lang, "b_gap_zero") if banded and gb[L] <= 0 <= gb[U] else ""),
               tx(lang, "b_pot", q=n["quarter"], pot=m1(g["potential_yoy"]["median"]),
                  pot2=m1(g.get("potential_2y", g["potential_yoy"])["median"]))]
        sections.append({"id": "gap", "h": tx(lang, "b_gap_h"), "items": gap})
    nxt = [tx(lang, "b_next_late" if r.get("late") else "b_next_item", label=r["label"],
              period=r["period"],
              date=("" if r.get("late") else "~") + fdate(r["date"], lang, "day_long"))
           for r in data["clock"]["upcoming"][:3]]
    # no date for the next bulletin: the site promises a rhythm, not a day (owner, 2026-12-05)
    if nxt:
        sections.append({"id": "next", "h": tx(lang, "b_next_h"), "items": nxt})
    card = f"images/nowcast/cards/{data['as_of']}{'' if lang == LANGS[0] else '.' + lang}.png"
    fm = {
        "title": title, "date": data["as_of"], "draft": False,
        "description": tx(lang, "b_description", q=n["quarter"], v=num(n["value"], lang),
                          verb=verb).replace("..", "."),        # "p.p." ends the verb in Spanish
        "image": card,                                  # the share card (publish/brand.py)
        # the level is stored with the bands, so the template prints the bulletin's own
        # (older bulletins carry lo68/hi68 and no level: the template reads them as 68)
        "nowcast": {k: n[k] for k in ("quarter", "value", "level",
                                      *(f"{s}{p}" for p in PCT for s in ("lo", "hi")),
                                      "days_to_publication", "information_index")},
        "change": {k: c[k] for k in ("from", "to", "before", "after", "delta")},
        "annual": [a for a in (an, an2) if a],
        "forecast": [{"quarter": r["quarter"], "h": r["h"], "central": r["median"],
                      "lo60": r["lo60"], "hi60": r["hi60"], "lo90": r["lo90"], "hi90": r["hi90"]}
                     for r in fc_rows[:5]],
        "chart": data.get("charts", {}).get("forecast"),
        "gap": ({"quarter": n["quarter"], "level": gl,
                 **{k: g["gap"].get(k) for k in ("median", L, U)},
                 "potential_yoy": g["potential_yoy"]["median"],
                 "potential_2y": g.get("potential_2y", {}).get("median")} if g else None),
        # up to three key messages, above their relevance thresholds (publish/messages.py)
        "messages": messages.compose(data, lang),
        "sections": sections,
        "next_update": data.get("next_update"),
        "parts": c["parts"], "releases": c["releases"], "run_id": data["run_id"],
    }
    path = site / "content" / "nowcast" / "bulletins" / bulletin_name(data["as_of"], lang)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = lead + "\n"
    path.write_text("---\n" + json.dumps(fm, indent=1, ensure_ascii=False) + "\n---\n\n" + body)
    return path


SITE_URL = "https://renatovassallo.github.io"
SOCIAL = REPO / "output" / "social"             # git-ignored: drafts to paste, never posted
COUNT = {"es": ("un trimestre publicado", "dos trimestres publicados", "tres trimestres publicados"),
         "en": ("one published quarter", "two published quarters", "three published quarters")}


def drivers(data: dict, k: int = 3) -> list[tuple[str, float]]:
    """What moved the nowcast since the last bulletin: the release items of the moves in
    the change window, summed by label, largest first (re-estimation included)."""
    c = data["change"]
    moves = {m["n"] for m in data.get("ledger", []) if c["from"] < m["to"] <= c["to"]}
    tot: dict[str, float] = {}
    for b in data.get("charts", {}).get("news", {}).get("bars", {}).get("bars", []):
        if b["n"] in moves:
            for it in b["items"]:
                tot[it["label"]] = tot.get(it["label"], 0.0) + it["v"]
    out = sorted(((lab, v) for lab, v in tot.items() if abs(v) >= 0.005), key=lambda t: -abs(t[1]))
    return out[:k]


def social_post(data: dict, lang: str = "en") -> str:
    """The LinkedIn draft of a bulletin, from its numbers (pasted by hand with its card).
    It carries the nowcast and what moved it. The year's growth appears only when it
    needs no forecast quarter (brand.card_annual); the forecast stays on the site."""
    from publish.brand import card_annual
    n, c = data["nowcast"], data["change"]
    d = c["delta"] or 0.0
    es = lang == "es"
    pp = "p.p." if es else "pp"
    lo, hi = num(n[f"lo{n['level']}"], lang, nd=1), num(n[f"hi{n['level']}"], lang, nd=1)
    since = fdate(c["from"], lang, "day_long")
    if abs(d) < 0.005:
        move = f"sin cambios desde el {since}" if es else f"unchanged since {since}"
    else:
        move = (f"{'+' if d > 0 else '−'}{num(abs(d), lang)} {pp} desde el {since}" if es else
                f"{'+' if d > 0 else '−'}{num(abs(d), lang)} {pp} since {since}")
    when = fdate(data["as_of"], lang, "day_long")
    sg = lambda v: f"{'+' if v > 0 else '−'}{num(abs(v), lang)} {pp}"          # noqa: E731
    drv = drivers(data)
    an = card_annual(data)
    url = f"{SITE_URL}/{'es/' if es else ''}nowcast/bulletins/{data['as_of']}/"
    low = lambda t: t[0].lower() + t[1:] if es and len(t) > 1 and t[1].islower() else t   # noqa: E731  ("PBI", "EE.UU." stay)
    nxt = ", ".join(f"{low(r['label'])} (~{fdate(r['date'], lang, 'day')})"
                    for r in data["clock"]["upcoming"][:3])
    g = data.get("gdp_month")
    sectors = ([tx(lang, "b_gdp_m", period=fdate(g["month"], lang, "month"),
                   **{k: num(g[c], lang, nd=1, minus=True) for k, c in
                      (("v", "total"), ("p", "primary"), ("n", "nonprimary"))}), ""]
               if g and any(r["series"] == MONTHLY_GDP_GROUP for r in c["releases"]) else [])
    if es:
        lines = [f"Nowcast del PBI de Perú para {n['quarter']}: {num(n['value'], lang)}% interanual "
                 f"(banda al {n['level']}%: {lo} a {hi}).",
                 f"Actualización del {when}: {move}.", ""]
        if drv:
            lines += ["Qué lo movió:"] + [f"· {lab}: {sg(v)}" for lab, v in drv] + [""]
        else:
            lines += ["Ningún dato nuevo llegó a los modelos; el cambio viene de la reestimación.", ""]
        lines += sectors
        if an:
            lines.append(f"Con {COUNT['es'][an['published'] - 1]} y este nowcast, el PBI de "
                         f"{an['year']} crecería {num(an['value'], lang, nd=1)}%.")
        lines += [f"Próximos datos: {nxt}.", "", f"Boletín, gráficos y datos: {url}", "",
                  "#PBI #Perú #Nowcasting"]
    else:
        lines = [f"Peru GDP nowcast for {n['quarter']}: {num(n['value'], lang)}% year on year "
                 f"({n['level']}% band: {lo} to {hi}).",
                 f"Update of {when}: {move}.", ""]
        if drv:
            lines += ["What moved it:"] + [f"· {lab}: {sg(v)}" for lab, v in drv] + [""]
        else:
            lines += ["No new data reached the models; the change comes from re-estimation.", ""]
        lines += sectors
        if an:
            lines.append(f"With {COUNT['en'][an['published'] - 1]} and this nowcast, GDP would grow "
                         f"{num(an['value'], lang, nd=1)}% in {an['year']}.")
        lines += [f"Next releases: {nxt}.", "", f"Bulletin, charts and data: {url}", "",
                  "#GDP #Peru #Nowcasting"]
    return "\n".join(lines) + "\n"


def social_bundle(datas: dict, site: Path) -> Path:
    """Everything needed to post one bulletin, in one dated folder outside the site:
    output/social/<as_of>/ with post.<lang>.txt (LinkedIn), thread.<lang>.txt (X),
    card.<lang>.png (copies of the cards
    the site serves) and run.txt. Nothing here is posted automatically."""
    import shutil
    from publish import x_thread
    first = next(iter(datas.values()))
    out = SOCIAL / first["as_of"]
    out.mkdir(parents=True, exist_ok=True)
    for lang, d in datas.items():
        (out / f"post.{lang}.txt").write_text(social_post(d, lang))
        x_thread.write(out, d, lang)
        src = site / "static" / "images" / "nowcast" / "cards" / \
            f"{d['as_of']}{'' if lang == LANGS[0] else '.' + lang}.png"
        if src.exists():
            shutil.copy2(src, out / f"card.{lang}.png")
    (out / "run.txt").write_text(f"run {first['run_id']}\nas_of {first['as_of']}\n"
                                 f"bulletin {SITE_URL}/es/nowcast/bulletins/{first['as_of']}/\n")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True, type=Path)
    ap.add_argument("--run", default="latest")
    ap.add_argument("--uc", type=Path, default=None,
                    help="the output-gap payload (default: the run's cycle/peru_output_gap.json)")
    ap.add_argument("--window-days", type=int, default=14)
    ap.add_argument("--no-bulletin", action="store_true")
    a = ap.parse_args(argv)
    run = (RUNS / a.run).resolve()
    uc = a.uc or run / "cycle" / "peru_output_gap.json"
    if not Path(uc).exists():
        raise SystemExit(f"no output gap for run {run.name} ({uc}): the cycle stage failed "
                         "or did not run")
    datas = build(run, uc, a.window_days)
    files = write_site(datas, a.site, run)
    if not a.no_bulletin:
        files += [write_bulletin(d, a.site, lang) for lang, d in datas.items()]
        from publish import brand                      # the bulletin's share card
        out = a.site / brand.CARDS
        out.mkdir(parents=True, exist_ok=True)
        files += [brand.write_card(out, d, lang) for lang, d in datas.items()]
        print("    social", social_bundle(datas, a.site).relative_to(REPO))   # outside the site
    data = datas[LANGS[0]]
    n = data["nowcast"]
    print(f"[site] {run.name}: {n['quarter']} = {n['value']:.2f}% "
          f"[{HEAD}% {n[f'lo{HEAD}']:.2f}, {n[f'hi{HEAD}']:.2f}] | {len(data['ledger'])} moves | "
          f"{'/'.join(datas)} | {len(files)} files -> {a.site}")
    for f in files:
        print("   ", f.relative_to(a.site))


if __name__ == "__main__":
    main()
