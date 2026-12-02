"""scripts/gen_traceability.py on a tiny fake repository in tmp_path (SE-5)."""

# Owner: MS, Day 9

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location(
        "gen_traceability", ROOT / "scripts" / "gen_traceability.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["gen_traceability"] = module
    spec.loader.exec_module(module)
    return module


gt = _load()

IDS = ["CON-1", "FR-1.1", "FR-1.2", "FR-1.3", "FR-2.1", "SK-1", "SK-1.1", "NFR-SEC-1", "NFR-SEC-2", "TQ-1"]
TQ = ["TQ-1", "TQ-2", "TQ-SEC", "TQ-3"]

TESTS = """
import pytest

pytestmark = pytest.mark.req("TQ-1")

CASES = [pytest.param(1, marks=pytest.mark.req("NFR-SEC-2"), id="one")]


@pytest.mark.req("FR-1.1", "TBD-4")
def test_one():
    pass


@pytest.mark.parametrize("n", CASES)
def test_cases(n):
    pass


@pytest.mark.req("SK-1.1")
class TestGroup:
    @pytest.mark.req("FR-1.2")
    def test_inside(self):
        pass


def helper():
    pytest.mark.req("FR-2.1")  # not a test: ignored
"""

NOTE = """---
title: A note
type: research
date: 2026-11-20
author: MS
tags: [x]
requirements: [FR-1, CON-1]
sources: []
---
## Summary
"""

TEMPLATE = NOTE.replace("A note", "Template").replace("[FR-1, CON-1]", "[FR-2.1]")

NEW_TEST = """

@pytest.mark.req("FR-1.3")
def test_new():
    pass
"""

INSPECTION = """# Verification by inspection

| Req | Method | Evidence | Status | By |
|---|---|---|---|---|
| CON-1 | Inspection | only the official API | Verified | MS |
| NFR-SEC-1 | Inspection | policy | Verified | PK |
"""


def _git(repo: Path, *args: str) -> str:
    command = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", *args]
    return subprocess.run(command, cwd=repo, check=True, capture_output=True, text=True).stdout  # noqa: S603


def _commit(repo: Path, name: str, message: str) -> None:
    (repo / name).write_text(message, encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path) -> Path:
    (tmp_path / "docs" / "srs").mkdir(parents=True)
    (tmp_path / "docs" / "srs" / "requirements.txt").write_text("\n".join(IDS) + "\n", encoding="utf-8")
    (tmp_path / "docs" / "verification-by-inspection.md").write_text(INSPECTION, encoding="utf-8")
    (tmp_path / "tests" / "unit").mkdir(parents=True)
    (tmp_path / "tests" / "unit" / "test_fake.py").write_text(TESTS, encoding="utf-8")
    (tmp_path / "brain" / "resources").mkdir(parents=True)
    (tmp_path / "brain" / "resources" / "a-note.md").write_text(NOTE, encoding="utf-8")
    (tmp_path / "brain" / "templates").mkdir()
    (tmp_path / "brain" / "templates" / "note.md").write_text(TEMPLATE, encoding="utf-8")

    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, "a.txt", "chore: initial commit")
    _git(tmp_path, "checkout", "-q", "-b", "d01/ms-feature")
    _commit(tmp_path, "b.txt", "feat: two features [FR-1.1–1.2]")
    _commit(tmp_path, "c.txt", "test: secrets [NFR-SEC-1,2]")
    _git(tmp_path, "checkout", "-q", "main")
    _git(
        tmp_path,
        "merge",
        "-q",
        "--no-ff",
        "d01/ms-feature",
        "-m",
        "Merge pull request #5 from team/d01/ms-feature",
    )
    _commit(tmp_path, "d.txt", "fix: direct change [FR-2.1, TBD-9]")
    return tmp_path


