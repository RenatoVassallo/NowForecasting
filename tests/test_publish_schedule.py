"""The scheduled publication is anchored to Lima time, whatever the machine's zone."""

from __future__ import annotations

import datetime as dt
import os
import time

import pytest

from publish import publish_site as ps


@pytest.fixture
def barcelona():
    old = os.environ.get("TZ")
    os.environ["TZ"] = "Europe/Madrid"
    time.tzset()
    yield
    if old is None:
        os.environ.pop("TZ")
    else:
        os.environ["TZ"] = old
    time.tzset()


def test_ten_in_lima_is_sixteen_or_seventeen_in_barcelona(barcelona):
    assert ps.local_hours(10, 2027) == [16, 17]


def test_slot_before_the_lima_hour_does_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(ps, "lima_now", lambda: dt.datetime(2027, 6, 8, 9, 0, tzinfo=ps.LIMA))
    monkeypatch.setattr(ps, "LOGS", tmp_path / "logs")
    rc = ps.main(["run", "--site", str(tmp_path), "--not-before-lima", "10"])
    assert rc == 0 and not (tmp_path / "logs").exists()     # returned before any work
