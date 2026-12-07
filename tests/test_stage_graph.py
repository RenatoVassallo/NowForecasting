"""F6: the stage configuration is validated BEFORE any output exists.

Stages form a dependency graph (forecast needs nowcast, cycle needs both,
report needs all three). An incoherent selection refuses up front instead of failing deep
inside a stage.
"""

from __future__ import annotations

import pytest

from pipeline.lib.run import StageConfigError, validate_stages


FULL = {"data": True, "nowcast": True, "forecast": True, "cycle": True, "report": True}


def test_full_run_is_valid():
    validate_stages(FULL)


def test_report_without_the_cycle_is_refused():
    with pytest.raises(StageConfigError, match="report"):
        validate_stages(FULL | {"cycle": False})


def test_cycle_without_the_forecast_is_refused():
    with pytest.raises(StageConfigError, match="cycle"):
        validate_stages({"nowcast": True, "forecast": False, "cycle": True})


def test_report_only_is_refused():
    with pytest.raises(StageConfigError, match="report"):
        validate_stages({"data": False, "nowcast": False, "forecast": False, "report": True})


def test_forecast_without_nowcast_is_refused():
    with pytest.raises(StageConfigError, match="forecast"):
        validate_stages({"data": False, "nowcast": False, "forecast": True, "report": False})


def test_retired_stages_are_unknown():
    with pytest.raises(StageConfigError, match="unknown"):
        validate_stages({"nowcast": True, "forecast": True, "fanchart": True})


def test_estimation_only_selections_are_valid():
    validate_stages({"data": True, "nowcast": False, "forecast": False, "report": False})
    validate_stages({"data": False, "nowcast": True, "forecast": True, "report": False})


def test_main_refuses_incoherent_config_before_any_output(tmp_path, monkeypatch):
    from pipeline.config import params

    monkeypatch.setattr(params, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(params, "STAGES",
                        {"data": False, "nowcast": False, "forecast": False, "report": True})
    from pipeline.main import main

    with pytest.raises(StageConfigError):
        main(as_of="2026-08-04", run_id="2026-08-04__bad")
    assert not any(tmp_path.rglob("*")), "no output may exist for an invalid config"
