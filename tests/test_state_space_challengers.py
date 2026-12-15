"""The level-based models (nowcast/state_space.py) must never block, mislead or
silently fall back:

* DFM (m/m) and BVAR (monthly) are members of the Peru headline (an equal-weight
  mean with the sectoral flash bridge, since 2026-12-04); Level carry stays a
  research class, out of production;
* absent inputs give NaN with ``extra["absent_inputs"]`` (the panel block is
  fail-open: a missing raw-level cache leaves the panel loadable, loudly);
* an implausible nowcast (non-finite, or outside the released target history
  widened by ``guard_pp``) gives NaN with ``extra["implausible"]`` and a warning;
* the disk cache returns the identical value on a hit and MISSES when the data
  change (a revision must never be served from a stale record);
* every new column stays out of the headline information index.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import pytest

from pipeline.config import metadata
from pipeline.lib import models as modelset
from data.targets import peru_gdp as tgt

NEW = ["DFM (m/m)", "BVAR (monthly)"]
NEW_COLUMNS = list(tgt.NSA_LEVELS) + list(tgt.INEI_NSA_LEVELS)


def _x13_available() -> bool:
    try:
        from nowcast.state_space import _x13_binary
        return _x13_binary() is not None
    except Exception:
        return False


def _synthetic_info(shift: float = 0.0) -> "InformationSet":
    """A seasonal NSA monthly level through 2019-11 and its quarterly YoY target."""
    from MIDAS.base import InformationSet

    idx = pd.date_range("2005-01-01", "2019-11-01", freq="MS")
    t = np.arange(len(idx))
    eps = np.random.default_rng(7).normal(0, 0.01, len(idx))     # X13 needs real noise
    level = 100 * np.exp(0.003 * t + 0.05 * np.sin(2 * np.pi * idx.month / 12)
                         + np.cumsum(eps) * 0.3 + eps)
    monthly = pd.DataFrame({"nsa_pbim": level}, index=idx)
    monthly.iloc[-1, 0] += shift                                  # a "revision"
    qm = monthly["nsa_pbim"].resample("QS").mean()
    q = (100 * np.log(qm / qm.shift(4))).dropna()
    q.index = q.index + pd.DateOffset(months=2)                   # MIDAS: end-month dating
    quarterly = pd.DataFrame({tgt.TARGET: q.loc[:"2019-09-01"]})
    return InformationSet(monthly=monthly, quarterly=quarterly, target=tgt.TARGET,
                          origin=pd.Timestamp("2019-12-20"),
                          target_period=pd.Timestamp("2019-12-01"))


def _carry(**kw):
    from nowcast.state_space import LevelCarryNowcaster
    return LevelCarryNowcaster(**{"level": "nsa_pbim", **kw})


def test_level_models_are_headline_members():
    peru = metadata.MODELS["peru_gdp"]
    assert set(NEW) <= set(peru) and "Level carry" not in peru
    assert metadata.ADAPTIVE_MEMBERS["peru_gdp"] == ["DFM (m/m)", "BVAR (monthly)",
                                                     "Bridge (INEI flash, sectoral)"]
    spec = metadata.combo("peru_gdp")
    assert spec["method"] == "equal" and spec["name"] == "Ensemble"
    assert metadata.combo("china")["name"] == "Adaptive-IC"       # China unchanged
    built = modelset.build({k: peru[k] for k in NEW})
    assert [built[k].name for k in NEW] == NEW


def test_index_exclude_covers_every_new_column():
    assert set(NEW_COLUMNS) <= set(tgt.SPEC.index_exclude)
    models = modelset.build({k: metadata.MODELS["peru_gdp"][k] for k in NEW})
    read = set().union(*(m.inputs() for m in models.values()))
    # every column the new models read is either challenger-only (excluded) or a
    # survey the panel already carried before them; none is both new and indexed
    assert read - set(tgt.SPEC.index_exclude) == {"exp_sec3m", "exp_eco3m", "exp_act",
                                                  "exp_ord", "exp_ven"}


def test_absent_inputs_give_nan_and_the_list():
    info = _synthetic_info()
    info.monthly = info.monthly.drop(columns=["nsa_pbim"])
    models = modelset.build({k: metadata.MODELS["peru_gdp"][k] for k in NEW})
    for name, mod in models.items():
        res = mod.fit(info).nowcast(info)
        assert np.isnan(res.mean), name
        assert "nsa_pbim" in res.extra["absent_inputs"], name
        assert set(res.extra["absent_inputs"]) == set(mod.inputs()), name


@pytest.mark.parametrize("bad", [1e3, -1e3, float("inf"), float("nan")])
def test_implausible_nowcast_is_nan_and_flagged(monkeypatch, bad):
    info = _synthetic_info()
    mod = _carry(cache_dir=None)
    monkeypatch.setattr(type(mod), "_compute", lambda self, i: (bad, None, {}))
    with pytest.warns(RuntimeWarning, match="implausible"):
        res = mod.fit(info).nowcast(info)
    assert np.isnan(res.mean)
    assert "implausible" in res.extra and len(res.extra["bounds"]) == 2


def test_plausible_nowcast_passes_the_guard(monkeypatch):
    info = _synthetic_info()
    mod = _carry(cache_dir=None)
    monkeypatch.setattr(type(mod), "_compute", lambda self, i: (2.5, 0.4, {}))
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        res = mod.fit(info).nowcast(info)
    assert res.mean == 2.5 and "implausible" not in res.extra


@pytest.mark.skipif(not _x13_available(), reason="x13as binary not available")
def test_cache_hit_is_identical_and_a_revision_misses(tmp_path, monkeypatch):
    monkeypatch.delenv("NOWCAST_CHALLENGER_CACHE", raising=False)
    mod = _carry(cache_dir=str(tmp_path))
    info = _synthetic_info()
    cold = mod.fit(info).nowcast(info)
    assert np.isfinite(cold.mean) and "cache" not in cold.extra
    files = list(tmp_path.rglob("*.json"))
    assert len(files) == 1

    warm = mod.fit(info).nowcast(info)
    assert warm.extra.get("cache") == "hit"
    assert warm.mean == cold.mean                                 # bit-identical

    revised = _synthetic_info(shift=0.5)
    rev = mod.fit(revised).nowcast(revised)
    assert "cache" not in rev.extra                               # a data change misses
    assert len(list(tmp_path.rglob("*.json"))) == 2
    assert rev.mean != cold.mean

    # a different origin or spec is a different key as well
    other = _carry(cache_dir=str(tmp_path), window=36)
    assert other._cache_path(info) != mod._cache_path(info)


def test_cache_can_be_disabled_by_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("NOWCAST_CHALLENGER_CACHE", "off")
    assert _carry(cache_dir=str(tmp_path))._cache_path(_synthetic_info()) is None


def test_missing_level_cache_does_not_fail_the_panel(monkeypatch, capsys):
    if not (tgt.PROCESSED_DIR / "monthly_panel_spec3.parquet").exists():
        pytest.skip("private data layer absent (public clone)")

    def gone(*a, **k):
        raise FileNotFoundError("monthly_raw_spec3.parquet")

    monkeypatch.setattr(tgt, "nsa_level_block", gone)
    monthly, quarterly, _ = tgt.load_panel()
    assert not set(tgt.NSA_LEVELS) & set(monthly.columns)
    assert set(tgt.INEI_NSA_LEVELS) <= set(monthly.columns)
    assert "g_pbim_yoy" in monthly.columns and quarterly[tgt.TARGET].notna().any()
    assert "NSA levels (level challengers) block unavailable" in capsys.readouterr().out


def test_new_columns_present_in_the_default_panel():
    if not (tgt.PROCESSED_DIR / "monthly_panel_spec3.parquet").exists():
        pytest.skip("private data layer absent (public clone)")
    monthly, _, panel = tgt.load_panel()
    assert set(NEW_COLUMNS) <= set(monthly.columns)
    assert panel.delay_of("nsa_pbim") == tgt.MONTHLY_GDP_DELAY_DAYS
    assert all(panel.delay_of(c) == tgt.INEI_FLASH_DELAY_DAYS for c in tgt.INEI_NSA_LEVELS)
    m0, _, _ = tgt.load_panel(level_challengers=False)
    assert not set(NEW_COLUMNS) & set(m0.columns)


@pytest.mark.skipif(not _x13_available(), reason="x13as binary not available")
def test_realtime_sa_reproduces_the_project_sa_on_the_full_sample():
    """The in-model X13 on the full released span equals the project's m_sa."""
    if not (tgt.PROCESSED_DIR / "monthly_panel_spec3.parquet").exists():
        pytest.skip("private data layer absent (public clone)")
    from nowcast.state_space import realtime_sa

    _, _, m_sa, _ = tgt.load_processed()
    monthly, _, _ = tgt.load_panel()
    got = realtime_sa(monthly["nsa_pbim"].rename("nsa_pbim"))
    ref = m_sa["pbim"].astype(float)
    ref.index = pd.DatetimeIndex(ref.index)
    common = got.dropna().index.intersection(ref.dropna().index)
    assert len(common) > 200
    np.testing.assert_allclose(got[common].to_numpy(), ref[common].to_numpy(), rtol=0, atol=1e-9)
