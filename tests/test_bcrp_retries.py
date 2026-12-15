"""BCRPData downloads: a dropped connection is retried, and a dead portal says so."""

import re
from pathlib import Path

import pandas as pd
import pytest

MacroPy = pytest.importorskip("MacroPy")

from data.sources import bcrp  # noqa: E402
from data.sources.base import SourceError  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


def _portal(monkeypatch, answers):
    calls = []

    def fake(*args, **kwargs):
        calls.append((args, kwargs))
        return answers[min(len(calls), len(answers)) - 1]

    monkeypatch.setattr(MacroPy, "get_bcrp_data", fake)
    monkeypatch.setattr(bcrp, "RETRY_WAITS", (0, 0, 0))
    return calls


def test_a_dropped_connection_is_retried(monkeypatch):
    ok = pd.DataFrame({"date": ["2026-10-01"], "x": [1.0]})
    calls = _portal(monkeypatch, [None, None, ok])
    assert bcrp.get_bcrp_data(["x"], frequency="M") is ok
    assert calls == [((["x"],), {"frequency": "M"})] * 3


def test_a_dead_portal_raises_instead_of_returning_none(monkeypatch):
    calls = _portal(monkeypatch, [None])
    with pytest.raises(SourceError, match="after 3 attempts"):
        bcrp.get_bcrp_data(["x"])
    assert len(calls) == 3


def test_a_defect_is_not_retried(monkeypatch):
    calls = []

    def broken(*args, **kwargs):
        calls.append(1)
        raise ValueError("invalid frequency")

    monkeypatch.setattr(MacroPy, "get_bcrp_data", broken)
    with pytest.raises(ValueError):
        bcrp.get_bcrp_data(["x"])
    assert len(calls) == 1


def test_no_download_bypasses_the_retries():
    direct = re.compile(r"from MacroPy import[^\n]*get_bcrp_data")
    for pkg in ("core", "data", "nowcast", "forecast", "cycle", "pipeline", "publish"):
        for p in (REPO / pkg).rglob("*.py"):
            assert not direct.search(p.read_text()), p
