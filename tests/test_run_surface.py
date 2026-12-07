"""F2: the staged run directory is the ONLY production information surface.

Blocks and stages write inside ``store.root`` and consume run-local paths;
nothing in the current run imports the ``publish`` package or writes outside
the run. The website edition is built from a PROMOTED run by
``publish/publish_site.py``, so a failed or concurrent run can never partially
update published outputs.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]

# every module that participates in a production run
SCANNED = [p for p in [*(REPO / "pipeline" / "blocks").glob("*.py"),
                       *(REPO / "pipeline" / "stages").glob("*.py"),
                       *(REPO / "pipeline" / "lib").glob("*.py")]
           if "__pycache__" not in p.parts]


def _non_docstring_strings(tree: ast.AST):
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) \
                    and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                docs.add(id(body[0].value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in docs:
            yield node.value


def test_no_run_participant_touches_the_publish_surface():
    offenders = []
    for f in SCANNED:
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            mods = ([a.name for a in node.names] if isinstance(node, ast.Import) else
                    [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level
                    else [])
            offenders += [f"{f.relative_to(REPO)}: imports {m}" for m in mods
                          if m == "publish" or m.startswith("publish.")]
        for s in _non_docstring_strings(tree):
            if "publish/" in s:
                offenders.append(f"{f.relative_to(REPO)}: {s!r}")
    assert not offenders, (
        "run participants reach the publication surface:\n" + "\n".join(offenders))


def _fake_builder(tag):
    def build(ctx=None, out_dir=None, **_):
        if out_dir is None:
            raise ValueError("out_dir is required")
        df = pd.DataFrame({"quarter": ["2026Q3"], "h": [1], "source": [tag],
                           "centre": [1.0], "mode": [1.0], "s": [0.5],
                           "gamma": [0.0], "sigma_left": [0.5],
                           "sigma_right": [0.5]})
        p = Path(out_dir) / f"{tag}_path_uncertainty.csv"
        df.to_csv(p, index=False)
        return df, [f"- {tag} ok"], p
    return build


def test_interleaved_runs_never_share_block_paths(tmp_path, monkeypatch):
    import pipeline.stages.forecast as fc
    from pipeline.lib.run import RunContext
    from pipeline.lib.store import RunStore

    fakes = {n: (_fake_builder(n), ("peru",)) for n in ("china", "other")}
    monkeypatch.setattr(fc, "BLOCKS", fakes)
    monkeypatch.setattr(fc, "ORDER", tuple(fakes))

    stores = {}
    for rid in ("2026-08-04__A", "2026-08-04__B"):
        ctx = RunContext(as_of=pd.Timestamp("2026-08-04"), run_id=rid,
                         code_version="t")
        st = RunStore(tmp_path, ctx=ctx, staged=True)

        fc.blocks(st, object())
        stores[rid] = st

    for rid, st in stores.items():
        assert set(st.blocks) == {"china", "other"}
        for name, path in st.blocks.items():
            path = Path(path)
            assert str(path).startswith(str(st.root)), (
                f"{rid}: {name} block path {path} is outside the run root")
            assert pd.read_csv(path)["source"].iloc[0] == name
    a, b = stores.values()
    assert {str(p) for p in a.blocks.values()}.isdisjoint(
        {str(p) for p in b.blocks.values()})
