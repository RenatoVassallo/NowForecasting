"""Stage 4: trend and cycle of Peru's real GDP (UC-SV), the output gap and
potential growth.

``cycle.uc_gap`` estimates the trend-cycle model on the seasonally adjusted GDP
of this run's vintage, extended with the published nowcast and the BVAR fan (one
forecast path per posterior draw), and writes ``cycle/peru_output_gap.json``: the
history, the nowcast quarter and the forecast quarters of the gap and of
potential growth. The website reads it from the run (two of its four headline
numbers), so a run carries every number the edition publishes.

Explanatory: a failure never blocks the run, but the edition cannot ship without
the file (``publish/publish_site.py`` stops).
"""

from __future__ import annotations

import json
from pathlib import Path

OUTPUT_GAP_FILE = "cycle/peru_output_gap.json"


def run(store, params) -> list[str]:
    from cycle import uc_gap

    root = Path(store.root)
    try:
        out = uc_gap.from_run(root)
    except Exception as exc:                               # the edition then stops
        return [f"- output gap FAILED ({type(exc).__name__}: {exc}); not written"]
    path = root / OUTPUT_GAP_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    if hasattr(store, "_track"):
        store._track(path, "output-gap")
    n = out["nowcast"]
    return [f"- output gap {n['quarter']}: {n['gap']['median']:+.2f}, potential growth "
            f"{n['potential_yoy']['median']:.2f} ({OUTPUT_GAP_FILE}; UC-SV fit "
            f"{out['seconds']['fit']:.0f}s)"]
