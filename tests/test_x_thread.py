"""The X thread of a bulletin: lengths, conditional posts, never the forecast."""
import copy

import pytest

from publish import site_export as sx
from publish import x_thread as xt


def edition():
    def part(a, b):
        return {"member_from": a, "member_to": b}
    return {
        "as_of": "2026-12-15", "run_id": "r",
        "nowcast": {"quarter": "2026Q4", "value": 2.42, "level": 60, "lo60": 1.53, "hi60": 3.12},
        "previous": {"quarter": "2026Q3", "outcome": 3.041},
        "change": {"from": "2026-12-08", "to": "2026-12-15", "delta": -0.727,
                   "parts": [part(3.08, 2.152), part(2.534, 2.203), part(3.83, 2.907)],
                   "releases": [{"series": sx.MONTHLY_GDP_GROUP}]},
        "ledger": [{"n": 3, "from": "2026-12-08", "to": "2026-12-15"}],
        "charts": {"news": {"bars": {"bars": [{"n": 3, "items": [
            {"label": "PBI mensual", "v": -0.75}, {"label": "Términos de intercambio", "v": 0.03}]}]}}},
        "gdp_month": {"month": "2026-10-01", "total": 1.58, "primary": -9.263, "nonprimary": 4.537},
        "clock": {"upcoming": [{"date": "2026-12-15", "label": "Importaciones"},
                               {"date": "2027-01-01", "label": "Avance INEI"}]},
        "annual_next": {"year": 2027, "value": 1.85},
        "forecast": {"rows": [{"h": 1, "median": 2.05}]},
    }


def test_weight_counts_as_x_does():
    assert xt.weight("abc ñ") == 5
    assert xt.weight("−•") == 4
    assert xt.weight(xt.FLAG) == 2
    assert xt.weight("a https://example.org/" + "x" * 90) == 25


@pytest.mark.parametrize("lang", sx.LANGS)
def test_every_post_fits_and_no_forecast(lang):
    posts = xt.thread(edition(), lang)
    assert len(posts) == 4 and all(xt.weight(p) <= xt.LIMIT for p in posts)
    text = " ".join(posts)
    assert "2027Q" not in text and sx.num(1.85, lang) not in text and sx.num(2.05, lang) not in text
    assert "--" not in text and "None" not in text
    assert "/nowcast/bulletins/2026-12-15/" in posts[-1]


def test_spanish_wording_follows_the_numbers():
    d = edition()
    posts = xt.thread(d, "es")
    assert "crecería 2,42%" in posts[0] and "menos que el 3,0% del tercero" in posts[0]
    assert "baja 0,73 p.p. desde el 8 de diciembre" in posts[0]
    assert "bajaron y estiman entre 2,2% y 2,9%" in posts[3]
    assert "mportaciones" not in posts[3]                      # due on the edition's own day
    d = copy.deepcopy(d)
    d["nowcast"]["value"], d["change"]["delta"] = -1.2, 0.0
    d["previous"]["quarter"] = "2026Q2"                        # not the quarter before: no comparison
    d["change"]["parts"][0]["member_to"] = 3.5                 # the models disagree on the direction
    posts = xt.thread(d, "es")
    assert "caería 1,20%" in posts[0] and "no cambia" in posts[0] and "que el" not in posts[0]
    assert "bajaron" not in posts[3] and "promediamos estiman" in posts[3]


def test_sector_post_only_with_a_new_monthly_gdp():
    d = edition()
    d["change"]["releases"] = []
    assert len(xt.thread(d, "es")) == 3


def test_long_labels_never_break_the_limit():
    d = edition()
    for it in d["charts"]["news"]["bars"]["bars"][0]["items"]:
        it["label"] = "x" * 150
    d["clock"]["upcoming"][1]["label"] = "y" * 250
    posts = xt.thread(d, "es")
    assert all(xt.weight(p) <= xt.LIMIT for p in posts)
