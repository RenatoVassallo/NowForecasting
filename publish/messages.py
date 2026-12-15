"""An edition's key messages: up to three sentences for the bulletin's front matter.

Each message says something proper to THIS edition that the four numbers of the grid
(nowcast and band, growth this year and next, output gap, potential growth) do not
already say, and is published only above its relevance threshold; fewer than three
pass, fewer are published (never filler). Candidates, scored in percentage points:

(a) the release that moved the nowcast most over the bulletin window, from the exact
    news decomposition (|contribution| >= 0.10 pp);
(b) a change in this year's or next year's growth against the previous published
    edition (>= 0.1 pp), with the quarter that accounts for most of it;
(c) the band's narrowing over the window and the release that has moved the nowcast
    most per publication this quarter (>= 0.10 pp on average), with its next date;
(d) the output gap changes sign, or its band stops containing zero, against the
    previous published edition.

No judgement adjectives, no causality beyond the decomposition, nothing that ages
between editions ("today", "this week"). Same numbers in every language
(tests/test_messages.py). The previous edition is the latest archived edition with a
``live`` event before this one (publish/edition.py); without one, (b) and (d) are
silent.
"""

from __future__ import annotations

import json
from pathlib import Path

from publish import site_export as se

EDITIONS = se.EDITIONS
MIN_NEWS = 0.10        # (a), (c): pp
MIN_ANNUAL = 0.10      # (b): pp, on the published (rounded) annual figures
MIN_NARROW = 0.05      # (c): the band clause, pp of the headline band's width
MAX = 3

TEXT = {
    "en": {
        "a": "The release that moved the nowcast most since {date}: {label}{period}, {v} pp.",
        "a_period": " for {p}",
        "b": "Growth for {y} went from {a}% to {b}% since the {date} edition{cause}.",
        "b_cause": ", mostly through {what}",
        "b_pub": "the first GDP release of {q}",
        "b_now": "the nowcast of {q}",
        "b_fc": "the forecast of {q}",
        "c_band": "The {p}% band narrowed by {x} pp since {date}. ",
        "c": ("The release that has moved the nowcast most this quarter: {label} "
              "({v} pp per release, on average); its next release, ~{next}."),
        "d_sign": ("The output gap for {q} turned {sign} ({g}%) since the {date} edition."),
        "d_zero": ("The {p}% band of the output gap for {q} no longer contains zero: "
                   "the economy would be {pos} its potential."),
        "pos": "positive", "neg": "negative", "above": "above", "below": "below",
    },
    "es": {
        "a": "Dato que más movió el nowcast desde el {date}: {label}{period}, {v} p.p.",
        "a_period": " de {p}",
        "b": "El crecimiento para {y} pasó de {a}% a {b}% desde la edición del {date}{cause}.",
        "b_cause": ", sobre todo por {what}",
        "b_pub": "la primera publicación del PBI de {q}",
        "b_now": "el nowcast de {q}",
        "b_fc": "el pronóstico de {q}",
        "c_band": "La banda al {p}% se estrechó {x} p.p. desde el {date}. ",
        "c": ("Dato que más ha movido el nowcast en lo que va del trimestre: {label} "
              "({v} p.p. por publicación, en promedio); su próxima publicación, ~{next}."),
        "d_sign": ("La brecha del producto de {q} pasó a ser {sign} ({g}%) desde la edición "
                   "del {date}."),
        "d_zero": ("La banda al {p}% de la brecha del producto de {q} ya no incluye el cero: "
                   "la economía estaría {pos} de su potencial."),
        "pos": "positiva", "neg": "negativa", "above": "por encima", "below": "por debajo",
    },
}


def t(lang: str, key: str, **kw) -> str:
    return TEXT[lang][key].format(**kw)


# ----------------------------------------------------------------------------------
# the previous published edition
# ----------------------------------------------------------------------------------
def previous(as_of: str, root: Path = EDITIONS) -> dict | None:
    """The page data (English file: the numbers) of the latest live edition before ``as_of``."""
    root = Path(root)
    for a in sorted(se.live_editions(root), reverse=True):
        if a < as_of:
            f = root / a / "data" / "nowcast" / se.data_name(se.LANGS[0])
            if f.exists():
                return json.loads(f.read_text())
    return None


