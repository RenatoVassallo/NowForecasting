"""NowForecasting production pipeline - the single entry point.

    python -m pipeline.main

Four stages, each skippable via ``pipeline/config/params.py``:

1. **data**      - refresh every source (NBS, INEI, BCRP, FRED, SPF, IMF WEO,
                   commodities), snapshot the vintage, report what's new.
2. **nowcast**   - current-quarter nowcasts: the China satellite (Adaptive-IC)
                   and the Peru headline (Ensemble of DFM, BVAR and the sectoral
                   INEI flash bridge), with the official artifact and its news.
3. **forecast**  - the China block (its path anchors China in the fan), then the
                   Peru BVAR fan h=0..7 and the scenario payload.
4. **report**    - report.md, quoting the numbers the website publishes.

The products are built afterwards from the promoted run by
``products/publish_site.py`` (website edition, archive, off-machine copy).
"""

from __future__ import annotations

import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message="A worker stopped while some jobs")
warnings.filterwarnings("ignore", category=FutureWarning, module="joblib")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pipeline.config import params                        # noqa: E402
from pipeline.lib.context import RunContext               # noqa: E402
from pipeline.lib.store import RunStore                   # noqa: E402


def main(as_of=None, run_id: str | None = None) -> Path:
    from pipeline.lib.stagegraph import validate_stages

    validate_stages(params.STAGES)               # refuse BEFORE any output exists
    ctx = RunContext.create(as_of=as_of, run_id=run_id)
    store = RunStore(params.RUNS_DIR, ctx=ctx, staged=True)
    from core.evaluation import EVALUATION_REGIME
    store.set_meta(evaluation_regime=EVALUATION_REGIME,
                   params={k: getattr(params, k) for k in
                           ("STAGES", "TARGETS", "REFRESH_DATA", "SAVE_MODELS",
                            "N_JOBS")})
    print(f"[run] {store.run_id}  as_of={ctx.as_of.date()}  "
          f"code={ctx.code_version}  ->  staging {store.root}")

    timings: dict = {}
    status = {s: "skipped" for s in
              ("data", "preflight", "nowcast", "forecast", "report")}
    panels: dict = {}
    whatsnew = ""
    lines: list[str] = []
    input_pins: dict = {}

    def _stage(name, fn):
        print(f"[stage] {name} started {time.strftime('%H:%M:%S')} ...", flush=True)
        t = time.time()
        try:
            out = fn()
        except BaseException:
            status[name] = "failed"
            timings[name] = time.time() - t
            raise
        status[name] = "ok"
        timings[name] = time.time() - t
        return out

    try:
        if params.STAGES.get("data"):
            from pipeline.stages import data as s_data
            panels, whatsnew = _stage("data", lambda: s_data.run(store, params))
            print(f"[1/4] data ({timings['data']:.0f}s)")

        if any(params.STAGES.get(s) for s in
               ("nowcast", "forecast", "report")):
            from pipeline.lib.preflight import run_preflight
            _stage("preflight", lambda: run_preflight(store, params))
            print(f"[gate] availability preflight ({timings['preflight']:.0f}s) ok")
            # pin every production input NOW; verified again before _SUCCESS,
            # so a cache mutated mid-run can never publish (fail closed)
            from pipeline.lib.inputs import pin_inputs, sources_code_sha
            input_pins = pin_inputs()
            store.set_meta(input_hashes=input_pins,
                           sources_code_sha=sources_code_sha())
            print(f"[gate] {len(input_pins)} input files pinned")

        if params.STAGES.get("nowcast"):
            from pipeline.stages import domestic as s_dom
            from pipeline.stages import satellites as s_sat
            lines += _stage("nowcast",
                            lambda: s_sat.run(store, params, panels)
                            + s_dom.run(store, params, panels))
            print(f"[2/4] nowcast ({timings['nowcast']:.0f}s)")

        if params.STAGES.get("forecast"):
            from pipeline.stages import chain as s_chain
            from pipeline.stages import domestic as s_dom
            lines += _stage("forecast",
                            lambda: s_chain.run(store, params, panels)
                            + s_dom.run_var_fan(store, params))
            print(f"[3/4] forecast ({timings['forecast']:.0f}s)")

        if params.STAGES.get("report"):
            from pipeline.stages import report as s_report
            _stage("report",
                   lambda: s_report.run(store, params, whatsnew, lines, timings))
            print(f"[4/4] report ({timings['report']:.0f}s) -> "
                  f"{store.root / 'report.md'}")
    except BaseException as exc:
        # record what happened, quarantine the staging dir, and re-raise: the
        # failed run must never be promoted, linked, or fallen back to
        store.set_meta(status="failed", timings=timings, stage_status=status,
                       error=f"{type(exc).__name__}: {exc}")
        store.write_manifest(strict=False)
        store.abort(f"{type(exc).__name__}: {exc}")
        print(f"[failed] staging kept for forensics: {store.root}")
        raise

    if input_pins:                                   # inputs must not have moved
        from pipeline.lib.inputs import verify_inputs
        verify_inputs(input_pins)
    store.set_meta(status="success", timings=timings, stage_status=status)
    store.write_manifest()                           # hashes + validates artifacts
    store.mark_success()
    root = store.promote()                           # atomic rename into runs/
    if params.UPDATE_LATEST_SYMLINK:                 # only after promotion
        store.update_latest_symlink()
    print(f"[done] {root}")
    return root


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="NowForecasting production run")
    parser.add_argument("--as-of", default=None,
                        help="release-selection cutoff (YYYY-MM-DD); today if omitted")
    parser.add_argument("--run-id", default=None,
                        help="explicit run identifier; derived from as-of if omitted")
    args = parser.parse_args()
    main(as_of=args.as_of, run_id=args.run_id)
