"""The website export is bilingual (English, Spanish) and must stay in step.

publish/site_export.py keeps every generated display string in per-language packs
(TEXT, MODEL_INFO, DISPLAY, SHORT, TAG, MONTHS). A key present in one
language and missing in the other would publish English inside the Spanish page (or
crash the export on the 8th or the 22nd), so the packs must match key for key and
placeholder for placeholder. Both languages must export on a small synthetic page
(no network, no output/ data); a real run is exercised only when one is on disk.
The Hugo side (i18n/en.yaml, i18n/es.yaml) gets the same parity check when the
website checkout is present (NOWCAST_SITE, default ~/GitRepos/PersonalWeb/...).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import string
from pathlib import Path

import pandas as pd
import pytest

from publish import site_export as se

LANGS = se.LANGS
SITE = Path(os.environ.get("NOWCAST_SITE",
                           "~/GitRepos/PersonalWeb/renatovassallo.github.io")).expanduser()


def _fields(s: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(s) if f}


def _strings(obj):
    """Every string inside a nested pack."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _strings(v)


# ----------------------------------------------------------------------------------
# the packs
# ----------------------------------------------------------------------------------
def test_languages_are_english_first_and_spanish():
    assert LANGS == ("en", "es")


@pytest.mark.parametrize("name", ["TEXT", "MODEL_INFO", "DISPLAY", "SHORT",
                                  "TAG", "MONTHS", "UNIT", "STRIP_NAME"])
def test_pack_has_every_language_with_the_same_keys(name):
    pack = getattr(se, name)
    assert set(pack) == set(LANGS), f"{name}: languages {sorted(pack)}"
    ref = pack[LANGS[0]]
    for lang in LANGS[1:]:
        other = pack[lang]
        if isinstance(ref, dict):
            missing, extra = set(ref) - set(other), set(other) - set(ref)
            assert not missing and not extra, f"{name}[{lang}]: missing {missing}, extra {extra}"
            for k, v in ref.items():           # nested dicts must match too
                if isinstance(v, dict):
                    assert set(v) == set(other[k]), f"{name}[{lang}][{k}]"
                if isinstance(v, tuple):       # MODEL_INFO: (type, description)
                    assert len(v) == len(other[k]), f"{name}[{lang}][{k}]"
        else:                                  # MONTHS: (short, long)
            assert [len(x) for x in ref] == [len(x) for x in other] == [12, 12]


def test_text_placeholders_match_across_languages():
    for k, v in se.TEXT["en"].items():
        for lang in LANGS[1:]:
            assert _fields(v) == _fields(se.TEXT[lang][k]), f"TEXT[{lang}][{k!r}]"


def test_every_described_model_has_a_name_in_every_language():
    for lang in LANGS:
        assert set(se.MODEL_INFO[lang]) <= set(se.DISPLAY[lang]), lang


def test_no_double_hyphen_in_any_generated_string():
    packs = [se.TEXT, se.MODEL_INFO, se.DISPLAY, se.SHORT, se.TAG, se.MONTHS, se.UNIT,
             se.STRIP_NAME]
    bad = [s for p in packs for s in _strings(p) if "--" in s]
    assert not bad, bad


def test_numbers_and_dates_follow_the_language_never_the_locale():
    assert se.num(2.957, "en") == "2.96" and se.num(2.957, "es") == "2,96"
    assert se.num(-1.2592, "es", sign=True, minus=True) == "−1,26"
    assert se.num(0.107, "en", sign=True, minus=True) == "+0.11"
    assert se.fdate("2026-11-20", "en", "day") == "20 Nov"
    assert se.fdate("2026-11-20", "es", "day") == "20 nov"
    assert se.fdate("2026-12-04", "en", "long") == "4 December 2026"
    assert se.fdate("2026-12-04", "es", "long") == "4 de diciembre de 2026"
    assert se.fdate("2026-09-21", "es", "date") == "21 set 2026"       # Peruvian usage
    import pandas as pd
    assert se.fdate(pd.Period("2026-10", freq="M"), "es", "month") == "oct 2026"
    assert se.fdate(pd.Period("2026-10", freq="M"), "en", "month") == "Oct 2026"


# ----------------------------------------------------------------------------------
# both languages export a small synthetic page
# ----------------------------------------------------------------------------------
DELAYS = {"g_pbim_yoy": 51, "exp_sec3m": 7, "exp_eco3m": 7, "cem": 51}


