"""Task 23: synthetic pipeline smoke run.

Exercises the production entry point end to end on the run-lifecycle level:
context creation, staged store, manifest (environment, hashes, seeds,
calibration inputs, statuses), success marker, atomic promotion, and the
``latest`` pointer. Stage bodies are disabled or faked, so the smoke run works
on a public clone without the private data layer; stage logic has its own tests.
"""

from __future__ import annotations

import json

import pytest


def test_main_lifecycle_smoke(tmp_path, monkeypatch):
    from pipeline.config import params

    monkeypatch.setattr(params, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(params, "STAGES", {k: False for k in params.STAGES})
    monkeypatch.setattr(params, "UPDATE_LATEST_SYMLINK", True)

    from pipeline.main import main

    root = main(as_of="2026-08-04", run_id="2026-08-04__smoke")

    assert root == tmp_path / "2026-08-04__smoke"
    assert (root / "_SUCCESS").exists()
    assert not (tmp_path / ".staging" / "2026-08-04__smoke").exists()
    assert (tmp_path / "latest").resolve() == root.resolve()

    man = json.loads((root / "manifest.json").read_text())
    assert man["status"] == "success"
    assert man["as_of"] == "2026-08-04"
    assert set(man["stage_status"]) == {"data", "preflight", "nowcast",
                                        "forecast", "cycle", "report"}
    assert all(v == "skipped" for v in man["stage_status"].values())
    assert man["environment"]["python"].startswith("3.11")
    assert man["registry_sha"] not in (None, "", "absent")
    assert "seeds" in man and "calibration_inputs" in man


def test_full_run_with_faked_stage_bodies(tmp_path, monkeypatch):
    """The REAL main() lifecycle with faked stage bodies producing the run's
    contract surface: promoted, linked, and nothing written outside the run."""
    import pipeline.lib.availability as pf
    import pipeline.lib.run as inputs
    import pipeline.stages.cycle as s_cyc
    import pipeline.stages.forecast as s_fc
    import pipeline.stages.nowcast as s_now
    import pipeline.stages.report as s_rep
    from pipeline.config import params

    monkeypatch.setattr(params, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(params, "STAGES",
                        {"data": False, "nowcast": True, "forecast": True, "cycle": True,
                         "report": True})
    monkeypatch.setattr(params, "UPDATE_LATEST_SYMLINK", True)
    monkeypatch.setattr(pf, "run_preflight", lambda store, params: None)
    monkeypatch.setattr(inputs, "pin_inputs",
                        lambda root=None: {"fake.parquet": {"sha256": "0" * 64,
                                                            "bytes": 1}})
    monkeypatch.setattr(inputs, "verify_inputs", lambda pins, root=None: None)

    def _w(store, rel, content, kind):
        p = store.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        store._track(p, kind)
        store.require(rel)

    def dom(store, params_, panels):
        _w(store, "peru_nowcast_official.csv", "as_of,value\n2026-08-04,2.7\n",
           "official-nowcast")
        return ["- domestic ok"]

    def chain(store, params_):
        _w(store, "blocks/china_path_uncertainty.csv", "quarter\n2026Q3\n", "block")
        store.blocks = {"china": store.root / "blocks/china_path_uncertainty.csv"}
        return ["- chain ok"]

    def var_fan(store, params_):
        _w(store, "peru_gdp_var_fan.csv", "h,quarter,median\n0,2026Q3,2.7\n", "var-fan")
        return ["- fan ok"]

    def cyc(store, params_):
        _w(store, "cycle/peru_output_gap.json", "{}", "output-gap")
        return ["- cycle ok"]

    def rep(store, params_, whatsnew, lines, timings):
        assert lines == ["- satellites ok", "- domestic ok", "- chain ok", "- fan ok",
                         "- cycle ok"]
        _w(store, "report.md", "# r", "report")

    monkeypatch.setattr(s_now, "satellites", lambda store, params_, panels: ["- satellites ok"])
    monkeypatch.setattr(s_now, "domestic", dom)
    monkeypatch.setattr(s_fc, "blocks", chain)
    monkeypatch.setattr(s_fc, "bvar_fan", var_fan)
    monkeypatch.setattr(s_cyc, "run", cyc)
    monkeypatch.setattr(s_rep, "run", rep)

    from pipeline.main import main

    root = main(as_of="2026-08-04", run_id="2026-08-04__integration")
    assert (root / "_SUCCESS").exists()
    assert (tmp_path / "runs" / "latest").resolve() == root.resolve()
    man = json.loads((root / "manifest.json").read_text())
    assert set(man["required"]) >= {"peru_nowcast_official.csv", "peru_gdp_var_fan.csv",
                                    "blocks/china_path_uncertainty.csv",
                                    "cycle/peru_output_gap.json", "report.md"}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["runs"]   # nothing outside


def test_report_quotes_the_published_numbers(tmp_path):
    """report.md's Peru path follows the site's rule: h=0 the official nowcast with
    its anchored two-piece-normal bands, h>=1 the BVAR fan's quantiles."""
    import pandas as pd

    from pipeline.stages import report as R

    pd.DataFrame([{"quarter": "2026Q4", "as_of": "2026-12-04", "days_to_publication": -78,
                   "value": 3.1878, "mode": 3.1878, "sigma_left": 1.0957,
                   "sigma_right": 0.839, "adaptive_name": "Ensemble",
                   "member_values": "DFM (m/m):3.186|BVAR (monthly):2.517",
                   "information_index": 0.649}]).to_csv(
        tmp_path / "peru_nowcast_official.csv", index=False)
    q = {"lo90": 0.52, "lo60": 1.63, "lo30": 2.26, "median": 2.78, "hi30": 3.31,
         "hi60": 3.93, "hi90": 5.02}
    pd.DataFrame([{"origin": "2026-12-04", "h": 0, "quarter": "2026Q4", **q},
                  {"origin": "2026-12-04", "h": 1, "quarter": "2027Q1", **q}]).to_csv(
        tmp_path / "peru_gdp_var_fan.csv", index=False)
    path = R.published_path(tmp_path).round(2)
    assert list(path["central"]) == [3.19, 2.78]                    # h0 = the nowcast
    assert (path.loc[0, "lo60"], path.loc[0, "hi60"]) == (2.27, 3.89)
    assert (path.loc[1, "lo90"], path.loc[1, "hi90"]) == (0.52, 5.02)
    text = "\n".join(R.peru_section(tmp_path))
    assert "60% [2.27, 3.89]" in text and "| 2027Q1 | 1 | 2.78 |" in text
    assert "50%" not in text


def test_report_quotes_the_output_gap(tmp_path):
    """The cycle section quotes the nowcast quarter's gap and potential growth at
    the payload's band level, as the site's headline grid does."""
    import json

    from pipeline.stages import report as R

    b = lambda m: {"lo60": m - 0.8, "median": m, "hi60": m + 0.8}   # noqa: E731
    (tmp_path / "cycle").mkdir()
    (tmp_path / "cycle" / "peru_output_gap.json").write_text(json.dumps(
        {"bands": [60], "nowcast": {"quarter": "2026Q4", "gap": b(0.19),
                                    "potential_yoy": b(2.85), "potential_2y": b(2.97)}}))
    text = "\n".join(R.cycle_section(tmp_path))
    assert "2026Q4: output gap +0.19, 60% [-0.61, +0.99]" in text
    assert "potential growth +2.85" in text
    assert "edition check will stop" in "\n".join(R.cycle_section(tmp_path / "none"))


def test_failed_run_is_quarantined(tmp_path, monkeypatch):
    from pipeline.config import params
    import pipeline.lib.availability as pf

    monkeypatch.setattr(params, "RUNS_DIR", tmp_path)
    # a VALID selection (nowcast has no dependencies) whose preflight fails:
    # the quarantine path, not the config-validation path
    monkeypatch.setattr(params, "STAGES",
                        {k: False for k in params.STAGES} | {"nowcast": True})
    monkeypatch.setattr(params, "UPDATE_LATEST_SYMLINK", True)
    monkeypatch.setattr(pf, "run_preflight",
                        lambda store, params: (_ for _ in ()).throw(
                            RuntimeError("synthetic preflight failure")))

    from pipeline.main import main

    with pytest.raises(RuntimeError, match="synthetic preflight"):
        main(as_of="2026-08-04", run_id="2026-08-04__fail")

    assert not (tmp_path / "2026-08-04__fail").exists()
    assert not (tmp_path / "latest").exists()
    staged = tmp_path / ".staging" / "2026-08-04__fail"
    assert (staged / "_FAILED").exists()
    man = json.loads((staged / "manifest.json").read_text())
    assert man["status"] == "failed"
    assert man["stage_status"]["preflight"] == "failed"
