"""INEI publishes on fixed days of the month; the models mask with a day count. On every
edition day, and at every back-test origin, the two must agree: nothing published is
missed (January was, with 45 and 32 days) and nothing is read before its release."""

from __future__ import annotations

import pandas as pd
import pytest

from data.targets import peru_gdp as tgt
from publish import site_export as se

RULES = {"gdp_m": tgt.MONTHLY_GDP_DELAY_DAYS, "inei_flash": tgt.INEI_FLASH_DELAY_DAYS}
MONTHS = pd.period_range("2009-01", "2033-12", freq="M")


def _seen(month, lag, origin):
    return month.to_timestamp(how="end").normalize() + pd.Timedelta(days=lag) <= origin


@pytest.mark.parametrize("group", list(RULES))
def test_every_edition_reads_exactly_what_inei_has_published(group):
    for year in range(2027, 2033):
        for month in range(1, 13):
            for day in se.PUBLICATION_DAYS:
                e = pd.Timestamp(year, month, day)
                near = [m for m in MONTHS if abs((e.to_period("M") - m).n) <= 4]
                assert [_seen(m, RULES[group], e) for m in near] == \
                       [se.released_on(m, 0, group) <= e for m in near], e


@pytest.mark.parametrize("group", list(RULES))
def test_no_backtest_origin_reads_a_month_before_its_release(group):
    for q in pd.period_range("2010Q1", "2026Q4", freq="Q"):
        pub = q.to_timestamp(how="end").normalize() + pd.Timedelta(days=tgt.TARGET_DELAY_DAYS)
        for lead in (*range(15, 121, 15), 1):
            o = pub - pd.Timedelta(days=lead)
            for m in [m for m in MONTHS if abs((o.to_period("M") - m).n) <= 4]:
                assert not (_seen(m, RULES[group], o) and se.released_on(m, 0, group) > o), (o, m)
