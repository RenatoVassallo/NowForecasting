"""NowForecasting identity: the symbol, the wordmark and the social-media images.

    python -m products.brand --site <path to the Hugo repo>

The symbol is one monoline figure in the project's visual grammar: a line of published
data in the nowcast blue reaches the nowcast and opens into a three-ray fan in the
forecast red (upper band, median, lower band; the lower ray longer, as Peru's bands
lean down). No tile, no fill. The wordmark is lowercase ``nowforecasting`` in IBM
Plex Mono Medium, in ink. Colours are the site tokens (assets/css/tokens.css).

Writes, under ``static/images/brand/`` of the Hugo repo (text outlined as paths, so
the SVGs need no font):

* ``nowforecasting_symbol_{light,dark}.svg`` and ``nowforecasting_avatar_{light,dark}.png``
  (400 x 400, LinkedIn page logo / profile);
* ``nowforecasting_logo_light.svg`` / ``_dark.svg``: symbol + wordmark, horizontal;
* ``nowforecasting_linkedin_banner.png`` (1584 x 396) and ``nowforecasting_og.png``
  / ``.es.png`` (1200 x 627, the default share image; the mark sits in the central
  square that WhatsApp crops to);
* ``nowforecasting_card_<as_of>.png`` (1200 x 627): the bulletin's share card, drawn
  as a working-paper figure (serif, two-spine chart, booktabs table of the site's four
  headline numbers, notes and sources) from ``data/nowcast/peru.json``.

The share images use a Times-like serif (STIX, bundled with matplotlib) to match the
methodology note; the wordmark stays in Plex Mono.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager as fm  # noqa: E402

INK, PAPER = "#0A0A0A", "#F2F2F2"
CANVAS = "#FAFAF7"
NOW = {"light": "#1F5FA8", "dark": "#6EA8E8"}
FC = {"light": "#C8102E", "dark": "#FF4D5E"}
GREY = "#8A8A8A"
plt.rcParams["svg.fonttype"] = "path"          # outlined text: no font needed downstream
plt.rcParams["svg.hashsalt"] = "nowforecasting"  # stable ids: regenerated SVGs diff only on change


def _font(weight="Bold") -> fm.FontProperties:
    hits = [f for f in fm.findSystemFonts() if f"IBMPlexMono-{weight}.ttf" in f]
    if not hits:
        raise SystemExit(f"IBM Plex Mono {weight} is not installed (fonts.google.com/specimen/IBM+Plex+Mono)")
    return fm.FontProperties(fname=hits[0])


def symbol(ax, x0=0.0, y0=0.0, s=100.0, theme="light"):
    """Draw the symbol in a square of side ``s`` with lower-left corner (x0, y0)."""
    u = s / 100.0
    P = lambda x, y: (x0 + x * u, y0 + y * u)
    lw = 5.0 * u
    data = [P(10, 40), P(22, 60), P(34, 36), P(52, 52)]       # published data -> nowcast
    ax.plot(*zip(*data), color=NOW[theme], lw=lw, solid_joinstyle="round",
            solid_capstyle="round", zorder=3)
    k = data[-1]
    for e in (P(86, 72), P(86, 52), P(86, 18)):                # upper band, median, lower band
        ax.plot(*zip(k, e), color=FC[theme], lw=lw, solid_capstyle="round", zorder=2)


def wordmark(ax, x, y, size, theme="light", font=None):
    """Lowercase ``nowforecasting`` in ink; returns the right edge (data units)."""
    font = font or _font("Medium")
    t = ax.text(x, y, "nowforecasting", color=INK if theme == "light" else PAPER,
                fontproperties=font, fontsize=size, va="center", ha="left")
    ax.figure.canvas.draw()
    return t.get_window_extent().transformed(ax.transData.inverted()).x1


def _canvas(w, h, bg):
    fig = plt.figure(figsize=(w / 100, h / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.patch.set_facecolor(bg if bg else "none")
    fig.patch.set_alpha(1 if bg else 0)
    return fig, ax


def write_symbol(out: Path):
    for th, bg in (("light", "#FFFFFF"), ("dark", INK)):
        fig, ax = _canvas(512, 512, None)
        symbol(ax, 0, 0, 512, th)
        fig.savefig(out / f"nowforecasting_symbol_{th}.svg", transparent=True, metadata={"Date": None})
        plt.close(fig)
        fig, ax = _canvas(400, 400, bg)                       # square avatar, safe margin
        symbol(ax, 70, 70, 260, th)
        fig.savefig(out / f"nowforecasting_avatar_{th}.png", dpi=100, facecolor=bg)
        plt.close(fig)


def write_logo(out: Path, theme: str):
    fig, ax = _canvas(1800, 256, None)
    symbol(ax, 8, 8, 240, theme)
    wordmark(ax, 262, 122, 96, theme)
    kw = dict(transparent=True, bbox_inches="tight", pad_inches=0.08)
    fig.savefig(out / f"nowforecasting_logo_{theme}.svg", metadata={"Date": None}, **kw)
    fig.savefig(out / f"nowforecasting_logo_{theme}.png", dpi=100, **kw)
    plt.close(fig)


def write_banner(out: Path):
    """LinkedIn cover, 1584 x 396, paper style. The profile photo covers the lower left
    of a personal cover, so the block sits right of x = 480."""
    fig, ax = _canvas(1584, 396, "#FFFFFF")
    symbol(ax, 520, 262, 54, "light")
    wordmark(ax, 584, 290, 26, "light")
    x0, x1 = 524, 1500
    ax.plot([x0, x1], [244, 244], color=RULE, lw=1.1)
    ax.text(x0, 198, "Peru\u2019s GDP, nowcast in real time and forecast with uncertainty",
            color=INK, va="baseline", **_serif(25, "bold"))
    ax.text(x0, 156, "Dynamic factor model, Bayesian VARs and a sectoral bridge; bands from "
            "real-time errors", color="#444444", va="baseline", **_serif(18, style="italic"))
    ax.plot([x0, x1], [128, 128], color=RULE, lw=0.5)
    ax.text(x0, 96, "Updated twice a month  \u00b7  open data  \u00b7  "
            "renatovassallo.github.io/nowcast", color="#333333", va="baseline", **_serif(17))
    fig.savefig(out / "nowforecasting_linkedin_banner.png", dpi=100, facecolor="#FFFFFF")
    plt.close(fig)


OG_TEXT = {"en": ("Peru\u2019s GDP, nowcast in real time", "and forecast with uncertainty",
                   "Updated twice a month  \u00b7  open data"),
           "es": ("El PBI del Per\u00fa en tiempo real", "y su pron\u00f3stico con incertidumbre",
                  "Dos veces al mes  \u00b7  datos abiertos")}


def write_og(out: Path, lang: str = "en"):
    """The default share image (1200 x 627), paper style. Everything that matters sits
    in the CENTRAL SQUARE (x 286 to 913): WhatsApp and other messengers crop the
    preview to that square, so they show the mark; LinkedIn shows the whole card."""
    W, H = 1200, 627
    fig, ax = _canvas(W, H, "#FFFFFF")
    s = 250
    symbol(ax, (W - s) / 2, 300, s, "light")
    font = _font("Medium")
    ax.text(W / 2, 270, "nowforecasting", color=INK, fontproperties=font, fontsize=44,
            va="center", ha="center")
    l1, l2, foot = OG_TEXT[lang]
    ax.plot([330, 870], [222, 222], color=RULE, lw=0.8)
    ax.text(W / 2, 176, l1, color=INK, ha="center", va="baseline", **_serif(28, "bold"))
    ax.text(W / 2, 138, l2, color="#444444", ha="center", va="baseline",
            **_serif(25, style="italic"))
    ax.text(W / 2, 80, foot, color="#333333", ha="center", va="baseline", **_serif(19))
    name = "nowforecasting_og" + ("" if lang == "en" else "." + lang) + ".png"
    fig.savefig(out / name, dpi=100, facecolor="#FFFFFF")
    plt.close(fig)


SERIF = "STIXGeneral"            # Times-like and bundled with matplotlib: matches the
                                 # methodology note (newtx) on any machine
RULE = "#222222"


def _serif(size, weight="normal", style="normal") -> dict:
    return {"family": SERIF, "size": size, "weight": weight, "style": style}


CARD_TEXT = {
    "en": dict(title="Peru: GDP growth, nowcast and forecast",
               sub="Real GDP, year-on-year % change, seasonally adjusted",
               col="%", nc="Nowcast {q}", band="{p}% band", to=" to ", gdp="GDP growth {y}",
               gap="Output gap {q}", pot="Potential growth {q}",
               note="Notes: shaded areas are the 30, 60 and 90% bands; the dot is the nowcast. "
                    "Output gap in % of potential (UC-SV model).",
               src="Sources: BCRP, INEI; NowForecasting estimates."),
    "es": dict(title="Perú: crecimiento del PBI, nowcast y pronóstico",
               sub="PBI real, variación % interanual, desestacionalizado",
               col="%", nc="Nowcast {q}", band="Banda al {p}%", to=" a ", gdp="Crecimiento del PBI {y}",
               gap="Brecha del producto {q}", pot="Crecimiento potencial {q}",
               note="Notas: las áreas sombreadas son las bandas al 30, 60 y 90%; el punto es el "
                    "nowcast. Brecha en % del potencial (modelo UC-SV).",
               src="Fuentes: BCRP, INEI; estimaciones de NowForecasting."),
}
MONTHS = {"en": "January February March April May June July August September October "
                "November December".split(),
          "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre "
                "noviembre diciembre".split()}


def _date(iso: str, lang: str, year=True) -> str:
    y, m, d = (int(v) for v in iso[:10].split("-"))
    mo = MONTHS[lang][m - 1]
    if lang == "es":
        return f"{d} de {mo}" + (f" de {y}" if year else "")
    return f"{d} {mo}" + (f" {y}" if year else "")


def write_card(out: Path, data: dict, lang: str = "en") -> Path:
    """The bulletin's share card, drawn as a working-paper figure: title and subtitle,
    the forecast chart (published GDP, the nowcast, the BVAR fan), a booktabs table of
    the four headline numbers of the site, and notes and sources underneath."""
    T = CARD_TEXT[lang]
    n = data["nowcast"]
    lvl = int(n["level"])
    dec = "," if lang == "es" else "."
    f = lambda v, k=1, sg=False: (f"{v:+.{k}f}" if sg else f"{v:.{k}f}").replace(".", dec).replace("-", "\u2212")  # noqa: E731
    W, H = 1200, 627
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    fig.patch.set_facecolor("white")
    X = lambda px: px / W                                                   # noqa: E731
    Y = lambda px: px / H                                                   # noqa: E731
    # title block
    fig.text(X(56), Y(574), T["title"], ha="left", va="baseline", color=INK, **_serif(29, "bold"))
    fig.text(X(56), Y(540), T["sub"], ha="left", va="baseline", color="#444444", **_serif(20, style="italic"))
    fig.text(X(W - 56), Y(540), _date(data["as_of"], lang), ha="right", va="baseline",
             color="#444444", **_serif(20))
    fig.add_artist(plt.Line2D([X(56), X(W - 56)], [Y(520), Y(520)], color=RULE, lw=1.1))
    # the chart
    fc = data.get("charts", {}).get("forecast")
    if fc:
        _paper_fan(fig.add_axes([X(100), Y(132), X(600), Y(360)]), fc)
    # the table: the site's four numbers
    rows = [(T["nc"].format(q=n["quarter"]), f(n["value"], 2))]
    rows.append(("    " + T["band"].format(p=lvl), f(n[f"lo{lvl}"]) + T["to"] + f(n[f"hi{lvl}"])))
    for a in (data.get("annual"), data.get("annual_next")):
        if a:
            rows.append((T["gdp"].format(y=a["year"]), f(a["value"])))
    g = (data.get("gap") or {}).get("nowcast")
    if g:
        rows.append((T["gap"].format(q=n["quarter"]), f(g["gap"]["median"], sg=True)))
        rows.append((T["pot"].format(q=n["quarter"]), f(g["potential_yoy"]["median"])))
    x0, x1, top = X(748), X(W - 56), 470
    step = 38
    fig.add_artist(plt.Line2D([x0, x1], [Y(top + 26), Y(top + 26)], color=RULE, lw=1.1))
    for i, (lab, val) in enumerate(rows):
        yy = Y(top - i * step)
        first = i == 0
        fig.text(x0, yy, lab, ha="left", va="center", color=INK,
                 **_serif(19, "bold" if first else "normal"))
        fig.text(x1, yy, val, ha="right", va="center", color=NOW["light"] if first else INK,
                 **_serif(21 if first else 19, "bold" if first else "normal"))
        if i == 1:                                                          # midrule
            fig.add_artist(plt.Line2D([x0, x1], [yy - Y(step / 2), yy - Y(step / 2)],
                                      color=RULE, lw=0.5))
    yb = Y(top - (len(rows) - 1) * step - 24)
    fig.add_artist(plt.Line2D([x0, x1], [yb, yb], color=RULE, lw=1.1))
    # notes, sources and the mark
    fig.add_artist(plt.Line2D([X(56), X(W - 56)], [Y(92), Y(92)], color=RULE, lw=0.5))
    fig.text(X(56), Y(64), T["note"], ha="left", va="baseline", color="#333333", **_serif(15))
    fig.text(X(56), Y(38), T["src"], ha="left", va="baseline", color="#333333", **_serif(15))
    ax = fig.add_axes([0, 0, 1, 1], facecolor="none")
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    symbol(ax, W - 262, 33, 22, "light")
    wordmark(ax, W - 234, 38, 15, "light")
    path = out / f"nowforecasting_card_{data['as_of']}{'' if lang == 'en' else '.' + lang}.png"
    fig.savefig(path, dpi=100, facecolor="white")
    plt.close(fig)
    return path


def _paper_fan(ax, fc: dict):
    """The site's forecast chart (charts.forecast) as a journal figure: two spines,
    inward ticks, no grid, the fan in graded red, history in ink, the nowcast in blue."""
    x = list(range(len(fc["x"])))
    reg = fc.get("region", {}).get("i")
    if reg is not None:
        ax.axvline(reg, color=INK, lw=0.8, ls=(0, (2, 3)), zorder=1)
    for b in fc["bands"]:
        for seg in b["segments"]:
            xs = [p[0] for p in seg]
            ax.fill_between(xs, [p[1] for p in seg], [p[2] for p in seg], color=FC["light"],
                            alpha={"30": 0.50, "60": 0.28, "90": 0.13}.get(b["cls"][-2:], 0.2),
                            lw=0, zorder=2)
    for ln in fc["lines"]:
        col = {"ch-line--now": NOW["light"], "ch-line--fc": FC["light"]}.get(ln["cls"], INK)
        for seg in ln["segments"]:
            ax.plot([p[0] for p in seg], [p[1] for p in seg], color=col, lw=1.8, zorder=4)
    for p in fc.get("points", []):
        ax.plot(p["i"], p["y"], "o", ms=7, color=NOW["light"], mec="white", mew=1.2, zorder=5)
    ax.axhline(0, color=INK, lw=0.5, zorder=1)
    ax.set_ylim(*fc["y"])
    ax.set_xlim(-0.3, x[-1] + 0.3)
    ticks = [i for i, q in enumerate(fc["x"]) if q.endswith("Q1")]
    ax.set_xticks(ticks, [fc["x"][i][:4] for i in ticks])
    for k in ("top", "right"):
        ax.spines[k].set_visible(False)
    for k in ("left", "bottom"):
        ax.spines[k].set_linewidth(0.8)
        ax.spines[k].set_color(INK)
    ax.tick_params(direction="in", length=4, width=0.8, colors=INK, labelsize=16)
    for lab in ax.get_xticklabels() + ax.get_yticklabels():
        lab.set_family(SERIF)
    ax.set_facecolor("white")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True, type=Path)
    a = ap.parse_args(argv)
    out = a.site / "static" / "images" / "brand"
    out.mkdir(parents=True, exist_ok=True)
    write_symbol(out)
    for th in ("light", "dark"):
        write_logo(out, th)
    write_banner(out)
    for lang in ("en", "es"):
        write_og(out, lang)
    for lang, name in (("en", "peru.json"), ("es", "peru.es.json")):
        f = a.site / "data" / "nowcast" / name
        if f.exists():
            print("  card", write_card(out, json.loads(f.read_text()), lang).name)
    print(f"[brand] -> {out}")


if __name__ == "__main__":
    main()