# ----------------------------------------------------------------------------------
# the candidates: each returns (score in pp, text) or None
# ----------------------------------------------------------------------------------
def _window_moves(data: dict) -> list[dict]:
    c = data["change"]
    return [m for m in data.get("ledger", []) if c["from"] < m["to"] <= c["to"]]


def top_release(data: dict, lang: str):
    """(a) the release with the largest summed contribution over the bulletin window."""
    tot: dict[str, dict] = {}
    for m in _window_moves(data):
        for r in m.get("news") or []:
            if r["kind"] != "release":
                continue
            e = tot.setdefault(r["unit"], {"label": r["label"], "v": 0.0, "periods": set()})
            e["v"] += r["value"]
            if r.get("period"):
                e["periods"].add(r["period"])
    if not tot:
        return None
    e = max(tot.values(), key=lambda x: abs(x["v"]))
    if abs(e["v"]) < MIN_NEWS:
        return None
    period = t(lang, "a_period", p=next(iter(e["periods"]))) if len(e["periods"]) == 1 else ""
    return abs(e["v"]), t(lang, "a", date=se.fdate(data["change"]["from"], lang, "day_long"),
                          label=e["label"], period=period,
                          v=se.num(e["v"], lang, sign=True, minus=True))


def _quarters(page: dict) -> dict[str, tuple[float, str]]:
    """Quarter -> (y/y growth, kind) as the page states it: published, nowcast, forecast."""
    out = {h["quarter"]: (h["gdp_yoy"], "pub") for h in page.get("history", [])}
    for r in (page.get("forecast") or {}).get("rows", []):
        if r["quarter"] not in out:
            out[r["quarter"]] = (r["median"], "now" if r["h"] == 0 else "fc")
    return out


def annual_change(data: dict, prev: dict | None, lang: str) -> list:
    """(b) this year's and next year's growth against the previous published edition."""
    if prev is None:
        return []
    old = {a["year"]: a for a in (prev.get("annual"), prev.get("annual_next")) if a}
    q1, q0 = _quarters(data), _quarters(prev)
    out = []
    for a in (data.get("annual"), data.get("annual_next")):
        if not a or a["year"] not in old:
            continue
        b0, b1 = round(old[a["year"]]["value"], 1), round(a["value"], 1)
        if abs(b1 - b0) < MIN_ANNUAL - 1e-9:
            continue
        # the quarter that accounts for most of it: annual growth ~ the mean of the
        # year's four y/y rates, so each quarter adds about a quarter of its change
        moves = {q: q1[q][0] - q0[q][0] for q in q1
                 if q.startswith(str(a["year"])) and q in q0}
        cause = ""
        if moves:
            q, d = max(moves.items(), key=lambda kv: abs(kv[1]))
            if abs(d) >= 0.5 * sum(abs(v) for v in moves.values()):
                what = t(lang, "b_" + q1[q][1], q=q)
                cause = t(lang, "b_cause", what=what)
        m1 = lambda x: se.num(x, lang, nd=1, minus=True)                # noqa: E731
        out.append((abs(b1 - b0), t(lang, "b", y=a["year"], a=m1(b0), b=m1(b1),
                                    date=se.fdate(prev["as_of"], lang, "day_long"),
                                    cause=cause)))
    return out


def information(data: dict, lang: str):
    """(c) the band's narrowing and the release that moves the nowcast most this quarter."""
    per: dict[str, list[float]] = {}
    for m in data.get("ledger", []):
        g: dict[str, float] = {}
        for r in m.get("news") or []:
            if r["kind"] == "release" and r.get("group"):
                g[r["group"]] = g.get(r["group"], 0.0) + r["value"]
        for k, v in g.items():
            per.setdefault(k, []).append(abs(v))
    nxt = {}
    for u in data["clock"]["upcoming"]:
        if not u.get("late"):                     # a late release has no date to give
            nxt.setdefault(u.get("group"), u)
    cands = [(sum(v) / len(v), k) for k, v in per.items() if k in nxt]
    if not cands:
        return None
    mean, k = max(cands)
    if mean < MIN_NEWS:
        return None
    lead = ""
    c, lvl = data["change"], data["nowcast"]["level"]
    p0 = next((p for p in data["path"] if p["date"] == c["from"]), None)
    if p0 is not None and p0.get("band"):
        w0 = p0["band"][f"hi{lvl}"] - p0["band"][f"lo{lvl}"]
        b = data["path"][-1]["band"]
        w1 = b[f"hi{lvl}"] - b[f"lo{lvl}"]
        if w0 - w1 >= MIN_NARROW:
            lead = t(lang, "c_band", p=lvl, x=se.num(w0 - w1, lang),
                     date=se.fdate(c["from"], lang, "day_long"))
    u = nxt[k]
    return mean, lead + t(lang, "c", label=u["label"], v=se.num(mean, lang),
                          next=se.fdate(u["date"], lang, "day_long"))


