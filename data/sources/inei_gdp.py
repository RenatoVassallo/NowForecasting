"""Monthly GDP from INEI's own bulletin, days before BCRPData carries it.

INEI publishes "Producción Nacional" on the 15th of month m+2 (45 or 46 days after
the month); the BCRP loads the same figures about five days later. The panel keeps
the BCRP series: this module FILLS ONLY the months they lack (the rule of
``bcrp.provisional_fill``), and the BCRP's value replaces the fill when it arrives.

What is read from the PDF: the year-on-year rates of the total, agriculture,
fishing, mining and hydrocarbons, and primary manufacturing. What is computed, with
the BCRP's own levels twelve months earlier (2007 = 100)::

    total_t   = total_{t-12} (1 + g/100)
    primary_t = sum_i w_i x_{i,t-12} (1 + g_i/100)        (w: BCRP, fixed, 2007)
    nonprim_t = (total_t - W primary_t) / (1 - W)

The two identities hold in the BCRP series with no error since 2008. INEI prints two
decimals, so a filled level is off by at most 0.005% from rounding.

A bulletin is accepted only if its table names the month asked for and its printed
contributions agree with the rates read (``_check``). Otherwise ``SourceError``: the
caller leaves the month missing and the preflight decides.
"""

from __future__ import annotations

import html
import re
import subprocess
import time
import urllib.request
from pathlib import Path

import pandas as pd

from .base import SourceError

ROOT = Path(__file__).resolve().parents[2]
STORE = ROOT / "input" / "inei" / "gdp"                 # PDFs + rates.csv
BASE = "https://www.inei.gob.pe"
LIST = BASE + "/biblioteca-virtual/boletines/produccion-nacional/{page}/"
_UA = {"User-Agent": "Mozilla/5.0"}

TOTAL, PRIMARY, NONPRIMARY = "PN01770AM", "PN01771AM", "PN01772AM"
PRIMARY_WEIGHT = 0.25394                                # primary in total GDP, 2007
# rate -> (BCRP level series, weight inside primary GDP)
SECTORS = {"agro": ("PN01755AM", 0.23495), "fishing": ("PN01758AM", 0.02912),
           "mining": ("PN01759AM", 0.56529), "primary_manuf": ("PN01763AM", 0.17064)}
RATES = ["total", *SECTORS]
RETRY_WAITS = (0, 5, 15)
COLS = ["period", *RATES, "published", "url"]

MONTHS = ("enero febrero marzo abril mayo junio julio agosto setiembre octubre "
          "noviembre diciembre").split()
_NUM = r"(-?\s?\d+,\d+)"


def _f(s: str) -> float:
    return float(s.replace(" ", "").replace(",", "."))


def _get(url: str, timeout: int = 90) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=timeout) as r:
        return r.read()


def list_bulletins(page: int = 1, text: str | None = None) -> pd.DataFrame:
    """INEI's list of bulletins: publication date, data month, url (newest first)."""
    text = _get(LIST.format(page=page)).decode("utf-8", "replace") if text is None else text
    rows = []
    for rel, day in re.findall(r'<tr[^>]*\brel="([^"]+\.pdf)"[^>]*>\s*<td[^>]*>\s*'
                               r"(\d\d/\d\d/\d{4})", text, re.S):
        d = pd.to_datetime(day, format="%d/%m/%Y")
        rows.append({"published": d, "period": str(d.to_period("M") - 2),
                     "url": BASE + html.unescape(rel)})
    return pd.DataFrame(rows, columns=["published", "period", "url"])