@pytest.mark.req("SE-5")
@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("FR-1.1–1.3", ["FR-1.1", "FR-1.2", "FR-1.3"]),
        ("FR-1.1–FR-1.2", ["FR-1.1", "FR-1.2"]),
        ("NFR-SEC-1,2", ["NFR-SEC-1", "NFR-SEC-2"]),
        ("FR-1", ["FR-1.1", "FR-1.2", "FR-1.3"]),
        ("FR-1.3, TBD-4", ["FR-1.3"]),
        ("CON-1, SK-1", ["CON-1", "SK-1"]),
        ("TBD-4", []),
    ],
)
def test_commit_tags_are_expanded(tag, expected):
    assert gt.expand_tags(tag, IDS) == expected


@pytest.mark.req("SE-5")
def test_a_range_follows_the_requirements_order():
    assert gt.expand_tags("TQ-1–TQ-3", TQ) == TQ  # TQ-SEC sits between TQ-2 and TQ-3 in the SRS


@pytest.mark.req("SE-5")
def test_tests_are_found_in_every_marker_form(repo):
    ids, trace = gt.build(repo)
    assert trace.tests["FR-1.1"] == {"unit/test_fake.py::test_one"}
    assert trace.tests["FR-1.2"] == {"unit/test_fake.py::TestGroup::test_inside"}  # method in a class
    assert trace.tests["SK-1.1"] == {"unit/test_fake.py::TestGroup::test_inside"}  # class decorator
    assert trace.tests["NFR-SEC-2"] == {"unit/test_fake.py::test_cases"}  # pytest.param marks in a list
    assert len(trace.tests["TQ-1"]) == 3  # module pytestmark applies to every test
    assert "FR-2.1" not in trace.tests  # helper() is not a test


@pytest.mark.req("SE-5")
def test_a_sub_id_test_covers_its_parent(repo):
    _, trace = gt.build(repo)
    assert trace.tests["SK-1"] == trace.tests["SK-1.1"]


@pytest.mark.req("SE-5")
def test_commits_map_to_their_pull_request_or_hash(repo):
    _, trace = gt.build(repo)
    assert trace.commits["FR-1.1"] == trace.commits["FR-1.2"] == {"#5"}
    assert trace.commits["NFR-SEC-1"] == trace.commits["NFR-SEC-2"] == {"#5"}
    direct = _git(repo, "log", "-1", "--format=%h", "--abbrev=7").strip()
    assert trace.commits["FR-2.1"] == {direct}  # not merged through a PR: shown by hash


@pytest.mark.req("SE-5", "SB-1")
def test_brain_notes_apply_to_sub_ids_and_templates_are_skipped(repo):
    _, trace = gt.build(repo)
    assert trace.notes["FR-1.3"] == {"a-note"}  # the note lists the parent FR-1
    assert trace.notes["CON-1"] == {"a-note"}
    assert "FR-2.1" not in trace.notes  # only the template mentions it


@pytest.mark.req("SE-5")
def test_check_fails_on_an_uncovered_id_and_names_it(repo, capsys):
    assert gt.main([], root=repo) == 0
    assert gt.main(["--check"], root=repo) == 1  # FR-1.3 and FR-2.1 have no test or inspection row
    out = capsys.readouterr().out
    assert "FR-1.3" in out and "FR-2.1" in out and "out of date" not in out


@pytest.mark.req("SE-5")
def test_check_passes_when_every_id_is_covered_and_the_file_is_current(repo, capsys):
    rows = "| FR-1.3 | Inspection | x | Verified | MS |\n| FR-2.1 | Inspection | x | Verified | MS |\n"
    inspection = repo / "docs" / "verification-by-inspection.md"
    inspection.write_text(INSPECTION + rows, encoding="utf-8")
    assert gt.main([], root=repo) == 0
    assert gt.main(["--check"], root=repo) == 0
    text = (repo / "docs" / "traceability.md").read_text(encoding="utf-8")
    summary = (
        "6 verified by tests, 4 by inspection records only (4 verified, 0 partial, 0 pending), 0 uncovered"
    )
    assert f"**10 requirements: {summary}.**" in text
    assert "**Outstanding inspection evidence (0):** none." in text
    assert "| FR-1.1 | `unit/test_fake.py`: test_one | #5 |" in text
    out = capsys.readouterr().out
    assert "OK (10 requirements covered)" in out and "Outstanding" not in out


