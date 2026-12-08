"""Key messages: thresholds, order, no filler, same figures in both languages."""

from __future__ import annotations

import csv
import json

from publish import messages as msg
from publish import site_export as se


def _page(as_of="2026-12-22", news=(("gdp_m", "gdp_m", -0.30, "2026-10-01"),),
          annual=3.2, annual_next=2.4, gap=(0.2, -0.7, 1.2), fc=2.78):
    rows = [{"kind": "release", "unit": u, "group": g, "label": se.UNIT["en"][u],
             "period": "Oct 2026", "date": d, "value": v} for u, g, v, d in news]
    return {
        "as_of": as_of,
        "nowcast": {"quarter": "2026Q4", "value": 3.0, "level": 60},
        "change": {"from": "2026-12-08", "to": as_of},
        "ledger": [{"from": "2026-12-08", "to": as_of, "news": rows}],
        "path": [{"date": "2026-12-08", "band": {"lo60": 2.0, "hi60": 4.0}},
                 {"date": as_of, "band": {"lo60": 2.3, "hi60": 3.8}}],
        "clock": {"upcoming": [{"date": "2027-01-15", "label": "Monthly GDP",
                                "period": "Nov 2026", "group": "gdp_m"}]},
        "annual": {"year": 2026, "value": annual}, "annual_next": {"year": 2027, "value": annual_next},
        "history": [{"quarter": q, "gdp_yoy": 3.0} for q in ("2026Q1", "2026Q2", "2026Q3")],
        "forecast": {"rows": [{"h": 0, "quarter": "2026Q4", "median": 3.0},
                              {"h": 1, "quarter": "2027Q1", "median": fc}]},
        "gap": {"nowcast": {"gap": {"median": gap[0], "lo60": gap[1], "hi60": gap[2]}}},
    }


def _archive(root, page):
    d = root / page["as_of"] / "data" / "nowcast"
    d.mkdir(parents=True)
    (d / "peru.json").write_text(json.dumps(page))
    with open(root / "ledger.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["as_of", "event"])
        w.writeheader()
        w.writerow({"as_of": page["as_of"], "event": "live"})


def test_no_filler_below_thresholds(tmp_path):
    page = _page(news=(("cement", "inei_flash", 0.05, "2026-12-15"),))
    page["clock"]["upcoming"][0]["group"] = "surveys"      # nothing heavy is upcoming
    assert msg.compose(page, "en", root=tmp_path) == []


def test_release_and_information_messages(tmp_path):
    out = msg.compose(_page(), "en", root=tmp_path)
    assert len(out) == 2
    assert out[0].startswith("The release that moved the nowcast most since 8 December: Monthly GDP")
    assert "−0.30 pp" in out[0]
    assert "band narrowed by 0.50 pp" in out[1] and "~15 January" in out[1]


def test_previous_edition_drives_annual_and_gap(tmp_path):
    _archive(tmp_path, _page(as_of="2026-12-08", annual_next=2.7, gap=(-0.3, -1.0, 0.4), fc=3.9))
    page = _page(gap=(0.9, 0.1, 1.7))
    out = msg.compose(page, "es", root=tmp_path)
    assert len(out) == 3                                   # never more than three
    joined = " ".join(out)
    assert "El crecimiento para 2027 pasó de 2,7% a 2,4%" in joined
    assert "el pronóstico de 2027Q1" in joined
    assert "pasó a ser positiva" in joined or "ya no incluye el cero" in joined


def test_same_figures_in_both_languages(tmp_path):
    _archive(tmp_path, _page(as_of="2026-12-08", annual_next=2.7, gap=(-0.3, -1.0, 0.4), fc=3.9))
    page = _page(gap=(0.9, 0.1, 1.7))
    en, es = (msg.compose(page, lang, root=tmp_path) for lang in ("en", "es"))
    assert [sorted(msg.numbers(m)) for m in en] == [sorted(msg.numbers(m)) for m in es]


def test_no_words_that_age():
    for lang in msg.TEXT:
        for s in msg.TEXT[lang].values():
            assert not any(w in s.lower() for w in ("today", "hoy", "this week", "esta semana"))


def test_a_late_release_is_neither_in_hand_nor_a_mover(monkeypatch):
    """The calendar says November's surveys are out on 7 December; the data end in
    October: the bulletin must not list them as moving the nowcast, nor the clock as in."""
    import pandas as pd
    monkeypatch.setattr(se, "THROUGH", {"surveys": pd.Period("2026-10", "M")})
    delays = {"surveys": 7}
    rel = se.releases_between("2026-11-22", "2026-12-08", delays, "es")
    assert rel == []
    clock = se.information_clock(pd.Period("2026Q4", "Q"), "2026-12-08", delays, "es")
    cells = {c["month"]: c["in"] for c in clock["rows"][0]["cells"]}
    assert cells == {"oct": True, "nov": False, "dic": False}
    late = [u for u in clock["upcoming"] if u.get("late")]
    assert len(late) == 1 and late[0]["period"] == "nov 2026"
    monkeypatch.setattr(se, "THROUGH", {})
    assert len(se.releases_between("2026-11-22", "2026-12-08", delays, "es")) == 1
