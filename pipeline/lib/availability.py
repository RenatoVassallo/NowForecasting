"""Data availability: what each series has published, when, and whether a run may go.

* **dashboard**: per series, the latest observation against its expected release
  (registry lag, publication calendar) and a status (``build_availability``);
* **refresh events**: the append-only log of every refresh attempt and outcome
  (``record``, ``read``), whose history dates releases as first seen;
* **observed release calendar**: evidence-based expected dates and provider probes
  for series whose check window is open (``annotate_expectations``);
* **preflight**: the gate before any model runs, which fails closed on a stale or
  broken required series (``run_preflight``).

    python -m pipeline.lib.availability      # the dashboard, as of today
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------- #
# Availability dashboard
#
# Build a pre-run data availability view from the machine-readable registry.
#
# The registry is static economic metadata. Mutable refresh outcomes belong in an
# append-only event table and are joined only when this view is built. This keeps a
# failed refresh from rewriting economic definitions and makes the state at any
# forecast vintage reproducible.
#
# Typical use::
#
#     python -m pipeline.lib.availability \
#         --as-of 2026-08-03 \
#         --output output/data_quality/availability_dashboard.md
#
# An optional event file may be JSON, JSON Lines, or CSV and must contain
# ``internal_code``, ``attempted_at``, ``status``, and optionally ``detail``.
# --------------------------------------------------------------------------- #
DEFAULT_REGISTRY = REPO_ROOT / "pipeline" / "config" / "data_registry.json"

STATUSES = (
    "not_yet_released",
    "source_unavailable",
    "ingestion_failure",
    "validation_failure",
    "stale_observation",
    "manually_overridden",
    "successfully_updated",
)

REQUIRED_FIELDS = (
    "variable_name",
    "internal_code",
    "provider_code",
    "source_institution",
    "source_url",
    "frequency",
    "unit",
    "transformation",
    "geographic_coverage",
    "start_date",
    "release_calendar",
    "publication_lag_days",
    "revision_policy",
    "seasonal_adjustment_status",
    "vintage_availability",
    "expected_update_frequency",
    "current_availability_status",
    "ingestion_script",
    "downstream_models",
    "fallback_source",
    "validation_rules",
    "last_successful_refresh",
    "known_issues",
    "monitor",
    "required_for_publication",
)

ERROR_STATUSES = {
    "source_unavailable",
    "ingestion_failure",
    "validation_failure",
}


class RegistryError(ValueError):
    """The data registry is incomplete or internally inconsistent."""


def load_registry(path: str | Path = DEFAULT_REGISTRY) -> dict[str, Any]:
    """Load and validate the parts of the registry needed by the monitor."""

    registry = json.loads(Path(path).read_text())
    if not isinstance(registry.get("series"), list):
        raise RegistryError("registry.series must be a list")
    rows = registry["series"]
    codes = [row.get("internal_code") for row in rows]
    dupes = sorted({c for c in codes if c is not None and codes.count(c) > 1})
    if dupes:
        raise RegistryError(f"duplicate internal_code values: {dupes}")
    for i, row in enumerate(rows):
        missing = [field for field in REQUIRED_FIELDS if field not in row]
        if missing:
            raise RegistryError(f"series row {i} is missing fields: {missing}")
        status = row["current_availability_status"]
        if status is not None and status not in STATUSES:
            raise RegistryError(f"{row['internal_code']}: invalid current status {status!r}")
        cal = row["release_calendar"]
        if not isinstance(cal, dict) or "rule" not in cal or "source" not in cal:
            raise RegistryError(f"{row['internal_code']}: release_calendar needs rule and source")
        if not isinstance(row["downstream_models"], list) or not row["downstream_models"]:
            raise RegistryError(f"{row['internal_code']}: downstream_models must be non-empty")
    declared = set(registry.get("status_definitions", {}))
    missing_statuses = sorted(set(STATUSES) - declared)
    if missing_statuses:
        raise RegistryError(f"status definitions missing: {missing_statuses}")
    return registry


def _read_tabular(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    raise ValueError(f"unsupported monitored file type: {path.suffix}")


def _validate_series(series: pd.Series, rules: dict[str, Any]) -> str | None:
    if rules.get("unique_periods", False) and series.index.has_duplicates:
        return "duplicate reference periods"
    if rules.get("monotonic_periods", False) and not series.index.is_monotonic_increasing:
        return "reference periods are not sorted"
    values = pd.to_numeric(series, errors="coerce")
    if not rules.get("allow_all_missing", False) and values.notna().sum() == 0:
        return "series is entirely missing"
    bounds = rules.get("plausible_range")
    if bounds is not None and values.notna().any():
        # This is an operational refresh check. Known historical events such as
        # 2020 base effects must not make every future run fail forever. A caller
        # can request a wider tail with validation_window_periods.
        window = int(rules.get("validation_window_periods", 1))
        checked = values.dropna().iloc[-window:]
        lo, hi = map(float, bounds)
        bad = checked[(checked < lo) | (checked > hi)]
        if not bad.empty:
            return f"{len(bad)} values outside plausible range [{lo:g}, {hi:g}]"
    return None


def _cache_mtime(path: Path) -> pd.Timestamp | pd.NaT:
    if not path.exists():
        return pd.NaT
    return pd.Timestamp(datetime.fromtimestamp(path.stat().st_mtime))


def collect_observations(
    registry: dict[str, Any] | Iterable[dict[str, Any]],
    *,
    repo_root: str | Path = REPO_ROOT,
) -> pd.DataFrame:
    """Inspect current caches without network access.

    Each failure becomes a row-level status so the dashboard itself can still be
    rendered when an optional source, private cache, or parser is absent.
    """

    rows = registry["series"] if isinstance(registry, dict) else list(registry)
    root = Path(repo_root)
    panel_cache: dict[str, tuple[pd.DataFrame, pd.DataFrame] | Exception] = {}
    out: list[dict[str, Any]] = []

    for meta in rows:
        code = meta["internal_code"]
        monitor = meta["monitor"]
        record: dict[str, Any] = {
            "internal_code": code,
            "last_observation": pd.NaT,
            "last_value": np.nan,
            "n_observations": 0,
            "cache_modified_at": pd.NaT,
            "collector_status": None,
            "collector_detail": "",
        }
        try:
            kind = monitor["type"]
            path_value = monitor.get("path")
            path = root / path_value if path_value else None
            if path is not None:
                record["cache_modified_at"] = _cache_mtime(path)

            if kind == "none":
                # static metadata only; the series is declared but not monitored
                continue

            if kind == "manual":
                if monitor.get("manual_override", False):
                    record["collector_status"] = "manually_overridden"
                    record["collector_detail"] = "registry declares an active manual override"
                out.append(record)
                continue

            if kind == "target_panel":
                target = monitor["target"]
                if target not in panel_cache:
                    try:
                        from data import targets

                        monthly, quarterly, _ = targets.get(target).load_panel()
                        panel_cache[target] = (monthly, quarterly)
                    except Exception as exc:  # dashboard must survive missing private data
                        panel_cache[target] = exc
                cached = panel_cache[target]
                if isinstance(cached, Exception):
                    raise cached
                frame = cached[0] if monitor["frame"] == "monthly" else cached[1]
            elif kind == "tabular_file":
                if path is None or not path.exists():
                    raise FileNotFoundError(path or "monitor.path is missing")
                frame = _read_tabular(path)
                for key, expected in monitor.get("filters", {}).items():
                    if key not in frame.columns:
                        raise KeyError(f"filter column {key!r} is absent")
                    frame = frame[frame[key] == expected]
                date_col = monitor.get("date_column")
                if date_col is not None:
                    if date_col not in frame.columns:
                        raise KeyError(f"date column {date_col!r} is absent")
                    frame = frame.set_index(pd.to_datetime(frame[date_col]))
            else:
                raise ValueError(f"unknown monitor type {kind!r}")

            column = monitor.get("column")
            if column not in frame.columns:
                record["collector_status"] = "validation_failure"
                record["collector_detail"] = f"monitored column {column!r} is absent"
                out.append(record)
                continue
            series = frame[column].copy()
            series.index = pd.to_datetime(series.index)
            validation = _validate_series(series, meta["validation_rules"])
            if validation:
                record["collector_status"] = "validation_failure"
                record["collector_detail"] = validation
            valid = pd.to_numeric(series, errors="coerce").dropna()
            if not valid.empty:
                record["last_observation"] = pd.Timestamp(valid.index.max()).normalize()
                record["last_value"] = float(valid.sort_index().iloc[-1])
                record["n_observations"] = int(valid.shape[0])
        except FileNotFoundError as exc:
            record["collector_status"] = "ingestion_failure"
            record["collector_detail"] = f"local cache is missing: {exc}"
        except Exception as exc:
            record["collector_status"] = "ingestion_failure"
            record["collector_detail"] = f"{type(exc).__name__}: {exc}"
        out.append(record)
    return pd.DataFrame(out)


def load_events(path: str | Path | None, as_of=None) -> pd.DataFrame:
    """Read an optional append-only refresh event table.

    ``as_of`` filters to events KNOWN by that date: a historical dashboard
    must not be driven by refresh attempts recorded later.
    """

    if path is None:
        return pd.DataFrame(columns=["internal_code", "attempted_at", "status", "detail"])
    p = Path(path)
    if p.suffix.lower() == ".csv":
        events = pd.read_csv(p)
    elif p.suffix.lower() in {".jsonl", ".ndjson"}:
        events = pd.read_json(p, lines=True)
    else:
        payload = json.loads(p.read_text())
        events = pd.DataFrame(payload if isinstance(payload, list) else payload.get("events", []))
    required = {"internal_code", "attempted_at", "status"}
    missing = sorted(required - set(events.columns))
    if missing:
        raise ValueError(f"event table is missing columns: {missing}")
    if not events["status"].isin(STATUSES).all():
        bad = sorted(events.loc[~events["status"].isin(STATUSES), "status"].unique())
        raise ValueError(f"event table has invalid statuses: {bad}")
    if "detail" not in events:
        events["detail"] = ""
    events["attempted_at"] = pd.to_datetime(events["attempted_at"])
    if as_of is not None:
        cutoff = pd.Timestamp(as_of).normalize() + pd.Timedelta(days=1)
        events = events[events["attempted_at"] < cutoff]
    return events


def _candidate_period(as_of: pd.Timestamp, frequency: str, rule: str) -> pd.Period:
    current = pd.Period(as_of, freq=frequency)
    if rule == "period_start_plus_lag":
        return current
    end = current.end_time.normalize()
    return current if end <= as_of.normalize() else current - 1


def _release_date(period: pd.Period, rule: str, lag: int) -> pd.Timestamp:
    anchor = period.start_time.normalize() if rule == "period_start_plus_lag" \
        else period.end_time.normalize()
    return anchor + pd.Timedelta(days=int(lag))


def _latest_due_period(
    as_of: pd.Timestamp,
    frequency: str,
    rule: str,
    lag: int,
) -> tuple[pd.Period, pd.Period]:
    candidate = _candidate_period(as_of, frequency, rule)
    due = candidate
    for _ in range(40):
        if _release_date(due, rule, lag) <= as_of.normalize():
            return candidate, due
        due -= 1
    raise ValueError(f"could not resolve latest due {frequency} period")


def _latest_event(events: pd.DataFrame, code: str) -> pd.Series | None:
    block = events[events["internal_code"] == code]
    if block.empty:
        return None
    return block.sort_values("attempted_at").iloc[-1]


def _last_success(events: pd.DataFrame, code: str, static_value: Any) -> pd.Timestamp | pd.NaT:
    block = events[(events["internal_code"] == code)
                   & (events["status"] == "successfully_updated")]
    if not block.empty:
        return pd.Timestamp(block["attempted_at"].max())
    return pd.to_datetime(static_value) if static_value else pd.NaT


def build_availability(
    registry: dict[str, Any] | Iterable[dict[str, Any]],
    observations: pd.DataFrame,
    *,
    events: pd.DataFrame | None = None,
    as_of: str | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Classify each series at one explicit forecast vintage."""

    rows = registry["series"] if isinstance(registry, dict) else list(registry)
    as_of_ts = pd.Timestamp.now().normalize() if as_of is None else pd.Timestamp(as_of).normalize()
    events = events if events is not None else pd.DataFrame(
        columns=["internal_code", "attempted_at", "status", "detail"])
    if not events.empty:
        events = events.copy()
        events["attempted_at"] = pd.to_datetime(events["attempted_at"])
    obs = observations.set_index("internal_code", drop=False)
    output: list[dict[str, Any]] = []

    for meta in rows:
        code = meta["internal_code"]
        if meta.get("monitor", {}).get("type") == "none":
            continue                    # declared but unmonitored: no status row
        row = obs.loc[code] if code in obs.index else pd.Series(dtype=object)
        last_obs = pd.to_datetime(row.get("last_observation"), errors="coerce")
        cache_mtime = pd.to_datetime(row.get("cache_modified_at"), errors="coerce")
        collector_status = row.get("collector_status")
        detail = str(row.get("collector_detail") or "")
        latest_event = _latest_event(events, code)
        last_success = _last_success(events, code, meta["last_successful_refresh"])
        status: str
        latest_expected = pd.NaT
        next_release = pd.NaT
        days_late = np.nan

        monitor = meta["monitor"]
        if monitor.get("manual_override", False) or collector_status == "manually_overridden":
            status = "manually_overridden"
        elif collector_status in ERROR_STATUSES:
            status = str(collector_status)
        elif latest_event is not None and latest_event["status"] in ERROR_STATUSES:
            status = str(latest_event["status"])
            detail = str(latest_event.get("detail") or detail)
        elif pd.isna(last_obs):
            status = "ingestion_failure"
            detail = detail or "no usable observation was collected"
        elif last_obs.normalize() > as_of_ts:
            status = "validation_failure"
            detail = f"last observation {last_obs.date()} is after the as-of date"
        else:
            calendar = meta["release_calendar"]
            rule = calendar["rule"]
            if rule == "age_threshold":
                basis = cache_mtime if monitor.get("freshness_basis") == "cache_mtime" else last_obs
                stale_after = int(calendar["stale_after_days"])
                age = (as_of_ts - pd.Timestamp(basis).normalize()).days if pd.notna(basis) else np.inf
                if age > stale_after:
                    status = "stale_observation"
                    detail = f"freshness age {age:g} days exceeds {stale_after} days"
                else:
                    status = "successfully_updated"
            elif rule in {"period_end_plus_lag", "period_start_plus_lag"}:
                lag = meta["publication_lag_days"]
                if lag is None:
                    status = "validation_failure"
                    detail = "period-based calendar has no publication lag"
                else:
                    candidate, due = _latest_due_period(as_of_ts, meta["frequency"], rule, int(lag))
                    last_period = pd.Period(last_obs, freq=meta["frequency"])
                    latest_expected = due.start_time.normalize()
                    next_release = _release_date(due + 1, rule, int(lag))
                    if last_period > candidate:
                        status = "validation_failure"
                        detail = f"reference period {last_period} is after candidate {candidate}"
                    elif last_period < due:
                        status = "stale_observation"
                        # lateness counts from the OLDEST missed release: how
                        # long the provider (or our cache) has been behind
                        missed = _release_date(last_period + 1, rule, int(lag))
                        days_late = int((as_of_ts - missed).days)
                        detail = (f"latest due period is {due}, cache ends at "
                                  f"{last_period} ({days_late}d past expected)")
                    elif last_period < candidate:
                        status = "not_yet_released"
                        detail = f"next period {last_period + 1} is expected on or after {next_release.date()}"
                    else:
                        status = "successfully_updated"
            elif rule == "manual":
                status = "manually_overridden"
            else:
                status = "validation_failure"
                detail = f"unknown release-calendar rule {rule!r}"

        output.append({
            "internal_code": code,
            "variable_name": meta["variable_name"],
            "source_institution": meta["source_institution"],
            "frequency": meta["frequency"],
            "status": status,
            "last_observation": last_obs,
            "latest_expected_observation": latest_expected,
            "next_expected_release": next_release,
            "last_value": row.get("last_value", np.nan),
            "n_observations": int(row.get("n_observations", 0) or 0),
            "cache_modified_at": cache_mtime,
            "last_successful_refresh": last_success,
            "days_late": days_late,
            "vintage_consistent": status != "validation_failure",
            "detail": detail,
        })
    return pd.DataFrame(output)


