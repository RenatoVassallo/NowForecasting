"""The "Dato contra nowcast" piece reads published editions only, and says so."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from publish import accountability as acc


def _edition(root: Path, as_of: str, value: float, quarter="2026Q4", half60=0.8):
    d = root / as_of
    (d / "data" / "nowcast").mkdir(parents=True)
    head = {"quarter": quarter, "value": value,
            "lo30": value - 0.35, "hi30": value + 0.35, "lo60": value - half60,
            "hi60": value + half60, "lo90": value - 1.6, "hi90": value + 1.6}
    (d / "manifest.json").write_text(json.dumps({"as_of": as_of, "run_id": f"{as_of}__x",
                                                 "headline": head}))
    page = {"nowcast": {**head, "publication_date": "2027-02-20", "days_to_publication": 12},
            "accuracy": [{"days_to_publication": 15, "Ensemble": 0.34},
                         {"days_to_publication": 90, "Ensemble": 0.9}]}
    (d / "data" / "nowcast" / "peru.es.json").write_text(json.dumps(page))


def _ledger(root: Path, rows):
    with open(root / "ledger.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["as_of", "event"])
        w.writeheader()
        w.writerows({"as_of": a, "event": e} for a, e in rows)


@pytest.fixture
def archive(tmp_path):
    root = tmp_path / "editions"
    for a, v in (("2026-12-08", 3.19), ("2026-12-22", 3.30), ("2027-01-08", 3.10),
                 ("2027-02-08", 3.00)):
        _edition(root, a, v)
    _edition(root, "2027-02-22", 2.5, quarter="2027Q1")          # another quarter
    return root


def test_live_editions_are_preferred_and_ordered(archive):
    _ledger(archive, [(a, "committed") for a in ("2026-12-08", "2026-12-22", "2027-01-08", "2027-02-08")]
            + [("2026-12-08", "live"), ("2027-02-08", "live")])
    eds, confirmed = acc.published("2026Q4", archive)
    assert confirmed and [e["as_of"] for e in eds] == ["2026-12-08", "2027-02-08"]


def test_committed_editions_are_the_fallback(archive):
    eds, confirmed = acc.published("2026Q4", archive)
    assert not confirmed and len(eds) == 4


def test_band_verdicts():
    e = {"lo30": 2.6, "hi30": 3.4, "lo60": 2.2, "hi60": 3.8, "lo90": 1.4, "hi90": 4.6}
    assert acc.band_verdict(3.0, e) == "dentro de la banda al 30%"
    assert acc.band_verdict(3.6, e) == "dentro de la banda al 60%, fuera de la de 30%"
    assert acc.band_verdict(4.0, e) == "dentro de la banda al 90%, fuera de la de 60%"
    assert acc.band_verdict(5.0, e) == "fuera de la banda al 90%"


def test_outcome_order(archive, tmp_path):
    assert acc.outcome("2026Q4", 3.05, archive, tmp_path)[0] == 3.05
    with open(archive / "outcomes.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["quarter", "first_release", "first_seen_as_of", "run_id"])
        w.writeheader()
        w.writerow({"quarter": "2026Q4", "first_release": 2.9, "first_seen_as_of": "2027-02-22",
                    "run_id": "r"})
    y, src = acc.outcome("2026Q4", None, archive, tmp_path)
    assert y == 2.9 and "primera publicación" in src
    with pytest.raises(SystemExit):
        acc.outcome("2027Q2", None, archive, tmp_path)


def _fake_explainer(out, name, n, title, chart_title, draw, points, note, lang="es"):
    d = Path(out) / name
    d.mkdir(parents=True, exist_ok=True)
    (d / f"imagen.{lang}.png").write_bytes(b"")
    return d / f"imagen.{lang}.png"


def test_make_writes_image_post_and_source(archive, tmp_path, monkeypatch):
    """The numbers, the verdict and the post; the drawing is stubbed so this runs
    on CI, where the brand font is not installed (the render test below)."""
    monkeypatch.setattr(acc, "explainer", _fake_explainer)
    info = acc.make("2026Q4", 3.05, out=tmp_path / "out", root=archive, runs=tmp_path)
    d = tmp_path / "out" / "2026Q4"
    assert (d / "imagen.es.png").exists() and (d / "texto.es.txt").exists()
    assert info["estimate"] == 3.00 and info["error"] == pytest.approx(0.05)
    assert info["verdict"] == "dentro de la banda al 30%"
    post = (d / "texto.es.txt").read_text()
    assert post.startswith("Estimamos 3,0% para el PBI de 2026Q4. El dato fue 3,0%.")
    assert "Los 4 puntos del gráfico" in post
    assert json.loads((d / "fuente.json").read_text())["confirmed_live"] is False


def test_make_renders_the_image(archive, tmp_path):
    from matplotlib import font_manager as fm

    if not any("IBMPlexMono-Medium.ttf" in f for f in fm.findSystemFonts()):
        pytest.skip("IBM Plex Mono (brand wordmark font) is not installed: render not checked")
    acc.make("2026Q4", 3.05, out=tmp_path / "out", root=archive, runs=tmp_path)
    img = tmp_path / "out" / "2026Q4" / "imagen.es.png"
    assert img.stat().st_size > 10_000


def test_no_pseudo_real_time_source():
    """The site's `previous` path is a reconstruction on revised data: never read here."""
    src = Path(acc.__file__).read_text()
    assert '["previous"]' not in src and "get(\"previous\")" not in src
