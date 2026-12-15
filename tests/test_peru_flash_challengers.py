"""The INEI flash feeds ONLY scoreboard-only challengers: it must never block.

* a missing INEI store leaves the Peru panel loadable, with the two flash
  columns ABSENT and a loud message, and the flash bridge reports no value
  (never a silent M-AR);
* a stale or failing flash row in the availability table warns in the
  preflight and never enters the blocking set;
* the challengers are in the production ladder but NOT in Adaptive-IC.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pipeline.config import metadata
from pipeline.lib import availability as preflight
from data.targets import peru_gdp as tgt

FLASH = metadata.PERU_FLASH
SECTORAL = "Bridge (INEI flash, sectoral)"
LEVELS = ["pbim_prim_sa", "pbim_noprim_sa"]


def test_sectoral_is_a_member_and_benchmarks_are_not():
    peru = metadata.MODELS["peru_gdp"]
    members = metadata.ADAPTIVE_MEMBERS["peru_gdp"]
    assert "M-AR" in peru and SECTORAL in peru and "RW" in peru
    assert "Bridge (INEI flash)" not in peru          # nested by the sectoral model
    assert SECTORAL in members and not {"RW", "M-AR"} & set(members)


def test_missing_inei_store_does_not_fail_the_panel(tmp_path, monkeypatch, capsys):
    if not (tgt.PROCESSED_DIR / "monthly_panel_spec3.parquet").exists():
        pytest.skip("private data layer absent (public clone)")
    import data.sources.inei as inei

    monkeypatch.setattr(inei, "DEFAULT_CACHE_DIR", tmp_path / "no_inei_store")
    monthly, quarterly, panel = tgt.load_panel()
    assert not set(FLASH) & set(monthly.columns)
    assert "g_pbim_yoy" in monthly.columns and quarterly[tgt.TARGET].notna().any()
    assert "INEI flash block unavailable" in capsys.readouterr().out

    from MIDAS.realtime import RealtimeEngine
    from pipeline.lib import models as modelset

    models = modelset.build({k: metadata.MODELS["peru_gdp"][k]
                             for k in ("M-AR", SECTORAL)})
    info = RealtimeEngine(panel).information_set(pd.Timestamp("2019-12-10"), tgt.TARGET,
                                                 target_period=pd.Timestamp("2019-12-01"))
    sect = models[SECTORAL].fit(info).nowcast(info)
    assert np.isnan(sect.mean) and sect.extra["absent_inputs"] == FLASH
    assert np.isfinite(models["M-AR"].fit(info).nowcast(info).mean)   # needs no flash


def test_flash_present_in_the_default_panel():
    if not (tgt.PROCESSED_DIR / "monthly_panel_spec3.parquet").exists():
        pytest.skip("private data layer absent (public clone)")
    monthly, _, panel = tgt.load_panel()
    assert set(FLASH) <= set(monthly.columns)
    assert all(panel.delay_of(c) == tgt.INEI_FLASH_DELAY_DAYS for c in FLASH)
    m0, _, _ = tgt.load_panel(inei_flash=False)
    assert not set(FLASH) & set(m0.columns)
    assert set(LEVELS) <= set(monthly.columns)
    assert all(panel.delay_of(c) == tgt.MONTHLY_GDP_DELAY_DAYS for c in LEVELS)


def test_sectoral_challenger_present_by_default_and_finite():
    if not (tgt.PROCESSED_DIR / "monthly_panel_spec3.parquet").exists():
        pytest.skip("private data layer absent (public clone)")
    from MIDAS.realtime import RealtimeEngine
    from pipeline.lib import models as modelset

    _, _, panel = tgt.load_panel()
    mod = modelset.build({SECTORAL: metadata.MODELS["peru_gdp"][SECTORAL]})[SECTORAL]
    info = RealtimeEngine(panel).information_set(pd.Timestamp("2019-12-10"), tgt.TARGET,
                                                 target_period=pd.Timestamp("2019-12-01"))
    res = mod.fit(info).nowcast(info)
    assert np.isfinite(res.mean)
    assert res.extra["source"][pd.Timestamp("2019-10-01")] == "nonprimary:flash+primary:ar"


def test_missing_sector_levels_give_nan_and_a_warning(monkeypatch, capsys):
    if not (tgt.PROCESSED_DIR / "monthly_panel_spec3.parquet").exists():
        pytest.skip("private data layer absent (public clone)")
    from MIDAS.realtime import RealtimeEngine
    from pipeline.lib import models as modelset

    real = tgt.load_processed

    def no_sectors():
        m, q, m_sa, mm = real()
        return m, q, m_sa.drop(columns=["pbim_prim", "pbim_noprim"]), mm

    monkeypatch.setattr(tgt, "load_processed", no_sectors)
    monthly, _, panel = tgt.load_panel()
    assert not set(LEVELS) & set(monthly.columns)
    assert set(FLASH) <= set(monthly.columns)
    assert "primary/non-primary GDP levels block unavailable" in capsys.readouterr().out
    models = modelset.build({k: metadata.MODELS["peru_gdp"][k] for k in (SECTORAL, "M-AR")})
    info = RealtimeEngine(panel).information_set(pd.Timestamp("2019-12-10"), tgt.TARGET,
                                                 target_period=pd.Timestamp("2019-12-01"))
    sect = models[SECTORAL].fit(info).nowcast(info)
    assert np.isnan(sect.mean) and sect.extra["absent_inputs"] == LEVELS
    assert np.isfinite(models["M-AR"].fit(info).nowcast(info).mean)


def _registry():
    req = {"internal_code": "g_pbim_yoy", "required_for_publication": True,
           "monitor": {"type": "target_panel"}}
    chal = [{"internal_code": c, "required_for_publication": False,
             "monitor": {"type": "target_panel", "warn_if_stale": True}} for c in FLASH + LEVELS]
    return {"series": [req] + chal}


def test_stale_flash_warns_and_never_blocks():
    table = pd.DataFrame([
        {"internal_code": "g_pbim_yoy", "status": "successfully_updated", "detail": "", "days_late": 0},
        {"internal_code": FLASH[0], "status": "stale_observation",
         "detail": "cache ends at 2026-09", "days_late": 40},
        {"internal_code": FLASH[1], "status": "validation_failure",
         "detail": "monitored column absent", "days_late": np.nan},
    ])
    offenders, waived, tolerated, unknown = preflight.evaluate(table, _registry())
    assert offenders == [] and tolerated == []
    warned = preflight.challenger_warnings(table, _registry())
    assert len(warned) == 2 and all(any(c in w for c in FLASH) for w in warned)


def test_headline_input_still_blocks():
    table = pd.DataFrame([
        {"internal_code": "g_pbim_yoy", "status": "stale_observation",
         "detail": "cache ends at 2026-08", "days_late": 60},
        {"internal_code": FLASH[0], "status": "successfully_updated", "detail": "", "days_late": 0},
    ])
    offenders, *_ = preflight.evaluate(table, _registry())
    assert offenders and offenders[0].startswith("g_pbim_yoy")
    assert preflight.challenger_warnings(table, _registry()) == []


def test_challenger_columns_stay_out_of_the_information_index():
    """Adding challenger-only columns must not move the headline's information
    index: with ``Target.index_exclude`` the index equals the one computed on the
    panel without those columns, cell for cell."""
    from MIDAS import add_information_index
    from nowcast.release_cycle import index_panel

    assert set(tgt.SPEC.index_exclude) == (set(f"inei_{c}" for c in tgt.INEI_FLASH) | set(LEVELS)
                                           | set(tgt.NSA_LEVELS) | set(tgt.INEI_NSA_LEVELS))
    rng = pd.date_range("2018-01-01", "2020-12-01", freq="MS")
    base = pd.DataFrame({"a": np.arange(len(rng), dtype=float)}, index=rng)
    with_ch = base.assign(**{c: 1.0 for c in tgt.SPEC.index_exclude})

    class P:
        def __init__(self, m):
            self.monthly = m

        def delays(self):
            return pd.Series(10, index=self.monthly.columns.union(list(tgt.SPEC.index_exclude)))

    rc = pd.DataFrame({"ref_quarter": [pd.Timestamp("2020-12-01")] * 3,
                       "origin_date": pd.to_datetime(["2020-10-15", "2020-11-15", "2020-12-20"]),
                       "model": "RW"})
    with_ch.loc["2020-11-01":, list(tgt.SPEC.index_exclude)] = np.nan   # challengers lag
    ref = add_information_index(rc, P(base), window_months=6).info_index.to_numpy()
    raw = add_information_index(rc, P(with_ch), window_months=6).info_index.to_numpy()
    got = add_information_index(rc, index_panel(P(with_ch), tgt.SPEC.index_exclude),
                                window_months=6).info_index.to_numpy()
    assert not np.allclose(raw, ref)          # the coupling the exclusion removes
    np.testing.assert_array_equal(got, ref)