def parse_text(text: str, period: str) -> dict:
    """The rates of ``period`` (YYYY-MM) from the bulletin's text (pdftotext -layout)."""
    p = pd.Period(period, freq="M")
    month = MONTHS[p.month - 1].replace("setiembre", "se(?:p)?tiembre")
    head = re.search(rf"Evolución del Índice Mensual de la Producción Nacional:\s*{month}\s+{p.year}",
                     text, re.I)
    if not head:
        raise SourceError(f"INEI GDP bulletin: its first table is not for {period}")
    table = text[head.start():head.start() + 9000]

    def rate(block: str, label: str) -> float:          # label, weight, month's rate
        m = re.search(label + r"(?:\s\d/)?\s+" + _NUM + r"\s+" + _NUM, block)
        if not m:
            raise SourceError(f"INEI GDP bulletin {period}: row {label!r} not found")
        return _f(m.group(2))

    out = {"total": rate(table, "Economía Total"), "agro": rate(table, "Agropecuario"),
           "fishing": rate(table, "Pesca"), "mining": rate(table, "Minería e Hidrocarburos"),
           "primary_manuf": rate(text, "Sector Fabril Primario")}
    out["_manuf"] = rate(table, "Manufactura")
    out["_nonprimary_manuf"] = rate(text, "Sector Fabril No Primario")

    # the month's contribution chart, the one marked "Variación Mensual" (December's
    # bulletin prints the year's chart too; the mark sits among the bars)
    charts = []
    for m in re.finditer(r"Variación Mensu", text):
        block, c = text[max(0, m.start() - 5000):m.start() + 3000], {}
        for k, label in (("agro", "Agropecuario"), ("fishing", "Pesca"),
                         ("mining", "Minería e Hidrocarburos")):
            hits = [h for h in re.finditer(rf"^\s*{label}\s+{_NUM}(?=\s*$|\s{{4,}}\D)", block, re.M)]
            if hits:
                near = min(hits, key=lambda h: abs(h.start() - min(5000, m.start())))
                c[k] = _f(near.group(1))
        if len(c) == 3:
            charts.append(c)
    if not charts:
        raise SourceError(f"INEI GDP bulletin {period}: the month's contribution chart was not found")
    out["_charts"] = charts
    return out


def _check(period: str, r: dict, lag: pd.Series) -> None:
    """The rates must reproduce the contributions INEI prints, and manufacturing must
    lie between its two parts (``lag``: BCRP levels twelve months earlier)."""
    c = {k: PRIMARY_WEIGHT * SECTORS[k][1] * lag[SECTORS[k][0]] / lag[TOTAL] * r[k]
         for k in ("agro", "fishing", "mining")}
    if not any(all(abs(c[k] - ch[k]) <= 0.035 for k in c) for ch in r["_charts"]):
        raise SourceError(f"INEI GDP bulletin {period}: the rates read imply contributions "
                          f"{ {k: round(v, 2) for k, v in c.items()} }, the bulletin prints {r['_charts']}")
    lo, hi = sorted((r["primary_manuf"], r["_nonprimary_manuf"]))
    if not lo - 0.02 <= r["_manuf"] <= hi + 0.02:
        raise SourceError(f"INEI GDP bulletin {period}: manufacturing {r['_manuf']} outside its "
                          f"parts ({lo}, {hi})")


def levels(rates: dict | pd.Series, lag: pd.Series) -> dict[str, float]:
    """BCRP-concept levels of total, primary and non-primary GDP from INEI's rates."""
    total = lag[TOTAL] * (1 + rates["total"] / 100)
    prim = sum(w * lag[c] * (1 + rates[k] / 100) for k, (c, w) in SECTORS.items())
    return {TOTAL: total, PRIMARY: prim,
            NONPRIMARY: (total - PRIMARY_WEIGHT * prim) / (1 - PRIMARY_WEIGHT)}


def read_pdf(path: Path) -> str:
    return subprocess.run(["pdftotext", "-layout", str(path), "-"], check=True,
                          capture_output=True, timeout=120).stdout.decode("utf-8", "replace")


