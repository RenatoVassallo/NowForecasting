"""The record of what was published lives in git; the edition copies and runs do not,
and the record never makes the code identity "+dirty"."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from publish import edition
from pipeline.lib import run as runlib

REPO = Path(__file__).resolve().parents[1]


def _ignored(rel: str) -> bool:
    return subprocess.run(["git", "check-ignore", "-q", "--no-index", rel], cwd=REPO).returncode == 0


@pytest.mark.parametrize("rel", ["output/editions/ledger.csv", "output/editions/outcomes.csv",
                                 "output/editions/last_published_quarter.txt",
                                 "output/editions/2027-02-22/manifest.json"])
def test_record_is_versioned(rel):
    assert not _ignored(rel)


@pytest.mark.parametrize("rel", ["output/editions/2027-02-22/data/nowcast/peru.json",
                                 "output/editions/2027-02-22/static/images/x.png",
                                 "output/runs/2026-12-08__x/manifest.json", "output/social/a.txt",
                                 "output/logs/x.log", "notebooks/peru/output/x.csv"])
def test_copies_runs_and_logs_stay_local(rel):
    assert _ignored(rel)


def test_record_is_not_code(tmp_path):
    git = lambda *c: subprocess.run(["git", *c], cwd=tmp_path, check=True,   # noqa: E731
                                    capture_output=True)
    git("init", "-q")
    git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / "output" / "editions").mkdir(parents=True)
    (tmp_path / "output" / "editions" / "ledger.csv").write_text("as_of\n")
    git("add", "-A")
    git("commit", "-qm", "init")
    (tmp_path / "output" / "editions" / "ledger.csv").write_text("as_of\n2026-12-22\n")
    assert runlib.dirty_inventory(tmp_path) == {}
    assert not edition._git_head(tmp_path).endswith("+dirty")
    msg = edition.commit_records("2026-12-22", repo=tmp_path,
                                 root=tmp_path / "output" / "editions")
    assert msg.startswith("record committed; NOT pushed")         # no upstream here
    assert edition.commit_records("2026-12-22", repo=tmp_path,
                                  root=tmp_path / "output" / "editions") == "record: already committed"
    (tmp_path / "a.py").write_text("x = 2\n")
    assert "a.py" in runlib.dirty_inventory(tmp_path)              # code still counts
