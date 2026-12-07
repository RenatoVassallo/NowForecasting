"""Stage 2: the nowcasts of the quarter not yet published.

Satellites first (China: Adaptive-IC), then the domestic headline (Peru: the
equal-weight Ensemble of DFM, BVAR and the sectoral flash bridge), written as the
official artifact (anchored two-piece normal), with the exact news decomposition
of every move of its live path. Each target's backtest, live nowcast, combination
and bands come from ``pipeline.lib.models``; the run layout keeps one folder per
role (``satellites/<target>``, ``domestic/<target>``).
"""

from __future__ import annotations

import time

import pandas as pd

from data import targets

from ..config import metadata
from ..lib import models


def run(store, params, panels) -> list[str]:
    return satellites(store, params, panels) + domestic(store, params, panels)


def satellites(store, params, panels) -> list[str]:
    return run_targets(store, params, panels, targets.SATELLITES, "satellites")


def domestic(store, params, panels) -> list[str]:
    lines = run_targets(store, params, panels, targets.DOMESTIC, "domestic")
    result = getattr(store, "nowcast_results", {}).get("peru_gdp")
    if result is not None:
        from pipeline.lib.run import resolve_as_of
        from pipeline.lib.nowcast_artifact import write_official

        path = write_official(store, result,
                              as_of=resolve_as_of(getattr(store, "ctx", None)))
        if hasattr(store, "require"):
            store.require("peru_nowcast_official.csv", "peru_nowcast_sweep.csv")
        lines.append(f"- official Peru nowcast artifact written ({path.name})")
        warn = missing_members_line(path)
        if warn:
            lines.append(warn)
        lines.append(_write_news(store, result, panels.get("peru_gdp"),
                                 resolve_as_of(getattr(store, "ctx", None))))
    return lines


def missing_members_line(path) -> str:
    """A WARNING report line if the official headline was combined without a member."""
    import pandas as pd

    row = pd.read_csv(path, keep_default_na=False).iloc[0]
    missing = str(row.get("missing_members", "")).strip()
    dropped = str(row.get("dropped_members", "")).strip()
    if not missing and not dropped:
        return ""
    why = []
    if missing:
        why.append(f"{missing.replace('+', ', ')} (non-finite member nowcast)")
    if dropped:
        why.append(f"{dropped.replace('+', ', ')} (more than {row.get('outlier_pp')} pp from "
                   f"the members' median; values {row['member_values']})")
    return (f"- WARNING: the official {row['adaptive_name']} at {row['origin_date']} is computed "
            f"WITHOUT {'; '.join(why)}; weights {row['weights_realized']}")


NEWS_TOL = 1e-8


def _write_news(store, result, panel, as_of) -> str:
    """News of every move of the live path (``nowcast.news``) -> news.parquet.

    Explanatory, never blocking: on an error, or if the parts do not sum to the
    moves or the fixed-parameter evaluation does not reproduce the published
    member values, nothing is written and the report says so (the site then
    falls back to the by-model ledger).
    """
    import numpy as np

    from nowcast import news
    from data.targets import peru_gdp as tgt

    if panel is None:
        monthly, quarterly, mpanel = result.target.load_panel()
    else:
        _, _, mpanel = panel
    members = list(result.members)
    nc = result.nowcasts
    live = nc[nc["y_true"].isna() & (nc["ref_quarter"] == nc["ref_quarter"].max())]
    try:
        N, C = news.live_news(
            mpanel, result.target, result.models, members, tgt.NEWS_UNITS,
            specs={m: metadata.MODELS["peru_gdp"][m][1] for m in members},
            step_days=metadata.LIVE["step_days"], days_before=metadata.BACKTEST["days_before"],
            today=as_of, live=live, headline=metadata.combo("peru_gdp")["name"],
            calendar_days=metadata.LIVE["calendar_days"],
            outlier_pp=metadata.combo("peru_gdp").get("outlier_pp"))
    except Exception as exc:                               # explanatory layer: never blocks
        return f"- news decomposition FAILED ({type(exc).__name__}: {exc}); not written"
    recon = float(C["recon_error"].abs().max()) if len(C) else 0.0
    rep = float(np.nanmax(np.abs(np.r_[C["f00"] - C["live0"], C["f11"] - C["live1"]]))) if len(C) else 0.0
    if not (recon <= NEWS_TOL and (not np.isfinite(rep) or rep <= NEWS_TOL)):
        return (f"- news decomposition REJECTED (max |sum of parts - move| {recon:.2e}, "
                f"max |fixed-parameter - published| {rep:.2e}); not written")
    d = store.target_dir("domestic", "peru_gdp")
    store.save_df(d / "news.parquet", N, kind="news")
    store.save_df(d / "news_checks.parquet", C, kind="news-checks")
    return (f"- news decomposition: {N[['from', 'to']].drop_duplicates().shape[0]} moves, "
            f"exact to {max(recon, 0.0):.1e} (news.parquet)")


def _current_registry_sha() -> str:
    from pipeline.lib.run import registry_sha

    return registry_sha()


_BT_SCHEMA = {"target", "ref_quarter", "origin_date", "days_to_publication",
              "model", "y_true", "y_hat"}


