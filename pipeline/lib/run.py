"""The identity and provenance of one production run.

* **identity**: ``RunContext`` (as-of date, run id, code version with a digest of
  every working-tree deviation) and ``resolve_as_of``;
* **stage graph**: which stages a run may enable together (``validate_stages``);
* **input pinning**: sha256 of every production input at start, verified again
  before ``_SUCCESS`` (``pin_inputs``, ``verify_inputs``, ``registry_sha``);
* **frozen calibration assets**: the only research outputs production reads,
  hash-verified (``asset_path``, ``freeze_asset``, ``manifest_hashes``);
* **provenance**: the seeds and calibration hashes stamped into the manifest.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------------- #
# Run identity
#
# One immutable identity per production run.
#
# Every stage and block must select releases against the SAME as-of date. Before
# this module each component read the wall clock on its own, so a run crossing
# midnight (or replayed later) could mix information sets and could not be
# reproduced. The rule now is:
#
# - ``RunContext.create(as_of=...)`` is built once, in ``pipeline.main``.
# - Everything downstream receives the context (or the store carrying it) and
#   resolves dates through it.
# - The ONLY wall-clock read in pipeline code lives here, as the fallback when no
#   context is supplied (ad-hoc interactive calls). ``tests/test_run_context.py``
#   scans the blocks and stages to keep it that way.
# --------------------------------------------------------------------------- #
# the published record (output/editions: ledger, outcomes, manifests) is versioned
# but is not code: archiving an edition must not mark the next run "+dirty"
RECORDS = "output/editions"


def dirty_inventory(repo_root: Path = REPO) -> dict[str, str]:
    """Relative path -> content sha256 for every deviation from HEAD.

    Covers staged and unstaged changes to tracked files AND untracked
    non-ignored files (``git status --porcelain -uall`` respects .gitignore),
    so a new production module cannot change silently. Deleted files map to
    the literal ``"deleted"``. Recorded in the run manifest so two differing
    code fingerprints can be diagnosed file by file. A hash DETECTS
    difference; it does not reconstruct an uncommitted tree, so a clean
    commit remains the preferred operator state for an external release.
    """
    out = subprocess.run(["git", "status", "--porcelain", "-uall", "--", ".",
                          f":(exclude){RECORDS}"],
                         cwd=repo_root, capture_output=True, text=True,
                         timeout=30, check=True).stdout
    inv: dict[str, str] = {}
    for line in out.splitlines():
        if len(line) < 4:
            continue
        path = line[3:]
        if " -> " in path:                       # rename: hash the new side
            path = path.split(" -> ", 1)[1]
        if path.startswith('"') and path.endswith('"'):
            path = path[1:-1]
        p = Path(repo_root) / path
        inv[path] = (hashlib.sha256(p.read_bytes()).hexdigest()
                     if p.is_file() else "deleted")
    return dict(sorted(inv.items()))


def _code_version(repo_root: Path = REPO) -> str:
    """Short commit id, plus a digest over EVERY working-tree deviation.

    The digest is a sha256 over the sorted (path, content-sha) inventory of
    staged, unstaged and untracked non-ignored files, so untracked production
    modules are part of the code identity (the old ``git diff HEAD`` digest
    was blind to them).
    """
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"],
                              cwd=repo_root, capture_output=True, text=True,
                              timeout=10, check=True).stdout.strip()
        inv = dirty_inventory(repo_root)
        if inv:
            h = hashlib.sha256()
            for path, sha in inv.items():        # already sorted: deterministic
                h.update(path.encode())
                h.update(b"\0")
                h.update(sha.encode())
                h.update(b"\n")
            head += "+dirty." + h.hexdigest()[:8]
        return head
    except Exception:
        return "unknown"


@dataclass(frozen=True)
class RunContext:
    as_of: pd.Timestamp          # release-selection cutoff (normalized date)
    run_id: str
    code_version: str

    @classmethod
    def create(cls, as_of=None, run_id: str | None = None,
               repo_root: Path = REPO) -> "RunContext":
        now = pd.Timestamp.now()
        as_of_ts = (now if as_of is None else pd.Timestamp(as_of)).normalize()
        # the vintage date leads the id; the wall-clock suffix only disambiguates
        # two runs of the same vintage on the same machine
        rid = run_id or f"{as_of_ts:%Y-%m-%d}__{now:%H%M%S}"
        return cls(as_of=as_of_ts, run_id=rid, code_version=_code_version(repo_root))


def resolve_as_of(ctx: RunContext | None) -> pd.Timestamp:
    """The run's as-of date, or today when called without a run (interactive)."""
    return ctx.as_of if ctx is not None else pd.Timestamp.now().normalize()