def _date_text(value: Any) -> str:
    ts = pd.to_datetime(value, errors="coerce")
    return "" if pd.isna(ts) else str(pd.Timestamp(ts).date())


def _reference_text(value: Any, frequency: str) -> str:
    ts = pd.to_datetime(value, errors="coerce")
    if pd.isna(ts):
        return ""
    if frequency in {"M", "Q"}:
        return str(pd.Period(ts, freq=frequency))
    return str(pd.Timestamp(ts).date())


def render_markdown(table: pd.DataFrame, *, as_of: str | pd.Timestamp) -> str:
    """Render a compact, diff-friendly monitoring table."""

    as_of_text = str(pd.Timestamp(as_of).date())
    order = {
        "validation_failure": 0,
        "ingestion_failure": 1,
        "source_unavailable": 2,
        "stale_observation": 3,
        "manually_overridden": 4,
        "not_yet_released": 5,
        "successfully_updated": 6,
    }
    view = table.copy()
    view["_order"] = view["status"].map(order).fillna(99)
    view = view.sort_values(["_order", "source_institution", "internal_code"])
    counts = view["status"].value_counts().reindex(STATUSES, fill_value=0)
    summary = ", ".join(f"{name}: {int(count)}" for name, count in counts.items() if count)
    lines = [
        f"# Data availability dashboard as of {as_of_text}",
        "",
        f"Status counts: {summary or 'no series'}.",
        "",
        "| status | code | source | freq | last observation | latest expected | next release | cache modified | detail |",
        "|---|---|---|:---:|---|---|---|---|---|",
    ]
    for row in view.itertuples(index=False):
        detail = str(row.detail).replace("|", "/").replace("\n", " ")
        lines.append(
            f"| {row.status} | `{row.internal_code}` | {row.source_institution} | "
            f"{row.frequency} | {_reference_text(row.last_observation, row.frequency)} | "
            f"{_reference_text(row.latest_expected_observation, row.frequency)} | "
            f"{_date_text(row.next_expected_release)} | "
            f"{_date_text(row.cache_modified_at)} | {detail} |"
        )
    lines.extend([
        "",
        "The dashboard is a pre-run control, not proof of real-time vintage integrity. "
        "A scalar publication lag cannot replace dated release calendars or historical source vintages.",
        "",
    ])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    parser.add_argument("--events", default=None)
    parser.add_argument("--as-of", default=str(pd.Timestamp.now().date()))
    parser.add_argument("--output", default=None, help="Markdown output path; stdout if omitted")
    args = parser.parse_args(argv)

    registry = load_registry(args.registry)
    observations = collect_observations(registry)
    events = load_events(args.events, as_of=args.as_of)
    table = build_availability(registry, observations, events=events, as_of=args.as_of)
    text = render_markdown(table, as_of=args.as_of)
    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    else:
        print(text)
    return 0


