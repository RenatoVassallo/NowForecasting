"""The edition check: a website edition ships whole and coherent, or not at all."""
from __future__ import annotations

import io
import json
import subprocess

import pytest

from products import edition, publish_site
from products import site_export as se

AS_OF, RUN = "2026-12-08", "2026-12-08__080000"
NOW = {"quarter": "2026Q4", "value": 3.19, "level": 60, "lo30": 2.8, "hi30": 3.5,
       "lo60": 2.3, "hi60": 3.9, "lo90": 1.4, "hi90": 4.6}


def _page(lang):
    return {"as_of": AS_OF, "run_id": RUN, "nowcast": dict(NOW),
            "forecast": {"rows": [{"quarter": f"q{h}", "h": h} for h in range(8)]},
            "gap": {"nowcast": {"as_of": AS_OF}},
            "charts": {"path": {}, "forecast": {}, "gap": {}}, "lang": lang}


def _edition(site):
    """A minimal edition that passes every check."""
    (site / "data" / "nowcast").mkdir(parents=True)
    for lang in se.LANGS:
        (site / "data" / "nowcast" / se.data_name(lang)).write_text(json.dumps(_page(lang)))
    api = site / "static" / "data" / "nowcast"
    api.mkdir(parents=True)
    rows = "quarter,h,kind,central,origin\n" + "\n".join(
        f"q{h},{h},{'nowcast' if h == 0 else 'forecast'},{3.19 if h == 0 else 2.5},{AS_OF}"
        for h in range(8))
    (api / se.PUBLIC_FILE).write_text(rows + "\n")
    for name in se.OPEN.values():
        if name != se.PUBLIC_FILE:
            (api / name).write_text("a,b\n1,2\n")
    (api / "scenario.json").write_text(json.dumps({"origin": AS_OF}))
    cards = site / "static" / "images" / "nowcast" / "cards"
    cards.mkdir(parents=True)
    b = site / "content" / "nowcast" / "bulletins"
    b.mkdir(parents=True)
    for lang in se.LANGS:
        img = f"images/nowcast/cards/{AS_OF}{'' if lang == 'en' else '.' + lang}.png"
        (site / "static" / img).write_bytes(b"png")
        fm = {"run_id": RUN, "nowcast": dict(NOW), "image": img}
        (b / se.bulletin_name(AS_OF, lang)).write_text("---\n" + json.dumps(fm) + "\n---\n\nLead.\n")
    return site


def test_a_complete_edition_passes(tmp_path):
    assert edition.check_local(_edition(tmp_path)) == []


@pytest.mark.parametrize("break_it, expect", [
    (lambda s: (s / "static/data/nowcast" / se.PUBLIC_FILE).write_text(
        "quarter,h,kind,central,origin\nq0,0,nowcast,3.19,2026-11-22\n"), "origin"),
    (lambda s: (s / "static/data/nowcast/scenario.json").unlink(), "scenario.json"),
    (lambda s: (s / "static/data/nowcast/scenario.json").write_text('{"origin": "2026-11-22"}'),
     "scenario.json is from"),
    (lambda s: (s / f"static/images/nowcast/cards/{AS_OF}.es.png").unlink(), "share card"),
    (lambda s: (s / "content/nowcast/bulletins" / f"{AS_OF}.es.md").unlink(), "missing bulletin"),
])
def test_a_missing_or_stale_piece_stops_the_edition(tmp_path, break_it, expect):
    site = _edition(tmp_path)
    break_it(site)
    bad = edition.check_local(site)
    assert any(expect in b for b in bad), bad


def test_languages_must_agree_and_downloads_must_match_the_page(tmp_path):
    site = _edition(tmp_path)
    es = site / "data/nowcast" / se.data_name("es")
    d = json.loads(es.read_text())
    d["nowcast"]["value"] = 3.21
    es.write_text(json.dumps(d))
    assert any("differs" in b for b in edition.check_local(site))
    site2 = _edition(tmp_path / "b")
    fc = site2 / "static/data/nowcast" / se.PUBLIC_FILE
    fc.write_text(fc.read_text().replace("q0,0,nowcast,3.19", "q0,0,nowcast,3.05"))
    assert any("h=0" in b for b in edition.check_local(site2))


def test_files_without_a_date_must_be_rewritten_by_this_export(tmp_path):
    site = _edition(tmp_path)
    later = max(p.stat().st_mtime for p in (site / "static/data/nowcast").iterdir()) + 10
    bad = edition.check_local(site, newer_than=later)
    assert any("not rewritten" in b for b in bad)


def test_export_without_a_forecast_or_scenario_leaves_nothing_stale(tmp_path, monkeypatch):
    site = _edition(tmp_path)
    monkeypatch.setattr(se, "SCENARIO", None)
    datas = {lang: {k: v for k, v in _page(lang).items() if k != "forecast"} for lang in se.LANGS}
    se.write_site(datas, site)
    api = site / "static/data/nowcast"
    assert not (api / se.PUBLIC_FILE).exists() and not (api / "scenario.json").exists()
    bad = edition.check_local(site)
    assert any("forecast missing" in b for b in bad) and any("scenario" in b for b in bad)


def test_a_stop_restores_the_previous_edition(tmp_path):
    site = tmp_path
    git = lambda *a: subprocess.run(["git", "-C", str(site), *a], check=True,   # noqa: E731
                                    capture_output=True)
    git("init", "-q")
    git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    (site / "data/nowcast").mkdir(parents=True)
    (site / "data/nowcast/peru.json").write_text("old")
    (site / "keep.txt").write_text("mine")
    git("add", "-A")
    git("commit", "-qm", "edition 1")
    (site / "data/nowcast/peru.json").write_text("half-written")
    (site / "data/nowcast/peru.es.json").write_text("new file")
    (site / "keep.txt").write_text("mine, edited")             # outside the generated paths
    publish_site.restore_generated(site, io.StringIO())
    assert (site / "data/nowcast/peru.json").read_text() == "old"
    assert not (site / "data/nowcast/peru.es.json").exists()
    assert (site / "keep.txt").read_text() == "mine, edited"    # never touched


