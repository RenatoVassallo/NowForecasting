"""Per-target artifacts and short markdown reports for a run.

No figures: the published charts are the website's, drawn from the edition's
data; the diagnostics behind them live in the notebooks.
"""

from __future__ import annotations

import pandas as pd

from ..config import metadata
from .nowcast_job import Result


# --------------------------------------------------------------------------- #
# Persistence
# --------------------------------------------------------------------------- #
def save_result(store, result: Result, params) -> None:
    """Persist every artifact for one target."""

    role = result.target.role + "s" if result.target.role == "satellite" else result.target.role
    d = store.target_dir(role, result.target.name)

    if params.SAVE_NOWCASTS:
        store.save_df(d / "nowcasts.parquet", result.nowcasts, kind="nowcasts")
        store.save_df(d / "weights.parquet", result.weights, kind="weights")
        store.save_df(d / "bands.parquet", result.bands, kind="bands")
    store.save_df(d / "latest.parquet", result.latest, kind="latest-nowcast")

    md = store.dir(role, result.target.name, "metrics")
    for lab, s in result.summary.items():
        store.save_df(md / f"summary_{lab.replace(' ', '_')}.csv", s, kind="metrics")

    if params.SAVE_MODELS:
        store.save_pickle(store.dir(role, result.target.name, "models") / "ladder.pkl",
                          result.models, kind="models")

    store.save_text(d / "report.md", target_report(result), kind="report")


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #
def target_report(result: Result) -> str:
    t = result.target
    q = pd.Timestamp(result.latest["ref_quarter"].max())
    qp = pd.Period(q, freq="Q")
    pub = qp.end_time.normalize() + pd.Timedelta(days=t.target_delay_days)
    lines = [f"## {t.label}  \n`{t.name}` &middot; {t.role}", ""]

    ADAPTIVE = metadata.combo(t.name)["name"]
    ad = result.latest[result.latest["model"] == ADAPTIVE]
    if len(ad):
        # the point only: a target's published density is fitted downstream
        # (Peru: the anchored two-piece normal of the official artifact; China:
        # its block's path file), never these research bands
        r = ad.iloc[0]
        live = pd.isna(r.get("y_true"))
        status = f"publishes ~{pub:%b %d, %Y}" if live else "published"
        lines += [f"**Nowcast for {qp.year}Q{qp.quarter}: {r['y_hat']:.2f}**  ",
                  f"_{ADAPTIVE} at origin {pd.Timestamp(r['origin_date']):%b %d} "
                  f"({int(r['days_to_publication'])}d to release; {status})._", ""]

    lines += [f"| subperiod | best model | {ADAPTIVE} rel_" + t.baseline + " | fires |",
              "|---|---|---|---|"]
    for lab, s in result.summary.items():
        best = s.index[0]
        rel, fin = "-", "-"
        if ADAPTIVE in s.index:
            rel = f"{s.loc[ADAPTIVE, 'rel_' + t.baseline]:.2f}"
            fin = f"{s.loc[ADAPTIVE, 'finite']:.0%}"
        lines.append(f"| {lab} | {best} | {rel} | {fin} |")
    lines += ["", f"_Models: {', '.join(result.nowcasts['model'].unique())}._", ""]
    return "\n".join(lines)


def whatsnew_report(name: str, monthly: pd.DataFrame, quarterly: pd.DataFrame, prev_monthly=None) -> str:
    last_m = pd.Timestamp(monthly.dropna(how="all").index.max())
    last_q = pd.Timestamp(quarterly.dropna().index.max())
    lines = [f"### {name}",
             f"- monthly panel through **{last_m.date()}** ({monthly.shape[1]} series)",
             f"- target realized through **{last_q.year}Q{last_q.quarter}**"]
    if prev_monthly is not None:
        prev_last = pd.Timestamp(prev_monthly.dropna(how="all").index.max())
        n_new = int((monthly.dropna(how="all").index > prev_last).sum())
        lines.append(f"- new since last run: **{n_new} month(s)**" if n_new else "- no new months since last run")
    return "\n".join(lines)
