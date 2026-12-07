"""The Peru Ensemble's outlier rule (2026-12-07).

With three finite members, a member more than ``outlier_pp`` (9 pp) from their
median is left out of the equal-weight mean. Pre-registered as twice the largest
normal-time deviation (4.08 pp, 2010-2026 ex-COVID), where it never fires; it is
insurance against absurd but finite member forecasts (the DFM gave -34.4 for
2008Q4 at lead -1 against +5.9) that the level guard's bounds, widened to
[-45.5, 45.4] by 2020Q2 and 2021Q2, now admit. The same rule must hold in the
combine, the official artifact, the news headline and the site's reconstruction.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nowcast.news import headline_members
from nowcast.release_cycle import combine_release_cycle, mask_outliers, outlier_members
from pipeline.config import metadata

MEMBERS = list(metadata.ADAPTIVE_MEMBERS["peru_gdp"])
DFM, BVAR, BRIDGE = MEMBERS


def test_peru_spec_carries_the_rule_and_china_does_not():
    assert metadata.combo("peru_gdp")["outlier_pp"] == 9.0
    assert metadata.combo("china").get("outlier_pp") is None


@pytest.mark.parametrize("vals, out", [
    ({DFM: -34.4, BVAR: 0.2, BRIDGE: 1.0}, [DFM]),        # the 2008Q4 case
    ({DFM: 3.0, BVAR: 4.0, BRIDGE: 12.9}, []),            # 8.9 pp from the median: kept
    ({DFM: 3.0, BVAR: 4.0, BRIDGE: 13.1}, [BRIDGE]),
    ({DFM: np.nan, BVAR: 0.2, BRIDGE: 40.0}, []),         # two finite members: no rule
    ({DFM: np.inf, BVAR: 0.2, BRIDGE: 40.0}, []),
    ({DFM: -30.0, BVAR: -28.0, BRIDGE: -31.0}, []),       # a crash all members see
])
def test_outlier_members(vals, out):
    assert outlier_members(vals, 9.0) == out


def test_no_rule_without_a_threshold():
    assert outlier_members({DFM: -600.0, BVAR: 0.2, BRIDGE: 1.0}, None) == []


def _rc():
    rows = [dict(ref_quarter=pd.Timestamp("2008-09-01"), origin_date=pd.Timestamp("2008-10-15"),
                 days_to_publication=-30, model=m, y_true=8.6, y_hat=v, info_index=0.5)
            for m, v in zip(MEMBERS, [8.0, 8.5, 9.0])]
    for o, d, vals in [("2009-01-10", -45, [-34.4, 0.2, 1.0]), ("2009-02-20", -1, [5.0, 6.0, 7.0])]:
        rows += [dict(ref_quarter=pd.Timestamp("2008-12-01"), origin_date=pd.Timestamp(o),
                      days_to_publication=d, model=m, y_true=5.9, y_hat=v, info_index=0.5)
                 for m, v in zip(MEMBERS, vals)]
    return pd.DataFrame(rows)


def test_mask_then_combine_leaves_the_outlier_out_of_the_mean_only():
    rc = _rc()
    masked, dropped = mask_outliers(rc, MEMBERS, 9.0)
    assert dropped[["days_to_publication", "model"]].values.tolist() == [[-45, DFM]]
    assert rc.y_hat.notna().all()                                    # input untouched
    out, _ = combine_release_cycle(masked, MEMBERS, method="equal", name="Ensemble")
    y = out.set_index("days_to_publication")["y_hat"]
    assert y[-45] == pytest.approx((0.2 + 1.0) / 2)
    assert y[-1] == pytest.approx(6.0) and y[-30] == pytest.approx(8.5)  # rule silent: plain mean


def test_mask_is_identity_without_a_threshold_or_an_outlier():
    rc = _rc()
    same, dropped = mask_outliers(rc, MEMBERS, None)
    assert same is rc and dropped.empty
    calm = rc[rc.days_to_publication != -45]
    same, dropped = mask_outliers(calm, MEMBERS, 9.0)
    assert same is calm and dropped.empty


def test_news_headline_uses_the_same_members():
    vals = {DFM: -34.4, BVAR: 0.2, BRIDGE: 1.0}
    assert headline_members(vals, 9.0) == [BVAR, BRIDGE]
    assert headline_members(vals, None) == MEMBERS
    assert headline_members({DFM: np.nan, BVAR: 0.2, BRIDGE: 1.0}, 9.0) == [BVAR, BRIDGE]


def test_site_reconstruction_applies_the_rule(monkeypatch):
    """publish/site_export.quarter_path refuses to publish when its weight
    reconstruction misses the headline by > 0.01 pp: it must drop the same member."""
    from publish import site_export as se

    monkeypatch.setattr(se, "COMBO", "Ensemble")
    rc = _rc()
    masked, _ = mask_outliers(rc, MEMBERS, 9.0)
    combo, w = combine_release_cycle(masked, MEMBERS, method="equal", name="Ensemble")
    nc = pd.concat([rc, combo.assign(info_index=0.5)], ignore_index=True)
    w["ref_quarter"] = pd.to_datetime(w["ref_quarter"])
    ref, path, check = se.quarter_path(nc, w, MEMBERS)
    assert ref == pd.Timestamp("2008-12-01") and check < 1e-9
    first = path[0]
    assert set(first["weights"]) == {BVAR, BRIDGE}
    assert first["value"] == pytest.approx(0.6)