# --------------------------------------------------------------------------- #
# Refresh events (append-only log)
#
# Append-only per-series refresh events.
#
# The registry describes what a series IS; this log records what HAPPENED each
# time we tried to refresh it. One JSON line per (series, attempt), never
# rewritten: a failed refresh must not be able to alter economic metadata, and
# the state at any past vintage must be reconstructible by replaying the log up
# to a cutoff.
#
# Event statuses are attempt-level: ``successfully_updated``,
# ``source_unavailable``, ``ingestion_failure``, ``validation_failure``,
# ``manually_overridden``. The state-level readings (``not_yet_released``,
# ``stale_observation``) are produced by the availability dashboard when it
# joins the registry, the caches and this log at one as-of date; they are valid
# in an event only for manual entries that assert them explicitly.
# --------------------------------------------------------------------------- #
REPO = Path(__file__).resolve().parents[2]
EVENTS_PATH = REPO / "output" / "data_quality" / "refresh_events.jsonl"

FIELDS = ("internal_code", "attempted_at", "as_of", "status", "detail",
          "source_url", "raw_response_sha256", "parser_version",
          "n_rows", "n_cols", "first_observation", "last_observation",
          "artifact_sha256", "override_author", "override_reason",
          "override_effective_from", "override_effective_to")


def _sources_sha() -> str:
    # uncached on purpose: two sequential runs in one process must each see
    # the loader code as it stands when their events are recorded
    from pipeline.lib.run import sources_code_sha

    return sources_code_sha()