def _bands(mid: float, w: float) -> dict:
    """lo30/hi30, lo60/hi60, lo90/hi90 around ``mid``, widening with the level."""
    return {f"{s}{p}": round(mid + (-1 if s == "lo" else 1) * w * p / 60, 3)
            for p in se.PCT for s in ("lo", "hi")}


def _page(lang: str) -> dict:
    """A minimal page shaped like build()'s output: two readings, one move, a fan."""
    members = {"P-MIDAS(leaders)": 3.0, "RW": 2.9}
    path = [
        {"date": "2026-11-06", "value": 2.95, "info_index": 0.5,
         "members": dict(members), "weights": {"P-MIDAS(leaders)": 0.5, "RW": 0.5},
         "band": _bands(2.95, 0.9)},
        {"date": "2026-11-13", "value": 2.85, "info_index": 0.6,
         "members": {"P-MIDAS(leaders)": 2.8, "RW": 2.9},
         "weights": {"P-MIDAS(leaders)": 0.5, "RW": 0.5},
         "band": _bands(2.85, 0.9)},
    ]
    fan = [{"date": "2027-02-20", "days_to_publication": 0, **_bands(2.85, 0.9)}]
    models = [{"id": m, "name": se.DISPLAY[lang][m], "role": r}
              for m, r in (("Adaptive-IC", "headline"), ("P-MIDAS(leaders)", "member"),
                           ("RW", "member"), ("M-AR", "reference"))]
    data = {
        "as_of": "2026-11-13", "run_id": "fixture",
        "nowcast": {"quarter": "2026Q4", "value": 2.85, "level": se.HEAD,
                    **_bands(2.85, 0.9),
                    "days_to_publication": 99, "publication_date": "2027-02-20",
                    "information_index": 0.6},
        "path": path, "fan": fan, "previous": None, "models": models,
        "ledger": se.ledger(path, DELAYS, lang),
        "change": se.change_since(path, 14, DELAYS, lang),
        "clock": se.information_clock(se.pd.Period("2026Q4", freq="Q"), "2026-11-13",
                                      DELAYS, lang),
        "history": [{"quarter": f"2025Q{k}", "gdp_yoy": 3.0 + 0.1 * k} for k in range(1, 5)],
        "accuracy": [{"days_to_publication": d, "Adaptive-IC": 1.0 / d ** 0.2,
                      "RW": 1.2 / d ** 0.1} for d in (99, 60, 30, 1)],
        "gap": {"history": [], "nowcast": {"gap": {"median": -1.26},
                                           "potential_yoy": {"median": 3.22}}},
    }
    data["charts"] = se.charts({k: v for k, v in data.items() if k != "gap"}, lang)
    return data


@pytest.mark.parametrize("lang", LANGS)
def test_both_languages_export_charts_and_bulletin(lang, tmp_path):
    data = _page(lang)
    path = se.write_bulletin(data, tmp_path, lang)
    assert path.name == se.bulletin_name("2026-11-13", lang)
    text = path.read_text()
    fm = json.loads(text.split("---\n")[1])
    assert fm["nowcast"]["value"] == 2.85                   # numbers stay numeric
    assert fm["nowcast"]["level"] == 60                     # the template prints this level
    assert {"lo60", "hi60", "lo30", "hi90"} <= set(fm["nowcast"])
    assert "lo68" not in fm["nowcast"] and "lo50" not in fm["nowcast"]
    assert ("60% band" if lang == "en" else "banda al 60%") in text
    assert "--" not in text.split("---\n", 2)[2]
    labels = json.dumps(data["charts"], ensure_ascii=False)
    if lang == "es":
        assert "2,85" in text and "noviembre" in text and "PBI" in text
        assert "days before" not in labels and "días antes del PBI" in labels
        # displayed numbers in Spanish never carry a decimal point
        shown = [p["text"] for p in data["charts"]["path"]["notes"]] + \
                [p["text"] for p in data["charts"]["gdp"]["points"]]
        assert shown and not any(re.search(r"\d\.\d", s) for s in shown), shown
    else:
        assert "2.85" in text and "November" in text
    # sections in reading order; the body is the lead only
    ids = [s["id"] for s in fm["sections"]]
    order = ["moved", "outlook", "gap", "next"]
    assert ids == [k for k in order if k in ids] and ids[0] == "moved" and ids[-1] == "next", ids
    assert all(s["items"] and s["h"] for s in fm["sections"])
    assert text.split("---\n", 2)[2].strip().count("\n") == 0
    # nothing that goes stale between runs: chart markers carry the as-of date
    stale = re.compile(r"\b(Today|Hoy|today|hoy)\b")
    for ch in data["charts"].values():
        for v in ch.get("vlines", []):
            assert not stale.search(v["text"]), v
    assert not stale.search(json.dumps(fm["sections"], ensure_ascii=False))
    assert "HP" not in json.dumps(fm["sections"])            # the HP benchmark stays on the charts


