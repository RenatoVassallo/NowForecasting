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


def test_the_agent_can_cover_a_machine_that_travels(barcelona):
    assert ps.local_hours(8, 2027) == [14, 15]
    assert ps.local_hours(8, 2027, zone="Asia/Tokyo") == [22]


def test_the_change_of_calendar_keeps_the_published_readings():
    import pandas as pd

    from nowcast.release_cycle import calendar_origins
    from publish.site_export import PUBLICATION_CALENDAR, next_update

    got = calendar_origins(pd.Timestamp("2026-11-01"), pd.Timestamp("2027-02-05"), PUBLICATION_CALENDAR)
    assert [str(d.date()) for d in got] == ["2026-11-08", "2026-11-22", "2026-12-08", "2026-12-15",
                                            "2027-01-02", "2027-01-16", "2027-02-02"]
    assert next_update("2026-12-15") == "2027-01-02"
    # the old slots of December belong to the extraordinary edition's cycle: nothing to do
    for d in (16, 22):
        assert ps.cycle_day(dt.date(2026, 12, d)) == dt.date(2026, 12, 15)
    assert ps.cycle_day(dt.date(2027, 1, 2)) == dt.date(2027, 1, 2)
    assert ps.cycle_day(dt.date(2027, 2, 1)) == dt.date(2027, 1, 16)
