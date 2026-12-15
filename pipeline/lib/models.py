"""The model side of a run: build a target's ladder, run its nowcast job, save it.

* **ladder**: instantiate the models declared in ``metadata.MODELS`` (``build``);
* **job**: the release-cycle backtest, the live nowcast, the combination and the
  bands of one target (``run`` -> ``Result``);
* **artifacts**: persist a ``Result`` into the run and summarise it (``save_result``,
  ``target_report``).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
from MIDAS import (
    ADLMIDASNowcaster, ARNowcaster, BridgeNowcaster, DFMNowcaster,
    GBTreesNowcaster, PooledMIDASNowcaster, RandomWalkNowcaster,
)

from core import scoring
from forecast.models import BVARNowcaster, DirectARXNowcaster
from nowcast import release_cycle as rcyc
from nowcast.models import (
    FlashBridgeNowcaster, MonthlyYoYARNowcaster, SectoralFlashBridgeNowcaster,
)
from nowcast.state_space import DFMmmNowcaster, LevelCarryNowcaster, MonthlyBVARNowcaster

from ..config import metadata


# --------------------------------------------------------------------------- #
# Model ladder from the declarative specs
#
# Instantiate a target's model ladder from the declarative specs in metadata.
#
# A spec is ``(class_name, kwargs)``; the dict key names the model in every
# artifact (``run_release_cycle_backtest`` labels by the dict key, so the model's
# own ``name`` is cosmetic - we still pass it where the class accepts it).
# --------------------------------------------------------------------------- #
CLASSES = {c.__name__: c for c in [
    RandomWalkNowcaster, ARNowcaster, BridgeNowcaster, PooledMIDASNowcaster,
    ADLMIDASNowcaster, BVARNowcaster, DFMNowcaster, DirectARXNowcaster, GBTreesNowcaster,
    MonthlyYoYARNowcaster, FlashBridgeNowcaster, SectoralFlashBridgeNowcaster,
    DFMmmNowcaster, MonthlyBVARNowcaster, LevelCarryNowcaster,
]}


def build(specs: dict[str, tuple]) -> dict:
    """``{name: (class_name, kwargs)}`` -> ``{name: instance}``."""

    out = {}
    for name, (cls_name, kwargs) in specs.items():
        cls = CLASSES[cls_name]
        for name_kw in ("_name", "name"):          # pass the label where supported
            try:
                out[name] = cls(**kwargs, **{name_kw: name})
                break
            except TypeError:
                continue
        else:
            out[name] = cls(**kwargs)
    return out


# --------------------------------------------------------------------------- #
# The nowcast job
#
# The per-target nowcast job: one function that turns a target + its data into
# the full product - the historical release-cycle backtest, the **live weekly
# nowcast of the current unpublished quarter**, the Adaptive-IC combination,
# rolling-window uncertainty bands and the evaluation metrics.
#
# Pure compute - it returns a ``Result``; persistence and figures are the caller's
# job (see ``stages`` and ``reporting``). All mechanics come from
# ``nowcast.release_cycle`` so notebooks and production share one implementation.
# --------------------------------------------------------------------------- #
@dataclass
class Result:
    target: object
    monthly: pd.DataFrame
    quarterly: pd.DataFrame
    nowcasts: pd.DataFrame                 # backtest + live rows, all models + Adaptive-IC
    weights: pd.DataFrame
    bands: pd.DataFrame
    pools: dict                            # (quarter, bin) -> residual pool (for densities)
    summary: dict                          # subperiod -> horse_race_summary (incl. rolling last-10y)
    curves: dict
    members: list
    latest: pd.DataFrame                   # newest nowcast per model (live quarter)
    models: dict = field(default_factory=dict)


def _production_subperiods(as_of: pd.Timestamp) -> dict:
    """Production reports ONE window: the rolling last N years (ex-COVID).

    The academic subperiods (2010-2019, ex-COVID, 2022-2026) live in the research
    notebooks; the monthly production report evaluates on the same rolling window
    that calibrates the bands.
    """

    start = as_of - pd.DateOffset(years=metadata.METRICS_LOOKBACK_YEARS)
    return {f"last {metadata.METRICS_LOOKBACK_YEARS}y ex-COVID":
            (start.strftime("%Y-%m-%d"), as_of.strftime("%Y-%m-%d"), (2020, 2021))}


def run(target, models: dict, *, panel=None, n_jobs: int = 8,
        backtest: pd.DataFrame | None = None, as_of=None) -> Result:
    """Nowcast one target end-to-end. ``models`` = instantiated ladder (see modelset).

    ``backtest``: pass a previous run's member nowcasts to SKIP the backtest (the
    fast monthly-update mode, ``params.RUN_BACKTEST = False``); weights and bands
    are then calibrated on that reused history.
    ``as_of``: the run's canonical date (pipeline.lib.run); today when absent.
    """
    from pipeline.lib.run import resolve_as_of

    as_of = resolve_as_of(None) if as_of is None else pd.Timestamp(as_of).normalize()

    if panel is None:
        monthly, quarterly, mpanel = target.load_panel()
    else:
        monthly, quarterly, mpanel = panel

    # Historical backtest over the rolling production window (or a reused one)
    # + the live weekly sweep of the unpublished quarter.
    if backtest is None:
        eval_start = max(pd.Timestamp(target.backtest_start),
                         as_of - pd.DateOffset(years=metadata.METRICS_LOOKBACK_YEARS))
        bt = rcyc.run_horse_race(mpanel, target, models, n_jobs=n_jobs,
                                 eval_start=eval_start, **metadata.BACKTEST)
    else:
        bt = backtest
    live = rcyc.live_path(mpanel, target, models, step_days=metadata.LIVE["step_days"],
                          days_before=metadata.BACKTEST["days_before"], today=as_of,
                          calendar_days=metadata.LIVE["calendar_days"])
    full = (pd.concat([f.astype({"y_std": "float64"}, errors="ignore")
                   for f in (bt, live) if len(f)], ignore_index=True)
            if len(live) else bt)

    spec = metadata.combo(target.name)
    rc_all, weights = rcyc.adaptive_combine(
        full, mpanel, metadata.ADAPTIVE_MEMBERS[target.name],
        index_col=target.adaptive_index, n_bins=spec["n_bins"],
        min_train=spec["min_train"], method=spec["method"],
        name=spec["name"], window_months=spec["window_months"],
        index_exclude=getattr(target, "index_exclude", ()),
        outlier_pp=spec.get("outlier_pp"))

    bands, pools = rcyc.conditional_bands(
        rc_all, spec["name"], index_col=target.adaptive_index,
        n_bins=spec["n_bins"], levels=metadata.BANDS["levels"],
        lookback_years=metadata.BANDS["lookback_years"],
        exclude_years=metadata.BANDS["exclude_years"],
        min_quarters=metadata.BANDS["min_quarters"],
        max_lead=metadata.BANDS_MAX_LEAD.get(target.name), collect_pools=True)

    subs = _production_subperiods(as_of)
    summary = scoring.subperiod_summary(rc_all, subs, baseline=target.baseline)
    curves = scoring.subperiod_curves(rc_all, subs)
    latest = rcyc.latest_nowcast(rc_all, bands, spec["name"],
                                 levels=metadata.BANDS["levels"])
    members = [m for m in metadata.ADAPTIVE_MEMBERS[target.name] if m in full["model"].unique()]

    return Result(target=target, monthly=monthly, quarterly=quarterly, nowcasts=rc_all,
                  weights=weights, bands=bands, pools=pools, summary=summary,
                  curves=curves, members=members, latest=latest, models=models)


# --------------------------------------------------------------------------- #
# Per-target artifacts and reports
#
# Per-target artifacts and short markdown reports for a run.
#
# No figures: the published charts are the website's, drawn from the edition's
# data; the diagnostics behind them live in the notebooks.
# --------------------------------------------------------------------------- #
# --------------------------------------------------------------------------- #
# Persistence
# --------------------------------------------------------------------------- #
def save_result(store, result: Result, params) -> None:
    """Persist every artifact for one target."""

    role = result.target.role + "s" if result.target.role == "satellite" else result.target.role
    d = store.target_dir(role, result.target.name)

    if params.SAVE_NOWCASTS:
        store.save_df(d / "nowcasts.parquet", result.nowcasts, kind="nowcasts")
        store.save_df(d / "weights.parquet", result.weights, kind="weights")
        store.save_df(d / "bands.parquet", result.bands, kind="bands")
    store.save_df(d / "latest.parquet", result.latest, kind="latest-nowcast")

    md = store.dir(role, result.target.name, "metrics")
    for lab, s in result.summary.items():
        store.save_df(md / f"summary_{lab.replace(' ', '_')}.csv", s, kind="metrics")

    if params.SAVE_MODELS:
        store.save_pickle(store.dir(role, result.target.name, "models") / "ladder.pkl",
                          result.models, kind="models")

    store.save_text(d / "report.md", target_report(result), kind="report")


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #
def target_report(result: Result) -> str:
    t = result.target
    q = pd.Timestamp(result.latest["ref_quarter"].max())
    qp = pd.Period(q, freq="Q")
    pub = qp.end_time.normalize() + pd.Timedelta(days=t.target_delay_days)
    lines = [f"## {t.label}  \n`{t.name}` &middot; {t.role}", ""]

    ADAPTIVE = metadata.combo(t.name)["name"]
    ad = result.latest[result.latest["model"] == ADAPTIVE]
    if len(ad):
        # the point only: a target's published density is fitted downstream
        # (Peru: the anchored two-piece normal of the official artifact; China:
        # its block's path file), never these research bands
        r = ad.iloc[0]
        live = pd.isna(r.get("y_true"))
        status = f"publishes ~{pub:%b %d, %Y}" if live else "published"
        lines += [f"**Nowcast for {qp.year}Q{qp.quarter}: {r['y_hat']:.2f}**  ",
                  f"_{ADAPTIVE} at origin {pd.Timestamp(r['origin_date']):%b %d} "
                  f"({int(r['days_to_publication'])}d to release; {status})._", ""]

    lines += [f"| subperiod | best model | {ADAPTIVE} rel_" + t.baseline + " | fires |",
              "|---|---|---|---|"]
    for lab, s in result.summary.items():
        best = s.index[0]
        rel, fin = "-", "-"
        if ADAPTIVE in s.index:
            rel = f"{s.loc[ADAPTIVE, 'rel_' + t.baseline]:.2f}"
            fin = f"{s.loc[ADAPTIVE, 'finite']:.0%}"
        lines.append(f"| {lab} | {best} | {rel} | {fin} |")
    lines += ["", f"_Models: {', '.join(result.nowcasts['model'].unique())}._", ""]
    return "\n".join(lines)


def whatsnew_report(name: str, monthly: pd.DataFrame, quarterly: pd.DataFrame, prev_monthly=None) -> str:
    last_m = pd.Timestamp(monthly.dropna(how="all").index.max())
    last_q = pd.Timestamp(quarterly.dropna().index.max())
    lines = [f"### {name}",
             f"- monthly panel through **{last_m.date()}** ({monthly.shape[1]} series)",
             f"- target realized through **{last_q.year}Q{last_q.quarter}**"]
    if prev_monthly is not None:
        prev_last = pd.Timestamp(prev_monthly.dropna(how="all").index.max())
        n_new = int((monthly.dropna(how="all").index > prev_last).sum())
        lines.append(f"- new since last run: **{n_new} month(s)**" if n_new else "- no new months since last run")
    return "\n".join(lines)
