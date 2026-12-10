"""Checks that a website edition is complete and coherent, before and after it ships.

    python -m publish.edition --site <hugo repo> [--as-of YYYY-MM-DD] [--live] [--archive]

An edition is everything one export writes for one as-of date: the page data per
language, the public downloads, the scenario payload, the bulletins and their share
cards. ``check_local`` reads the Hugo checkout and returns every problem found (an
empty list means the edition is publishable); ``publish.publish_site`` runs it
before committing and stops, restoring the previous edition, on any problem.
``check_live`` fetches the public URLs after the site is promoted to ``main``.

What is checked, and why:
* every file carries the same as-of date and run id: a piece the export skipped
  would otherwise leave last edition's file next to this edition's numbers;
* English and Spanish show the same headline numbers (the translation is of text);
* the public forecast CSV starts at the page's nowcast, so a download never
  contradicts the page;
* the bulletin pair and its two share cards exist and quote the same run.

``archive`` keeps what was actually published, for the long-run track record (the
run itself, with its inputs and code fingerprint, stays in ``output/runs/<id>/``):
* ``output/editions/<as_of>/``: a copy of the edition's files and a manifest (file
  hashes, run id and the run manifest's hash, code and website commits, headline);
* ``output/editions/ledger.csv``: one row per event, ``committed`` (written by
  ``publish.publish_site``) and ``live`` (written by ``--live`` once the public
  URLs serve the edition);
* ``output/editions/outcomes.csv``: the FIRST release of each quarter's GDP that
  appears after the archive starts, kept apart from later revisions (those are
  recoverable from the archived runs' data snapshots).

``backup`` copies ``output/editions/`` and ``output/runs/`` to the folder named by
``NF_BACKUP_DIR`` in the repo .env (a Dropbox folder on the owner's Mac): additive,
it never deletes at the destination, so the track record survives the loss of this
machine or of a local file.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from publish.site_export import (LANGS, OPEN, PUBLIC_FILE, SITE_URL, bulletin_name,
                                  data_name)

HEADLINE = ("value", "lo30", "hi30", "lo60", "hi60", "lo90", "hi90")


def _front_matter(path: Path) -> dict:
    text = path.read_text()
    parts = text.split("---\n")
    return json.loads(parts[1]) if len(parts) > 2 else {}


def _close(a, b, tol=0.006) -> bool:
    try:
        return math.isclose(float(a), float(b), abs_tol=tol)
    except (TypeError, ValueError):
        return False


def check_local(site: Path, as_of: str | None = None, run_id: str | None = None,
                newer_than: float | None = None) -> list[str]:
    """Every problem with the edition in the checkout (empty: publishable).

    ``as_of``/``run_id`` default to the English page data; ``newer_than`` (a POSIX
    time) also requires the open-data files to have been written after it, for the
    files whose content carries no date."""
    site = Path(site)
    bad: list[str] = []
    datas = {}
    for lang in LANGS:
        p = site / "data" / "nowcast" / data_name(lang)
        if not p.exists():
            bad.append(f"missing page data {p.name}")
            continue
        datas[lang] = json.loads(p.read_text())
    if LANGS[0] not in datas:
        return bad
    en = datas[LANGS[0]]
    as_of = as_of or en.get("as_of")
    run_id = run_id or en.get("run_id")

    # page data: dates, run, the pieces the monitor needs, bilingual numbers
    for lang, d in datas.items():
        tag = data_name(lang)
        if d.get("as_of") != as_of:
            bad.append(f"{tag}: as_of {d.get('as_of')} is not {as_of}")
        if d.get("run_id") != run_id:
            bad.append(f"{tag}: run_id {d.get('run_id')} is not {run_id}")
        rows = (d.get("forecast") or {}).get("rows") or []
        if len(rows) < 5:
            bad.append(f"{tag}: forecast missing or short ({len(rows)} rows)")
        gap_asof = ((d.get("gap") or {}).get("nowcast") or {}).get("as_of")
        if gap_asof != as_of:
            bad.append(f"{tag}: output gap is dated {gap_asof}, not {as_of}")
        for ch in ("path", "forecast", "gap"):
            if ch not in (d.get("charts") or {}):
                bad.append(f"{tag}: chart '{ch}' missing")
        v = (d.get("nowcast") or {}).get("value")
        if v is None or not math.isfinite(float(v)):
            bad.append(f"{tag}: nowcast value missing")
    # annual references (publish/references.py): the page's years, one value per row
    years = {a["year"] for a in (en.get("annual"), en.get("annual_next")) if a}
    for lang, d in datas.items():
        for r in d.get("references") or []:
            if r.get("year") not in years:
                bad.append(f"{data_name(lang)}: reference {r.get('source')} {r.get('year')} "
                           f"is not one of the page's years {sorted(years)}")
            if not str(r.get("url", "")).startswith("https://"):
                bad.append(f"{data_name(lang)}: reference {r.get('source')} has no absolute url")
        if d.get("record_basis") == "first_release":
            if not any(x.get("as_of") == as_of for x in d.get("record") or []):
                bad.append(f"{data_name(lang)}: the track record lacks this edition")
    for lang, d in datas.items():
        if lang == LANGS[0]:
            continue
        ref0 = [(r["published"], r["year"], r["value"], r["stale"]) for r in en.get("references") or []]
        ref1 = [(r["published"], r["year"], r["value"], r["stale"]) for r in d.get("references") or []]
        if ref0 != ref1:
            bad.append(f"{data_name(lang)}: references differ from {data_name(LANGS[0])}")
        if (en.get("record") or []) != (d.get("record") or []):
            bad.append(f"{data_name(lang)}: track record differs from {data_name(LANGS[0])}")
        for k in HEADLINE:
            if not _close((en.get("nowcast") or {}).get(k), (d.get("nowcast") or {}).get(k), 1e-9):
                bad.append(f"{data_name(lang)}: nowcast {k} differs from {data_name(LANGS[0])}")

    # public downloads
    api = site / "static" / "data" / "nowcast"
    fc = api / PUBLIC_FILE
    if not fc.exists():
        bad.append(f"missing download {PUBLIC_FILE}")
    else:
        with open(fc, newline="") as f:
            rows = list(csv.DictReader(f))
        origins = {r.get("origin") for r in rows}
        if origins != {as_of}:
            bad.append(f"{PUBLIC_FILE}: origin {sorted(o or '' for o in origins)} is not {as_of}")
        h0 = [r for r in rows if r.get("h") == "0"]
        if not h0 or not _close(h0[0].get("central"), (en.get("nowcast") or {}).get("value")):
            bad.append(f"{PUBLIC_FILE}: the h=0 row does not match the page's nowcast")
    for key, name in OPEN.items():
        p = api / name
        if not p.exists() or p.stat().st_size == 0:
            bad.append(f"missing or empty download {name}")
        elif newer_than is not None and p.stat().st_mtime < newer_than:
            bad.append(f"{name} was not rewritten by this export")
    sc = api / "scenario.json"
    if not sc.exists():
        bad.append("missing scenario.json (the scenario tool)")
    elif json.loads(sc.read_text()).get("origin") != as_of:
        bad.append(f"scenario.json is from {json.loads(sc.read_text()).get('origin')}, not {as_of}")

    # bulletins and share cards
    msgs: dict[str, list[str]] = {}
    for lang in LANGS:
        b = site / "content" / "nowcast" / "bulletins" / bulletin_name(as_of, lang)
        if not b.exists():
            bad.append(f"missing bulletin {b.name}")
            continue
        fm = _front_matter(b)
        if fm.get("run_id") != run_id:
            bad.append(f"{b.name}: run_id {fm.get('run_id')} is not {run_id}")
        if not _close((fm.get("nowcast") or {}).get("value"), (en.get("nowcast") or {}).get("value")):
            bad.append(f"{b.name}: nowcast differs from the page data")
        img = fm.get("image")
        if not img or not (site / "static" / img).exists():
            bad.append(f"{b.name}: share card {img} missing")
        msgs[lang] = fm.get("messages") or []
        if len(msgs[lang]) > 3:
            bad.append(f"{b.name}: {len(msgs[lang])} key messages (at most 3)")
    # the key messages carry the same figures in every language
    from publish.messages import numbers
    if len(msgs) == len(LANGS):
        n0 = [sorted(numbers(m)) for m in msgs[LANGS[0]]]
        for lang in LANGS[1:]:
            if [sorted(numbers(m)) for m in msgs[lang]] != n0:
                bad.append(f"key messages of {lang} differ in their figures from {LANGS[0]}")
    return bad


def live_urls(as_of: str, base: str = SITE_URL) -> dict[str, str]:
    urls = {
        "monitor (en)": f"{base}/nowcast/",
        "monitor (es)": f"{base}/es/nowcast/",
        "bulletin (en)": f"{base}/nowcast/bulletins/{as_of}/",
        "bulletin (es)": f"{base}/es/nowcast/bulletins/{as_of}/",
        "methodology": f"{base}/pdf/nowforecasting_methodology.pdf",
        "card (en)": f"{base}/images/nowcast/cards/{as_of}.png",
        "card (es)": f"{base}/images/nowcast/cards/{as_of}.es.png",
        "scenario": f"{base}/data/nowcast/scenario.json",
    }
    urls.update({name: f"{base}/data/nowcast/{name}" for name in OPEN.values()})
    return urls


def _get(url: str, timeout=30) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "nowforecasting-edition-check"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:                                   # noqa: BLE001  network, DNS, TLS
        return 0, b""


def check_live(as_of: str, run_id: str, base: str = SITE_URL, get=_get) -> list[str]:
    """Every problem with the edition as served (empty: the promotion is live)."""
    bad = []
    pages = {}
    for label, url in live_urls(as_of, base).items():
        code, body = get(url)
        if code != 200:
            bad.append(f"{label}: HTTP {code} at {url}")
        pages[label] = body
    for lang in ("en", "es"):
        body = pages.get(f"bulletin ({lang})", b"").decode("utf-8", "ignore")
        if body and run_id not in body:
            bad.append(f"bulletin ({lang}) does not show run {run_id}")
        mon = pages.get(f"monitor ({lang})", b"").decode("utf-8", "ignore")
        if mon and f"bulletins/{as_of}/" not in mon:
            bad.append(f"monitor ({lang}) does not link the {as_of} bulletin")
    fc = pages.get(PUBLIC_FILE, b"").decode("utf-8", "ignore").splitlines()
    if fc:
        rows = list(csv.DictReader(fc))
        if {r.get("origin") for r in rows} != {as_of}:
            bad.append(f"{PUBLIC_FILE} served is not the {as_of} edition")
    return bad


REPO = Path(__file__).resolve().parents[1]
EDITIONS = REPO / "output" / "editions"            # copies local; the record versioned (.gitignore)
RUNS = REPO / "output" / "runs"
LEDGER_COLS = ["as_of", "run_id", "event", "at", "code_sha", "site_sha", "quarter",
               "nowcast", "lo60", "hi60"]
BACKUP_KEY = "NF_BACKUP_DIR"        # in the repo .env: the off-machine copy (a Dropbox folder)


def backup_dir() -> Path | None:
    """The configured backup folder: ``NF_BACKUP_DIR`` from the environment, else
    from the repo ``.env`` (git-ignored, so no private path enters the code)."""
    val = os.environ.get(BACKUP_KEY)
    env = REPO / ".env"
    if not val and env.exists():
        for line in env.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip() == BACKUP_KEY and not line.lstrip().startswith("#"):
                val = v.strip().strip("'\"")
    return Path(val).expanduser() if val else None


def backup(dest: Path | None = None, *, sources: tuple[Path, ...] = (EDITIONS, RUNS)
           ) -> list[Path]:
    """Copy the edition archive and the runs to ``dest`` (default ``backup_dir()``).

    Additive only: a file is copied when it is missing there or differs in size or
    modification time; nothing is ever deleted at the destination, so a file lost
    locally survives in the copy (Dropbox keeps the older versions of overwritten
    ones). Dotfiles (``.staging`` is a run in progress) and symlinks (``latest``) are
    skipped. Raises if the destination's parent folder is missing (Dropbox not
    mounted) or if any file did not arrive. Returns the files copied this time."""
    dest = Path(dest) if dest is not None else backup_dir()
    if dest is None:
        raise RuntimeError(f"no backup folder: set {BACKUP_KEY} in {REPO / '.env'}")
    if not dest.parent.is_dir():
        raise RuntimeError(f"backup folder's parent {dest.parent} does not exist")
    copied, expected = [], []
    for src in sources:
        if not src.is_dir():
            continue
        for path in sorted(src.rglob("*")):
            rel = path.relative_to(src)
            if any(part.startswith(".") for part in rel.parts) or path.is_symlink() \
                    or not path.is_file():
                continue
            out = dest / src.name / rel
            expected.append((path, out))
            st = path.stat()
            if out.exists():
                o = out.stat()
                if o.st_size == st.st_size and int(o.st_mtime) == int(st.st_mtime):
                    continue
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, out)
            copied.append(out)
    missing = [str(o) for p, o in expected
               if not o.exists() or o.stat().st_size != p.stat().st_size]
    if missing:
        raise RuntimeError(f"{len(missing)} files did not reach the backup: {missing[:2]}")
    return copied


def edition_files(site: Path, as_of: str) -> list[Path]:
    """The files one edition consists of (those that exist)."""
    site = Path(site)
    out = [site / "data" / "nowcast" / data_name(lang) for lang in LANGS]
    api = site / "static" / "data" / "nowcast"
    out += [api / name for name in OPEN.values()] + [api / "scenario.json"]
    for lang in LANGS:
        b = site / "content" / "nowcast" / "bulletins" / bulletin_name(as_of, lang)
        out.append(b)
        if b.exists():
            img = _front_matter(b).get("image")
            if img:
                out.append(site / "static" / img)
    return [p for p in out if p.exists()]


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _git_head(repo: Path, ref: str = "HEAD") -> str:
    p = subprocess.run(["git", "-C", str(repo), "rev-parse", ref], capture_output=True, text=True)
    if p.returncode != 0:
        return ""
    sha = p.stdout.strip()
    dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--", ".",
                            ":(exclude)output/editions"],
                           capture_output=True, text=True).stdout.strip()
    return sha + ("+dirty" if dirty and ref == "HEAD" else "")


def _ledger(root: Path, row: dict) -> None:
    f = root / "ledger.csv"
    new = not f.exists()
    with open(f, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=LEDGER_COLS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in LEDGER_COLS})


def _first_releases(root: Path, as_of: str, run_id: str, runs: Path) -> list[dict]:
    """Quarters whose GDP first appears in this edition's run (none on the first)."""
    import pandas as pd

    f = runs / run_id / "data" / "peru_gdp" / "quarterly.parquet"
    if not f.exists():
        return []
    gdp = pd.read_parquet(f)["g_pbiq"].dropna()
    last_now = str(gdp.index.max().to_period("Q"))
    state = root / "last_published_quarter.txt"
    prev = state.read_text().strip() if state.exists() else None
    state.write_text(last_now + "\n")
    if prev is None:                       # the archive starts here: no first release seen
        return []
    rows = []
    for ix, v in gdp.items():
        q = str(ix.to_period("Q"))
        if q > prev:
            rows.append({"quarter": q, "first_release": round(float(v), 4),
                         "first_seen_as_of": as_of, "run_id": run_id})
    if rows:
        out = root / "outcomes.csv"
        new = not out.exists()
        with open(out, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            if new:
                w.writeheader()
            w.writerows(rows)
    return rows


def archive(site: Path, as_of: str, run_id: str, *, root: Path = EDITIONS,
            runs: Path = RUNS, event: str = "committed") -> Path:
    """Copy the published edition, write its manifest and log the event."""
    site, root = Path(site), Path(root)
    dest = root / as_of
    dest.mkdir(parents=True, exist_ok=True)
    files = {}
    for p in edition_files(site, as_of):
        rel = p.relative_to(site)
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest / rel)
        files[str(rel)] = _sha256(p)
    en = json.loads((site / "data" / "nowcast" / data_name(LANGS[0])).read_text())
    n = en.get("nowcast") or {}
    run_man = runs / run_id / "manifest.json"
    manifest = {
        "as_of": as_of, "run_id": run_id, "event": event,
        "archived_at": dt.datetime.now().isoformat(timespec="seconds"),
        "code_sha": _git_head(REPO), "site_sha": _git_head(site),
        "run_manifest_sha256": _sha256(run_man) if run_man.exists() else None,
        "run_code_version": (json.loads(run_man.read_text()).get("code_version")
                             if run_man.exists() else None),
        "headline": {k: n.get(k) for k in ("quarter", *HEADLINE)},
        "annual": [en.get("annual"), en.get("annual_next")],
        "gap": ((en.get("gap") or {}).get("nowcast") or {}).get("gap"),
        "files": files,
    }
    manifest["first_releases"] = _first_releases(root, as_of, run_id, runs)
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    _ledger(root, {"as_of": as_of, "run_id": run_id, "event": event,
                   "at": manifest["archived_at"], "code_sha": manifest["code_sha"],
                   "site_sha": manifest["site_sha"], "quarter": n.get("quarter"),
                   "nowcast": n.get("value"), "lo60": n.get("lo60"), "hi60": n.get("hi60")})
    return dest