def test_nowcast_bands_are_30_60_90_with_a_60_headline():
    assert se.LEVELS == (0.30, 0.60, 0.90) and se.HEAD == 60
    b = se.bands_at(3.0, 1.0, 0.9)
    assert set(b) == {"lo30", "hi30", "lo60", "hi60", "lo90", "hi90"}
    assert b["lo90"] < b["lo60"] < b["lo30"] < 3.0 < b["hi30"] < b["hi60"] < b["hi90"]
    lo, hi = se.headline_band(3.0, 1.0, 0.9)
    assert abs(lo - b["lo60"]) < 1e-9 and abs(hi - b["hi60"]) < 1e-9
    assert set(se.bands_at(3.0, 0.0, 0.0).values()) == {3.0}        # a point


@pytest.mark.parametrize("lang", LANGS)
def test_path_chart_shows_the_headline_only(lang):
    """No member lines and no fan: the headline, its 30/60/90 real-time bands and
    today's value carried ahead (the previous quarter's grey cycle when there is one)."""
    ch = _page(lang)["charts"]["path"]
    assert [b["cls"] for b in ch["bands"]] == ["ch-band--rt90", "ch-band--rt60", "ch-band--rt30"]
    assert [ln["cls"] for ln in ch["lines"]] == ["ch-line--now", "ch-line--proj"]   # the nowcast colour
    gdp = _page(lang)["charts"]["gdp"]["points"][0]
    assert gdp["lo"] == _bands(2.85, 0.9)["lo60"] and "60" in gdp["band"]


def test_spanish_bulletin_is_a_translation_by_filename():
    assert se.bulletin_name("2026-12-08", "en") == "2026-12-08.md"
    assert se.bulletin_name("2026-12-08", "es") == "2026-12-08.es.md"
    assert se.data_name("en") == "peru.json" and se.data_name("es") == "peru.es.json"


def test_publication_cycle_guard_ignores_spanish_bulletins(tmp_path):
    """publish_site.published_since parses each bulletin stem as an ISO date: a Spanish
    file (stem 2026-12-08.es) must neither break it nor count as a second bulletin."""
    from publish.publish_site import published_since

    b = tmp_path / "content" / "nowcast" / "bulletins"
    b.mkdir(parents=True)
    (b / "2026-12-08.es.md").write_text("x")
    assert published_since(tmp_path, dt.date(2026, 12, 8)) == []
    (b / "2026-12-08.md").write_text("x")
    assert published_since(tmp_path, dt.date(2026, 12, 8)) == ["2026-12-08"]


# ----------------------------------------------------------------------------------
# a real run, when one is on disk (skipped on a fresh clone)
# ----------------------------------------------------------------------------------
def _a_run():
    run = (se.RUNS / "latest").resolve() if (se.RUNS / "latest").exists() else None
    need = ["peru_nowcast_official.csv", "domestic/peru_gdp/nowcasts.parquet",
            "domestic/peru_gdp/weights.parquet"]
    if run is None or not all((run / p).exists() for p in need):
        return None
    if not (se.REPO / "input/peru/metadata_map_spec3.csv").exists():
        return None
    return run


@pytest.mark.skipif(_a_run() is None, reason="no promoted run on disk")
def test_real_run_exports_both_languages_with_the_same_numbers(tmp_path):
    datas = se.build(_a_run(), None, 14)
    en, es = datas["en"], datas["es"]
    for k in ("as_of", "run_id", "path", "fan", "previous", "accuracy", "record", "history"):
        assert en[k] == es[k], k
    assert {k: v for k, v in en["nowcast"].items() if k != "model"} == \
        {k: v for k, v in es["nowcast"].items() if k != "model"}
    n = en["nowcast"]
    assert n["level"] == 60 and not {"lo50", "hi50", "lo68", "hi68"} & set(n)
    assert n["lo90"] <= n["lo60"] <= n["lo30"] <= n["value"] <= n["hi30"] <= n["hi60"] <= n["hi90"]
    assert set(en["path"][-1]["band"]) == {"lo30", "hi30", "lo60", "hi60", "lo90", "hi90"}
    assert [m["id"] for m in en["models"]] == [m["id"] for m in es["models"]]
    assert [m["rmse"] for m in en["models"]] == [m["rmse"] for m in es["models"]]
    files = se.write_site(datas, tmp_path)
    names = {p.name for p in files}
    assert {"peru.json", "peru.es.json"} <= names
    assert not names & set(se.RETIRED)                         # publication policy
    assert not any(n.endswith(".es.csv") for n in names)      # one CSV set, shared
    if "forecast" in datas["en"]:
        pub = pd.read_csv(tmp_path / "static" / "data" / "nowcast" / se.PUBLIC_FILE)
        assert list(pub["kind"]) == ["nowcast"] + ["forecast"] * (len(pub) - 1)
        assert (pub["lo90"] <= pub["lo30"]).all() and (pub["hi30"] <= pub["hi90"]).all()
        assert list(pub.columns[:4]) == ["quarter", "h", "kind", "central"]   # mode at h0, medians after
        assert ((pub["lo30"] <= pub["central"]) & (pub["central"] <= pub["hi30"])).all()
    for lang, d in datas.items():
        se.write_bulletin(d, tmp_path, lang)