def file_sha(path: Path) -> str | None:
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def describe_series(series: pd.Series) -> dict:
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        return {"n_rows": 0, "first_observation": None, "last_observation": None}
    return {"n_rows": int(s.size),
            "first_observation": str(pd.Timestamp(s.index.min()).date()),
            "last_observation": str(pd.Timestamp(s.index.max()).date())}


def record(internal_code: str, status: str, *, as_of, detail: str = "",
           source_url: str | None = None, raw_response_sha256: str | None = None,
           parser_version: str | None = None, n_rows: int | None = None,
           n_cols: int | None = None, first_observation: str | None = None,
           last_observation: str | None = None, artifact_sha256: str | None = None,
           override_author: str | None = None, override_reason: str | None = None,
           override_effective_from: str | None = None,
           override_effective_to: str | None = None,
           attempted_at=None, path: Path = EVENTS_PATH) -> dict:
    """Append one immutable event line; returns the recorded payload."""
    if status not in STATUSES:
        raise ValueError(f"invalid event status {status!r}; expected one of {STATUSES}")
    if status == "manually_overridden" and not (override_author and override_reason):
        raise ValueError("manual overrides must carry an author and a reason")
    event = {
        "internal_code": str(internal_code),
        "attempted_at": (datetime.now().isoformat(timespec="seconds")
                         if attempted_at is None else str(attempted_at)),
        "as_of": str(pd.Timestamp(as_of).date()),
        "status": status,
        "detail": str(detail)[:500],
        # the loader-code content hash (data/sources/*.py) is
        # the only record of WHICH ingestion code produced this attempt
        "sources_code_sha": _sources_sha(),
        "source_url": source_url,
        "raw_response_sha256": raw_response_sha256,
        "parser_version": parser_version,
        "n_rows": None if n_rows is None else int(n_rows),
        "n_cols": None if n_cols is None else int(n_cols),
        "first_observation": first_observation,
        "last_observation": last_observation,
        "artifact_sha256": artifact_sha256,
        "override_author": override_author,
        "override_reason": override_reason,
        "override_effective_from": override_effective_from,
        "override_effective_to": override_effective_to,
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(event, default=str) + "\n")
    return event


def read(path: Path = EVENTS_PATH) -> pd.DataFrame:
    p = Path(path)
    if not p.exists():
        return pd.DataFrame(columns=list(FIELDS))
    rows = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    out = pd.DataFrame(rows)
    if len(out):
        out["attempted_at"] = pd.to_datetime(out["attempted_at"])
    return out


def codes_for(registry: dict, *, provider: str | None = None,
              target: str | None = None) -> list[str]:
    """Registry series covered by one ingestion script or one target panel."""
    out = []
    for s in registry["series"]:
        if provider is not None and f"data/sources/{provider}" in str(s.get("ingestion_script", "")):
            out.append(s["internal_code"])
        elif target is not None and s.get("monitor", {}).get("target") == target:
            out.append(s["internal_code"])
    return out


def record_batch(codes: list[str], status: str, *, as_of, detail: str = "",
                 parser_version: str | None = None,
                 path: Path = EVENTS_PATH) -> int:
    """One attempt covering many series (a provider-level fetch)."""
    for code in codes:
        record(code, status, as_of=as_of, detail=detail,
               parser_version=parser_version, path=path)
    return len(codes)