# --------------------------------------------------------------------------- #
# Stage graph
#
# Stage dependency graph: validate the configuration BEFORE anything runs.
#
# The stages are not independent switches: the forecast stage consumes the
# official nowcast artifact, the cycle stage extends GDP with the forecast fan,
# and the report quotes all three. An enabled stage
# requires every stage it depends on, validated up front, so an incoherent
# selection fails before any output exists.
# --------------------------------------------------------------------------- #
# stage -> stages it consumes artifacts from (within one run)
DEPS: dict[str, set] = {
    "data": set(),
    "nowcast": set(),
    "forecast": {"nowcast"},
    "cycle": {"nowcast", "forecast"},
    "report": {"nowcast", "forecast", "cycle"},
}


class StageConfigError(RuntimeError):
    """The selected stages cannot produce a coherent run."""


def validate_stages(stages: dict) -> None:
    enabled = {s for s, on in stages.items() if on}
    unknown = enabled - set(DEPS)
    if unknown:
        raise StageConfigError(f"unknown stages: {sorted(unknown)}")
    for s in sorted(enabled):
        missing = DEPS[s] - enabled
        if missing:
            raise StageConfigError(
                f"stage '{s}' requires {sorted(missing)} in the same run "
                "(artifacts are run-local; nothing is found implicitly).")


# --------------------------------------------------------------------------- #
# Input pinning
#
# Input pinning: verified immutability of everything a run consumes.
#
# Downstream blocks load target panels from local caches at stage time, so a
# cache rewritten between the data stage and a later stage would silently change
# the run. Rather than re-plumbing every loader (an architecture rewrite), the
# run PINS the sha256 of every production input file at start and RE-VERIFIES
# before ``_SUCCESS``: any drift fails the run, so no publication can mix input
# vintages. The pins live in the manifest, which also makes every input
# reconstructible byte-for-byte after the fact.
#
# ``sources_code_sha``, a content hash of the loaders in ``data/sources/``, is
# recorded in the run manifest and in refresh events, so a loader change is
# visible per event even between commits.
# --------------------------------------------------------------------------- #
REGISTRY_PATH = REPO / "pipeline" / "config" / "data_registry.json"


def registry_sha(path: Path = REGISTRY_PATH) -> str:
    """sha256 of the series registry (recorded in every run manifest)."""
    path = Path(path)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "absent"

# every glob production reads at stage time (data/targets/*.load_panel and the
# direct parquet reads in the blocks); extend when a loader gains an input
PRODUCTION_INPUTS = (
    "peru/*.parquet", "peru/*.csv",
    "bcrp/*.parquet",
    "us/*.parquet",
    "china/*.csv", "china/*.parquet",
    "imf/*.parquet",
    "commodities/*.parquet",
)



def pin_inputs(root: Path | None = None) -> dict:
    """sha256 + size of every production input file, keyed by relative path."""
    root = REPO / "input" if root is None else Path(root)
    if not root.is_dir():
        raise RuntimeError(
            f"input pinning: {root} does not exist; an estimation run needs "
            "the private data layer")
    pins: dict = {}
    for pattern in PRODUCTION_INPUTS:
        for p in sorted(root.glob(pattern)):
            if p.is_file():
                pins[str(p.relative_to(root))] = {"sha256": _sha(p),
                                                  "bytes": p.stat().st_size}
    if not pins:
        raise RuntimeError(f"input pinning: no production inputs under {root}")
    return pins


def verify_inputs(pins: dict, root: Path | None = None) -> None:
    """Fail closed when any pinned input changed, appeared or vanished."""
    root = REPO / "input" if root is None else Path(root)
    drift: list[str] = []
    for rel, meta in pins.items():
        p = root / rel
        if not p.exists():
            drift.append(f"{rel}: deleted during the run")
        elif _sha(p) != meta["sha256"]:
            drift.append(f"{rel}: content changed during the run")
    if drift:
        raise RuntimeError(
            "input caches mutated between run start and completion; the run "
            "cannot publish on a mixed information set: " + "; ".join(drift))


def sources_code_sha(root: Path | None = None) -> str:
    """Content hash of the source-loader code (data/sources/*.py)."""
    root = REPO / "data" / "sources" if root is None else Path(root)
    if not root.is_dir():
        return "absent"
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        h.update(str(p.relative_to(root)).encode())
        h.update(p.read_bytes())
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# Frozen calibration assets
#
# Frozen calibration assets: the only research outputs production may read.
#
# Production never reaches into ``notebooks/``. When a research backtest becomes
# a production input (combination weights, error pools, tilt paths), the lab
# FREEZES it: the file is copied into ``calibration/`` and its sha256 recorded in
# ``calibration/MANIFEST.json`` (tracked in git, unlike the binaries, which stay
# local under the repository's data policy). Production reads the file only
# through :func:`asset_path`, which verifies the hash, so a casual notebook rerun
# can never silently change published numbers. Refreshing an asset is a
# deliberate, reviewable act: replace the file, update the manifest, commit both
# in one change.
# --------------------------------------------------------------------------- #
ROOT = REPO / "calibration"

