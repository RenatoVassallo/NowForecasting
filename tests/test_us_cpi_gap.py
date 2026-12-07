"""US CPI YoY across the October-2025 BLS publication gap.

BLS never published the October 2025 CPI (2025 federal shutdown), so FRED's
CPIAUCSL is blank there. The derived 12-month YoY must still be defined a year
later (October 2026 is published); otherwise the availability preflight sees
``us_cpi_yoy`` as stale although the source is current.
"""

import numpy as np
import pandas as pd

from data.targets.usa import bridge_skipped_months


def _cpi():
    idx = pd.date_range("2024-09-01", "2026-11-01", freq="MS")
    s = pd.Series(np.linspace(300.0, 340.0, len(idx)), index=idx)
    s.loc["2025-10-01"] = np.nan          # the skipped BLS month
    s.loc["2026-11-01"] = np.nan          # not yet released: must stay missing
    return s


def test_single_interior_gap_is_geometric_midpoint():
    s = _cpi()
    out = bridge_skipped_months(s)
    sep, nov = s.loc["2025-09-01"], s.loc["2025-11-01"]
    assert np.isclose(out.loc["2025-10-01"], np.sqrt(sep * nov))
    # published values untouched, trailing (unreleased) month stays missing
    pd.testing.assert_series_equal(out.drop(pd.Timestamp("2025-10-01")),
                                   s.drop(pd.Timestamp("2025-10-01")))
    assert np.isnan(out.loc["2026-11-01"])


def test_yoy_defined_one_year_after_the_gap():
    out = bridge_skipped_months(_cpi())
    yoy = 100.0 * (out / out.shift(12) - 1.0)
    assert np.isfinite(yoy.loc["2026-10-01"])
    assert np.isfinite(yoy.loc["2025-10-01"])
    assert np.isnan(yoy.loc["2026-11-01"])


def test_longer_runs_and_edges_are_not_invented():
    idx = pd.date_range("2025-01-01", periods=8, freq="MS")
    s = pd.Series([np.nan, 100.0, np.nan, np.nan, 103.0, 104.0, 105.0, np.nan],
                  index=idx)
    out = bridge_skipped_months(s, max_gap=1)
    assert np.isnan(out.iloc[0])           # leading edge
    assert out.iloc[2:4].isna().all()      # two-month run exceeds max_gap
    assert np.isnan(out.iloc[-1])          # trailing edge (unreleased)


def test_no_gap_is_identity():
    s = pd.Series([1.0, 2.0, 3.0],
                  index=pd.date_range("2026-01-01", periods=3, freq="MS"))
    pd.testing.assert_series_equal(bridge_skipped_months(s), s)