def _row(text: str, requirement: str) -> str:
    return next(line for line in text.splitlines() if line.startswith(f"| {requirement} |"))


@pytest.mark.req("SE-5")
def test_partial_and_pending_records_are_shown_counted_and_listed_as_outstanding(repo, capsys):
    rows = (
        "| FR-1.3 | Demonstration | live run | Pending (PK, Day 10) | PK |\n"
        "| FR-2.1 | Inspection | x | Partial: 2 of 3 records | MS |\n"
        "| TQ-1 | Inspection | x | Pending: evals | SH |\n"  # TQ-1 also has tests
    )
    (repo / "docs" / "verification-by-inspection.md").write_text(INSPECTION + rows, encoding="utf-8")
    assert gt.main([], root=repo) == 0
    assert gt.main(["--check"], root=repo) == 0  # recorded counts as covered; the evidence is still listed
    out = capsys.readouterr().out
    assert "Outstanding inspection evidence (3): FR-1.3 (Pending), FR-2.1 (Partial), TQ-1 (Pending)" in out
    text = (repo / "docs" / "traceability.md").read_text(encoding="utf-8")
    assert "4 by inspection records only (2 verified, 1 partial, 1 pending), 0 uncovered" in text
    assert (
        "**Outstanding inspection evidence (3):** FR-1.3 (Pending), FR-2.1 (Partial), TQ-1 (Pending)." in text
    )
    assert _row(text, "FR-1.3").endswith("| [Pending](verification-by-inspection.md) |")
    assert _row(text, "FR-2.1").endswith("| [Partial](verification-by-inspection.md) |")
    assert _row(text, "CON-1").endswith("| [Verified](verification-by-inspection.md) |")
    assert "[yes]" not in text


@pytest.mark.req("SE-5")
def test_the_weaker_status_wins_when_two_rows_cover_an_id(repo):
    rows = "| FR-1.3 | Demonstration | x | Pending | PK |\n| FR-1 | Inspection | x | Verified | MS |\n"
    (repo / "docs" / "verification-by-inspection.md").write_text(INSPECTION + rows, encoding="utf-8")
    _, trace = gt.build(repo)
    assert trace.inspected["FR-1.3"] == "Pending"  # the parent's Verified row does not hide it
    assert trace.inspected["FR-1.1"] == "Verified"


@pytest.mark.req("SE-5")
def test_check_fails_on_an_unknown_inspection_status(repo, capsys):
    rows = "| FR-1.3 | Inspection | x | Done | MS |\n| FR-2.1 | Inspection | x | Verified | MS |\n"
    (repo / "docs" / "verification-by-inspection.md").write_text(INSPECTION + rows, encoding="utf-8")
    gt.main([], root=repo)
    assert gt.main(["--check"], root=repo) == 1
    assert (
        "FR-1.3 has status 'Done'; it must start with Pending, Partial, Verified." in capsys.readouterr().out
    )


@pytest.mark.req("SE-5")
def test_check_fails_when_a_test_is_added_but_the_file_is_not_regenerated(repo, capsys):
    rows = "| FR-1.3 | Inspection | x | Verified | MS |\n| FR-2.1 | Inspection | x | Verified | MS |\n"
    (repo / "docs" / "verification-by-inspection.md").write_text(INSPECTION + rows, encoding="utf-8")
    gt.main([], root=repo)
    tests = repo / "tests" / "unit" / "test_fake.py"
    tests.write_text(TESTS + NEW_TEST, encoding="utf-8")
    assert gt.main(["--check"], root=repo) == 1
    assert "out of date" in capsys.readouterr().out


@pytest.mark.req("SE-5")
def test_check_ignores_the_commits_column(repo):
    rows = "| FR-1.3 | Inspection | x | Verified | MS |\n| FR-2.1 | Inspection | x | Verified | MS |\n"
    (repo / "docs" / "verification-by-inspection.md").write_text(INSPECTION + rows, encoding="utf-8")
    gt.main([], root=repo)
    _commit(repo, "e.txt", "docs: later change [FR-1.3]")  # history moved on, e.g. another PR merged
    assert gt.main(["--check"], root=repo) == 0