def _previous_backtest(store, role: str, name: str, *, expected_target: str,
                       members: set) -> tuple[pd.DataFrame | None, str | None]:
    """Newest COHERENT promoted run's member nowcasts, or (None, None).

    A prior backtest is evidence about today's model only when the run is
    promoted, no later than this as-of, and matches code version, registry,
    evaluation regime, target, member set and schema, with the artifact hash
    equal to the prior manifest's record. Anything less is skipped with a
    reason; the reused run and hash are stamped into the new manifest.
    """
    import hashlib
    import json

    ctx = getattr(store, "ctx", None)
    reg_now = _current_registry_sha()
    runs = sorted((p for p in store.runs_dir.glob("*")
                   if p.is_dir() and not p.is_symlink()
                   and not p.name.startswith(".")
                   and p.name != store.run_id),
                  reverse=True)
    for r in runs:
        f = r / role / name / "nowcasts.parquet"
        if not f.exists():
            continue

        def _skip(why: str):
            print(f"    [reuse] {r.name}: {why}; skipped")

        if not (r / "_SUCCESS").exists():
            _skip("not promoted")
            continue
        mpath = r / "manifest.json"
        if not mpath.exists():
            _skip("no manifest")
            continue
        try:
            man = json.loads(mpath.read_text())
        except Exception as exc:
            _skip(f"unreadable manifest ({exc})")
            continue
        if ctx is not None and man.get("as_of") \
                and pd.Timestamp(man["as_of"]) > ctx.as_of:
            _skip(f"as_of {man['as_of']} is after this run")
            continue
        if ctx is not None and man.get("code_version") != ctx.code_version:
            _skip(f"code version {man.get('code_version')} differs")
            continue
        if man.get("registry_sha") not in (None, reg_now):
            _skip("registry hash changed")
            continue
        regime = man.get("evaluation_regime")
        if regime not in (None, "pseudo_real_time_final_vintage"):
            _skip(f"evaluation regime {regime!r} differs")
            continue
        rel = f"{role}/{name}/nowcasts.parquet"
        recorded = {e["path"]: e.get("sha256") for e in man.get("files", [])}
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        if recorded.get(rel) is not None and recorded[rel] != sha:
            _skip("artifact hash differs from the prior manifest")
            continue
        rc = pd.read_parquet(f)
        if not _BT_SCHEMA <= set(rc.columns):
            _skip(f"schema lacks {sorted(_BT_SCHEMA - set(rc.columns))}")
            continue
        if str(rc["target"].iloc[0]) != str(expected_target):
            _skip(f"target {rc['target'].iloc[0]!r} differs")
            continue
        got = set(rc["model"].unique()) - {metadata.combo(name)["name"]}
        if got != set(members):
            _skip(f"member set {sorted(got)} differs from {sorted(members)}")
            continue

        bt = rc[(rc["model"] != metadata.combo(name)["name"])      # members only
                & rc["y_true"].notna()]                          # drop the old live quarter
        drop = [c for c in ("info_index",) if c in bt.columns]
        if hasattr(store, "_manifest"):
            store._manifest.setdefault("reused_backtests", {})[f"{role}/{name}"] = {
                "run_id": r.name, "artifact_sha256": sha}
        return bt.drop(columns=drop), r.name
    return None, None


def run_targets(store, params, panels, names, stage_name) -> list[str]:
    t0 = time.time()
    reports = []
    enabled = [n for n in names if params.TARGETS.get(n)]
    for name in enabled:
        if name not in metadata.MODELS:
            kind = ("forecast-stage target - no release-cycle nowcast"
                    if name in metadata.FORECAST
                    else "external/consensus target - no in-house model (data + report only)")
            print(f"    [{stage_name}] {name}: {kind}")
            continue
        t = targets.get(name)
        role = "satellites" if t.role == "satellite" else t.role

        bt = None
        if not getattr(params, "RUN_BACKTEST", True):
            bt, run_id = _previous_backtest(
                store, role, name, expected_target=t.target,
                members=set(metadata.MODELS[name]))
            if bt is not None:
                print(f"    [{stage_name}] {name}: RUN_BACKTEST=False -> reusing the "
                      f"backtest from run {run_id} ({bt['ref_quarter'].nunique()} quarters); "
                      "computing only the live nowcast", flush=True)
            else:
                print(f"    [{stage_name}] {name}: RUN_BACKTEST=False but no previous "
                      "run found -> running the backtest once", flush=True)

        print(f"    [{stage_name}] {name} ...", flush=True)
        ladder = models.build(metadata.MODELS[name])
        ctx = getattr(store, "ctx", None)
        result = models.run(t, ladder, panel=panels.get(name),
                                 n_jobs=params.N_JOBS, backtest=bt,
                                 as_of=ctx.as_of if ctx is not None else None)
        models.save_result(store, result, params)
        store.nowcast_results = getattr(store, "nowcast_results", {})
        store.nowcast_results[name] = result
        reports.append(models.target_report(result))
    store.log_stage(stage_name, {"targets": enabled, "seconds": round(time.time() - t0, 1)})
    return reports
