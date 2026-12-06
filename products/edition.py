"""Checks that a website edition is complete and coherent, before and after it ships.

    python -m products.edition --site <hugo repo> [--as-of YYYY-MM-DD] [--live]

An edition is everything one export writes for one as-of date: the page data per
language, the public downloads, the scenario payload, the bulletins and their share
cards. ``check_local`` reads the Hugo checkout and returns every problem found (an
empty list means the edition is publishable); ``products.publish_site`` runs it
before committing and stops, restoring the previous edition, on any problem.
``check_live`` fetches the public URLs after the site is promoted to ``main``.

What is checked, and why:
* every file carries the same as-of date and run id: a piece the export skipped
  would otherwise leave last edition's file next to this edition's numbers;
* English and Spanish show the same headline numbers (the translation is of text);
* the public forecast CSV starts at the page's nowcast, so a download never
  contradicts the page;
* the bulletin pair and its two share cards exist and quote the same run.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import urllib.request
from pathlib import Path

from products.site_export import (LANGS, OPEN, PUBLIC_FILE, SITE_URL, bulletin_name,
                                  data_name)

HEADLINE = ("value", "lo30", "hi30", "lo60", "hi60", "lo90", "hi90")


def _front_matter(path: Path) -> dict:
    text = path.read_text()
    parts = text.split("---\n")
    return json.loads(parts[1]) if len(parts) > 2 else {}


def _close(a, b, tol=0.006) -> bool:
    try:
        return math.isclose(float(a), float(b), abs_tol=tol)
    except (TypeError, ValueError):
        return False


def check_local(site: Path, as_of: str | None = None, run_id: str | None = None,
                newer_than: float | None = None) -> list[str]:
    """Every problem with the edition in the checkout (empty: publishable).

    ``as_of``/``run_id`` default to the English page data; ``newer_than`` (a POSIX
    time) also requires the open-data files to have been written after it, for the
    files whose content carries no date."""
    site = Path(site)
    bad: list[str] = []
    datas = {}
    for lang in LANGS:
        p = site / "data" / "nowcast" / data_name(lang)
        if not p.exists():
            bad.append(f"missing page data {p.name}")
            continue
        datas[lang] = json.loads(p.read_text())
    if LANGS[0] not in datas:
        return bad
    en = datas[LANGS[0]]
    as_of = as_of or en.get("as_of")
    run_id = run_id or en.get("run_id")

    # page data: dates, run, the pieces the monitor needs, bilingual numbers
    for lang, d in datas.items():
        tag = data_name(lang)
        if d.get("as_of") != as_of:
            bad.append(f"{tag}: as_of {d.get('as_of')} is not {as_of}")
        if d.get("run_id") != run_id:
            bad.append(f"{tag}: run_id {d.get('run_id')} is not {run_id}")
        rows = (d.get("forecast") or {}).get("rows") or []
        if len(rows) < 5:
            bad.append(f"{tag}: forecast missing or short ({len(rows)} rows)")
        gap_asof = ((d.get("gap") or {}).get("nowcast") or {}).get("as_of")
        if gap_asof != as_of:
            bad.append(f"{tag}: output gap is dated {gap_asof}, not {as_of}")
        for ch in ("path", "forecast", "gap"):
            if ch not in (d.get("charts") or {}):
                bad.append(f"{tag}: chart '{ch}' missing")
        v = (d.get("nowcast") or {}).get("value")
        if v is None or not math.isfinite(float(v)):
            bad.append(f"{tag}: nowcast value missing")
    for lang, d in datas.items():
        if lang == LANGS[0]:
            continue
        for k in HEADLINE:
            if not _close((en.get("nowcast") or {}).get(k), (d.get("nowcast") or {}).get(k), 1e-9):
                bad.append(f"{data_name(lang)}: nowcast {k} differs from {data_name(LANGS[0])}")

    # public downloads
    api = site / "static" / "data" / "nowcast"
    fc = api / PUBLIC_FILE
    if not fc.exists():
        bad.append(f"missing download {PUBLIC_FILE}")
    else:
        with open(fc, newline="") as f:
            rows = list(csv.DictReader(f))
        origins = {r.get("origin") for r in rows}
        if origins != {as_of}:
            bad.append(f"{PUBLIC_FILE}: origin {sorted(o or '' for o in origins)} is not {as_of}")
        h0 = [r for r in rows if r.get("h") == "0"]
        if not h0 or not _close(h0[0].get("central"), (en.get("nowcast") or {}).get("value")):
            bad.append(f"{PUBLIC_FILE}: the h=0 row does not match the page's nowcast")
    for key, name in OPEN.items():
        p = api / name
        if not p.exists() or p.stat().st_size == 0:
            bad.append(f"missing or empty download {name}")
        elif newer_than is not None and p.stat().st_mtime < newer_than:
            bad.append(f"{name} was not rewritten by this export")
    sc = api / "scenario.json"
    if not sc.exists():
        bad.append("missing scenario.json (the scenario tool)")
    elif json.loads(sc.read_text()).get("origin") != as_of:
        bad.append(f"scenario.json is from {json.loads(sc.read_text()).get('origin')}, not {as_of}")

    # bulletins and share cards
    for lang in LANGS:
        b = site / "content" / "nowcast" / "bulletins" / bulletin_name(as_of, lang)
        if not b.exists():
            bad.append(f"missing bulletin {b.name}")
            continue
        fm = _front_matter(b)
        if fm.get("run_id") != run_id:
            bad.append(f"{b.name}: run_id {fm.get('run_id')} is not {run_id}")
        if not _close((fm.get("nowcast") or {}).get("value"), (en.get("nowcast") or {}).get("value")):
            bad.append(f"{b.name}: nowcast differs from the page data")
        img = fm.get("image")
        if not img or not (site / "static" / img).exists():
            bad.append(f"{b.name}: share card {img} missing")
    return bad


def live_urls(as_of: str, base: str = SITE_URL) -> dict[str, str]:
    urls = {
        "monitor (en)": f"{base}/nowcast/",
        "monitor (es)": f"{base}/es/nowcast/",
        "bulletin (en)": f"{base}/nowcast/bulletins/{as_of}/",
        "bulletin (es)": f"{base}/es/nowcast/bulletins/{as_of}/",
        "methodology": f"{base}/pdf/nowforecasting_methodology.pdf",
        "card (en)": f"{base}/images/nowcast/cards/{as_of}.png",
        "card (es)": f"{base}/images/nowcast/cards/{as_of}.es.png",
        "scenario": f"{base}/data/nowcast/scenario.json",
    }
    urls.update({name: f"{base}/data/nowcast/{name}" for name in OPEN.values()})
    return urls


def _get(url: str, timeout=30) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "nowforecasting-edition-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:                                   # noqa: BLE001  network, DNS, TLS
        return 0, b""


def check_live(as_of: str, run_id: str, base: str = SITE_URL, get=_get) -> list[str]:
    """Every problem with the edition as served (empty: the promotion is live)."""
    bad = []
    pages = {}
    for label, url in live_urls(as_of, base).items():
        code, body = get(url)
        if code != 200:
            bad.append(f"{label}: HTTP {code} at {url}")
        pages[label] = body
    for lang in ("en", "es"):
        body = pages.get(f"bulletin ({lang})", b"").decode("utf-8", "ignore")
        if body and run_id not in body:
            bad.append(f"bulletin ({lang}) does not show run {run_id}")
        mon = pages.get(f"monitor ({lang})", b"").decode("utf-8", "ignore")
        if mon and f"bulletins/{as_of}/" not in mon:
            bad.append(f"monitor ({lang}) does not link the {as_of} bulletin")
    fc = pages.get(PUBLIC_FILE, b"").decode("utf-8", "ignore").splitlines()
    if fc:
        rows = list(csv.DictReader(fc))
        if {r.get("origin") for r in rows} != {as_of}:
            bad.append(f"{PUBLIC_FILE} served is not the {as_of} edition")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--site", required=True, type=Path)
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--live", action="store_true", help="also fetch the public URLs")
    a = ap.parse_args(argv)
    en = json.loads((a.site / "data" / "nowcast" / data_name(LANGS[0])).read_text())
    as_of, run_id = a.as_of or en["as_of"], en["run_id"]
    bad = check_local(a.site, as_of, run_id)
    print(f"edition {as_of} (run {run_id}), local: " + ("ok" if not bad else f"{len(bad)} problems"))
    for b in bad:
        print("   ", b)
    if a.live:
        live = check_live(as_of, run_id)
        print("live: " + ("ok" if not live else f"{len(live)} problems"))
        for b in live:
            print("   ", b)
        bad += live
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
