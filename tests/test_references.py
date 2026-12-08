"""Reference projections and the edition track record."""

from __future__ import annotations

import csv
import json

import pandas as pd
import pytest

from publish import references as refs
from publish import site_export as se

HEAD = "source,published,year,value,url,document_en,document_es,next_due\n"


def _csv(tmp_path, rows):
    p = tmp_path / "refs.csv"
    p.write_text(HEAD + "".join(r + "\n" for r in rows))
    return p


def _weo(tmp_path):
    p = tmp_path / "weo.parquet"
    pd.DataFrame({"round": ["2026-12-live"] * 2, "release_date": pd.to_datetime(["2026-12-07"] * 2),
                  "iso": ["PER"] * 2, "subject": ["NGDP_RPCH"] * 2, "year": [2026, 2027],
                  "value": [3.0, 2.87]}).to_parquet(p)
    return p


ROWS = ["mef,2026-11-23,2026,3.1,https://x.pe/m.pdf,Update,Informe,2027-04-30",
        "bcrp_ri,2026-09-18,2026,3.2,https://x.pe/ri.pdf,IR Sep,RI set,2026-12-18",
        "bcrp_ri,2026-09-18,2027,3.0,https://x.pe/ri.pdf,IR Sep,RI set,2026-12-18",
        "bcrp_ri,2026-06-19,2026,3.4,https://x.pe/ri6.pdf,IR Jun,RI jun,2026-09-18"]


def test_fixed_order_latest_document_and_stale(tmp_path):
    out = refs.build("2026-12-22", (2026, 2027), ("en", "es"), _csv(tmp_path, ROWS), _weo(tmp_path))
    es = out["es"]
    assert [r["source"] for r in es] == ["BCRP", "BCRP", "MEF", "FMI", "FMI"]   # never by value
    assert {r["value"] for r in es if r["source"] == "BCRP"} == {3.2, 3.0}       # June superseded
    assert all(r["stale"] for r in es if r["source"] == "BCRP")                  # December RI due
    assert not any(r["stale"] for r in es if r["source"] != "BCRP")
    assert es[-1]["document"] == "Perspectivas de la economía mundial, octubre 2026"
    assert [r["value"] for r in out["en"]] == [r["value"] for r in es]


def test_documents_after_the_edition_are_ignored(tmp_path):
    out = refs.build("2026-11-01", (2026,), ("es",), _csv(tmp_path, ROWS), _weo(tmp_path))
    assert [r["source"] for r in out["es"]] == ["BCRP", "FMI"]


def test_bad_rows_stop_the_export(tmp_path):
    for bad in ("bcrp_ri,2026-09-18,2026,32,https://x.pe/a,IR,RI,2026-12-18",
                "bcrp_ri,2026-09-18,2026,3.2,http://x.pe/a,IR,RI,2026-12-18",
                "eemx,2026-09-18,2026,3.2,https://x.pe/a,IR,RI,2026-12-18",
                "bcrp_ri,2026-09-18,2026,3.2,https://x.pe/a,IR,RI,2026-09-01"):
        with pytest.raises(SystemExit):
            refs.read_csv(_csv(tmp_path, [bad]))


def test_unverified_weo_edition_is_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(refs, "WEO_EDITIONS", {})
    assert refs.weo_rows(pd.Timestamp("2026-12-08").date(), (2026,), _weo(tmp_path)) == []


def _edition(root, as_of, quarter, value, live=True):
    d = root / as_of
    (d / "data" / "nowcast").mkdir(parents=True)
    (d / "manifest.json").write_text(json.dumps({"as_of": as_of, "run_id": f"{as_of}__x",
                                                 "headline": {"quarter": quarter, "value": value}}))
    (d / "data" / "nowcast" / "peru.json").write_text(json.dumps(
        {"nowcast": {"days_to_publication": 70}}))
    f = root / "ledger.csv"
    new = not f.exists()
    with open(f, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["as_of", "event"])
        if new:
            w.writeheader()
        w.writerow({"as_of": as_of, "event": "committed"})
        if live:
            w.writerow({"as_of": as_of, "event": "live"})


def test_record_is_every_live_edition_against_the_first_release(tmp_path):
    root = tmp_path / "editions"
    _edition(root, "2026-12-08", "2026Q4", 3.2)
    _edition(root, "2026-12-22", "2026Q4", 3.0, live=False)     # never served: left out
    _edition(root, "2027-01-08", "2026Q4", 2.9)
    (root / "last_published_quarter.txt").write_text("2026Q3\n")
    gdp = pd.Series([2.5], index=pd.to_datetime(["2026-12-01"]))     # this run sees 2026Q4
    cur = {"run": "r", "as_of": "2027-02-22", "quarter": "2027Q1", "days_to_publication": 85,
           "nowcast": 2.6}
    rec = se.edition_record(cur, gdp, root)
    assert [r["as_of"] for r in rec] == ["2026-12-08", "2027-01-08", "2027-02-22"]
    assert rec[0]["outcome"] == 2.5 and rec[0]["error"] == pytest.approx(-0.7)
    assert rec[-1]["outcome"] is None
    # once logged, outcomes.csv wins over later (revised) data
    (root / "outcomes.csv").write_text("quarter,first_release,first_seen_as_of,run_id\n"
                                       "2026Q4,2.5,2027-02-22,r\n")
    (root / "last_published_quarter.txt").write_text("2026Q4\n")
    rev = pd.Series([2.8], index=pd.to_datetime(["2026-12-01"]))
    assert se.edition_record(cur, rev, root)[0]["outcome"] == 2.5
