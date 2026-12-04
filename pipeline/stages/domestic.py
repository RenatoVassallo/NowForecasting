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
            today=as_of, live=live, headline=metadata.combo("peru_gdp")["name"])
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
