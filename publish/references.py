"""Reference projections of Peru's annual GDP growth, beside NowForecasting's own.

The page key ``references`` (data/nowcast/peru(.lang).json): a list of
``{source, document, published, year, value, url, stale}``, sources in a FIXED order
(BCRP Inflation Report, MEF, BCRP expectations survey consensus, IMF WEO), never
sorted by value; ``year`` is one of the page's two annual years; ``source`` and
``document`` are translated; ``value`` in %, decimal point; ``url`` absolute.

Where the numbers come from:
* BCRP, MEF and the EEM consensus: ``input/references/peru_annual.csv``, typed by
  hand when a document comes out (about six times a year for BCRP and MEF), one row
  per document and year, with the document's URL and the date its successor is due
  (``next_due``). Checked on read (range, dates, URL, one value per document and year).
* IMF: the WEO vintages the China block already downloads
  (``input/imf/weo_vintages.parquet``, ``PER`` / ``NGDP_RPCH``). The ``*-live`` round
  is dated by its download, so it is mapped to the WEO edition in force on that day
  through ``WEO_EDITIONS`` (verified publication dates); an edition missing there
  leaves the IMF row out with a warning rather than guess its date.

``stale``: the source has published, or by its calendar should have published, a
newer document than the one shown (the edition's as-of date is past ``next_due``). A
stale reference keeps its row; the site marks its date. Nothing here blocks an
edition: a reference is context, never the product.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
CSV = REPO / "input" / "references" / "peru_annual.csv"
WEO = REPO / "input" / "imf" / "weo_vintages.parquet"

ORDER = ("bcrp_ri", "mef", "eem", "weo")
SOURCE = {
    "en": {"bcrp_ri": "BCRP", "mef": "MEF", "eem": "EEM consensus (BCRP)", "weo": "IMF"},
    "es": {"bcrp_ri": "BCRP", "mef": "MEF", "eem": "Consenso EEM (BCRP)", "weo": "FMI"},
}
COLS = ("source", "published", "year", "value", "url", "document_en", "document_es", "next_due")

# WEO editions (round -> publication date, URL), each verified on imf.org. A live
# round maps to the latest edition published on or before its download date.
WEO_EDITIONS: dict[str, tuple[str, str]] = {
    "2026-10": ("2026-10-13", "https://www.imf.org/en/publications/weo/issues/2026/10/13/"
                              "world-economic-outlook-october-2026"),
}
WEO_DOC = {"en": "World Economic Outlook, {month} {y}",
           "es": "Perspectivas de la economía mundial, {month} {y}"}
MONTH = {"en": {4: "April", 10: "October"}, "es": {4: "abril", 10: "octubre"}}


def _warn(msg: str) -> None:
    print(f"  [warn] references: {msg}")


def read_csv(path: Path = CSV) -> pd.DataFrame:
    """The hand-typed references, validated: a bad row stops the export (a typo must
    not reach the page), a missing file only warns."""
    if not Path(path).exists():
        _warn(f"{path} absent: no BCRP, MEF or EEM rows")
        return pd.DataFrame(columns=COLS)
    df = pd.read_csv(path, dtype={"source": str, "url": str})
    miss = [c for c in COLS if c not in df.columns]
    if miss:
        raise SystemExit(f"{path}: missing columns {miss}")
    df["published"] = pd.to_datetime(df["published"]).dt.date
    df["next_due"] = pd.to_datetime(df["next_due"]).dt.date
    bad = []
    for r in df.itertuples():
        if r.source not in ORDER or r.source == "weo":
            bad.append(f"row {r.Index}: source {r.source!r}")
        if not -15.0 <= float(r.value) <= 15.0:
            bad.append(f"row {r.Index}: value {r.value} outside [-15, 15]")
        if not str(r.url).startswith("https://"):
            bad.append(f"row {r.Index}: url not absolute https")
        if r.next_due <= r.published:
            bad.append(f"row {r.Index}: next_due before published")
        if not str(r.document_en).strip() or not str(r.document_es).strip():
            bad.append(f"row {r.Index}: document name missing")
    dup = df.duplicated(["source", "published", "year"], keep=False)
    bad += [f"row {i}: duplicate source/published/year" for i in df.index[dup]]
    if bad:
        raise SystemExit(f"{path}:\n  " + "\n  ".join(bad))
    return df


def weo_edition(rnd: str, release: dt.date) -> str:
    """The WEO edition key (YYYY-04 / YYYY-10) a round stands for. A live round is the
    edition of its download's half-year, unless it was downloaded before that edition's
    verified publication day (then the previous one)."""
    if not rnd.endswith("-live"):
        return rnd
    y, m = release.year, release.month
    key = f"{y}-10" if m >= 10 else f"{y}-04" if m >= 4 else f"{y - 1}-10"
    if key in WEO_EDITIONS and release < dt.date.fromisoformat(WEO_EDITIONS[key][0]):
        key = f"{y}-04" if key.endswith("-10") else f"{y - 1}-10"
    return key


def weo_rows(as_of: dt.date, years: tuple[int, ...], path: Path = WEO) -> list[dict]:
    """The IMF row: the latest WEO round with Peru's GDP, as known on ``as_of``."""
    if not Path(path).exists():
        _warn(f"{path} absent: no IMF row")
        return []
    w = pd.read_parquet(path)
    w = w[(w["iso"] == "PER") & (w["subject"] == "NGDP_RPCH") & w["year"].isin(years)]
    if w.empty:
        return []
    # each round's edition; the latest edition published (verified date) by as_of
    eds = {r: weo_edition(r, pd.Timestamp(d).date())
           for r, d in w.groupby("round")["release_date"].first().items()}
    known = {r: k for r, k in eds.items()
             if k in WEO_EDITIONS and dt.date.fromisoformat(WEO_EDITIONS[k][0]) <= as_of}
    newer = sorted(k for k in eds.values() if k not in WEO_EDITIONS
                   and (not known or k > max(known.values())))
    if newer:
        _warn(f"WEO edition {newer[-1]} is in the cache but its publication date is not "
              "verified in publish/references.py:WEO_EDITIONS")
    if not known:
        _warn("no verified WEO edition published by this date: no IMF row")
        return []
    key = max(known.values())
    last = max(r for r, k in known.items() if k == key)
    w = w[w["round"] == last]
    pub, url = WEO_EDITIONS[key]
    y, m = int(key[:4]), int(key[5:])
    due = dt.date(y, 10, 31) if m == 4 else dt.date(y + 1, 4, 30)   # the next edition, by then
    return [{"source": "weo", "published": dt.date.fromisoformat(pub), "year": int(r.year),
             "value": float(r.value), "url": url, "next_due": due,
             "document": {lang: WEO_DOC[lang].format(month=MONTH[lang][m], y=y)
                          for lang in ("en", "es")}}
            for r in w.itertuples()]


