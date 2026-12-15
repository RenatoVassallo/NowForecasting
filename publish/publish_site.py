"""Twice-monthly publication: production run -> site export -> website commit.

    python -m publish.publish_site run --site <hugo repo>
        [--push] [--skip-pipeline] [--dry-run] [--force]
    python -m publish.publish_site install --site ... [--push] [--lima-hour 8]
        [--zone Europe/Madrid ...]
    python -m publish.publish_site uninstall

Bulletins go out on the 2nd and the 16th (publish.site_export.PUBLICATION_CALENDAR).
``install`` writes a macOS LaunchAgent for those days at <lima-hour>:00 LIMA time (Peru
has no daylight saving; this machine may): launchd only speaks local time, so the agent
fires at every local hour that can be <lima-hour> in Lima over the year (14:00 and
15:00 in Barcelona for 08:00), in this machine's time zone and in every ``--zone``
given (for a machine that travels), and ``run --not-before-lima`` lets through only the
slots at or past that hour. In winter the second slot finds the cycle published and
skips, or retries a first slot that stopped. launchd runs a missed slot when the
machine wakes, so a run can land a day or two late. The
cycle guard publishes at most once per cycle: it skips when a bulletin dated on or
after the cycle's publication day already exists (``--force`` overrides it).

Fail closed, in this order, with a desktop notification and a log under output/logs/:
* the website checkout must be on ``develop``, fast-forwardable to origin/develop,
  with no change outside the generated paths (the script never commits anything else);
* the production pipeline must exit 0 and promote a run whose official artifact is
  dated today (a blocking preflight stops here: nothing is published);
* the run must carry its output gap (stage 4, ``cycle/peru_output_gap.json``), and
  the export and a full Hugo build must succeed;
* the edition must be complete and coherent (``publish.edition.check_local``: same
  as-of and run id in every file, English and Spanish numbers equal, downloads and
  bulletins matching the page). A stop after the export restores the generated paths,
  so the previous edition stays in place with its own date.
Only then are the generated paths committed on ``develop`` (and pushed with --push),
and the edition is archived in ``output/editions/`` (``publish.edition.archive``),
then ``output/editions/`` and ``output/runs/`` are copied to the off-machine folder
named by ``NF_BACKUP_DIR`` in the repo .env (``publish.edition.backup``: additive,
never deletes; a failure there is notified but does not undo the publication).
After promoting ``develop`` to ``main``, ``python -m publish.edition --site <repo>
--live`` checks the public URLs.
``main`` (the live site) is never touched: promotion stays a human decision.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[1]
RUNS = REPO / "output" / "runs"
LOGS = REPO / "output" / "logs"
LABEL = "local.nowforecasting.publish"
LIMA = ZoneInfo("America/Lima")                  # UTC-5 all year
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
GENERATED = ("data/nowcast", "static/data/nowcast", "content/nowcast/bulletins",
             "static/images/nowcast",           # the bulletin share cards
             "assets/js/scenario-engine.js")    # copied from publish/web by the export
BRANCH = "develop"
PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"


class Stop(Exception):
    """A fail-closed stop: report it and publish nothing."""


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def notify(title: str, msg: str) -> None:
    if shutil.which("osascript"):
        msg = msg.replace('"', "'")
        subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "{title}"'],
                       check=False, capture_output=True)


def sh(cmd, log, *, cwd=None, env=None, step="") -> str:
    """Run a command, tee its output to the log, raise Stop on a non-zero exit."""
    log.write(f"\n$ {' '.join(map(str, cmd))}\n")
    log.flush()
    p = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log.write(p.stdout)
    log.flush()
    if p.returncode != 0:
        tail = p.stdout.strip().splitlines()[-1:] or [""]
        raise Stop(f"{step or cmd[0]} failed (exit {p.returncode}): {tail[0][:160]}")
    return p.stdout


def cycle_day(today: dt.date) -> dt.date:
    """The publication day this run belongs to: the latest one on or before today."""
    from nowcast.release_cycle import calendar_origins
    from publish.site_export import PUBLICATION_CALENDAR

    return calendar_origins(today - dt.timedelta(days=45), today, PUBLICATION_CALENDAR)[-1].date()


def published_since(site: Path, day: dt.date) -> list[str]:
    out = []
    for p in (site / "content" / "nowcast" / "bulletins").glob("20*.md"):
        try:
            if dt.date.fromisoformat(p.stem) >= day:
                out.append(p.stem)
        except ValueError:
            continue
    return sorted(out)


def restore_generated(site: Path, log) -> None:
    """Put the generated paths back as committed (the previous edition)."""
    log.write("\nrestoring the generated paths to the last committed edition\n")
    for path in GENERATED:
        subprocess.run(["git", "-C", str(site), "checkout", "--", path],
                       capture_output=True, check=False)
        subprocess.run(["git", "-C", str(site), "clean", "-fdq", "--", path],
                       capture_output=True, check=False)


def site_guard(site: Path, log, fetch: bool) -> None:
    branch = sh(["git", "-C", site, "rev-parse", "--abbrev-ref", "HEAD"], log).strip()
    if branch != BRANCH:
        raise Stop(f"website checkout is on '{branch}', not '{BRANCH}'")
    dirty = [ln[3:] for ln in sh(["git", "-C", site, "status", "--porcelain"], log).splitlines()]
    foreign = [p for p in dirty if not p.strip('"').startswith(GENERATED)]
    if foreign:
        raise Stop(f"website has uncommitted changes outside the generated paths: {foreign[:3]}")
    if fetch:
        sh(["git", "-C", site, "fetch", "origin", BRANCH], log, step="git fetch")
        sh(["git", "-C", site, "merge", "--ff-only", f"origin/{BRANCH}"], log,
           step="fast-forward to origin/develop")


# --------------------------------------------------------------------------- #
# run
# --------------------------------------------------------------------------- #
def lima_now() -> dt.datetime:
    return dt.datetime.now(LIMA)


def local_hours(lima_hour: int, year: int | None = None, zone: str | None = None) -> list[int]:
    """Every hour, in ``zone`` (default: this machine's), that is ``lima_hour`` in Lima on
    some day of the year."""
    tz = ZoneInfo(zone) if zone else None
    year = year or dt.date.today().year
    out = set()
    for d in range(0, 366, 7):
        t = dt.datetime(year, 1, 1, lima_hour, tzinfo=LIMA) + dt.timedelta(days=d)
        out.add(t.astimezone(tz).hour)
    return sorted(out)


def run(a) -> int:
    if a.not_before_lima is not None and lima_now().hour < a.not_before_lima:
        print(f"{lima_now():%H:%M} in Lima, before {a.not_before_lima:02d}:00: not yet")
        return 0
    LOGS.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    lock = LOGS / "publish.lock"
    site = Path(a.site).expanduser().resolve()
    with open(LOGS / f"publish_{stamp}.log", "w") as log:
        log.write(f"publish_site run {stamp} (as of {today})\n")
        touched = False                     # the export has written into the site
        try:
            if lock.exists() and (dt.datetime.now().timestamp() - lock.stat().st_mtime) < 4 * 3600:
                raise Stop(f"another publication is running ({lock})")
            lock.write_text(str(os.getpid()))
            day = cycle_day(today)
            done = published_since(site, day)
            if done and not a.force:
                log.write(f"cycle {day}: already published ({done}); nothing to do\n")
                print(f"cycle {day}: already published {done}; skipping (use --force)")
                return 0

            # 1. website first: fail fast before a 10-minute run
            site_guard(site, log, fetch=not a.dry_run)

            # 2. production run
            env = dict(os.environ, PATH=PATH + ":" + os.environ.get("PATH", ""))
            if not a.skip_pipeline:
                sh([sys.executable, "-m", "pipeline.main"], log, cwd=REPO, env=env,
                   step="production pipeline")
            run_dir = (RUNS / "latest").resolve()
            if not (run_dir / "_SUCCESS").exists():
                raise Stop(f"latest run {run_dir.name} has no _SUCCESS marker")
            with open(run_dir / "peru_nowcast_official.csv", newline="") as f:
                row = next(csv.DictReader(f))
            if row.get("as_of") != today.isoformat() and not a.skip_pipeline:
                raise Stop(f"official nowcast is dated {row.get('as_of')}, not {today}")
            as_of = row["as_of"]

            # 3. the run's output gap (pipeline stage 4); without it there is no edition
            uc = run_dir / "cycle" / "peru_output_gap.json"
            if not uc.exists():
                raise Stop(f"run {run_dir.name} has no output gap ({uc.relative_to(run_dir)})")

            # 4. site export (data, downloads, bulletin)
            exported_from = dt.datetime.now().timestamp() - 1
            touched = True
            sh([sys.executable, "-m", "publish.site_export", "--site", site,
                "--run", run_dir.name, "--uc", uc], log, cwd=REPO, env=env, step="site export")

            # 4b. the edition must be complete and coherent before anything is committed
            from publish.edition import check_local
            problems = check_local(site, as_of, run_dir.name, newer_than=exported_from)
            if problems:
                log.write("edition check:\n" + "\n".join(f"  {p}" for p in problems) + "\n")
                raise Stop(f"edition {as_of} incomplete: {problems[0]}"
                           + (f" (+{len(problems) - 1} more)" if len(problems) > 1 else ""))

            # 5. the whole site must build
            with tempfile.TemporaryDirectory() as tmp:
                sh(["hugo", "--gc", "--minify", "-s", site, "-d", tmp], log, env=env,
                   step="hugo build")

            # 6. commit the generated paths only
            if a.dry_run:
                log.write("dry run: no commit, no push\n")
                msg = f"dry run ok: {row['quarter']} {float(row['value']):.2f}% ({run_dir.name})"
            else:
                sh(["git", "-C", site, "add", "-A", "--", *GENERATED], log)
                staged = sh(["git", "-C", site, "diff", "--cached", "--name-only"], log).split()
                if staged:
                    sh(["git", "-C", site, "commit", "-q", "-m",
                        f"Nowcast: bulletin {as_of} (run {run_dir.name})"], log, step="git commit")
                if a.push:
                    sh(["git", "-C", site, "push", "origin", BRANCH], log, step="git push")
                # 7. keep what was published (output/editions/: files, manifest, ledger)
                from publish.edition import archive
                try:
                    kept = archive(site, as_of, run_dir.name)
                    log.write(f"archived edition in {kept}\n")
                except Exception as exc:                          # noqa: BLE001
                    log.write(f"ARCHIVE FAILED: {exc!r}\n")
                    notify("Nowcast committed, NOT archived", repr(exc)[:160])
                # 8. off-machine copy of editions and runs (NF_BACKUP_DIR, a Dropbox folder)
                from publish.edition import backup
                try:
                    log.write(f"backed up {len(backup())} files\n")
                except Exception as exc:                          # noqa: BLE001
                    log.write(f"BACKUP FAILED: {exc!r}\n")
                    notify("Nowcast committed, NOT backed up", repr(exc)[:160])
                msg = (f"{row['quarter']} nowcast {float(row['value']):.2f}%, "
                       f"{len(staged)} files {'pushed to' if a.push else 'committed on'} {BRANCH}")
            log.write(msg + "\n")
            print(msg)
            notify("Nowcast published", msg)
            return 0
        except Stop as exc:
            if touched:
                restore_generated(site, log)
            log.write(f"STOP: {exc}\n")
            print(f"STOP: {exc}  (log: {log.name})", file=sys.stderr)
            notify("Nowcast NOT published", str(exc))
            return 1
        finally:
            if lock.exists() and lock.read_text() == str(os.getpid()):
                lock.unlink()


# --------------------------------------------------------------------------- #
# launchd
# --------------------------------------------------------------------------- #
def install(a) -> int:
    from publish.site_export import PUBLICATION_DAYS

    args = [sys.executable, "-m", "publish.publish_site", "run",
            "--site", str(Path(a.site).expanduser().resolve()),
            "--not-before-lima", str(a.lima_hour)] + (["--push"] if a.push else [])
    hours = sorted({h for z in (None, *(a.zone or ())) for h in local_hours(a.lima_hour, zone=z)})
    plist = {
        "Label": LABEL,
        "ProgramArguments": args,
        "WorkingDirectory": str(REPO),
        "StartCalendarInterval": [{"Day": d, "Hour": h, "Minute": 0}
                                  for d in PUBLICATION_DAYS for h in hours],
        "EnvironmentVariables": {"PATH": PATH},
        "StandardOutPath": str(LOGS / "launchd.out.log"),
        "StandardErrorPath": str(LOGS / "launchd.err.log"),
        "RunAtLoad": False,
    }
    LOGS.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["launchctl", "unload", str(PLIST)], capture_output=True, check=False)
    with open(PLIST, "wb") as f:
        plistlib.dump(plist, f)
    subprocess.run(["launchctl", "load", str(PLIST)], check=True)
    print(f"installed {PLIST}: days {PUBLICATION_DAYS} at {a.lima_hour:02d}:00 Lima "
          f"(local slots {', '.join(f'{h:02d}:00' for h in hours)}), "
          f"{'push' if a.push else 'commit only'} on {BRANCH}")
    print(json.dumps(plist, indent=1))
    return 0


def uninstall(_a) -> int:
    subprocess.run(["launchctl", "unload", str(PLIST)], capture_output=True, check=False)
    if PLIST.exists():
        PLIST.unlink()
        print(f"removed {PLIST}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("run", "install"):
        s = sub.add_parser(name)
        s.add_argument("--site", required=True, help="the Hugo website checkout")
        s.add_argument("--push", action="store_true", help=f"push {BRANCH} after committing")
    r = sub.choices["run"]
    r.add_argument("--skip-pipeline", action="store_true",
                   help="publish the latest promoted run instead of running the pipeline")
    r.add_argument("--dry-run", action="store_true", help="everything but commit and push")
    r.add_argument("--force", action="store_true", help="ignore the once-per-cycle guard")
    r.add_argument("--not-before-lima", type=int, default=None,
                   help="do nothing before this hour in Lima (set by install)")
    sub.choices["install"].add_argument("--lima-hour", type=int, default=8,
                                        help="publication hour, Lima time")
    sub.choices["install"].add_argument("--zone", action="append",
                                        help="also fire at that hour in this time zone (repeatable)")
    sub.add_parser("uninstall")
    a = p.parse_args(argv)
    return {"run": run, "install": install, "uninstall": uninstall}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
