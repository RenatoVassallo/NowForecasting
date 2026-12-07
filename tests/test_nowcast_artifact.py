"""Task 7: one official Peru nowcast artifact.

The headline Adaptive-IC and the fan's first node published different
ensembles under one label. The artifact is now generated once by the nowcast
stage and consumed by the fan, figures and report; these tests pin its
contract: value identity with the newest live Adaptive-IC origin, recorded
members and weights, the documented missing-member renormalization, and the
as-of coherence check on the consumer side. Under the exact-origin
contract (G1) the artifact's origin equals the as-of, so fixtures pass the
newest live origin as as_of.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pipeline.lib.nowcast_artifact import load_official, official_from

MEMBERS = ["RW", "Bridge(leaders)", "P-MIDAS(leaders)"]
ANAME = "Adaptive-IC"


def _inputs(rw_live=2.2):
    origins = pd.to_datetime(["2026-07-16", "2026-07-23", "2026-07-30"])
    ref = pd.Timestamp("2026-06-01")                      # 2026Q2 end-month stamp
    rows = []
    for o, dtp in zip(origins, [-36, -29, -22]):
        for m, v in [("RW", rw_live), ("Bridge(leaders)", 2.6),
                     ("P-MIDAS(leaders)", 2.8), (ANAME, 2.64)]:
            rows.append(dict(ref_quarter=ref, origin_date=o, days_to_publication=dtp,
                             model=m, y_true=np.nan, y_hat=v, info_index=0.9))
    hist = [dict(ref_quarter=pd.Timestamp("2026-03-01"), origin_date=pd.Timestamp("2026-05-01"),
                 days_to_publication=-21, model=m, y_true=3.5, y_hat=3.4, info_index=0.9)
            for m in MEMBERS + [ANAME]]
    nowcasts = pd.DataFrame(rows + hist)
    weights = pd.DataFrame([{"ref_quarter": ref, "bin": 3, "info_lo": 0.75, "info_hi": 1.0,
                             "RW": 0.2, "Bridge(leaders)": 0.5, "P-MIDAS(leaders)": 0.3}])
    pools = {(pd.Timestamp("2026-03-01"), 3): np.random.default_rng(3).normal(0, 0.5, 40)}
    return nowcasts, weights, pools


def test_value_is_the_newest_live_adaptive_origin():
    nowcasts, weights, pools = _inputs()
    art = official_from(nowcasts, weights, pools, members=MEMBERS,
                        adaptive_name=ANAME, as_of="2026-07-30").iloc[0]
    assert art["value"] == pytest.approx(2.64)
    assert art["quarter"] == "2026Q2"
    assert art["origin_date"] == "2026-07-30"
    assert art["members"] == "+".join(MEMBERS)
    assert art["information_bin"] == 3
    assert art["sigma_left"] > 0 and art["sigma_right"] > 0
    realized = dict(kv.split(":") for kv in art["weights_realized"].split("|"))
    assert sum(float(v) for v in realized.values()) == pytest.approx(1.0, abs=2e-3)


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_missing_member_weight_renormalizes_proportionally(bad):
    nowcasts, weights, pools = _inputs(rw_live=bad)
    with pytest.warns(RuntimeWarning, match="2 of 3 members; missing .*RW"):
        art = official_from(nowcasts, weights, pools, members=MEMBERS,
                            adaptive_name=ANAME, as_of="2026-07-30").iloc[0]
    assert art["missing_members"] == "RW"
    realized = {k: float(v) for k, v in
                (kv.split(":") for kv in art["weights_realized"].split("|"))}
    assert realized["RW"] == 0.0
    # learned 0.5 / 0.3 renormalized over the surviving 0.8
    assert realized["Bridge(leaders)"] == pytest.approx(0.5 / 0.8, abs=1e-3)
    assert realized["P-MIDAS(leaders)"] == pytest.approx(0.3 / 0.8, abs=1e-3)


def test_consumer_rejects_a_stale_as_of(tmp_path):
    nowcasts, weights, pools = _inputs()
    frame = official_from(nowcasts, weights, pools, members=MEMBERS,
                          adaptive_name=ANAME, as_of="2026-07-30")
    p = tmp_path / "official.csv"
    frame.to_csv(p, index=False)
    row = load_official(expected_as_of="2026-07-30", path=p)
    assert float(row["value"]) == pytest.approx(2.64)
    with pytest.raises(ValueError, match="information set"):
        load_official(expected_as_of="2026-08-03", path=p)
    with pytest.raises(FileNotFoundError):
        load_official(expected_as_of="2026-07-30", path=tmp_path / "absent.csv")


def test_density_is_anchored_at_the_point_nowcast():
    """The published density's mode IS the point nowcast (since 2026-12-04): a
    biased pool moves the skew, never the location, so every band holds the
    headline. The scales are the closed-form anchored MLE."""
    from forecast.fan_mc import fit_tpn_anchored, tpn_scales, tpn_shortest_bands
    from scipy import optimize

    nowcasts, weights, pools = _inputs()
    pool = next(iter(pools.values())) - 0.3             # a pool that over-predicts
    pools = {k: pool for k in pools}
    art = official_from(nowcasts, weights, pools, members=MEMBERS,
                        adaptive_name=ANAME, as_of="2026-07-30").iloc[0]
    assert art["mode"] == pytest.approx(art["value"], abs=1e-4)
    assert art["sigma_left"] > art["sigma_right"]       # the bias shows as downside skew
    lo, hi = tpn_shortest_bands(np.array([art["mode"]]), np.array([art["sigma_left"]]),
                                np.array([art["sigma_right"]]), (0.3, 0.6, 0.9))
    assert (lo[0] <= art["value"]).all() and (art["value"] <= hi[0]).all()
    # the closed form is the numerical MLE with the mode held fixed
    x = 2.64 + pool
    def negll(th):
        sl, sr = tpn_scales(np.exp(th[0]), np.tanh(th[1]))
        sig = np.where(x <= 2.64, sl, sr)
        return float(np.sum(((x - 2.64) / sig) ** 2) / 2 + x.size * np.log(sl + sr))
    r = optimize.minimize(negll, [0.0, 0.0], method="Nelder-Mead",
                          options={"xatol": 1e-10, "fatol": 1e-12, "maxiter": 8000})
    sl, sr = tpn_scales(np.exp(r.x[0]), np.tanh(r.x[1]))
    fit = fit_tpn_anchored(x, 2.64)
    assert fit["sigma_left"] == pytest.approx(float(sl), rel=1e-4)
    assert fit["sigma_right"] == pytest.approx(float(sr), rel=1e-4)
    assert art["sigma_left"] == pytest.approx(fit["sigma_left"], abs=1e-4)
    # too few errors for a TPN: a normal at the anchor, sd = RMS error
    small = {k: pool[:10] for k in pools}
    art2 = official_from(nowcasts, weights, small, members=MEMBERS,
                         adaptive_name=ANAME, as_of="2026-07-30").iloc[0]
    assert art2["mode"] == pytest.approx(art2["value"], abs=1e-4)
    assert art2["sigma_left"] == art2["sigma_right"]
    assert art2["sigma_left"] == pytest.approx(float(np.sqrt(np.mean(pool[:10] ** 2))), abs=1e-4)


def test_no_warning_when_every_member_is_finite(recwarn):
    nowcasts, weights, pools = _inputs()
    official_from(nowcasts, weights, pools, members=MEMBERS,
                  adaptive_name=ANAME, as_of="2026-07-30")
    assert not [w for w in recwarn if "members; missing" in str(w.message)]


@pytest.mark.parametrize("bad", [np.inf, -np.inf])
def test_non_finite_headline_stops_the_artifact(bad):
    nowcasts, weights, pools = _inputs()
    nowcasts.loc[nowcasts.model == ANAME, "y_hat"] = bad
    with pytest.raises(RuntimeError, match="non-finite official"):
        official_from(nowcasts, weights, pools, members=MEMBERS,
                      adaptive_name=ANAME, as_of="2026-07-30")


def test_missing_member_is_a_warning_line_in_the_report(tmp_path):
    from pipeline.stages.nowcast import missing_members_line

    nowcasts, weights, pools = _inputs()
    p = tmp_path / "official.csv"
    official_from(nowcasts, weights, pools, members=MEMBERS,
                  adaptive_name=ANAME, as_of="2026-07-30").to_csv(p, index=False)
    assert missing_members_line(p) == ""
    nowcasts, weights, pools = _inputs(rw_live=np.inf)
    with pytest.warns(RuntimeWarning):
        art = official_from(nowcasts, weights, pools, members=MEMBERS,
                            adaptive_name=ANAME, as_of="2026-07-30")
    art.to_csv(p, index=False)
    line = missing_members_line(p)
    assert line.startswith("- WARNING") and "WITHOUT RW" in line and ANAME in line


def test_outlier_member_is_dropped_reweighted_and_reported(tmp_path):
    from pipeline.stages.nowcast import missing_members_line

    nowcasts, weights, pools = _inputs(rw_live=-40.0)          # RW 40+ pp below the others
    with pytest.warns(RuntimeWarning, match=r"2 of 3 members.*dropped .*RW"):
        art = official_from(nowcasts, weights, pools, members=MEMBERS,
                            adaptive_name=ANAME, as_of="2026-07-30", outlier_pp=9.0)
    row = art.iloc[0]
    assert row["dropped_members"] == "RW" and row["missing_members"] == ""
    realized = {k: float(v) for k, v in
                (kv.split(":") for kv in row["weights_realized"].split("|"))}
    assert realized["RW"] == 0.0
    assert realized["Bridge(leaders)"] == pytest.approx(0.5 / 0.8, abs=1e-3)
    p = tmp_path / "official.csv"
    art.to_csv(p, index=False)
    line = missing_members_line(p)
    assert "WITHOUT RW (more than 9.0 pp" in line


def test_outlier_rule_is_silent_on_close_members():
    nowcasts, weights, pools = _inputs()
    row = official_from(nowcasts, weights, pools, members=MEMBERS, adaptive_name=ANAME,
                        as_of="2026-07-30", outlier_pp=9.0).iloc[0]
    assert row["dropped_members"] == "" and row["outlier_pp"] == 9.0
