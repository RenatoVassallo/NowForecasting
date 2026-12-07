"""F7: every series production consumes maps to ONE monitored registry entry.

The declared inputs are extracted from the model specifications themselves
(the nowcast ladders, the China production system with its US block, and the
Peru BVAR fan), so a spec change that consumes a new series fails this test
until the registry declares it. Publication-critical series must be monitored and marked
``required_for_publication``; making one optional to quiet the preflight is
exactly the failure mode this contract exists to prevent.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def consumed_series() -> dict[str, set]:
    """Column names production consumes, by consumer, from the specs."""
    from pipeline.blocks import _china_model as cm
    from pipeline.config import metadata
    from data.targets import peru_gdp

    consumed: dict[str, set] = {}

    def add(consumer, cols):
        consumed.setdefault(consumer, set()).update(cols)

    for target, specs in metadata.MODELS.items():
        for name, (_cls, kw) in specs.items():
            add(f"nowcast:{target}", kw.get("indicators", []))
            add(f"nowcast:{target}", kw.get("monthly_vars", []))
            add(f"nowcast:{target}", [kw["monthly_gdp"]] if "monthly_gdp" in kw else [])
            # scoreboard-only challengers: declared and monitored, never required
            add(f"challenger:{target}", kw.get("flash", []))
            add(f"challenger:{target}", [kw[k] for k in ("primary_level", "nonprimary_level")
                                          if k in kw])
            # level-based challengers (nowcast/state_space.py): NSA levels + surveys
            for key in ("hard", "sa_at_source", "surveys", "flash_levels", "sa_levels"):
                add(f"challenger:{target}", kw.get(key, []))
            add(f"challenger:{target}", [kw[k] for k in ("level", "gdp_level") if k in kw])

    add("china:system", [c for c in cm.SYSTEM if c != "gdp_yoy"])
    add("china:us_block", cm.US_COLS)
    add("china:leaders", metadata.CHINA_LEADERS)
    add("china:activity", metadata.CHINA_ACTIVITY)
    # the WEO judgment the China profile blends in and its steady-state BVAR
    # anchors on (pipeline/blocks/_china_model.py:WEO_MAP; china.py tilt)
    add("china:weo", ["weo_china_ngdp_rpch", "weo_usa_ngdp_rpch", "weo_usa_pcpipch"])

    fan = peru_gdp.VAR_FAN                     # the published h=0..7 path
    add("peru:var_fan", [col for _src, col in fan["quarterly"].values()])
    add("peru:var_fan", list(fan["monthly"].values()))
    add("peru:target", ["g_pbiq", "g_pbim"])
    return consumed


# model column -> registry internal_code, where the names legitimately differ;
# every alias must be documented in docs/registry_reconciliation.md
ALIASES = {
    "g_us_indpro": "g_us_indpro",
}


def test_every_consumed_series_has_exactly_one_registry_entry():
    reg = json.loads((REPO / "pipeline/config/data_registry.json").read_text())
    codes = [s["internal_code"] for s in reg["series"]]
    assert len(codes) == len(set(codes)), "registry codes are not unique"
    known = set(codes)

    missing = {}
    for consumer, cols in consumed_series().items():
        for col in sorted(cols):
            code = ALIASES.get(col, col)
            if code not in known:
                missing.setdefault(col, []).append(consumer)
    assert not missing, (
        "series consumed by production without a registry entry:\n"
        + "\n".join(f"  {c}: {v}" for c, v in sorted(missing.items())))


def test_publication_critical_series_are_required_and_monitored():
    reg = json.loads((REPO / "pipeline/config/data_registry.json").read_text())
    by_code = {s["internal_code"]: s for s in reg["series"]}
    problems = []
    for consumer, cols in consumed_series().items():
        if consumer.startswith("challenger:"):
            continue                          # see the challenger test below
        for col in sorted(cols):
            s = by_code.get(ALIASES.get(col, col))
            if s is None:
                continue                      # the other test reports absence
            if not s.get("required_for_publication"):
                problems.append(f"{col} ({consumer}): not required_for_publication")
            mon = s.get("monitor") or {}
            if mon.get("type") in (None, "none"):
                problems.append(f"{col} ({consumer}): not monitored")
    assert not problems, (
        "publication-critical series with weak registry status:\n"
        + "\n".join(sorted(set(problems))))


def test_every_required_series_has_a_consumer():
    """The converse: a series no production spec reads must not block an
    edition. Retired consumers (the S1 chain, the ToT block, the old report)
    left eight series required until 2026-12-07; they now warn when stale."""
    reg = json.loads((REPO / "pipeline/config/data_registry.json").read_text())
    used = {ALIASES.get(c, c) for cols in consumed_series().values() for c in cols}
    orphans = sorted(s["internal_code"] for s in reg["series"]
                     if s.get("required_for_publication") and s["internal_code"] not in used)
    assert not orphans, f"required for publication but read by no production spec: {orphans}"


def test_fed_alias_is_reconciled():
    """`fed` (Peru spec3 panel) and `us_fedfunds` (US block) are the same
    upstream FRED series ingested twice; both entries must say so."""
    reg = json.loads((REPO / "pipeline/config/data_registry.json").read_text())
    by_code = {s["internal_code"]: s for s in reg["series"]}
    for code, other in (("fed", "us_fedfunds"), ("us_fedfunds", "fed")):
        entry = by_code.get(code)
        assert entry is not None, f"{code} missing from the registry"
        note = json.dumps(entry).lower()
        assert other in note, (
            f"registry entry {code} does not cross-reference its alias {other}")


def test_level_and_flash_inputs_are_monitored_warn_only():
    """Inputs read through the level/flash keys (INEI flash, NSA levels, surveys)
    are monitored so staleness is visible and flagged ``warn_if_stale``. Since
    2026-12-04 their models are headline members, but the members are fail-open
    (a NaN member drops out of the mean), so these inputs keep the status they
    had: a stale flash warns and never blocks. Series that were already required
    (the old leaders, e.g. exp_sec3m) stay required: never weaken the preflight."""
    reg = json.loads((REPO / "pipeline/config/data_registry.json").read_text())
    by_code = {s["internal_code"]: s for s in reg["series"]}
    consumed = consumed_series()
    headline = set().union(*(v for k, v in consumed.items() if not k.startswith("challenger:")))
    challenger = set().union(*(v for k, v in consumed.items() if k.startswith("challenger:")))
    assert challenger, "no challenger inputs declared in metadata.MODELS"
    for col in sorted(challenger - headline):
        s = by_code[ALIASES.get(col, col)]
        mon = s.get("monitor") or {}
        assert mon.get("type") == "target_panel", col
        if s["required_for_publication"]:
            continue                                   # already blocking: stronger than a warning
        assert mon.get("warn_if_stale") is True, col