# --------------------------------------------------------------------------- #
# Observed release calendar
#
# Observed-release calendar: expected release dates learned from evidence.
#
# The registry's scalar ``publication_lag_days`` is a PRIOR, not a calendar.
# Providers move: BCRP published the July 2026 expectations block on August 5
# while the scalar rule said August 7. This module keeps an append-only store
# of OBSERVED release dates and derives, per series:
#
# - ``expected``: the next release date. The registry scalar until at least
#   ``MIN_HISTORY`` releases have been observed, then the observed MEDIAN lag
#   from period end to first sighting.
# - ``check_from``: when to start probing the provider for the next
#   observation. ``PROBE_EARLY_DAYS`` before the expected date with no
#   history; from the EARLIEST lag ever observed once there is any evidence.
# - detection: a probe (or any refresh) that sees the next period records an
#   observed release. The availability row is then annotated "released,
#   pending ingest" for the data frontier and the report.
#
# Contract with the preflight gate: the ``status`` column is NEVER touched.
# Gating stays on the conservative registry scalar so an early provider
# release can never flip a required series to ``stale_observation`` and block
# the run before the panel rebuild (which is X13-gated) can possibly ingest
# it. Detection is disclosure, not a gate.
#
# As-of safety: every read filters ``first_seen <= as_of``, and the probe
# channel must only be invoked when the as-of IS the wall-clock today
# (``is_live_as_of``), so a historical rerun can never leak later knowledge.
# --------------------------------------------------------------------------- #
DEFAULT_STORE = REPO_ROOT / "input" / "calendars" / "observed_releases.parquet"

MIN_HISTORY = 3          # observed releases before the median replaces the scalar
PROBE_EARLY_DAYS = 2     # probe window opens this many days before the scalar date
DEFAULT_GRACE_DAYS = 7   # tolerated lateness for a required series before the
                         # preflight hard-blocks (see grace_days_for)

_COLS = ["internal_code", "period", "first_seen", "source"]

# providers with a machine-probeable presence API (monthly and quarterly)
_PROBEABLE_HOSTS = ("estadisticas.bcrp.gob.pe/estadisticas/series/api",)


# --------------------------------------------------------------------------- #
# store
# --------------------------------------------------------------------------- #
def load_observed(path: str | Path | None = None, as_of=None) -> pd.DataFrame:
    """The observed-release table, restricted to sightings KNOWN by ``as_of``."""
    p = Path(path) if path is not None else DEFAULT_STORE
    if not p.exists():
        return pd.DataFrame(columns=_COLS)
    obs = pd.read_parquet(p)
    obs["first_seen"] = pd.to_datetime(obs["first_seen"])
    if as_of is not None:
        obs = obs[obs["first_seen"] <= pd.Timestamp(as_of).normalize()]
    return obs.reset_index(drop=True)


def record_observed(path: str | Path | None, rows) -> int:
    """Upsert sightings; the EARLIEST first_seen per (code, period) wins.

    Returns the number of genuinely new (code, period) pairs. Atomic write.
    """
    p = Path(path) if path is not None else DEFAULT_STORE
    new = pd.DataFrame(list(rows), columns=_COLS) if not isinstance(rows, pd.DataFrame) \
        else rows[_COLS].copy()
    if new.empty:
        return 0
    new["first_seen"] = pd.to_datetime(new["first_seen"])
    new["period"] = new["period"].astype(str)
    old = load_observed(p)
    before = {(c, per) for c, per in zip(old.internal_code, old.period)}
    n_added = sum((c, per) not in before
                  for c, per in zip(new.internal_code, new.period))
    both = new if old.empty else pd.concat([old, new], ignore_index=True)
    both = (both.sort_values("first_seen")
                .drop_duplicates(["internal_code", "period"], keep="first")
                .sort_values(["internal_code", "period"]).reset_index(drop=True))
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp.parquet")
    both.to_parquet(tmp, index=False)
    tmp.replace(p)
    return int(n_added)


# --------------------------------------------------------------------------- #
# expectation rule
# --------------------------------------------------------------------------- #
def _anchor(period: pd.Period, rule: str = "period_end_plus_lag") -> pd.Timestamp:
    """The date the publication lag counts from (period end, or start for
    start-anchored calendars such as the quarterly SPF)."""
    how = "start" if rule == "period_start_plus_lag" else "end"
    return period.to_timestamp(how=how).normalize()


def _observed_lags(observed: pd.DataFrame, code: str, freq: str,
                   rule: str = "period_end_plus_lag") -> pd.Series:
    block = observed[observed.internal_code == code]
    if block.empty:
        return pd.Series(dtype=float)
    ends = pd.DatetimeIndex(block.period.map(
        lambda s: _anchor(pd.Period(s, freq=freq), rule)))
    seen = pd.DatetimeIndex(pd.to_datetime(block.first_seen)).normalize()
    return pd.Series((seen - ends).days, dtype=float)


def expected_next_release(code: str, last_obs_period, lag_days: int,
                          observed: pd.DataFrame, freq: str = "M",
                          rule: str = "period_end_plus_lag") -> dict:
    """Expected date and probe window for the NEXT unseen observation."""
    nxt = pd.Period(str(last_obs_period), freq=freq) + 1
    end = _anchor(nxt, rule)
    scalar = end + pd.Timedelta(days=int(lag_days))
    lags = _observed_lags(observed, code, freq, rule)
    if len(lags) >= MIN_HISTORY:
        med = int(round(float(np.median(lags))))
        expected = end + pd.Timedelta(days=max(0, med))
        check_from = end + pd.Timedelta(days=max(0, int(lags.min())))
        basis = f"observed_median(n={len(lags)})"
    elif len(lags) >= 1:
        expected = scalar
        check_from = min(scalar - pd.Timedelta(days=PROBE_EARLY_DAYS),
                         end + pd.Timedelta(days=max(0, int(lags.min()))))
        basis = "registry_lag"
    else:
        expected = scalar
        check_from = scalar - pd.Timedelta(days=PROBE_EARLY_DAYS)
        basis = "registry_lag"
    return {"period": str(nxt), "expected": expected,
            "check_from": min(check_from, expected), "basis": basis}


