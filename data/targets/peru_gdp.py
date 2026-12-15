"""Peru domestic target: quarterly real GDP growth, YoY (`g_pbiq`).

Peru HAS a timely monthly GDP proxy (`g_pbim_yoy`, YoY of the SA monthly index),
so the proxy bridge is the workhorse; business surveys (7-day delay) add the
early signal. The heavy preprocessing (BCRP/FRED download, X13 SA, spec3
transforms) is cached under ``input/peru``; here we read those
caches and add the proxy.

This module is the reusable data interface used by ``notebooks/peru`` and the pipeline. Production models live in ``pipeline/config/metadata.py``.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from MIDAS import MetadataPanel, VariableMeta
from core.backtest import yoy_from_levels
from .base import Target

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = REPO_ROOT / "input" / "peru"

TARGET = "g_pbiq"
TARGET_DELAY_DAYS = 51          # quarterly GDP (BCRP national accounts)
# Monthly GDP: INEI's bulletin of the 15th of month m+2, 45 days after a 31-day month
# and 46 after a 30-day one (43 for January), read by data/sources/inei_gdp.py until
# BCRPData carries the month (about day 51, the lag used before 2026-12-15). 44 is the
# largest lag with which the edition of the 16th reads every month, January included;
# no edition and no back-test origin reads a month before its release with it
# (tests/test_release_lags.py).
MONTHLY_GDP_DELAY_DAYS = 44
MONTHLY_GDP = ("g_pbim", "g_pbim_yoy", "g_pbim_prim", "g_pbim_noprim")
TARGET_GROUP = "Real activity"
MONTHLY_PROXY = "g_pbim_yoy"

# Delays + groups + labels come from the spec3 metadata map (data-driven). It lives
# in the git-ignored input/ layer, so a public clone imports this module with empty
# maps (the pipeline itself refuses to run without its inputs; CI fakes the stages).
_META = PROCESSED_DIR / "metadata_map_spec3.csv"
_mm = (pd.read_csv(_META) if _META.exists() else
       pd.DataFrame(columns=["column", "frequency", "publication_delay_days", "group", "label"]))
_m = _mm[_mm.frequency == "M"]
DELAYS = {c: int(d) for c, d in zip(_m.column, _m.publication_delay_days)}
DELAYS.update({c: MONTHLY_GDP_DELAY_DAYS for c in MONTHLY_GDP})
GROUPS = dict(zip(_m.column, _m.group))
GROUPS["g_pbim_yoy"] = "Sectoral activity"
LABELS = dict(zip(_mm.column, _mm.label))

SELECTED_LEADS = (-120, -105, -90, -75, -60, -45, -30, -15, -1, 0)
EVAL_START, EVAL_END = "2010-01-01", "2019-12-31"
CORR_START, CORR_END = "2005-01-01", "2019-12-31"
BACKTEST_START, BACKTEST_END = "2010-01-01", "2026-12-31"
SUBPERIODS = {
    "2010-2019":          ("2010-01-01", "2019-12-31", ()),
    "2010-2026 ex-COVID": ("2010-01-01", "2026-12-31", (2020, 2021)),
    "2022-2026":          ("2022-01-01", "2026-12-31", ()),
}


def load_processed():
    return (pd.read_parquet(PROCESSED_DIR / "monthly_panel_spec3.parquet"),
            pd.read_parquet(PROCESSED_DIR / "quarterly_sa_spec3.parquet"),
            pd.read_parquet(PROCESSED_DIR / "monthly_sa_spec3.parquet"),
            pd.read_csv(PROCESSED_DIR / "metadata_map_spec3.csv"))


def load_panel(extra: pd.DataFrame | None = None, extra_meta: list | None = None,
               *, inei_flash: bool = True, sector_levels: bool = True,
               level_challengers: bool = True):
    """Transformed monthly panel (+ YoY proxy) and quarterly YoY target.

    ``extra`` / ``extra_meta`` promote screened candidate variables (see
    ``notebooks/peru/candidates.py``) into the pool for backtesting.

    ``inei_flash`` appends the INEI flash block (``inei_flash_block``) that
    feeds the scoreboard-only challengers. It never blocks the panel: if the
    INEI store is missing or unreadable the two columns are ABSENT, a loud
    message is printed, and the challengers report no value; the headline
    ladder does not use these columns.

    ``sector_levels`` appends the SA levels of primary / non-primary monthly GDP
    (``sector_level_block``) for the sectoral flash challenger, with the same
    fail-open rule: if they cannot be built the columns are ABSENT with a
    warning and that challenger reports no value.

    ``level_challengers`` appends the NSA (or SA-at-source) LEVELS that the
    level-based challengers (``nowcast/state_space.py``: DFM (m/m), BVAR
    (monthly), Level carry) seasonally adjust in real time at every origin:
    ``nsa_level_block`` (BCRP/FRED raw spec3 cache) and ``inei_nsa_level_block``
    (INEI lake), two independent fail-open blocks.
    """

    monthly, q_sa, m_sa, mm = load_processed()
    monthly = monthly.copy()
    lvl = m_sa["pbim"]
    monthly["g_pbim_yoy"] = 100.0 * (np.log(lvl) - np.log(lvl.shift(12)))
    quarterly = yoy_from_levels(q_sa["pbiq"]).rename(TARGET).to_frame()

    metas = [VariableMeta(column=c, frequency="M", group=GROUPS.get(c, "other"),
                          publication_delay_days=int(DELAYS[c]))
             for c in monthly.columns if c in DELAYS]
    # challenger-only blocks: never block the panel (fail open, loudly)
    blocks = []
    if inei_flash:
        blocks.append(("INEI flash", [f"inei_{c}" for c in INEI_FLASH], inei_flash_block))
    if sector_levels:
        blocks.append(("primary/non-primary GDP levels", list(SECTOR_LEVELS),
                       lambda: sector_level_block(m_sa)))
    if level_challengers:
        blocks.append(("NSA levels (level challengers)", list(NSA_LEVELS), nsa_level_block))
        blocks.append(("INEI NSA levels (level challengers)", list(INEI_NSA_LEVELS), inei_nsa_level_block))
    for label, cols, build in blocks:
        try:
            blk, blk_meta = build()
        except Exception as exc:
            print(f"    [peru_gdp] WARNING: {label} block unavailable "
                  f"({type(exc).__name__}: {exc}); columns {cols} are ABSENT and "
                  "the challengers using them report no value. The headline is unaffected.")
            continue
        blk = blk.drop(columns=[c for c in blk.columns
                                if extra is not None and c in extra.columns])
        extra = blk if extra is None else pd.concat([extra, blk], axis=1)
        extra_meta = list(extra_meta or []) + [m for m in blk_meta if m.column in blk.columns]
    if extra is not None:
        monthly = pd.concat([monthly, extra.reindex(monthly.index)], axis=1)
        metas.extend(extra_meta or [])
    metas.append(VariableMeta(column=TARGET, frequency="Q", group=TARGET_GROUP,
                              publication_delay_days=TARGET_DELAY_DAYS))
    return monthly, quarterly, MetadataPanel.from_frames(monthly, quarterly, metas)


# INEI "Avance Coyuntural" flash block: in the production panel since 2026-12-04,
# consumed ONLY by the scoreboard-only challengers (never by the headline).
# The two GDP-composing sector production indices that the bulletin publishes
# BEFORE monthly GDP and with a complete history in the vintage lake: electricity
# (from 2001) and domestic cement consumption (from 2005). Agro and manufacturing
# come out ~62 days after month end (after monthly GDP, the 15th), mining is not in
# the parsed bulletins, hydrocarbons and fishing have broken histories in the
# lake. Release lag: 31-32 days in the six regular 2026 bulletins (published on
# the 1st of month m+2, checked against the CDN upload stamps); historically the
# bulletins always carry CPI one month AHEAD of electricity/cement, so the lag
# was never below ~31 days, but the historical publication dates themselves are
# not recoverable from the lake (gob.pe stamps are re-upload dates).
# The lag is 30 since 2026-12-15 (32 before): the bulletin of 1 March is 29 days after
# January, and with 32 the edition of 2 March would not read it. No edition and no
# back-test origin reads a bulletin before its release (tests/test_release_lags.py).
# See docs/status/2026-12-04_new_models.md.
INEI_FLASH = ("prod_electricidad", "consumo_cemento")
INEI_FLASH_DELAY_DAYS = 30
INEI_FLASH_GROUP = "INEI flash"


def inei_flash_block(indicators=INEI_FLASH, delay_days: int = INEI_FLASH_DELAY_DAYS):
    """Log YoY (x100) of INEI flash indicators + their metas, for ``load_panel(extra=...)``.

    Built from the cross-vintage consensus levels (``data.sources.inei``,
    ``kind="level_chained"``): latest-vintage values, so the backtest stays in the
    same pseudo-real-time final-vintage regime as the rest of the panel. Columns
    are ``inei_<key>`` on month-start stamps.
    """

    from data.sources.inei import get_inei_series

    lv = get_inei_series(list(indicators), kind="level_chained")
    lv.index = lv.index.to_timestamp()
    lv = lv.astype(float).where(lambda d: d > 0)
    yoy = 100.0 * (np.log(lv) - np.log(lv.shift(12)))
    yoy.columns = [f"inei_{c}" for c in yoy.columns]
    metas = [VariableMeta(column=c, frequency="M", group=INEI_FLASH_GROUP,
                          publication_delay_days=int(delay_days)) for c in yoy.columns]
    return yoy, metas


SECTOR_LEVELS = {"pbim_prim_sa": "pbim_prim", "pbim_noprim_sa": "pbim_noprim"}

# NSA (or SA-at-source) LEVELS for the level-based scoreboard challengers
# (nowcast/state_space.py; owner decision 2026-12-04). The models run X13 IN REAL
# TIME on the values released at each origin, so the panel carries the raw
# levels, never the full-sample SA ones. US IP is SA at source and the terms of
# trade have no seasonal adjustment in the project (need_sa = 0): levels as is.
NSA_LEVELS = {"nsa_pbim": "pbim", "nsa_imp_bk": "imp_bk", "nsa_imp_ins": "imp_ins",
              "nsa_imp_bc": "imp_bc", "nsa_fis_fbk": "fis_fbk",
              "lvl_us_indpro": "us_indpro", "lvl_tdi": "tdi"}
INEI_NSA_LEVELS = {"nsa_inei_elec": "prod_electricidad", "nsa_inei_cem": "consumo_cemento"}

# every column the challenger-only blocks add; the information index of the
# headline ignores them (Target.index_exclude)
CHALLENGER_ONLY_COLUMNS = (tuple(f"inei_{c}" for c in INEI_FLASH) + tuple(SECTOR_LEVELS)
                           + tuple(NSA_LEVELS) + tuple(INEI_NSA_LEVELS))

# The h = 0..7 forecast fan (forecast/var_fan.py): a quarterly VAR, all YoY %,
# externals first and Peru GDP last (docs/status/2026-12-04_forecast_var.md).
# Quarterly columns come from the run's data/<target>/quarterly.parquet, the
# monthly ones from data/peru_gdp/monthly.parquet (quarterly means of released
# months). Delays in days after the period's end, as in data/sources/catalog.csv.
VAR_FAN = {
    "order": ["china", "tot", "conf", "gdp"],
    "target": "gdp",
    "quarterly": {"gdp": ("peru_gdp", TARGET), "china": ("china", "gdp_yoy")},
    "monthly": {"tot": "g_tdi", "conf": "exp_eco3m"},
    "delay_q": {"china": 18, "gdp": TARGET_DELAY_DAYS},
    "delay_m": {"tot": 40, "conf": 7},
    "sample_start": "2002-06-01",          # first complete quarter of exp_eco3m
}

# RELEASE UNITS of the headline members' inputs: column -> (unit, group). A unit
# is one release a reader recognises; several panel columns can carry it (the
# NSA level, its YoY, the sector splits of monthly GDP, the flash in both
# units). The news decomposition (nowcast/news.py) attributes every move of the
# live path to units; the site groups units for the strip. A member input
# missing here makes the decomposition fail (never a silent "other").
NEWS_UNITS: dict[str, tuple[str, str]] = {
    "nsa_pbim": ("gdp_m", "gdp_m"), "g_pbim_yoy": ("gdp_m", "gdp_m"),
    "pbim_prim_sa": ("gdp_m", "gdp_m"), "pbim_noprim_sa": ("gdp_m", "gdp_m"),
    "nsa_inei_elec": ("electricity", "inei_flash"),
    "inei_prod_electricidad": ("electricity", "inei_flash"),
    "nsa_inei_cem": ("cement", "inei_flash"),
    "inei_consumo_cemento": ("cement", "inei_flash"),
    "exp_sec3m": ("exp_sec3m", "surveys"), "exp_eco3m": ("exp_eco3m", "surveys"),
    "exp_act": ("exp_act", "surveys"), "exp_ord": ("exp_ord", "surveys"),
    "exp_ven": ("exp_ven", "surveys"),
    "nsa_imp_bk": ("imp_bk", "imports"), "nsa_imp_ins": ("imp_ins", "imports"),
    "nsa_imp_bc": ("imp_bc", "imports"),
    "nsa_fis_fbk": ("pub_inv", "pub_inv"),
    "lvl_us_indpro": ("us_ip", "us_ip"),
    "lvl_tdi": ("tot", "tot"),
}


def nsa_level_block(m_raw: pd.DataFrame | None = None):
    """Raw spec3 LEVELS (before the project X13) + metas at each series' own
    release lag (the lag of its ``g_`` transform in metadata_map_spec3.csv)."""

    if m_raw is None:
        m_raw = pd.read_parquet(PROCESSED_DIR / "monthly_raw_spec3.parquet")
    missing = [v for v in NSA_LEVELS.values() if v not in m_raw.columns]
    if missing:
        raise KeyError(f"raw spec3 cache lacks {missing}")
    lv = (m_raw[list(NSA_LEVELS.values())].astype(float)
          .rename(columns={v: k for k, v in NSA_LEVELS.items()}))
    lv.index = pd.DatetimeIndex(lv.index)
    metas = [VariableMeta(column=k, frequency="M", group="Challenger levels (NSA)",
                          publication_delay_days=int(DELAYS[f"g_{v}"]))
             for k, v in NSA_LEVELS.items()]
    return lv, metas


def inei_nsa_level_block(delay_days: int = INEI_FLASH_DELAY_DAYS):
    """INEI flash NSA LEVELS (cross-vintage consensus, ``level_chained``) at the
    flash lag; the level challengers seasonally adjust them in real time."""

    from data.sources.inei import get_inei_series

    lv = get_inei_series(list(INEI_NSA_LEVELS.values()), kind="level_chained")
    lv.index = lv.index.to_timestamp()
    lv = lv.astype(float).where(lambda d: d > 0).rename(columns={v: k for k, v in INEI_NSA_LEVELS.items()})
    metas = [VariableMeta(column=c, frequency="M", group=INEI_FLASH_GROUP,
                          publication_delay_days=int(delay_days)) for c in lv.columns]
    return lv, metas


def sector_level_block(m_sa: pd.DataFrame | None = None):
    """SA LEVELS of primary / non-primary monthly GDP (BCRP PN01771AM / PN01772AM,
    2007 = 100) + metas at the monthly GDP lag, for the sectoral flash bridge.
    The lagged level shares are computed inside the model from these levels."""

    if m_sa is None:
        _, _, m_sa, _ = load_processed()
    missing = [v for v in SECTOR_LEVELS.values() if v not in m_sa.columns]
    if missing:
        raise KeyError(f"SA cache lacks {missing}")
    lv = m_sa[list(SECTOR_LEVELS.values())].rename(columns={v: k for k, v in SECTOR_LEVELS.items()})
    metas = [VariableMeta(column=c, frequency="M", group="Sectoral activity",
                          publication_delay_days=MONTHLY_GDP_DELAY_DAYS) for c in lv.columns]
    return lv, metas


def metadata_map() -> pd.DataFrame:
    rows = [{"column": c, "label": LABELS.get(c, c.replace("_", " ")),
             "group": GROUPS.get(c, "other"), "frequency": "M",
             "publication_delay_days": d} for c, d in DELAYS.items()]
    rows.append({"column": TARGET, "label": "Real GDP YoY", "group": TARGET_GROUP,
                 "frequency": "Q", "publication_delay_days": TARGET_DELAY_DAYS})
    return pd.DataFrame(rows)


def series_summary(monthly: pd.DataFrame) -> pd.DataFrame:
    win = monthly.loc[EVAL_START:EVAL_END]
    return pd.DataFrame({
        "delay_days": pd.Series(DELAYS), "group": pd.Series(GROUPS),
        "missing_share": win.isna().mean().round(3), "std": win.std().round(2),
    }).dropna(subset=["missing_share"]).sort_values("delay_days")


class PanelRebuildError(RuntimeError):
    """A Peru release is due but the model panel cannot be rebuilt."""


def _release_due(last_obs_month, as_of, delay_days: int) -> tuple[bool, str]:
    """Pure due rule: the latest month whose release date has passed at
    ``as_of`` must be present in the panel."""
    as_of = pd.Timestamp(as_of).normalize()
    last = pd.Period(last_obs_month, freq="M")
    cand = pd.Period(as_of, freq="M")
    due = cand
    for _ in range(48):
        if (due.to_timestamp(how="end").normalize()
                + pd.Timedelta(days=int(delay_days))) <= as_of:
            break
        due -= 1
    if last >= due:
        return False, f"panel through {last}, latest due month is {due}"
    return True, f"month {due} was released by {as_of.date()} but the panel ends at {last}"


def panel_release_due(as_of=None) -> tuple[bool, str]:
    """Is a spec3 observation due at ``as_of`` that the cache lacks?

    The gate watches the raw monthly GDP proxy (``g_pbim``) in the processed
    snapshot, the slowest required series and the one the whole ladder hangs
    off; it comes out on the 15th (MONTHLY_GDP_DELAY_DAYS).
    """
    as_of = pd.Timestamp.now().normalize() if as_of is None else pd.Timestamp(as_of)
    monthly, _, _, _ = load_processed()
    col = "g_pbim" if "g_pbim" in monthly.columns else MONTHLY_PROXY
    last = monthly[col].dropna().index.max()
    return _release_due(last, as_of, MONTHLY_GDP_DELAY_DAYS)


def rebuild_panel(*, refresh_downloads: bool = True) -> list[str]:
    """Rebuild the EXACT spec3 panel production consumes: raw download, X13
    seasonal adjustment, transforms, snapshot export into ``input/peru``."""
    from core import preprocess

    preprocess.locate_x13_binary()          # fail fast with an actionable error
    art = preprocess.build_processed_artifacts(
        spec="spec3", refresh_downloads=refresh_downloads, refresh_sa=True)
    preprocess.export_processed_snapshot(art, output_dir=PROCESSED_DIR)
    m_last = art.panel.monthly.dropna(how="all").index.max()
    msgs = [f"spec3 panel REBUILT (X13 + transforms): monthly through {m_last:%Y-%m}"]
    prov = preprocess.CACHE_DIR / "provisional.json"
    if refresh_downloads and prov.exists():
        import json
        for a in json.loads(prov.read_text()):
            msgs.append(f"PROVISIONAL (not yet on BCRPData): {a['variable']} {a['period']} = "
                        f"{a['value']} from {a['source']} ({a['published']})")
    return msgs


def refresh(as_of=None, *, pending_upstream: list[str] | None = None) -> list[str]:
    """Pull fresh Peru data; rebuild the model panel when a release is due.

    * **INEI** bulletins: live idempotent update into ``input/inei``.
    * **spec3 caches** (the modelling panel production actually consumes):
      the panel is rebuilt through the full preprocess (download, X13,
      transforms) when EITHER the scalar release calendar says the monthly
      GDP proxy is due, OR ``pending_upstream`` names observations the
      provider has already published that the panel lacks (the data stage
      computes that list from the observed-release store after probing, so
      an early release, e.g. the July expectations block, is ingested in
      the same run instead of waiting for the next g_pbim wave). If the
      rebuild is impossible the refresh RAISES ``PanelRebuildError``: a
      refresh that only updated an unrelated INEI cache must never count
      as success while the model panel is stale.
    """

    msgs = []
    try:
        from data.sources.inei import update_inei_latest
        res = update_inei_latest(as_of=as_of)
        added = res.get("added", []) if isinstance(res, dict) else []
        if added:
            msgs.append(f"INEI: {len(added)} new bulletin(s) ingested: "
                        + ", ".join(added))
        else:
            frontier = ""
            try:
                import pandas as _pd
                gi = _pd.read_parquet(REPO_ROOT / "input/inei/gobpe_index.parquet")
                newest = gi.sort_values("pub_date").iloc[-1]
                frontier = (f" (lake current through {newest.report_id}, "
                            f"published {_pd.Timestamp(newest.pub_date).date()})")
            except Exception:
                pass
            msgs.append("INEI: no new bulletins" + frontier)
        if isinstance(res, dict) and res.get("failures"):
            msgs.append(f"INEI: {len(res['failures'])} bulletin(s) FAILED to "
                        f"ingest: {res['failures']}")
    except ImportError:
        msgs.append("INEI: loader not available in this checkout; using cached data")
    except Exception as exc:
        msgs.append(f"INEI: update FAILED ({type(exc).__name__}: {exc}); using cached data")

    # BCRP private investment (g_invq): no model reads it since the S1 chain was
    # retired; refreshed and monitored (warn only) as the base for an investment
    # target. Tolerated on failure like INEI above.
    try:
        from data.sources.bcrp import refresh_private_investment
        inv = refresh_private_investment()
        if inv["added"]:
            msgs.append(f"BCRP private investment: {len(inv['added'])} new quarter(s) "
                        f"(through {inv['last_period']} = {inv['last_value']:.2f}% YoY)")
        else:
            msgs.append("BCRP private investment: no new quarters "
                        f"(through {inv['last_period']})")
    except ImportError:
        msgs.append("BCRP: provider not available in this checkout; using cached data")
    except Exception as exc:
        msgs.append(f"BCRP private investment: update FAILED "
                    f"({type(exc).__name__}: {exc}); using cached data")

    due, why = panel_release_due(as_of)
    if not due and pending_upstream:
        due = True
        why = ("provider has published observations the panel lacks: "
               + ", ".join(pending_upstream))
    if not due:
        msgs.append(f"spec3 panel: current ({why})")
        return msgs
    msgs.append(f"spec3 panel: rebuild triggered ({why})")
    try:
        msgs += rebuild_panel()
    except Exception as exc:
        raise PanelRebuildError(
            f"a Peru release is due ({why}) but the spec3 model panel cannot "
            f"be rebuilt: {type(exc).__name__}: {exc}. Install the X13 binary "
            "(core.preprocess.locate_x13_binary) or rebuild manually; a refresh "
            "that only touched INEI is NOT a successful Peru refresh.") from exc
    return msgs


SPEC = Target(
    name="peru_gdp", role="domestic", label="Peru real GDP, YoY %",
    target=TARGET, target_delay_days=TARGET_DELAY_DAYS, monthly_proxy=MONTHLY_PROXY,
    selected_leads=SELECTED_LEADS, subperiods=SUBPERIODS,
    backtest_start=BACKTEST_START, backtest_end=BACKTEST_END,
    load_panel=load_panel, metadata_map=metadata_map,
    index_exclude=CHALLENGER_ONLY_COLUMNS,
)