# logical name -> frozen file (all documented in calibration/MANIFEST.json)
ASSETS = {
    "china_ladder_full": "china_ladder_full.parquet",
    "china_horizon_2012floor": "china_horizon_2012floor.parquet",
    "china_tilt_weo": "china_tilt_weo.parquet",
    "peru_fan_level_backtest": "peru_fan_level_backtest.parquet",
}



def _manifest(root: Path) -> dict:
    mf = Path(root) / "MANIFEST.json"
    if not mf.exists():
        raise RuntimeError(
            f"calibration manifest missing: {mf}. The frozen calibration "
            "assets are a declared production input; see calibration/README.md.")
    return json.loads(mf.read_text()).get("assets", {})


def asset_path(name: str, root: Path | None = None, verify: bool = True) -> Path:
    """The verified path of a frozen calibration asset; raises when unusable."""
    if name not in ASSETS:
        raise ValueError(f"unknown calibration asset {name!r}; "
                         f"known: {sorted(ASSETS)}")
    root = Path(root) if root is not None else ROOT
    fname = ASSETS[name]
    meta = _manifest(root).get(fname)
    if meta is None:
        raise RuntimeError(
            f"calibration asset {fname} is not in {root / 'MANIFEST.json'}; "
            "freeze it deliberately before production can read it.")
    path = root / fname
    if not path.exists():
        raise RuntimeError(
            f"frozen calibration asset missing: {path}. Restore the frozen "
            "file; production never falls back to the lab tree.")
    if verify and _sha(path) != meta.get("sha256"):
        raise RuntimeError(
            f"calibration asset hash mismatch: {path} changed since it was "
            "frozen. If the change is deliberate, re-freeze it (update "
            "calibration/MANIFEST.json in the same commit); otherwise restore "
            "the frozen file.")
    return path


def freeze_asset(name: str, src: Path, *, producer: str,
                 extra: dict | None = None, root: Path | None = None) -> dict:
    """Deliberately (re)freeze an asset: copy the file, rewrite its manifest entry.

    This is the ONLY sanctioned way to change a frozen asset. The existing
    ``role`` is preserved; ``producer`` and any ``extra`` provenance fields
    (panel rule, generation date, code version, seeds, windows) are recorded so
    the manifest states exactly how the frozen vintage was made.
    """
    if name not in ASSETS:
        raise ValueError(f"unknown calibration asset {name!r}")
    root = Path(root) if root is not None else ROOT
    fname = ASSETS[name]
    data = Path(src).read_bytes()
    if not data:
        raise RuntimeError(f"refusing to freeze empty file {src}")
    (root / fname).write_bytes(data)
    mf = root / "MANIFEST.json"
    man = json.loads(mf.read_text())
    entry = man.setdefault("assets", {}).get(fname, {})
    entry.update({"sha256": hashlib.sha256(data).hexdigest(),
                  "bytes": len(data),
                  "frozen_from": str(Path(src)),
                  "producer": producer, **(extra or {})})
    man["assets"][fname] = entry
    mf.write_text(json.dumps(man, indent=2, default=str) + "\n")
    return entry


def manifest_hashes(root: Path | None = None) -> dict:
    """Current sha256 of every frozen asset, for the run manifest."""
    root = Path(root) if root is not None else ROOT
    if not (root / "MANIFEST.json").exists():
        return {"calibration/": "absent"}
    out: dict = {}
    for fname in sorted(_manifest(root)):
        p = root / fname
        out[f"calibration/{fname}"] = _sha(p) if p.exists() else "missing"
    return out


# --------------------------------------------------------------------------- #
# Provenance: seeds and calibration inputs
#
# Run provenance: the seeds and frozen calibration inputs behind a run.
#
# Everything here feeds the run manifest. Seeds are read from the modules that
# actually use them (no duplicated literals); calibration inputs are the frozen
# artifacts production consumes, hashed so a manifest pins the exact vintage.
# --------------------------------------------------------------------------- #
# seed/spec constants, read from where they live so they cannot drift
_SEED_PROBES = {
    "core.preprocess.SEED": ("core.preprocess", "SEED"),
    "china_bvar.seed": ("pipeline.blocks._china_model", "BVAR_SEED"),
    # origin-derived, so the probe declares the RULE; a run that wrote the fan
    # overwrites this key with the realized seed (RunStore.record_seed)
    "peru.var_fan.seed": ("pipeline.stages.forecast", "VAR_FAN_SEED_RULE"),
}


def declared_seeds() -> dict:
    out: dict = {}
    for key, (mod, attr) in _SEED_PROBES.items():
        try:
            out[key] = getattr(import_module(mod), attr)
        except Exception as exc:            # record the gap, never crash a run
            out[key] = f"unavailable ({type(exc).__name__})"
    return out



def calibration_inputs() -> dict:
    """sha256 of every frozen calibration artifact production can read.

    Production consumes calibration data ONLY through the frozen assets;
    nothing under output/ is probed.
    """
    try:
        return dict(manifest_hashes())
    except Exception as exc:
        return {"calibration_assets": f"unavailable ({type(exc).__name__})"}