def due_for_probe(code: str, last_obs_period, lag_days: int,
                  observed: pd.DataFrame, as_of, freq: str = "M",
                  rule: str = "period_end_plus_lag") -> bool:
    """Probe when the window has opened and the period is not yet detected.

    A late release stays due indefinitely: we keep checking until it shows.
    """
    e = expected_next_release(code, last_obs_period, lag_days, observed, freq, rule)
    seen = ((observed.internal_code == code) & (observed.period == e["period"])).any()
    return (not seen) and pd.Timestamp(as_of).normalize() >= e["check_from"]


def is_live_as_of(as_of) -> bool:
    """True only when the run's as-of is the wall-clock today (probe allowed)."""
    return pd.Timestamp(as_of).normalize() == pd.Timestamp.now().normalize()


def grace_days_for(code: str, lag_days: int, observed: pd.DataFrame,
                   freq: str = "M", rule: str = "period_end_plus_lag") -> int:
    """Tolerated lateness for one series before the preflight hard-blocks.

    Providers slip a few days routinely; the scalar lag is a prior with
    noise. With enough observed releases the window covers the series' own
    HISTORICAL WORST slippage past its typical lag (plus a two-day margin),
    never less than ``DEFAULT_GRACE_DAYS``. Structural failures are not
    covered by grace at all; this only softens ``stale_observation``.
    """
    lags = _observed_lags(observed, code, freq, rule)
    if len(lags) >= MIN_HISTORY:
        med = float(np.median(lags))
        worst = float(lags.max())
        return max(DEFAULT_GRACE_DAYS, int(round(worst - med)) + 2)
    return DEFAULT_GRACE_DAYS


# --------------------------------------------------------------------------- #
# availability annotation (called by the preflight, consumed by the frontier)
# --------------------------------------------------------------------------- #
def annotate_expectations(table: pd.DataFrame, registry: dict, *, as_of,
                          store_path: str | Path | None = None) -> pd.DataFrame:
    """Join calendar evidence onto the availability table as NEW columns.

    Adds ``calendar_next_period``, ``calendar_expected_release``,
    ``calendar_check_from``, ``calendar_basis``, ``release_detected`` and
    ``detected_release_date``. The ``status`` column is left untouched.
    """
    as_of = pd.Timestamp(as_of).normalize()
    observed = load_observed(store_path, as_of=as_of)
    reg = {s["internal_code"]: s for s in registry.get("series", [])}
    out = table.copy()
    periods, expecteds, checks, bases = [], [], [], []
    detected, det_dates = [], []
    for _, row in out.iterrows():
        code = str(row["internal_code"])
        meta = reg.get(code, {})
        freq = str(row.get("frequency") or meta.get("frequency") or "M")
        lag = meta.get("publication_lag_days")
        rule = (meta.get("release_calendar") or {}).get("rule")
        last = row.get("last_observation")
        if (freq not in ("M", "Q") or lag is None or pd.isna(last)
                or rule not in ("period_end_plus_lag", "period_start_plus_lag")):
            periods.append(None); expecteds.append(pd.NaT); checks.append(pd.NaT)
            bases.append(None); detected.append(False); det_dates.append(pd.NaT)
            continue
        last_p = pd.Period(pd.Timestamp(last), freq=freq)
        e = expected_next_release(code, last_p, int(lag), observed, freq, rule)
        hit = observed[(observed.internal_code == code)
                       & (observed.period == e["period"])]
        if len(hit):
            d = pd.Timestamp(hit.first_seen.iloc[0]).normalize()
            periods.append(e["period"]); expecteds.append(d); checks.append(e["check_from"])
            bases.append("detected"); detected.append(True); det_dates.append(d)
        else:
            periods.append(e["period"]); expecteds.append(e["expected"])
            checks.append(e["check_from"]); bases.append(e["basis"])
            detected.append(False); det_dates.append(pd.NaT)
    out["calendar_next_period"] = periods
    out["calendar_expected_release"] = expecteds
    out["calendar_check_from"] = checks
    out["calendar_basis"] = bases
    out["release_detected"] = detected
    out["detected_release_date"] = det_dates
    return out


def probe_due_series(table: pd.DataFrame, registry: dict, *, as_of,
                     store_path: str | Path | None = None,
                     prober=None) -> tuple[list[str], list[str]]:
    """Probe probeable providers for series whose check window is open.

    Monthly AND quarterly series of providers in ``_PROBEABLE_HOSTS`` (today:
    the BCRP series API) are probed. Every failure is caught and reported as a
    warning string: the probe channel is strictly optional and can never
    fail a run. Hits are recorded with ``first_seen = as_of``.

    Callers must ensure ``is_live_as_of(as_of)`` before invoking this with a
    real network prober; probing the live API for a historical as-of would
    leak future information into the run.
    """
    as_of = pd.Timestamp(as_of).normalize()
    if prober is None:
        from data.sources.bcrp import probe_release as prober   # pragma: no cover
    observed = load_observed(store_path, as_of=as_of)
    reg = {s["internal_code"]: s for s in registry.get("series", [])}
    hits, errors = [], []
    for _, row in table.iterrows():
        code = str(row["internal_code"])
        meta = reg.get(code, {})
        url = str(meta.get("source_url") or "")
        pcode = meta.get("provider_code")
        lag = meta.get("publication_lag_days")
        last = row.get("last_observation")
        freq = str(row.get("frequency") or meta.get("frequency") or "M")
        if (not any(h in url for h in _PROBEABLE_HOSTS) or not pcode
                or freq not in ("M", "Q") or lag is None or pd.isna(last)):
            continue
        if bool(row.get("release_detected", False)):
            continue
        last_p = pd.Period(pd.Timestamp(last), freq=freq)
        if not due_for_probe(code, last_p, int(lag), observed, as_of, freq):
            continue
        # ``e["period"]`` carries its own frequency ("2026-07" vs "2026Q3"), so
        # the prober infers it without a signature change
        e = expected_next_release(code, last_p, int(lag), observed, freq)
        try:
            if prober(str(pcode), e["period"]):
                record_observed(store_path, [{
                    "internal_code": code, "period": e["period"],
                    "first_seen": as_of, "source": "api_probe"}])
                hits.append(code)
        except Exception as exc:
            errors.append(f"{code}: {type(exc).__name__}: {exc}")
    return hits, errors