def build(as_of: str, years: tuple[int, ...], langs: tuple[str, ...],
          csv_path: Path = CSV, weo_path: Path = WEO) -> dict[str, list[dict]]:
    """``{lang: references}`` for an edition: per source, its latest document published
    on or before ``as_of``, the rows of the page's years only."""
    day = dt.date.fromisoformat(as_of)
    df = read_csv(csv_path)
    rows = [{"source": r.source, "published": r.published, "year": int(r.year),
             "value": float(r.value), "url": r.url, "next_due": r.next_due,
             "document": {"en": r.document_en, "es": r.document_es}}
            for r in df.itertuples() if r.published <= day]
    rows += weo_rows(day, years, weo_path)
    out: dict[str, list[dict]] = {lang: [] for lang in langs}
    for src in ORDER:
        mine = [r for r in rows if r["source"] == src]
        if not mine:
            continue
        latest = max(r["published"] for r in mine)
        for r in sorted((r for r in mine if r["published"] == latest and r["year"] in years),
                        key=lambda r: r["year"]):
            for lang in langs:
                out[lang].append({"source": SOURCE[lang][src], "document": r["document"][lang],
                                  "published": str(r["published"]), "year": r["year"],
                                  "value": round(r["value"], 2), "url": r["url"],
                                  "stale": bool(day > r["next_due"])})
    return out
