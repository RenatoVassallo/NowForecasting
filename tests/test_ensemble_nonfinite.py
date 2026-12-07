"""The Peru headline Ensemble never inherits a non-finite member forecast.

The lab DFM (m/m) back-test returned +inf at five 2020 origins: on samples that
hold the unmasked COVID collapse, the unconstrained EM picks an explosive factor
VAR (spectral radius 1.29 at 2020Q1 lead -1, 0.92 a quarter earlier), the
smoothed states reach 1e20 and exp() of the chained m/m path overflows. In
production two layers stop it: the level challengers' guard turns a
non-finite or implausible nowcast into NaN (tests/test_state_space_challengers.py)
and the equal-weight combine (MIDAS ``combine_release_cycle``, called by
``nowcast.release_cycle.adaptive_combine``) masks non-finite members. These
tests pin the second layer, so a MIDAS upgrade cannot silently change it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nowcast.release_cycle import combine_release_cycle
from pipeline.config import metadata

MEMBERS = list(metadata.ADAPTIVE_MEMBERS["peru_gdp"])


def _rc(bad):
    """A realized 2019Q4 origin, then two live 2020Q1 origins; the first member is
    ``bad`` at the second."""
    rows = [dict(ref_quarter=pd.Timestamp("2019-12-01"), origin_date=pd.Timestamp("2020-01-15"),
                 days_to_publication=-30, model=m, y_true=2.0, y_hat=v, info_index=0.5)
            for m, v in zip(MEMBERS, [1.5, 2.5, 3.0])]
    for o, dtp, first in [("2020-04-01", -45, 1.0), ("2020-05-01", -15, bad)]:
        for m, v in zip(MEMBERS, [first, 2.0, 4.0]):
            rows.append(dict(ref_quarter=pd.Timestamp("2020-03-01"), origin_date=pd.Timestamp(o),
                             days_to_publication=dtp, model=m, y_true=np.nan, y_hat=v,
                             info_index=0.5))
    return pd.DataFrame(rows)


def test_peru_headline_is_the_equal_weight_mean_of_three_members():
    assert len(MEMBERS) == 3
    spec = metadata.combo("peru_gdp")
    assert spec["method"] == "equal"


@pytest.mark.parametrize("bad", [np.inf, -np.inf, np.nan])
def test_equal_combine_drops_a_non_finite_member(bad):
    out, w = combine_release_cycle(_rc(bad), MEMBERS, method="equal", name="Ensemble")
    y = out.set_index("days_to_publication")["y_hat"]
    assert y[-30] == pytest.approx((1.5 + 2.5 + 3.0) / 3)
    assert np.isfinite(y).all()
    assert y[-45] == pytest.approx((1.0 + 2.0 + 4.0) / 3)    # finite origin: unchanged
    assert y[-15] == pytest.approx((2.0 + 4.0) / 2)          # mean of the finite members
    assert np.allclose(w[MEMBERS].to_numpy(), 1 / 3, atol=1e-3)


def test_equal_combine_is_nan_when_every_member_is_non_finite():
    rc = _rc(np.inf)
    rc.loc[rc.days_to_publication == -15, "y_hat"] = [np.inf, np.nan, -np.inf]
    out, _ = combine_release_cycle(rc, MEMBERS, method="equal", name="Ensemble")
    y = out.set_index("days_to_publication")["y_hat"]
    assert np.isnan(y[-15]) and np.isfinite(y[-45])
