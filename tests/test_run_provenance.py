"""Run-manifest provenance: imported package versions, every seed, one lag.

Defects found in run 2026-12-04__191904:
1. the manifest recorded MacroPy 0.1.7 (a stale homebrew dist-info visible
   through system site-packages, later on sys.path, overwrote the venv's
   0.3.3 in a last-wins loop) while 0.3.3 was the module imported;
2. the BVAR fan / scenario seed (origin-derived, 20261204 in that run) was
   absent from the manifest's seeds;
3. data/sources/catalog.csv gave the INEI flash lag as 31 while the model uses 32.
"""

from __future__ import annotations

import ast
import importlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from pipeline.lib import store as store_mod
from pipeline.lib.run import RunContext
from pipeline.lib.store import RunStore

REPO = Path(__file__).resolve().parents[1]


# -- 1. versions of the IMPORTED modules -------------------------------------

def _fake_dist(site: Path, name: str, version: str, with_module: bool):
    site.mkdir(parents=True, exist_ok=True)
    di = site / f"{name}-{version}.dist-info"
    di.mkdir()
    (di / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n")
    if with_module:
        (site / name).mkdir()
        (site / name / "__init__.py").write_text(f"__version__ = '{version}'\n")


@pytest.mark.parametrize("stale_first", [True, False])
def test_environment_records_the_imported_distribution(tmp_path, monkeypatch, stale_first):
    """The recorded version is the one beside the imported module, whichever
    order the stale and the live dist-info appear on sys.path."""
    live, stale = tmp_path / "venv_site", tmp_path / "brew_site"
    _fake_dist(live, "provfake", "0.3.3", with_module=True)
    _fake_dist(stale, "provfake", "0.1.7", with_module=False)
    order = [str(stale), str(live)] if stale_first else [str(live), str(stale)]
    monkeypatch.setattr(sys, "path", order + sys.path)
    monkeypatch.setattr(store_mod, "_IMPORTED", {"provfake": "provfake"})
    monkeypatch.delitem(sys.modules, "provfake", raising=False)
    importlib.invalidate_caches()

    env = store_mod._environment()
    assert env["packages"]["provfake"] == "0.3.3"
    assert env["imported"]["provfake"]["resolved_by"] == "dist-info beside the imported module"
    assert Path(env["imported"]["provfake"]["path"]) == (live / "provfake").resolve()
    assert any(s.startswith("0.") for s in env["shadowed"]["provfake"])
    sys.modules.pop("provfake", None)


def test_environment_matches_the_real_modelling_packages():
    env = store_mod._environment()
    for dist_name, module_name in store_mod._IMPORTED.items():
        try:
            mod = importlib.import_module(module_name)
        except Exception:
            continue
        info = env["imported"][dist_name]
        assert Path(info["path"]) == Path(mod.__file__).resolve().parent
        assert env["packages"][dist_name] == info["version"]
        if getattr(mod, "__version__", None):
            assert info["version"] == str(mod.__version__)


# -- 2. every seed in the manifest -------------------------------------------

def test_var_fan_seed_is_declared_and_realized(tmp_path):
    from pipeline.lib.run import declared_seeds
    from pipeline.stages.forecast import VAR_FAN_SEED_RULE, var_fan_seed

    assert var_fan_seed(pd.Timestamp("2026-12-04")) == 20261204
    assert declared_seeds()["peru.var_fan.seed"] == VAR_FAN_SEED_RULE

    ctx = RunContext(as_of=pd.Timestamp("2026-12-04"), run_id="2026-12-04__seed",
                     code_version="testver")
    store = RunStore(tmp_path, ctx=ctx, staged=True)
    store.record_seed("peru.var_fan.seed", var_fan_seed("2026-12-04"))
    store.write_manifest()
    man = json.loads((store.root / "manifest.json").read_text())
    assert man["seeds"]["peru.var_fan.seed"] == 20261204
    assert man["seeds"]["china_bvar.seed"] == 7            # static probes kept
    assert "run_seeds" not in man


# -- 3. one INEI flash lag ----------------------------------------------------

def _module_constant(path: Path, name: str):
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise KeyError(name)


def test_catalog_inei_flash_lag_matches_the_model_constant():
    """data/targets/peru_gdp.py owns the lag (it carries the evidence); the catalog
    must state the same value for the modelled flash indicators."""
    peru = REPO / "data" / "targets" / "peru_gdp.py"
    lag = _module_constant(peru, "INEI_FLASH_DELAY_DAYS")
    flash = _module_constant(peru, "INEI_FLASH")
    assert lag == 32
    cat = pd.read_csv(REPO / "data" / "sources" / "catalog.csv").set_index("series_id")
    for key in flash:
        assert int(cat.loc[f"inei_{key}", "publication_delay_days"]) == lag, key