def sector_lags(period: str) -> pd.Series:
    """BCRP levels of the same month a year earlier, for the identity."""
    from .bcrp import fetch

    codes = [TOTAL, *[c for c, _ in SECTORS.values()]]
    t = pd.Period(period, freq="M") - 12
    w = fetch(series=codes, frequency="M", start=f"{t.year}-{t.month}",
              end=t.to_timestamp(how="end"))
    w.index = pd.PeriodIndex(pd.DatetimeIndex(w.index), freq="M")
    if t not in w.index or w.loc[t, codes].isna().any():
        raise SourceError(f"BCRP lacks a level of {t} needed for INEI's {period}")
    return w.loc[t, codes].astype(float)


def fill_rows(missing: list[str], *, bulletins: pd.DataFrame | None = None) -> list[dict]:
    """Provisional rows (the columns of ``bcrp.read_provisional``) for the ``missing``
    months INEI has published. [] when it has published none of them."""
    b = list_bulletins() if bulletins is None else bulletins
    out = []
    for period in missing:
        hit = b[b.period == period]
        if hit.empty:
            continue
        pub, url = hit.iloc[0].published, hit.iloc[0].url
        STORE.mkdir(parents=True, exist_ok=True)
        pdf = STORE / f"{period}.pdf"
        raw = _get(url)
        if not raw.startswith(b"%PDF"):
            raise SourceError(f"INEI GDP bulletin {period}: {url} is not a PDF")
        pdf.write_bytes(raw)
        r, lag = parse_text(read_pdf(pdf), period), sector_lags(period)
        _check(period, r, lag)
        _store(period, r, pub, url)
        out += [{"code": c, "period": period, "value": v, "source": "INEI Producción Nacional",
                 "url": url, "published": str(pub.date())} for c, v in levels(r, lag).items()]
    return out


def _store(period: str, r: dict, pub, url: str) -> None:
    """First-release rates, kept: the vintages the BCRP series overwrite."""
    f = STORE / "rates.csv"
    old = pd.read_csv(f, dtype={"period": str}) if f.exists() else pd.DataFrame(columns=COLS)
    if period in set(old.period):
        return
    row = {"period": period, **{k: r[k] for k in RATES}, "published": str(pub.date()), "url": url}
    new = pd.DataFrame([row], columns=COLS)
    (new if old.empty else pd.concat([old, new])).sort_values("period").to_csv(f, index=False)


def fill(monthly: pd.DataFrame, code_to_var: dict[str, str]) -> tuple[pd.DataFrame, list[dict]]:
    """``monthly`` (raw BCRP levels, month starts) with the GDP months INEI has published
    and the BCRP has not; and the list of cells filled (same record as
    ``bcrp.provisional_fill``). A failure is printed and leaves the month missing: the
    run then has what the BCRP has, and the preflight judges whether that is enough."""
    names = {c: code_to_var[c] for c in (TOTAL, PRIMARY, NONPRIMARY) if code_to_var.get(c) in monthly}
    if len(names) < 3:
        return monthly, []
    var = names[TOTAL]
    last = pd.Period(monthly[var].dropna().index.max(), freq="M")
    rows = None
    for wait in RETRY_WAITS:                        # both portals fail now and then
        time.sleep(wait)
        try:
            b = list_bulletins()
            missing = sorted(p for p in b.period if pd.Period(p, freq="M") > last)
            rows = fill_rows(missing, bulletins=b)
            break
        except Exception as exc:                               # noqa: BLE001
            problem = f"{type(exc).__name__}: {exc}"
            if isinstance(exc, SourceError) and "INEI GDP bulletin" in str(exc):
                break                               # a bulletin refused stays refused
    if rows is None:
        print(f"    [inei_gdp] WARNING: INEI's GDP bulletin not used ({problem}); "
              f"monthly GDP ends at {last}, as on BCRPData", flush=True)
        return monthly, []
    out, applied = monthly.copy(), []
    for r in rows:
        ix = pd.Period(r["period"], freq="M").to_timestamp()
        if ix not in out.index:
            out = out.reindex(out.index.union([ix]))
        if pd.isna(out.at[ix, names[r["code"]]]):
            out.at[ix, names[r["code"]]] = r["value"]
            applied.append({**r, "variable": names[r["code"]]})
    return out, applied
