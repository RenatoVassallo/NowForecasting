"""The X (Twitter) thread of a bulletin: a draft to paste by hand, never posted.

``site_export.social_bundle`` writes it beside the LinkedIn draft, as
``output/social/<as_of>/thread.<lang>.txt``. Same rules as that draft: the nowcast and
what moved it, every number from the bulletin's own data, never the forecast. Each post
fits X's 280 weighted characters; a line that does not fit is dropped from the end.
To rewrite the thread of the edition on the site: ``python -m publish.x_thread --site <repo>``.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pandas as pd

from publish import site_export as sx

LIMIT, URL_LEN = 280, 23                      # X counts every link as 23 characters
FLAG = "\U0001F1F5\U0001F1EA"                  # the flag of Peru: one emoji, weight 2
QUARTER = {"es": ("primer", "segundo", "tercer", "cuarto"),
           "en": ("first", "second", "third", "fourth")}
COUNT = {"es": {2: "dos", 3: "tres"}, "en": {2: "two", 3: "three"}}


def weight(text: str) -> int:
    """Length as X counts it: links 23; Latin letters and general punctuation 1; every
    other character 2 (the U+2212 minus and the bullet included), the flag 2."""
    text, links = re.subn(r"https?://\S+", "", text)
    text, flags = re.subn(FLAG, "", text)
    light = lambda c: c <= 0x10FF or 0x2000 <= c <= 0x200D or 0x2010 <= c <= 0x201F or 0x2032 <= c <= 0x2037   # noqa: E731,E501
    return URL_LEN * links + 2 * flags + sum(1 if light(ord(c)) else 2 for c in text)


def fit(required: list[str], optional: list[str] = ()) -> str:
    """The blocks joined by blank lines, keeping the optional ones (inserted before the
    last required block) while the post fits."""
    keep = list(optional)
    while True:
        blocks = required[:-1] + keep + required[-1:]
        text = "\n\n".join(b for b in blocks if b)
        if weight(text) <= LIMIT or not keep:
            return text
        keep.pop()


def _headline(d: dict, lang: str) -> str:
    n, es = d["nowcast"], lang == "es"
    q = pd.Period(n["quarter"], "Q")
    v, prev = n["value"], d.get("previous") or {}
    num = lambda x, nd=2: sx.num(abs(x), lang, nd=nd)                          # noqa: E731
    verb = (("crecería" if v >= 0 else "caería") if es else ("growing" if v >= 0 else "shrinking"))
    name = QUARTER[lang][q.quarter - 1]
    comp = ""
    if prev.get("outcome") is not None and pd.Period(prev["quarter"], "Q") == q - 1:
        o, p = prev["outcome"], QUARTER[lang][(q - 1).quarter - 1]
        o_txt = sx.num(o, lang, nd=1, minus=True)
        near = abs(v - o) < 0.1
        if es:
            p = {"primer": "primero", "tercer": "tercero"}.get(p, p)
            comp = f", {'similar al' if near else 'menos que el' if v < o else 'más que el'} {o_txt}% del {p}"
        else:
            comp = f", {'close to' if near else 'below' if v < o else 'above'} the {o_txt}% of the {p}"
    chg = d["change"]
    delta, since = chg["delta"] or 0.0, sx.fdate(chg["from"], lang, "day_long")
    if abs(delta) < 0.005:
        move = f"Nuestro nowcast no cambia desde el {since}." if es else f"Our nowcast is unchanged since {since}."
    elif es:
        move = f"Nuestro nowcast {'sube' if delta > 0 else 'baja'} {num(delta)} p.p. desde el {since}."
    else:
        move = f"Our nowcast is {'up' if delta > 0 else 'down'} {num(delta)} pp since {since}."
    lo, hi = (sx.num(n[f"{k}{n['level']}"], lang, nd=1, minus=True) for k in ("lo", "hi"))
    if es:
        return fit([f"{FLAG} El PBI de Perú {verb} {num(v)}% interanual en el {name} trimestre de "
                    f"{q.year}{comp}.", move, f"Banda al {n['level']}%: de {lo}% a {hi}%."])
    return fit([f"{FLAG} Peru's GDP would be {verb} {num(v)}% year on year in the {name} quarter of "
                f"{q.year}{comp}.", move, f"{n['level']}% band: {lo}% to {hi}%."])


def _drivers(d: dict, lang: str) -> str:
    es, drv = lang == "es", sx.drivers(d)
    if not drv:
        return ("Ningún dato nuevo movió el nowcast." if es else "No new data moved the nowcast.")
    pp = "p.p." if es else "pp"
    rows = [f"• {lab}: {'+' if v > 0 else '−'}{sx.num(abs(v), lang)} {pp}" for lab, v in drv]
    head = "¿Qué movió el nowcast?" if es else "What moved the nowcast?"
    while len(rows) > 1 and weight("\n".join([head, "", *rows])) > LIMIT:
        rows.pop()
    return "\n".join([head, "", *rows])


def _sectors(d: dict, lang: str) -> str | None:
    """Monthly GDP by sector group, only in the edition that first reads it."""
    g = d.get("gdp_month")
    if not g or not any(r["series"] == sx.MONTHLY_GDP_GROUP for r in d["change"]["releases"]):
        return None
    t = pd.Timestamp(g["month"])
    month = sx.MONTHS[lang][1][t.month - 1]
    sg = lambda x: f"{'+' if x >= 0 else '−'}{sx.num(abs(x), lang, nd=1)}%"     # noqa: E731
    if lang == "es":
        return fit([f"El PBI mensual de {month} varió {sg(g['total'])} interanual:",
                    f"• Sectores primarios: {sg(g['primary'])}\n• Sectores no primarios: {sg(g['nonprimary'])}",
                    "Cifras sin desestacionalizar, agrupadas con ponderaciones del BCRP."])
    return fit([f"Monthly GDP in {month}: {sg(g['total'])} year on year.",
                f"• Primary sectors: {sg(g['primary'])}\n• Non-primary sectors: {sg(g['nonprimary'])}",
                "Unadjusted figures, grouped with BCRP weights."])


def _signal(d: dict, lang: str) -> str:
    es = lang == "es"
    m = [p for p in d["change"]["parts"] if p.get("member_to") is not None]
    opt = []
    if len(m) in COUNT[lang]:
        lo, hi = (sx.num(f(p["member_to"] for p in m), lang, nd=1, minus=True) for f in (min, max))
        step = [p["member_to"] - p["member_from"] for p in m if p.get("member_from") is not None]
        same = len(step) == len(m) and (all(s <= -0.05 for s in step) or all(s >= 0.05 for s in step))
        k = COUNT[lang][len(m)]
        if es:
            verb = (("bajaron" if step[0] < 0 else "subieron") + " y ") if same else ""
            opt.append(f"Los {k} modelos que promediamos {verb}estiman entre {lo}% y {hi}%.")
        else:
            verb = (("moved down" if step[0] < 0 else "moved up") + " and ") if same else ""
            opt.append(f"The {k} models we average {verb}put growth between {lo}% and {hi}%.")
    low = lambda t: t[0].lower() + t[1:] if es and len(t) > 1 and t[1].islower() else t   # noqa: E731
    nxt = [r for r in d["clock"]["upcoming"] if r["date"] > d["as_of"]][:2]
    if nxt:
        what = ", ".join(f"{low(r['label'])} (~{sx.fdate(r['date'], lang, 'day')})" for r in nxt)
        opt.append(f"{'Próximos datos' if es else 'Next releases'}: {what}.")
    url = f"{sx.SITE_URL}/{'es/' if es else ''}nowcast/bulletins/{d['as_of']}/"
    return fit([f"{'Boletín, gráficos y datos' if es else 'Bulletin, charts and data'}:\n{url}"], opt)


def thread(d: dict, lang: str = "en") -> list[str]:
    """The posts of one bulletin, in order."""
    return [p for p in (_headline(d, lang), _drivers(d, lang), _sectors(d, lang), _signal(d, lang)) if p]


def render(posts: list[str], lang: str) -> str:
    """The text file: a bracketed label above each post (not part of it)."""
    es, k = lang == "es", len(posts)
    card = f", {'con' if es else 'with'} card.{lang}.png"
    return "\n\n".join(f"[{i}/{k}, {weight(p)} {'de' if es else 'of'} {LIMIT}{card if i == 1 else ''}]\n{p}"
                       for i, p in enumerate(posts, 1)) + "\n"


def write(out: Path, d: dict, lang: str) -> Path:
    path = out / f"thread.{lang}.txt"
    path.write_text(render(thread(d, lang), lang))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True, type=Path)
    a = ap.parse_args(argv)
    for lang in sx.LANGS:
        d = json.loads((a.site / "data" / "nowcast" / f"peru{'' if lang == sx.LANGS[0] else '.' + lang}.json").read_text())
        out = sx.SOCIAL / d["as_of"]
        out.mkdir(parents=True, exist_ok=True)
        print(write(out, d, lang))


if __name__ == "__main__":
    main()