# --------------------------------------------------------------------------- #
# panel auto-ingest: probe upstream, then force the rebuild on detection
# --------------------------------------------------------------------------- #
def _panel_series(registry: dict, monthly: pd.DataFrame, target: str):
    """(internal_code, meta, column, last_period) for monitored panel columns."""
    out = []
    for s in registry.get("series", []):
        mon = s.get("monitor") or {}
        if (mon.get("type") == "target_panel" and mon.get("target") == target
                and mon.get("frame", "monthly") == "monthly"):
            col = mon.get("column") or s["internal_code"]
            if col in monthly.columns:
                last = monthly[col].dropna().index.max()
                if pd.notna(last):
                    out.append((s["internal_code"], s, col,
                                pd.Period(pd.Timestamp(last), freq="M")))
    return out


def detected_pending_for_panel(registry: dict, monthly: pd.DataFrame, *, as_of,
                               store_path: str | Path | None = None,
                               target: str = "peru_gdp") -> list[str]:
    """Store sightings NEWER than the panel: released upstream, not ingested.

    Each entry reads ``<code> <period> (seen <date>)`` and is meant to force
    a panel rebuild in the same run (the data stage passes the list into the
    target's ``refresh``).
    """
    as_of = pd.Timestamp(as_of).normalize()
    observed = load_observed(store_path, as_of=as_of)
    pending = []
    for code, _s, _col, last_p in _panel_series(registry, monthly, target):
        rows = observed[observed.internal_code == code]
        for r in rows.itertuples(index=False):
            if pd.Period(str(r.period), freq="M") > last_p:
                pending.append(f"{code} {r.period} "
                               f"(seen {pd.Timestamp(r.first_seen).date()})")
    return sorted(pending)


def probe_panel_releases(registry: dict, monthly: pd.DataFrame, *, as_of,
                         store_path: str | Path | None = None,
                         prober=None,
                         target: str = "peru_gdp") -> tuple[list[str], list[str]]:
    """Probe BCRP panel series whose check window is open, BEFORE the
    rebuild decision, so an early release is ingested in the same run.

    Callers must gate on ``is_live_as_of``; the table is derived from the
    loaded panel itself, so this needs no availability artifact.
    """
    series = _panel_series(registry, monthly, target)
    table = pd.DataFrame([
        {"internal_code": code, "frequency": "M",
         "last_observation": last_p.to_timestamp(how="start")}
        for code, _s, _col, last_p in series
    ])
    if table.empty:
        return [], []
    return probe_due_series(table, registry, as_of=as_of,
                            store_path=store_path, prober=prober)


# --------------------------------------------------------------------------- #
# target publication date (the nowcast figure's dashed line)
# --------------------------------------------------------------------------- #
def expected_target_publication(ref_q: pd.Period, delay_days: int, *,
                                availability: pd.DataFrame | None = None,
                                code: str = "g_pbiq"):
    """(date, basis) for the reference quarter's publication.

    Observed evidence wins ONLY when the availability row's calendar entry
    refers to this exact reference quarter and its basis is empirical
    (``detected`` or ``observed_median``). Otherwise the canonical rule
    ``expected_publication(ref_q, delay_days)`` applies, so with an empty
    calendar the dashed line is exactly what it always was.
    """
    from pipeline.blocks._common import expected_publication

    if availability is not None and "calendar_basis" in availability.columns:
        rows = availability[availability.internal_code == code]
        if len(rows):
            row = rows.iloc[0]
            basis = str(row.get("calendar_basis") or "")
            same_q = str(row.get("calendar_next_period") or "") == str(ref_q)
            date = pd.to_datetime(row.get("calendar_expected_release"), errors="coerce")
            if same_q and pd.notna(date) and (
                    basis == "detected" or basis.startswith("observed_median")):
                return pd.Timestamp(date).normalize(), basis
    return expected_publication(ref_q, delay_days), "canonical_lag"


# --------------------------------------------------------------------------- #
# Preflight gate
#
# Availability preflight: the data-quality gate before any estimation.
#
# Joins the registry, the local caches and the append-only event log at the
# run's as-of date, saves the dashboard under the run directory, and BLOCKS the
# run when any series flagged ``required_for_publication`` is stale, failed,
# invalid or unreachable, unless a documented override waives it.
#
# Overrides live in ``params.AVAILABILITY_OVERRIDES``::
#
#     AVAILABILITY_OVERRIDES = {
#         "m2_yoy": {"author": "rvs", "reason": "PBoC portal outage, value judged
#                     unchanged; expires with the next release"},
#     }
#
# Every waiver is recorded as a ``manually_overridden`` event in the append-only
# log (author and reason are mandatory) and listed in the run manifest, so an
# override can never be silent.
# --------------------------------------------------------------------------- #
BLOCKING = ("stale_observation", "ingestion_failure",
            "validation_failure", "source_unavailable")


class PreflightError(RuntimeError):
    """Required inputs are not fit for publication."""


