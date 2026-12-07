"""Stage 3: the forecasts, h = 0..7 quarters.

First the satellite blocks (China, rebuilt from source data at every run: a
central path plus the two-piece-normal parameters fitted to its own real-time
errors, written to ``blocks/china_path_uncertainty.csv`` under the common path
contract), then the Peru BVAR fan (h = 0 anchored on the official nowcast; an
unpublished China quarter anchored on the satellite) and the scenario payload the
site's browser tool reads.

A failing block never aborts the stage: it is reported, and the BVAR fan then
refuses to anchor China on the BVAR's own forecast, so the edition check stops the
publication instead of shipping an inconsistent fan. The notebooks under
``notebooks/`` are the development surface and are never executed here.
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from pipeline.blocks import BLOCKS
from pipeline.blocks._common import CONTRACT


def run(store, params, panels=None) -> list[str]:
    return blocks(store, params) + bvar_fan(store, params)


ORDER = ("china",)


def _validate(path: Path) -> str:
    df = pd.read_csv(path)
    missing = [c for c in CONTRACT if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name} breaks the contract, missing {missing}")
    if df[["centre", "s", "gamma"]].isna().any().any():
        raise ValueError(f"{path.name} has NaN in the contract columns")
    return f"{len(df)} quarters"


def blocks(store, params) -> list[str]:
    lines, published = [], {}
    blocks_dir = store.dir("blocks") if hasattr(store, "dir") \
        else Path(store.root) / "blocks"
    blocks_dir.mkdir(parents=True, exist_ok=True)
    for name in ORDER:
        builder, feeds = BLOCKS[name]
        print(f"  [chain] {name:12s} running ...", flush=True)
        t0 = time.time()
        try:
            # blocks write INSIDE the run: the staged directory is the only
            # information surface until the run is promoted and published
            _df, block_lines, path = builder(ctx=getattr(store, "ctx", None),
                                             out_dir=blocks_dir)
            _validate(path)
            published[name] = Path(path)
            lines += block_lines
            if hasattr(store, "_track"):
                store._track(Path(path), "block")
            if hasattr(store, "require"):
                store.require(f"blocks/{Path(path).name}")
            print(f"  [chain] {name:12s} {time.time()-t0:6.0f}s  ok")
        except Exception as exc:
            lines.append(f"- **{name}**: FAILED ({type(exc).__name__}: {exc})")
            lines.append(f"  - downstream {', '.join(feeds)} cannot be built this run")
            print(f"  [chain] {name:12s} {time.time()-t0:6.0f}s  FAILED {exc}")
    store.blocks = published
    return lines


VAR_FAN_FILE = "peru_gdp_var_fan.csv"


SCENARIO_FILE = "peru_gdp_scenario.json"     # the browser scenario payload
# The BVAR fan and its scenario payload share ONE seed, derived from the fan
# origin so a rerun at the same as-of reproduces. Not a constant: the static
# rule is declared to the manifest (pipeline/lib/run.py:_SEED_PROBES) and the
# realized value is recorded by run_var_fan from the payload it writes.
VAR_FAN_SEED_RULE = "fan origin date as the integer YYYYMMDD (var_fan_seed)"


def var_fan_seed(origin) -> int:
    """Seed of the BVAR fan MCMC and of the scenario payload's draws."""
    import pandas as pd

    return int(pd.Timestamp(origin).strftime("%Y%m%d"))


def var_fan(root, origin=None, china_path=None):
    """The h = 0..7 BVAR fan (forecast/var_fan.py) from a run directory's artifacts.

    Reads data/<target>/{quarterly,monthly}.parquet, peru_nowcast_official.csv and
    domestic/peru_gdp/bands.parquet under ``root``; the origin defaults to the
    official artifact's as_of. ``china_path``: the China satellite's path file
    (default: the run's blocks/china_path_uncertainty.csv). Seeded by the origin
    date, so a run reproduces.
    Returns the quantile table (h, quarter, lo90 ... hi90) and the browser
    scenario payload (forecast/scenario.py).
    """
    from pathlib import Path

    import pandas as pd

    from forecast import var_fan as vf
    from data.targets import peru_gdp as tgt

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
    seed = var_fan_seed(origin)
    table, payload = vf.fan(hist, known, anchors, model, spec, h0, seed)
    table.insert(0, "origin", str(origin.date()))
    table["model"] = "BVAR"
    table["n_obs"] = len(hist)
    payload.update(origin=str(origin.date()), model="BVAR", n_obs=len(hist),
                   china_h0=china_h0)
    # China's presets are its own model's forecast (the China satellite), not the BVAR's
    payload["preset_source"] = {v: "bvar" for v in payload["user_vars"]}
    if sat is not None:
        from forecast import scenario as browser

        qs = payload["quarters"][1:]
        if set(qs) <= set(sat.index):
            payload["presets"]["china"] = browser.presets_from_tpn(
                [sat.loc[q] for q in qs])
            payload["preset_source"]["china"] = "china_satellite"
    return table, payload


def bvar_fan(store, params) -> list[str]:
    """Write the BVAR fan (csv) and the scenario payload (json) into the run.
    Explanatory: never blocks."""
    import json
    from pathlib import Path

    from pipeline.lib.run import resolve_as_of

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
    if hasattr(store, "record_seed"):
        store.record_seed("peru.var_fan.seed", int(payload["seed"]))
    med = " | ".join(f"{r.quarter}: {r.median:.2f}" for r in t.itertuples() if r.h >= 1)
    return [f"- BVAR fan written ({VAR_FAN_FILE}); medians h >= 1: {med}"]