def _gap(page: dict):
    g = (page.get("gap") or {}).get("nowcast")
    if not g:
        return None
    lvl = se.gap_level(page["gap"])
    b = g["gap"]
    return g.get("quarter") or page["nowcast"]["quarter"], b["median"], b.get(f"lo{lvl}"), b.get(f"hi{lvl}"), lvl


def cycle(data: dict, prev: dict | None, lang: str):
    """(d) the gap changes sign, or its band stops containing zero."""
    now, old = _gap(data), (_gap(prev) if prev else None)
    if now is None or old is None:
        return None
    q, m, lo, hi, lvl = now
    _, m0, lo0, hi0, _ = old
    if (m >= 0) != (m0 >= 0) and abs(m) >= 0.05:        # not a "-0.0%" turn
        return abs(m - m0), t(lang, "d_sign", q=q, sign=t(lang, "pos" if m >= 0 else "neg"),
                              g=se.num(m, lang, nd=1, sign=True, minus=True),
                              date=se.fdate(prev["as_of"], lang, "day_long"))
    if None in (lo, hi, lo0, hi0):
        return None
    if lo0 <= 0 <= hi0 and not lo <= 0 <= hi:
        return abs(m - m0), t(lang, "d_zero", q=q, p=lvl,
                              pos=t(lang, "above" if m >= 0 else "below"))
    return None


def compose(data: dict, lang: str, root: Path = EDITIONS) -> list[str]:
    """The edition's messages, most relevant first, at most three."""
    prev = previous(data["as_of"], root)
    cands = [top_release(data, lang), *annual_change(data, prev, lang),
             information(data, lang), cycle(data, prev, lang)]
    cands = [c for c in cands if c is not None]
    cands.sort(key=lambda c: -c[0])
    return [text for _, text in cands[:MAX]]


# Changes of method: (first day, last day or None, text). Told in editions dated in that
# range and, without a last day, only in the first one published from the first day on.
# A figure here must come from two runs on the same data, one per method.
METHOD_NOTES = [
    ("2026-12-11", None, {
        "en": "From this edition the forecast model reads GDP in log levels, and its bands are "
              "recalibrated on its own past errors.",
        "es": "Desde esta edición, el modelo del pronóstico usa el PBI en logaritmo de su nivel, y "
              "sus bandas se recalibran con sus propios errores pasados."}),
    # runs 2026-12-08__124024 (2.34%) and 2026-12-15__081824 (2.29%, before October's GDP)
    ("2026-12-15", "2026-12-15", {
        "en": "Before October's GDP the new model gave 2.3% for 2027, as in the previous edition: "
              "the cut comes from the data, not from the change of model.",
        "es": "Antes del PBI de octubre, el modelo nuevo daba 2,3% para 2027, igual que la edición "
              "anterior: el recorte viene del dato, no del cambio de modelo."}),
]


def method_notes(as_of: str, lang: str, root: Path = EDITIONS) -> list[str]:
    last = max((a for a in se.live_editions(root) if a < as_of), default="")
    return [txt[lang] for d0, d1, txt in METHOD_NOTES
            if d0 <= as_of and ((d1 and as_of <= d1) or (not d1 and last and last < d0))]


def numbers(s: str) -> list[str]:
    """The figures of a message, language-neutral (for the EN = ES check)."""
    import re
    return [x.replace(",", ".").replace("−", "-")
            for x in re.findall(r"[+−-]?\d+(?:[.,]\d+)?", s)]


if __name__ == "__main__":                        # a quick look at a site's current data
    import sys
    site = Path(sys.argv[1])
    for lang in se.LANGS:
        d = json.loads((site / "data" / "nowcast" / se.data_name(lang)).read_text())
        print(lang, json.dumps(compose(d, lang), indent=1, ensure_ascii=False))