def evaluate(table: pd.DataFrame, registry: dict,
             overrides: dict | None = None, *, grace_days: int = 7,
             grace_by_code: dict | None = None,
             ) -> tuple[list[str], list[str], list[str], list[str]]:
    """(offenders, waived, tolerated, unknown_overrides) for one table.

    A REQUIRED series that is merely ``stale_observation`` and whose
    ``days_late`` sits within its grace window is TOLERATED: the run
    proceeds, with the lateness disclosed everywhere (console, artifact,
    frontier, report). Error statuses and staleness beyond grace block as
    before; documented manual overrides waive anything.
    """
    overrides = overrides or {}
    grace_by_code = grace_by_code or {}
    required = {s["internal_code"] for s in registry["series"]
                if s.get("required_for_publication")}
    bad = table[table.status.isin(BLOCKING) & table.internal_code.isin(required)]
    offenders, waived, tolerated = [], [], []
    for _, r in bad.iterrows():
        code = str(r.internal_code)
        ov = overrides.get(code)
        if isinstance(ov, dict) and ov.get("author") and ov.get("reason"):
            waived.append(code)
            continue
        days_late = pd.to_numeric(r.get("days_late"), errors="coerce")
        grace = int(grace_by_code.get(code, grace_days))
        if (str(r.status) == "stale_observation" and pd.notna(days_late)
                and int(days_late) <= grace):
            tolerated.append(code)
        else:
            offenders.append(f"{code} [{r.status}] {r.detail}")
    unknown = [c for c in overrides if c not in set(table.internal_code)]
    return offenders, waived, tolerated, unknown


def challenger_warnings(table: pd.DataFrame, registry: dict) -> list[str]:
    """Non-blocking warnings for monitored inputs that feed only challengers.

    A series whose registry ``monitor`` sets ``warn_if_stale`` and that is NOT
    ``required_for_publication`` (e.g. the INEI flash, consumed only by the
    scoreboard-only Peru challengers) is reported when its status would block
    a required series, but it NEVER blocks: the headline stays fail-closed on
    its own required inputs only.
    """
    flagged = {s["internal_code"] for s in registry["series"]
               if (s.get("monitor") or {}).get("warn_if_stale")
               and not s.get("required_for_publication")}
    bad = table[table.status.isin(BLOCKING) & table.internal_code.isin(flagged)]
    return [f"{r.internal_code} [{r.status}] {r.detail}" for _, r in bad.iterrows()]


def run_preflight(store, params) -> pd.DataFrame:
    """Build, persist and enforce the availability dashboard for this run."""
    from pipeline.lib.run import resolve_as_of

    ctx = getattr(store, "ctx", None)
    as_of = resolve_as_of(ctx)
    registry = load_registry()
    observations = collect_observations(registry)
    events = read()
    if len(events) and "attempted_at" in events.columns:
        # only events KNOWN by the as-of drive a (possibly historical) gate
        cutoff = pd.Timestamp(as_of).normalize() + pd.Timedelta(days=1)
        events = events[pd.to_datetime(events["attempted_at"]) < cutoff]
    table = build_availability(registry, observations, events=events, as_of=as_of)

    # observed-release calendar: annotate evidence-based expected dates and,
    # on a live as-of only, probe providers whose check window is open. The
    # status column (the gate) stays scalar-driven: detection is disclosure.
    table = annotate_expectations(table, registry, as_of=as_of)
    probe_hits, probe_errors = [], []
    if getattr(params, "RELEASE_PROBE", True) and is_live_as_of(as_of):
        probe_hits, probe_errors = probe_due_series(table, registry, as_of=as_of)
        if probe_hits:
            table = annotate_expectations(table, registry, as_of=as_of)
            print("    [preflight] release probe: published on provider, "
                  "pending ingest: " + ", ".join(probe_hits))
        for w in probe_errors:
            print(f"    [preflight] release probe warning: {w}")

    d = store.dir("data_quality")
    store.save_text(d / "availability_dashboard.md",
                    render_markdown(table, as_of=as_of), kind="data-quality")
    # the CSV is saved ONCE below, after the tolerance verdicts are marked
    # (the strict manifest rejects duplicate artifact paths)

    overrides = getattr(params, "AVAILABILITY_OVERRIDES", {}) or {}
    grace_default = int(getattr(params, "AVAILABILITY_GRACE_DAYS", 7))
    observed = load_observed(as_of=as_of)
    reg_by_code = {s["internal_code"]: s for s in registry["series"]}
    grace_by_code = {
        code: grace_days_for(
            code, int(meta.get("publication_lag_days") or 0), observed,
            freq=str(meta.get("frequency") or "M"),
            rule=(meta.get("release_calendar") or {}).get("rule",
                                                          "period_end_plus_lag"))
        for code, meta in reg_by_code.items()
        if meta.get("required_for_publication")
    }
    grace_by_code = {c: max(g, grace_default) for c, g in grace_by_code.items()}
    offenders, waived, tolerated, unknown = evaluate(
        table, registry, overrides, grace_days=grace_default,
        grace_by_code=grace_by_code)
    warned = challenger_warnings(table, registry)
    for w in warned:
        print(f"    [preflight] WARNING (challenger input, non-blocking): {w}")
    table["tolerated_late"] = table.internal_code.isin(tolerated)
    store.save_df(d / "availability.csv", table.set_index("internal_code"),
                  kind="data-quality")
    for code in waived:
        ov = overrides[code]
        record(code, "manually_overridden", as_of=as_of,
                  detail=f"preflight waiver: {ov['reason']}",
                  override_author=ov["author"], override_reason=ov["reason"],
                  override_effective_from=str(as_of.date()))
    store.set_meta(availability={"blocking": offenders, "waived": waived,
                                 "tolerated_late": tolerated,
                                 "challenger_warnings": warned,
                                 "unknown_overrides": unknown,
                                 "release_probe": {"hits": probe_hits,
                                                   "errors": probe_errors}})
    if unknown:
        print(f"    [preflight] WARNING: overrides for unknown series: {unknown}")
    if waived:
        print(f"    [preflight] waived by documented override: {', '.join(waived)}")
    if tolerated:
        by = table.set_index("internal_code")
        for code in tolerated:
            r = by.loc[code]
            print(f"    [preflight] TOLERATED LATE ({int(r.days_late)}d <= "
                  f"{grace_by_code.get(code, grace_default)}d grace): {code}; "
                  f"{r.detail}")
    if offenders:
        raise PreflightError(
            "required inputs are not fit for publication: "
            + "; ".join(offenders)
            + ". Fix the data, or add a documented override to "
              "params.AVAILABILITY_OVERRIDES (author + reason).")
    return table


if __name__ == "__main__":
    raise SystemExit(main())