def record_live(site: Path, as_of: str, run_id: str, *, root: Path = EDITIONS) -> None:
    """Log that the public URLs serve this edition."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    en = json.loads((Path(site) / "data" / "nowcast" / data_name(LANGS[0])).read_text())
    n = en.get("nowcast") or {}
    _ledger(root, {"as_of": as_of, "run_id": run_id, "event": "live",
                   "at": dt.datetime.now().isoformat(timespec="seconds"),
                   "code_sha": _git_head(REPO), "site_sha": _git_head(Path(site), "main"),
                   "quarter": n.get("quarter"), "nowcast": n.get("value"),
                   "lo60": n.get("lo60"), "hi60": n.get("hi60")})


def record_paths(root: Path = EDITIONS) -> list[Path]:
    """The versioned record: ledger, first releases, archive state, one manifest per edition."""
    fixed = [root / n for n in ("ledger.csv", "outcomes.csv", "last_published_quarter.txt")]
    return [p for p in fixed + sorted(root.glob("20*/manifest.json")) if p.exists()]


def commit_records(as_of: str, repo: Path = REPO, root: Path = EDITIONS, push: bool = True) -> str:
    """Commit the record (and nothing else) after a live edition; push only when that
    commit is the one thing the local branch has over its upstream."""
    git = lambda *c: subprocess.run(["git", "-C", str(repo), *c], capture_output=True, text=True)  # noqa: E731
    paths = [str(p.relative_to(repo)) for p in record_paths(root)]
    git("add", "--", *paths)
    if not git("diff", "--cached", "--name-only", "--", *paths).stdout.strip():
        return "record: already committed"
    c = git("commit", "-q", "-m", f"editions: record of {as_of} (live)", "--only", "--", *paths)
    if c.returncode != 0:
        return f"record NOT committed: {c.stderr.strip()}"
    if not push:
        return "record committed"
    ahead = git("rev-list", "--count", "@{upstream}..HEAD").stdout.strip()
    if ahead != "1":
        return ("record committed; NOT pushed (the branch has other unpushed commits "
                f"or no upstream: {ahead or 'none'}), push it yourself")
    p = git("push", "-q")
    return "record committed and pushed" if p.returncode == 0 else f"record committed; push FAILED: {p.stderr.strip()}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--site", required=True, type=Path)
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--live", action="store_true", help="also fetch the public URLs")
    ap.add_argument("--archive", action="store_true",
                    help="archive the edition (when publish_site could not)")
    ap.add_argument("--backup", action="store_true",
                    help=f"copy output/editions and output/runs to {BACKUP_KEY}")
    a = ap.parse_args(argv)
    en = json.loads((a.site / "data" / "nowcast" / data_name(LANGS[0])).read_text())
    as_of, run_id = a.as_of or en["as_of"], en["run_id"]
    bad = check_local(a.site, as_of, run_id)
    print(f"edition {as_of} (run {run_id}), local: " + ("ok" if not bad else f"{len(bad)} problems"))
    for b in bad:
        print("   ", b)
    if a.live:
        live = check_live(as_of, run_id)
        print("live: " + ("ok" if not live else f"{len(live)} problems"))
        for b in live:
            print("   ", b)
        if not bad and not live:
            record_live(a.site, as_of, run_id)
            print(f"recorded as live in {EDITIONS / 'ledger.csv'}")
        bad += live
    if a.archive:
        if bad:
            print("not archived: the edition has problems")
        else:
            print(f"archived in {archive(a.site, as_of, run_id)}")
    if a.backup or (a.live and not bad):        # a live record changes the ledger
        print(f"backed up {len(backup())} new or changed files to {backup_dir()}")
    if a.live and not bad:
        print(commit_records(as_of))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
