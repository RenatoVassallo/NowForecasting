"""Stage dependency graph: validate the configuration BEFORE anything runs.

The stages are not independent switches: the forecast stage consumes the
official nowcast artifact, and the report quotes both. An enabled stage
requires every stage it depends on, validated up front, so an incoherent
selection fails before any output exists.
"""

from __future__ import annotations

# stage -> stages it consumes artifacts from (within one run)
DEPS: dict[str, set] = {
    "data": set(),
    "nowcast": set(),
    "forecast": {"nowcast"},
    "report": {"nowcast", "forecast"},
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
