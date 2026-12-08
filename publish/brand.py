"""NowForecasting identity: the symbol, the wordmark and the social-media images.

    python -m publish.brand --site <path to the Hugo repo>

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
* ``nowforecasting_linkedin_page_cover.es.png`` / ``.png`` (4200 x 700, the cover of a
  LinkedIn Page; made with ``--cover``), ``nowforecasting_linkedin_banner.png`` (1584 x 396, the cover of a
  personal profile) and ``nowforecasting_og.png``
  / ``.es.png`` (1200 x 627, the default share image; the mark sits in the central
  square that WhatsApp crops to);
* the bulletin's share card (1200 x 627), NOT under ``brand/`` but in
  ``static/images/nowcast/cards/<as_of>.png`` (``.es.png`` in Spanish): a working-paper
  figure of the nowcast and what moved it (no forecast), from ``data/nowcast/peru.json``.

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
            "back-test errors", color="#444444", va="baseline", **_serif(18, style="italic"))
    ax.plot([x0, x1], [128, 128], color=RULE, lw=0.5)
    ax.text(x0, 96, "Updated twice a month  \u00b7  open data  \u00b7  "
            "renatovassallo.github.io/nowcast", color="#333333", va="baseline", **_serif(17))
    fig.savefig(out / "nowforecasting_linkedin_banner.png", dpi=100, facecolor="#FFFFFF")
    plt.close(fig)


COVER_WORDS = {"en": ("Nowcast", "Forecast", "Scenarios"),
               "es": ("Nowcast", "Pron\u00f3stico", "Escenarios")}


def write_page_cover(out: Path, lang: str = "es") -> Path:
    """LinkedIn PAGE cover, 4200 x 700 (the 6:1 frame LinkedIn asks for; the older
    1128 x 191 has the same shape), on the site's black band. The Page logo is the
    symbol, so the cover does not repeat it: the wordmark, one hairline across the whole
    cover (blue up to now, red after, a dot where they meet) and the three products
    under it. A Page lays its logo over the lower left and phones trim the sides, so
    the text keeps to the middle; the hairline runs behind the logo."""
    W, H = 2100, 350                                           # drawn at half size, saved at 200 dpi
    fig, ax = _canvas(W, H, INK)
    ax.text(W / 2, 226, "nowforecasting", color=PAPER, fontproperties=_font("Medium"), fontsize=40,
            va="center", ha="center")
    ax.plot([0, W / 2], [158, 158], color=NOW["dark"], lw=1.6, solid_capstyle="butt", zorder=2)
    ax.plot([W / 2, W], [158, 158], color=FC["dark"], lw=1.6, solid_capstyle="butt", zorder=2)
    ax.plot(W / 2, 158, "o", ms=8, color=NOW["dark"], mec=INK, mew=1.6, zorder=5)
    ax.text(W / 2, 96, "   \u00b7   ".join(w.upper() for w in COVER_WORDS[lang]), color="#B9B9B9",
            fontproperties=_font("Regular"), fontsize=19, va="center", ha="center")
    path = out / ("nowforecasting_linkedin_page_cover" + ("" if lang == "en" else "." + lang) + ".png")
    fig.savefig(path, dpi=200, facecolor=INK)
    plt.close(fig)
    return path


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


CARDS = Path("static/images/nowcast/cards")   # in the Hugo repo: one share card per bulletin,
                                              # generated (publish/publish_site.py commits it)
SERIF = "STIXGeneral"            # Times-like and bundled with matplotlib: matches the
                                 # methodology note (newtx) on any machine
RULE = "#222222"


def _serif(size, weight="normal", style="normal") -> dict:
    return {"family": SERIF, "size": size, "weight": weight, "style": style}


CARD_TEXT = {
    "en": dict(title="Peru: GDP nowcast for {q}",
               sub="Real GDP, year-on-year % change, seasonally adjusted",
               nc="Nowcast {q}", band="{p}% band", to=" to ", chg="Change since {d}",
               gdp="GDP growth {y}", info="Information in hand", pub="Official release",
               top="Nowcast at each reading", bottom="Change between readings, by release (pp)",
               note="Notes: top, the nowcast with its 30, 60 and 90% bands; bottom, what moved it between "
                    "readings{yn}.",
               yn="; {y}: published quarters and the nowcast",
               src="Sources: BCRP, INEI; NowForecasting estimates."),
    "es": dict(title="Perú: nowcast del PBI de {q}",
               sub="PBI real, variación % interanual, desestacionalizado",
               nc="Nowcast {q}", band="Banda al {p}%", to=" a ", chg="Cambio desde el {d}",
               gdp="Crecimiento del PBI {y}", info="Información disponible", pub="Publicación oficial",
               top="Nowcast en cada lectura", bottom="Cambio entre lecturas, por publicación (p.p.)",
               note="Notas: arriba, el nowcast con bandas al 30, 60 y 90%; abajo, qué lo movió entre "
                    "lecturas{yn}.",
               yn="; {y}: trimestres publicados y el nowcast",
               src="Fuentes: BCRP, INEI; estimaciones de NowForecasting."),
}
MONTHS = {"en": "January February March April May June July August September October "
                "November December".split(),
          "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre "
                "noviembre diciembre".split()}
# the release groups of the drivers chart, in the site's palette (assets/css/nowcast.css)
NEWS_STYLE = {"gdp_m": (INK, 1.0), "inei_flash": (NOW["light"], 1.0), "surveys": (NOW["light"], 0.4),
              "other": ("#8C8C8C", 1.0), "reest": ("#8C8C8C", 0.35)}


def _date(iso: str, lang: str, year=True, short=False) -> str:
    y, m, d = (int(v) for v in iso[:10].split("-"))
    mo = MONTHS[lang][m - 1][:3] if short else MONTHS[lang][m - 1]
    if lang == "es" and not short:
        return f"{d} de {mo}" + (f" de {y}" if year else "")
    return f"{d} {mo}" + (f" {y}" if year else "")


def card_annual(data: dict) -> dict | None:
    """The year's growth when it rests on published quarters and the nowcast only (no
    forecast quarter): what the card and the post may quote. A year that needs the
    forecast stays on the site, with its band."""
    a = data.get("annual")
    return a if a and not a.get("forecast") and a.get("published") else None


def write_card(out: Path, data: dict, lang: str = "en", name: str | None = None) -> Path:
    """The bulletin's share card, drawn as a working-paper figure. It carries the nowcast
    and what moved it, not the forecast: top, the current quarter's nowcast at each
    reading with its bands; bottom, each change between readings split by release group; right, a
    booktabs table (nowcast and band, the change, the year's growth when it needs no
    forecast, the information in hand and the release date)."""
    from datetime import date

    from matplotlib.patches import Patch
    T = CARD_TEXT[lang]
    n, c = data["nowcast"], data["change"]
    lvl = int(n["level"])
    dec = "," if lang == "es" else "."
    f = lambda v, k=1, sg=False: (f"{v:+.{k}f}" if sg else f"{v:.{k}f}").replace(".", dec).replace("-", "\u2212")  # noqa: E731
    W, H = 1200, 627
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    fig.patch.set_facecolor("white")
    X = lambda px: px / W                                                   # noqa: E731
    Y = lambda px: px / H                                                   # noqa: E731
    fig.text(X(56), Y(574), T["title"].format(q=n["quarter"]), ha="left", va="baseline", color=INK,
             **_serif(29, "bold"))
    fig.text(X(56), Y(540), T["sub"], ha="left", va="baseline", color="#444444", **_serif(20, style="italic"))
    fig.text(X(W - 56), Y(540), _date(data["as_of"], lang), ha="right", va="baseline",
             color="#444444", **_serif(20))
    fig.add_artist(plt.Line2D([X(56), X(W - 56)], [Y(520), Y(520)], color=RULE, lw=1.1))
    # the two panels share the calendar of the quarter so far
    day = lambda iso: date.fromisoformat(iso[:10]).toordinal()              # noqa: E731
    path = data["path"]
    xs = [day(r["date"]) for r in path]
    x0, x1 = xs[0] - 2, xs[-1] + 3
    top = fig.add_axes([X(100), Y(300), X(560), Y(178)])
    for k, a in (("90", 0.12), ("60", 0.24), ("30", 0.40)):
        top.fill_between(xs, [r["band"]["lo" + k] for r in path], [r["band"]["hi" + k] for r in path],
                         color=NOW["light"], alpha=a, lw=0, zorder=2)
    top.plot(xs, [r["value"] for r in path], color=NOW["light"], lw=1.8, zorder=4)
    top.plot(xs[:-1], [r["value"] for r in path[:-1]], "o", ms=4.5, color=NOW["light"], mec="white",
             mew=0.8, zorder=5)
    top.plot(xs[-1], path[-1]["value"], "o", ms=8, color=NOW["light"], mec="white", mew=1.4, zorder=6)
    lo = min(r["band"]["lo90"] for r in path)
    hi = max(r["band"]["hi90"] for r in path)
    top.set_ylim(int(lo) if lo >= 0 else int(lo) - 1, int(hi) + 1)
    top.set_xticks([])
    top.text(0.0, 1.04, T["top"], transform=top.transAxes, ha="left", va="bottom", color="#444444",
             **_serif(15, style="italic"))
    bot = fig.add_axes([X(100), Y(138), X(560), Y(122)])
    nb = data.get("charts", {}).get("news", {}).get("bars", {})
    keys = {k["key"]: k["label"] for k in nb.get("keys", [])}
    to = {m["n"]: day(m["to"]) for m in data.get("ledger", [])}
    seen, lim = [], 0.25
    for b in nb.get("bars", []):
        if b["n"] not in to:
            continue
        xb, up, dn = to[b["n"]], 0.0, 0.0
        for p in b["parts"]:
            col, al = NEWS_STYLE.get(p["key"], ("#8C8C8C", 1.0))
            v = p["v"]
            bot.bar(xb, v, bottom=up if v >= 0 else dn, width=3.2, color=col, alpha=al, lw=0, zorder=3)
            up, dn = (up + v, dn) if v >= 0 else (up, dn + v)
            if p["key"] not in seen:
                seen.append(p["key"])
        lim = max(lim, up, -dn)
        bot.plot([xb - 2.4, xb + 2.4], [b["total"]] * 2, color=INK, lw=1.4, zorder=4)
    bot.axhline(0, color=INK, lw=0.5, zorder=1)
    bot.set_ylim(-lim * 1.15, lim * 1.15)
    bot.text(0.0, 1.04, T["bottom"], transform=bot.transAxes, ha="left", va="bottom", color="#444444",
             **_serif(15, style="italic"))
    from matplotlib.ticker import FuncFormatter
    bot.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f(v, 1)))
    first = date.fromordinal(xs[0])
    ticks = [date(first.year + (first.month + k - 1) // 12, (first.month + k - 1) % 12 + 1, 1).toordinal()
             for k in range(1, 5)]
    ticks = [t for t in ticks if x0 <= t <= x1]
    bot.set_xticks(ticks, [_date(date.fromordinal(t).isoformat(), lang, year=False, short=True) for t in ticks])
    for ax in (top, bot):
        ax.set_xlim(x0, x1)
        for k in ("top", "right"):
            ax.spines[k].set_visible(False)
        for k in ("left", "bottom"):
            ax.spines[k].set_linewidth(0.8)
            ax.spines[k].set_color(INK)
        ax.tick_params(direction="in", length=4, width=0.8, colors=INK, labelsize=14)
        for lab in ax.get_xticklabels() + ax.get_yticklabels():
            lab.set_family(SERIF)
        ax.set_facecolor("white")
    # the table
    rows = [(T["nc"].format(q=n["quarter"]), f(n["value"], 2)),
            ("    " + T["band"].format(p=lvl), f(n[f"lo{lvl}"]) + T["to"] + f(n[f"hi{lvl}"])),
            (T["chg"].format(d=_date(c["from"], lang, year=False, short=True)),
             f(c["delta"] or 0.0, 2, sg=True))]
    an = card_annual(data)
    if an:
        rows.append((T["gdp"].format(y=an["year"]), f(an["value"])))
    rows.append((T["info"], f"{round(100 * n['information_index'])}%"))
    rows.append((T["pub"], "~" + _date(n["publication_date"], lang, short=True)))
    tx0, tx1, ty = X(812), X(W - 56), 470
    step = 38
    fig.add_artist(plt.Line2D([tx0, tx1], [Y(ty + 26), Y(ty + 26)], color=RULE, lw=1.1))
    for i, (lab, val) in enumerate(rows):
        yy = Y(ty - i * step)
        head = i == 0
        fig.text(tx0, yy, lab, ha="left", va="center", color=INK, **_serif(18, "bold" if head else "normal"))
        fig.text(tx1, yy, val, ha="right", va="center", color=NOW["light"] if head else INK,
                 **_serif(21 if head else 18, "bold" if head else "normal"))
        if i == 1:
            fig.add_artist(plt.Line2D([tx0, tx1], [yy - Y(step / 2), yy - Y(step / 2)],
                                      color=RULE, lw=0.5))
    yb = Y(ty - (len(rows) - 1) * step - 24)
    fig.add_artist(plt.Line2D([tx0, tx1], [yb, yb], color=RULE, lw=1.1))
    order = [k for k in NEWS_STYLE if k in seen]                            # the bars' key, under the table
    if order:
        fig.legend(handles=[Patch(facecolor=NEWS_STYLE[k][0], alpha=NEWS_STYLE[k][1], lw=0,
                                  label=keys.get(k, k)) for k in order],
                   loc="upper left", bbox_to_anchor=(tx0, Y(246)), frameon=False, handlelength=0.9,
                   handleheight=0.9, labelspacing=0.3, borderaxespad=0.0, borderpad=0.0,
                   prop={"family": SERIF, "size": 14})
    # notes, sources and the mark
    fig.add_artist(plt.Line2D([X(56), X(W - 56)], [Y(92), Y(92)], color=RULE, lw=0.5))
    fig.text(X(56), Y(64), T["note"].format(yn=T["yn"].format(y=an["year"]) if an else ""),
             ha="left", va="baseline", color="#333333", **_serif(14))
    fig.text(X(56), Y(38), T["src"], ha="left", va="baseline", color="#333333", **_serif(14))
    over = fig.add_axes([0, 0, 1, 1], facecolor="none")
    over.set_xlim(0, W)
    over.set_ylim(0, H)
    over.axis("off")
    symbol(over, W - 262, 33, 22, "light")
    wordmark(over, W - 234, 38, 15, "light")
    path_out = out / (name or f"{data['as_of']}{'' if lang == 'en' else '.' + lang}.png")
    fig.savefig(path_out, dpi=100, facecolor="white")
    plt.close(fig)
    return path_out


# --------------------------------------------------------------- "Cómo leerlo"
EXPL_SERIES = {"en": "How to read it", "es": "C\u00f3mo leerlo"}
EXPL_SRC = {"en": "Sources: BCRP, INEI; NowForecasting estimates.",
            "es": "Fuentes: BCRP, INEI; estimaciones de NowForecasting."}


def _wrap(text: str, width: int) -> list[str]:
    import textwrap
    return textwrap.wrap(text, width=width, break_long_words=False)


def explainer(out: Path, name: str, n: int, title: str, chart_title: str, draw, points: list[str],
              note: str, lang: str = "es") -> Path:
    """One "How to read it" piece, 1080 x 1350 (4:5, the tall feed image), in the same
    working-paper style as the bulletin card: series and number, the question as a
    title, ONE chart drawn by ``draw(ax)``, up to three numbered readings, a note, the
    sources and the mark. One idea per piece."""
    W, H = 1080, 1350
    M = 64
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
    fig.patch.set_facecolor("white")
    X = lambda px: px / W                                                   # noqa: E731
    Y = lambda px: px / H                                                   # noqa: E731
    rule = lambda y, lw: fig.add_artist(plt.Line2D([X(M), X(W - M)], [Y(y), Y(y)], color=RULE, lw=lw))  # noqa: E731
    fig.text(X(M), Y(1268), f"{EXPL_SERIES[lang]}  \u00b7  {n}", ha="left", va="baseline",
             color="#444444", **_serif(23, style="italic"))
    lines = _wrap(title, 34)
    y = 1198
    for ln in lines:
        fig.text(X(M), Y(y), ln, ha="left", va="baseline", color=INK, **_serif(40, "bold"))
        y -= 56
    y += 56 - 34
    rule(y, 1.1)
    fig.text(X(M), Y(y - 44), chart_title, ha="left", va="baseline", color="#444444",
             **_serif(21, style="italic"))
    top = y - 70
    wrap = 62
    text_h = sum(len(_wrap(t, wrap)) * 37 for t in points) + 22 * (len(points) - 1)
    text_top = 92 + 44 + text_h                                # first baseline sits 37 below this
    bottom = text_top + 96                                     # room for the x label
    ax = fig.add_axes([X(118), Y(bottom), X(W - 118 - M), Y(top - bottom)])
    draw(ax)
    for k in ("top", "right"):
        ax.spines[k].set_visible(False)
    for k in ("left", "bottom"):
        ax.spines[k].set_linewidth(0.8)
        ax.spines[k].set_color(INK)
    ax.tick_params(direction="in", length=4, width=0.8, colors=INK, labelsize=17)
    for lab in ax.get_xticklabels() + ax.get_yticklabels():
        lab.set_family(SERIF)
    ax.set_facecolor("white")
    # the readings
    y = text_top - 37
    for i, t in enumerate(points, 1):
        fig.text(X(M), Y(y), f"{i}.", ha="left", va="baseline", color=NOW["light"], **_serif(25, "bold"))
        for ln in _wrap(t, wrap):
            fig.text(X(M + 40), Y(y), ln, ha="left", va="baseline", color=INK, **_serif(25))
            y -= 37
        y -= 22
    # note, sources and the mark
    rule(92, 0.5)
    fig.text(X(M), Y(64), note, ha="left", va="baseline", color="#333333", **_serif(15))
    fig.text(X(M), Y(38), EXPL_SRC[lang], ha="left", va="baseline", color="#333333", **_serif(15))
    over = fig.add_axes([0, 0, 1, 1], facecolor="none")
    over.set_xlim(0, W)
    over.set_ylim(0, H)
    over.axis("off")
    symbol(over, W - M - 206, 33, 22, "light")
    wordmark(over, W - M - 178, 38, 15, "light")
    out = out / name
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"imagen.{lang}.png"
    fig.savefig(path, dpi=100, facecolor="white")
    plt.close(fig)
    return path


def explainer_band(out: Path, data: dict, lang: str = "es") -> Path:
    """No. 1: what a 60% band means, shown on the last finished cycle (``previous``):
    the nowcast and its bands reading by reading, and the official figure they were
    aiming at. ``previous.path`` is RECONSTRUCTED, not the figures published on each
    date (those are in ``record``), and the piece says so."""
    p = data["previous"]
    q, o = p["quarter"], p["outcome"]
    path = p["path"]
    dec = "," if lang == "es" else "."
    f = lambda v, k=2: f"{v:.{k}f}".replace(".", dec)                       # noqa: E731
    xs = [r["days_to_publication"] for r in path]
    inside = sum(r["band"]["lo60"] <= o <= r["band"]["hi60"] for r in path)
    inside90 = sum(r["band"]["lo90"] <= o <= r["band"]["hi90"] for r in path)
    last = path[-1]["band"]

    def draw(ax):
        for k, a in (("90", 0.12), ("60", 0.24), ("30", 0.40)):
            ax.fill_between(xs, [r["band"]["lo" + k] for r in path], [r["band"]["hi" + k] for r in path],
                            color=NOW["light"], alpha=a, lw=0, zorder=2)
        ax.plot(xs, [r["value"] for r in path], color=NOW["light"], lw=2.0, marker="o", ms=5,
                mec="white", mew=0.8, zorder=4)
        ax.plot([xs[0], 0], [o, o], color=INK, lw=0.9, ls=(0, (2, 3)), zorder=3)
        ax.plot(0, o, "o", ms=9, color=INK, mec="white", mew=1.2, zorder=6, clip_on=False)
        from matplotlib.lines import Line2D
        from matplotlib.patches import Patch
        word = {"es": "Banda al {k}%", "en": "{k}% band"}[lang]
        keys = [Line2D([], [], color=NOW["light"], lw=2.0, marker="o", ms=5, mec="white", mew=0.8,
                       label="Nowcast")]
        keys += [Patch(facecolor=NOW["light"], alpha=a, lw=0, label=word.format(k=k))
                 for k, a in (("30", 0.76), ("60", 0.36), ("90", 0.12))]
        ax.legend(handles=keys, loc="upper right", frameon=False, borderaxespad=0.2,
                  handlelength=1.6, labelspacing=0.35, prop={"family": SERIF, "size": 16})
        lab = {"es": f"Dato oficial: {f(o)}", "en": f"Official figure: {f(o)}"}[lang]
        ax.text(-3, o - 0.16, lab, ha="right", va="top", color=INK, **_serif(17, "bold"))
        ax.set_xlim(xs[0] - 2, 4)
        ticks = [t for t in (-120, -90, -60, -30, 0) if t >= xs[0]]
        ax.set_xticks(ticks, [str(-t) for t in ticks])
        ax.set_xlabel({"es": "D\u00edas para la publicaci\u00f3n del PBI", "en": "Days to the GDP release"}[lang],
                      family=SERIF, size=17, labelpad=8)
        lo = min(r["band"]["lo90"] for r in path)
        hi = max(r["band"]["hi90"] for r in path)
        ax.set_ylim(int(lo) if lo > 0 else int(lo) - 1, int(hi) + 1)

    T = {"es": dict(
            title="\u00bfQu\u00e9 significa una banda al 60%?",
            chart=f"Nowcast del PBI de {q}, lecturas reconstruidas; variaci\u00f3n % interanual",
            points=[
                "Es el rango donde esperamos el dato oficial unas 6 de cada 10 veces. "
                "Las otras 4, el dato cae fuera: la banda no es una garant\u00eda.",
                "Se estrecha a medida que llegan los datos del trimestre.",
                f"En {q} el dato oficial fue {f(o)}%. Qued\u00f3 dentro de la banda al 60% en "
                f"{inside} de {len(path)} lecturas reconstruidas y dentro de la del 90% en {inside90} de {len(path)}. "
                f"En la \u00faltima qued\u00f3 apenas fuera ({f(last['lo60'])} a {f(last['hi60'])}).",
            ],
            note="Notas: lecturas reconstruidas, no las publicadas en su fecha. Bandas al 30, 60 y 90%; punto: dato publicado."),
         "en": dict(
            title="What does a 60% band mean?",
            chart=f"Nowcast of {q} GDP, reconstructed readings; year-on-year % change",
            points=[
                "It is the range where we expect the official figure about 6 times in 10. "
                "The other 4, the figure falls outside: the band is not a guarantee.",
                "It narrows as the quarter's data arrive.",
                f"In {q} the official figure was {f(o)}%. It fell inside the 60% band in "
                f"{inside} of {len(path)} reconstructed readings and inside the 90% band in {inside90} of {len(path)}. "
                f"In the last one it fell just outside ({f(last['lo60'])} to {f(last['hi60'])}).",
            ],
            note="Notes: reconstructed readings, not those published at the time. 30, 60 and 90% bands; dot: published figure.")}[lang]
    return explainer(out, "01_banda", 1, T["title"], T["chart"], draw,
                     T["points"], T["note"], lang)


EXPLAINERS = {"band": explainer_band}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True, type=Path)
    ap.add_argument("--explainer", choices=sorted(EXPLAINERS),
                    help='write one "How to read it" piece (both languages) and stop; a piece is '
                         "dated by the data it shows, so it is made once, on request")
    ap.add_argument("--cover", action="store_true",
                    help="write the LinkedIn Page cover (both languages) and stop")
    ap.add_argument("--social", type=Path, default=Path("output/social/leer"),
                    help="where the explainers go, one folder each (default: output/social/leer)")
    a = ap.parse_args(argv)
    if a.explainer or a.cover:
        data = {lang: json.loads((a.site / "data" / "nowcast" / name).read_text())
                for lang, name in (("en", "peru.json"), ("es", "peru.es.json"))}
        if a.explainer:
            a.social.mkdir(parents=True, exist_ok=True)
            for lang in ("es", "en"):
                print("  explainer", EXPLAINERS[a.explainer](a.social, data[lang], lang))
        if a.cover:
            brand = a.site / "static" / "images" / "brand"
            for lang in ("es", "en"):
                print("  cover", write_page_cover(brand, lang))
        return
    out = a.site / "static" / "images" / "brand"
    out.mkdir(parents=True, exist_ok=True)
    write_symbol(out)
    for th in ("light", "dark"):
        write_logo(out, th)
    write_banner(out)
    for lang in ("en", "es"):
        write_og(out, lang)
    cards = a.site / CARDS
    cards.mkdir(parents=True, exist_ok=True)
    for lang, name in (("en", "peru.json"), ("es", "peru.es.json")):
        f = a.site / "data" / "nowcast" / name
        if f.exists():
            print("  card", write_card(cards, json.loads(f.read_text()), lang).relative_to(a.site))
    print(f"[brand] -> {out}")


if __name__ == "__main__":
    main()
