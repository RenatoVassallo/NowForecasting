"""Satellite chain: the China block, rebuilt from source data at every run.

Pure Python: the notebooks under ``notebooks/`` are the development surface and
are never executed in production. The block writes
``blocks/china_path_uncertainty.csv`` inside the run (a central path plus the
two-piece-normal parameters fitted to its own real-time errors), which the Peru
BVAR fan reads for China's unpublished quarter.

A failing block never aborts this stage: it is reported, and the BVAR fan then
refuses to anchor China on the BVAR's own forecast, so the edition check stops
the publication instead of shipping an inconsistent fan.
"""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from pipeline.blocks import BLOCKS
from pipeline.blocks._common import CONTRACT

ORDER = ("china",)


def _validate(path: Path) -> str:
    df = pd.read_csv(path)
    missing = [c for c in CONTRACT if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name} breaks the contract, missing {missing}")
    if df[["centre", "s", "gamma"]].isna().any().any():
        raise ValueError(f"{path.name} has NaN in the contract columns")
    return f"{len(df)} quarters"


def run(store, params, panels=None) -> list[str]:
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