# ----------------------------------------------------------------------------------
# the Hugo side: i18n/en.yaml and i18n/es.yaml, when the website checkout is present
# ----------------------------------------------------------------------------------
@pytest.mark.skipif(not (SITE / "i18n" / "en.yaml").exists(), reason="website checkout absent")
def test_hugo_i18n_files_match_key_for_key():
    yaml = pytest.importorskip("yaml")
    tr = {lang: yaml.safe_load((SITE / "i18n" / f"{lang}.yaml").read_text())
          for lang in LANGS}
    en = tr["en"]
    for lang in LANGS[1:]:
        missing, extra = set(en) - set(tr[lang]), set(tr[lang]) - set(en)
        assert not missing and not extra, f"{lang}: missing {missing}, extra {extra}"
        for k, v in en.items():
            ph = lambda s: set(re.findall(r"\{\{\s*\.(\w+)\s*\}\}|\{(\w)\}", str(s)))
            assert ph(v) == ph(tr[lang][k]), f"i18n/{lang}.yaml {k}: placeholders differ"
    bad = [(lang, k) for lang in LANGS for k, v in tr[lang].items() if "--" in str(v)]
    assert not bad, bad


def test_every_release_unit_has_a_label_and_a_strip_stack():
    from data.targets import peru_gdp as tgt

    for lang in se.LANGS:
        assert {u for u, _ in tgt.NEWS_UNITS.values()} <= set(se.UNIT[lang]), lang
        assert set(se.STRIP_KEYS) == set(se.STRIP_NAME[lang]), lang
    assert {g for _, g in tgt.NEWS_UNITS.values()} <= set(se.STRIP_OF)
    assert set(se.STRIP_OF.values()) <= set(se.STRIP_KEYS)


def test_the_change_is_measured_from_the_last_edition():
    path = [{"date": d, "value": v, "members": {}} for d, v in
            (("2026-11-22", 3.1), ("2026-12-08", 3.2), ("2026-12-15", 2.4))]
    import unittest.mock as mock
    with mock.patch.object(se, "decompose", lambda *a, **k: []), \
         mock.patch.object(se, "releases_between", lambda *a, **k: []):
        assert se.change_since(path, 14, {}, since="2026-12-08")["from"] == "2026-12-08"
        assert se.change_since(path, 14, {})["from"] == "2026-11-22"


def test_a_gap_of_zero_is_not_a_change_of_sign(monkeypatch):
    from publish import messages
    page = lambda m: {"as_of": "2026-12-08", "nowcast": {"quarter": "2026Q4"},       # noqa: E731
                      "gap": {"nowcast": {"gap": {"median": m, "lo60": -1.0, "hi60": 1.0}}}}
    monkeypatch.setattr(se, "gap_level", lambda g: 60)
    assert messages.cycle(page(-0.03), page(0.25), "es") is None
    assert "negativa" in messages.cycle(page(-0.2), page(0.25), "es")[1]


def test_method_notes_are_told_once(tmp_path):
    from publish import messages
    led = tmp_path / "ledger.csv"
    led.write_text("as_of,event\n2026-12-08,live\n")
    assert len(messages.method_notes("2026-12-15", "es", tmp_path)) == 2
    assert len(messages.method_notes("2026-12-22", "es", tmp_path)) == 1    # 15 Dec never live
    led.write_text("as_of,event\n2026-12-08,live\n2026-12-15,live\n")
    assert messages.method_notes("2026-12-22", "en", tmp_path) == []
