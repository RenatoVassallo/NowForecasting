"""Stage 3: domestic GDP nowcast (Peru)."""

from __future__ import annotations

import targets

from ._models import run_targets


def run(store, params, panels) -> list[str]:
    lines = run_targets(store, params, panels, targets.DOMESTIC, "domestic")
    result = getattr(store, "nowcast_results", {}).get("peru_gdp")
    if result is not None:
        from pipeline.lib.context import resolve_as_of
        from pipeline.lib.nowcast_artifact import write_official

        path = write_official(store, result,
                              as_of=resolve_as_of(getattr(store, "ctx", None)))
        if hasattr(store, "require"):
            store.require("peru_nowcast_official.csv", "peru_nowcast_sweep.csv")
        lines.append(f"- official Peru nowcast artifact written ({path.name})")
        lines.append(_write_news(store, result, panels.get("peru_gdp"),
                                 resolve_as_of(getattr(store, "ctx", None))))
    return lines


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
    from targets import peru_gdp as tgt

    from ..config import metadata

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
            calendar_days=metadata.LIVE["calendar_days"])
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


VAR_FAN_FILE = "peru_gdp_var_fan.csv"
SCENARIO_FILE = "peru_gdp_scenario.json"     # the browser scenario payload


def var_fan(root, origin=None, china_path=None):
    """The h = 0..7 BVAR fan (forecast/var_fan.py) from a run directory's artifacts.

    Reads data/<target>/{quarterly,monthly}.parquet, peru_nowcast_official.csv and
    domestic/peru_gdp/bands.parquet under ``root``; the origin defaults to the
    official artifact's as_of. ``china_path``: the China satellite's path file
    (default: the run's blocks/china_path_uncertainty.csv; the pipeline passes a
    validated prior bundle's when this run's China block failed). Seeded by the
    origin date, so a run reproduces.
    Returns the quantile table (h, quarter, lo90 ... hi90) and the browser
    scenario payload (scenario/browser.py).
    """
    from pathlib import Path

    import pandas as pd

    from forecast import var_fan as vf
    from targets import peru_gdp as tgt

    from ..config import metadata

    root = Path(root)
    spec, model = tgt.VAR_FAN, metadata.VAR_FAN["peru_gdp"]
    off = pd.read_csv(root / "peru_nowcast_official.csv")
    origin = pd.Timestamp(origin if origin is not None else off["as_of"].iloc[0])
    q = pd.DataFrame({v: pd.read_parquet(root / "data" / src / "quarterly.parquet")[col]
                      for v, (src, col) in spec["quarterly"].items()})
    q.index = pd.DatetimeIndex(q.index)
    pm = pd.read_parquet(root / "data" / "peru_gdp" / "monthly.parquet")
    m = pd.DataFrame({v: pm[col] for v, col in spec["monthly"].items()})
    m.index = pd.DatetimeIndex(m.index)
    # the pool check ties the fan to the published nowcast's own error pool
    _, _, h0 = vf.anchor_pool(
        off, pd.read_parquet(root / "domestic" / "peru_gdp" / "bands.parquet"),
        metadata.combo("peru_gdp")["name"], exclude_years=model["exclude_years"],
        lookback_years=model["lookback_years"])
    hist, known = vf.vintage(q.sort_index(), m.sort_index(), origin, h0, spec,
                             horizon=model["horizon"])
    # h0 densities: Peru's published nowcast (fitted location included) and, if
    # China's h0 quarter is unpublished, the China satellite's nowcast: the BVAR
    # mean-reverts China toward its 2000s pace (back-test: it over-predicts China
    # by 0.6 pp one quarter ahead, 2.3 pp seven ahead).
    anchors = {spec["target"]: vf.official_density(off)}
    sat_path = Path(china_path) if china_path else root / "blocks" / "china_path_uncertainty.csv"
    sat = pd.read_csv(sat_path).set_index("quarter") if sat_path.exists() else None
    q0 = str(pd.Period(h0, freq="Q"))
    china_known = any(k["h"] == 0 and k["v"] == "china" for k in known)
    china_h0 = "observed"
    if not china_known:
        if sat is None or q0 not in sat.index:
            raise ValueError(f"China {q0} is unpublished and the satellite has no nowcast "
                             "for it: the fan would fall back to the BVAR's China forecast")
        r = sat.loc[q0]
        anchors["china"] = (float(r["mode"]), float(r["sigma_left"]), float(r["sigma_right"]))
        china_h0 = "china_satellite"
    seed = int(origin.strftime("%Y%m%d"))
    table, payload = vf.fan(hist, known, anchors, model, spec, h0, seed)
    table.insert(0, "origin", str(origin.date()))
    table["model"] = "BVAR"
    table["n_obs"] = len(hist)
    payload.update(origin=str(origin.date()), model="BVAR", n_obs=len(hist),
                   china_h0=china_h0)
    # China's presets are its own model's forecast (the China satellite), not the BVAR's
    payload["preset_source"] = {v: "bvar" for v in payload["user_vars"]}
    if sat is not None:
        from scenario import browser

        qs = payload["quarters"][1:]
        if set(qs) <= set(sat.index):
            payload["presets"]["china"] = browser.presets_from_tpn(
                [sat.loc[q] for q in qs])
            payload["preset_source"]["china"] = "china_satellite"
    return table, payload


def run_var_fan(store, params) -> list[str]:
    """Write the BVAR fan (csv) and the scenario payload (json) into the run.
    Explanatory: never blocks."""
    import json
    from pathlib import Path

    from pipeline.lib.context import resolve_as_of

    try:
        t, payload = var_fan(store.root, resolve_as_of(getattr(store, "ctx", None)),
                             china_path=(getattr(store, "blocks", {}) or {}).get("china"))
    except Exception as exc:                               # the site then shows no fan
        return [f"- BVAR fan FAILED ({type(exc).__name__}: {exc}); not written"]
    path = Path(store.root) / VAR_FAN_FILE
    t.to_csv(path, index=False)
    spath = Path(store.root) / SCENARIO_FILE
    spath.write_text(json.dumps(payload, separators=(",", ":")))
    if hasattr(store, "_track"):
        store._track(path, "var-fan")
        store._track(spath, "scenario-payload")
    med = " | ".join(f"{r.quarter}: {r.median:.1f}" for r in t.itertuples())
    return [f"- BVAR fan h = 0..{len(t) - 1} ({VAR_FAN_FILE}): {med}"]


def run_peru_fan(store, params) -> list[str]:
    """The BoE fan for Peru: the terminal block of the chain.

    Consumes the satellite blocks THIS run published (or one validated prior
    bundle if a block failed) plus this run's official nowcast artifact, and
    writes the fan inside the run directory. Publication to products/ happens
    only after promotion.
    """
    from pathlib import Path

    from pipeline.blocks import build_peru

    blocks = getattr(store, "blocks", {}) or {}
    official = Path(store.root) / "peru_nowcast_official.csv"
    df, lines, path = build_peru(blocks=blocks, ctx=getattr(store, "ctx", None),
                                 out_dir=Path(store.root), official_path=official)
    prospective = Path(store.root) / "peru_gdp_model_paths.csv"
    if not prospective.exists() or prospective.stat().st_size == 0:
        raise RuntimeError(
            "Peru fan did not produce the required prospective S1/S2 archive")
    if hasattr(store, "_track"):
        store._track(Path(path), "fan")
        store._track(prospective, "prospective-forecast")
    if hasattr(store, "require"):
        store.require("peru_gdp_fan.csv", "peru_gdp_model_paths.csv")
    return lines