def test_live_check_reads_the_served_edition():
    csv_ok = f"quarter,h,kind,central,origin\nq0,0,nowcast,3.19,{AS_OF}\n".encode()

    def get(url):
        if url.endswith(se.PUBLIC_FILE):
            return 200, csv_ok
        if "/bulletins/" in url:
            return 200, f"<p>{RUN}</p>".encode()
        if url.endswith("/nowcast/"):
            return 200, f'<a href="/nowcast/bulletins/{AS_OF}/">'.encode()
        return 200, b"x"
    assert edition.check_live(AS_OF, RUN, get=get) == []

    def stale(url):
        code, body = get(url)
        if url.endswith(se.PUBLIC_FILE):
            return 200, body.replace(AS_OF.encode(), b"2026-11-22")
        if url.endswith(".es.png"):
            return 404, b""
        return code, body
    bad = edition.check_live(AS_OF, RUN, get=stale)
    assert any("404" in b for b in bad) and any("not the" in b for b in bad)


def _run(runs, run_id, quarters):
    import pandas as pd

    d = runs / run_id / "data" / "peru_gdp"
    d.mkdir(parents=True)
    ix = pd.PeriodIndex(quarters, freq="Q").asfreq("M", "e").to_timestamp()
    pd.DataFrame({"g_pbiq": [3.0 + i / 10 for i in range(len(ix))]}, index=ix).to_parquet(
        d / "quarterly.parquet")
    (runs / run_id / "manifest.json").write_text(json.dumps({"code_version": "abc"}))


def test_archive_keeps_the_published_edition_and_first_releases(tmp_path):
    site = _edition(tmp_path / "site")
    root, runs = tmp_path / "editions", tmp_path / "runs"
    _run(runs, RUN, ["2026Q1", "2026Q2", "2026Q3"])
    dest = edition.archive(site, AS_OF, RUN, root=root, runs=runs)
    man = json.loads((dest / "manifest.json").read_text())
    assert man["run_id"] == RUN and man["headline"]["value"] == 3.19
    assert man["run_manifest_sha256"] and man["first_releases"] == []      # archive starts here
    assert set(man["files"]) == {str(p.relative_to(site)) for p in edition.edition_files(site, AS_OF)}
    for rel, sha in man["files"].items():                                  # an exact copy
        assert edition._sha256(dest / rel) == sha
    # next edition: 2026Q4 has been published, it is a first release; 2026Q3 is a revision
    run2, as2 = "2027-02-22__080000", "2027-02-22"
    _run(runs, run2, ["2026Q1", "2026Q2", "2026Q3", "2026Q4"])
    man2 = json.loads((edition.archive(site, as2, run2, root=root, runs=runs)
                       / "manifest.json").read_text())
    assert [r["quarter"] for r in man2["first_releases"]] == ["2026Q4"]
    rows = list(csv_rows(root / "ledger.csv"))
    assert [r["event"] for r in rows] == ["committed", "committed"] and rows[0]["nowcast"] == "3.19"
    assert [r["quarter"] for r in csv_rows(root / "outcomes.csv")] == ["2026Q4"]


def csv_rows(path):
    import csv
    with open(path, newline="") as f:
        yield from csv.DictReader(f)


def test_backup_is_additive_and_skips_work_in_progress(tmp_path):
    eds, runs = tmp_path / "editions", tmp_path / "runs"
    (eds / AS_OF).mkdir(parents=True)
    (eds / AS_OF / "manifest.json").write_text("{}")
    (eds / "ledger.csv").write_text("as_of\n")
    (runs / RUN).mkdir(parents=True)
    (runs / RUN / "data.parquet").write_bytes(b"p")
    (runs / ".staging" / "x").mkdir(parents=True)
    (runs / ".staging" / "x" / "half.parquet").write_bytes(b"h")
    (runs / "latest").symlink_to(RUN)
    dest = tmp_path / "Dropbox" / "NowForecasting"
    (tmp_path / "Dropbox").mkdir()
    first = edition.backup(dest, sources=(eds, runs))
    assert {str(p.relative_to(dest)) for p in first} == {
        f"editions/{AS_OF}/manifest.json", "editions/ledger.csv", f"runs/{RUN}/data.parquet"}
    assert edition.backup(dest, sources=(eds, runs)) == []                 # nothing new
    (eds / "ledger.csv").write_text("as_of\n2026-12-08\n")                 # the ledger grows
    (runs / RUN / "data.parquet").unlink()                                 # lost locally
    again = edition.backup(dest, sources=(eds, runs))
    assert [p.name for p in again] == ["ledger.csv"]
    assert (dest / "runs" / RUN / "data.parquet").exists()                 # never deleted
    assert "2026-12-08" in (dest / "editions/ledger.csv").read_text()


def test_backup_refuses_without_a_mounted_destination(tmp_path, monkeypatch):
    monkeypatch.setenv(edition.BACKUP_KEY, str(tmp_path / "no_dropbox" / "NowForecasting"))
    assert edition.backup_dir() == tmp_path / "no_dropbox" / "NowForecasting"
    with pytest.raises(RuntimeError, match="does not exist"):
        edition.backup(sources=(tmp_path,))
