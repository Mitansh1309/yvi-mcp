"""Generate docs/traceability.md: each SRS requirement with its tests, commits/PRs, brain notes and
inspection record (SE-5, NFR-QUAL-2).

Usage:
    uv run python scripts/gen_traceability.py           # write docs/traceability.md
    uv run python scripts/gen_traceability.py --check   # exit 1 if an ID is uncovered or the file is stale

Sources:
    docs/srs/requirements.txt           one requirement ID per line (the rows, in this order)
    tests/**/test_*.py                  ``pytest.mark.req("ID", ...)`` on a test, its class, the module's
                                        ``pytestmark``, or ``pytest.param(..., marks=...)`` cases
    git log                             commit subjects ending in ``[IDs]``, and the PR that merged each
                                        commit (from its "Merge pull request #N" commit)
    brain/**/*.md                       the ``requirements:`` list in each note's frontmatter (not templates/)
    docs/verification-by-inspection.md  the Req and Status columns of its table

A parent ID covers its sub-IDs both ways: a test marked ``SK-1.3`` covers ``SK-1``, and a note or commit
tagged ``FR-7`` is listed for every ``FR-7.x``. Commit tags such as ``FR-3.1–3.8`` and ``NFR-SEC-1,2,5``
are expanded.

Each inspection row's Status starts with Verified, Partial or Pending. The matrix shows that status, the
summary counts the three separately, and rows that are not yet Verified are listed as outstanding
evidence, so an inspection record is never presented as verified before its evidence exists.

``--check`` fails when an ID has neither a test nor an inspection entry, when an inspection status is not
one of the three, or when the Req, Tests, Brain notes or Inspection columns of docs/traceability.md differ
from a fresh run. Partial and Pending rows count as recorded but are printed as outstanding. The
Commits/PRs column is regenerated but not compared: it comes from git history, which changes with every
merge to main and is absent in CI's shallow clones.
"""

# Owner: MS, Day 9

from __future__ import annotations

import argparse
import ast
import re
import subprocess  # noqa: S404 - reads git history
import sys
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = Path("docs/traceability.md")
REQUIREMENTS = Path("docs/srs/requirements.txt")
INSPECTION = Path("docs/verification-by-inspection.md")

_ID = r"(?:NFR-[A-Z]+|[A-Z]+)-(?:\d+(?:\.\d+)?|SEC)"
_RANGE = re.compile(rf"({_ID})\s*[–—]\s*({_ID}|\d+(?:\.\d+)?)")
_SINGLE = re.compile(_ID)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_TAGS = re.compile(r"\[([^\[\]]+)\]\s*$")
_PR_MERGE = re.compile(r"Merge pull request #(\d+)")
_INSPECTION_ROW = re.compile(r"^\|\s*(" + _ID + r")\s*\|")
STATUSES = ("Pending", "Partial", "Verified")  # worst first: an ID with two rows shows the weaker one


@dataclass
class Trace:
    tests: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # id -> node ids
    commits: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # id -> "#12" or hash
    notes: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))  # id -> note stems
    inspected: dict[str, str] = field(default_factory=dict)  # id -> Verified, Partial or Pending
    bad_status: dict[str, str] = field(default_factory=dict)  # row ID -> status text that is none of those


# ---- requirement IDs


def read_requirements(root: Path) -> list[str]:
    lines = (root / REQUIREMENTS).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def resolve(tag: str, ids: Sequence[str]) -> list[str]:
    """The requirement IDs a tag stands for: itself, or all its sub-IDs if it is a parent (``FR-7``)."""
    if tag in ids:
        return [tag]
    return [i for i in ids if i.startswith(tag + ".")]


def expand_tags(text: str, ids: Sequence[str]) -> list[str]:
    """IDs in a tag list such as ``FR-3.1–3.8, NFR-SEC-1,2`` (unknown IDs such as TBD-4 are dropped)."""
    found: list[str] = []
    prefix = None
    for raw in text.split(","):
        token = raw.strip()
        if match := _RANGE.fullmatch(token):
            start, end = match.groups()
            prefix = start.rsplit("-", 1)[0]
            end = end if _SINGLE.fullmatch(end) else f"{prefix}-{end}"
            if start in ids and end in ids:
                found += ids[ids.index(start) : ids.index(end) + 1]
        elif _SINGLE.fullmatch(token):
            prefix = token.rsplit("-", 1)[0]
            found += resolve(token, ids)
        elif prefix and _NUMBER.fullmatch(token):  # NFR-SEC-1,2 -> NFR-SEC-2
            found += resolve(f"{prefix}-{token}", ids)
    return list(dict.fromkeys(found))


# ---- tests


def _req_ids(node: ast.AST) -> list[str]:
    """IDs in every ``*.req("...")`` call inside ``node`` (decorators, pytest.param marks, pytestmark)."""
    ids = []
    for call in ast.walk(node):
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "req":
            ids += [a.value for a in call.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
    return ids


def _module_values(tree: ast.Module) -> dict[str, ast.expr]:
    """Module-level ``NAME = value`` assignments (``pytestmark``, or a list of ``pytest.param`` cases)."""
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    values[target.id] = node.value
    return values


def _decorator_ids(decorators: list[ast.expr], values: dict[str, ast.expr]) -> list[str]:
    """IDs in the decorators, including ``pytest.param`` marks in a module-level list they name."""
    ids = []
    for decorator in decorators:
        ids += _req_ids(decorator)
        for name in {n.id for n in ast.walk(decorator) if isinstance(n, ast.Name)} & values.keys():
            ids += _req_ids(values[name])
    return ids


def scan_tests(root: Path, ids: Sequence[str], trace: Trace) -> None:
    for path in sorted((root / "tests").rglob("test_*.py")):
        relative = path.relative_to(root / "tests").as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        values = _module_values(tree)
        module = _req_ids(values["pytestmark"]) if "pytestmark" in values else []
        scopes: list[tuple[list[ast.stmt], list[str], str]] = [(tree.body, module, "")]
        while scopes:
            body, inherited, prefix = scopes.pop()
            for node in body:
                if isinstance(node, ast.ClassDef):
                    marks = inherited + _decorator_ids(node.decorator_list, values)
                    scopes.append((node.body, marks, f"{prefix}{node.name}::"))
                elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith(
                    "test"
                ):
                    marks = inherited + _decorator_ids(node.decorator_list, values)
                    for tag in marks:
                        for requirement in _covering(tag, ids):
                            trace.tests[requirement].add(f"{relative}::{prefix}{node.name}")


def _covering(tag: str, ids: Sequence[str]) -> list[str]:
    """A test marked ``SK-1.3`` covers SK-1.3 and its parent SK-1; one marked ``FR-6`` covers every FR-6.x."""
    covered = resolve(tag, ids)
    parent = tag.rsplit(".", 1)[0] if "." in tag else None
    if parent in ids:
        covered.append(parent)
    return covered


# ---- git


def _git(root: Path, *args: str) -> str:
    try:
        proc = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")  # noqa: S603, S607
    except FileNotFoundError:
        return ""
    return proc.stdout if proc.returncode == 0 else ""


def scan_git(root: Path, ids: Sequence[str], trace: Trace) -> None:
    pr_of: dict[str, str] = {}
    for line in _git(root, "log", "--first-parent", "--reverse", "--format=%H %P%x09%s").splitlines():
        head, _, subject = line.partition("\t")
        parents = head.split()[1:]
        if (match := _PR_MERGE.search(subject)) and len(parents) == 2:
            merged = _git(root, "rev-list", f"{parents[0]}..{parents[1]}").split()
            for sha in merged:
                pr_of.setdefault(sha, f"#{match[1]}")
    for line in _git(root, "log", "--no-merges", "--format=%H%x09%s").splitlines():
        sha, _, subject = line.partition("\t")
        if match := _TAGS.search(subject):
            for requirement in expand_tags(match[1], ids):
                trace.commits[requirement].add(pr_of.get(sha, sha[:7]))


# ---- brain and inspection


def scan_brain(root: Path, ids: Sequence[str], trace: Trace) -> None:
    for path in sorted((root / "brain").rglob("*.md")):
        if "templates" in path.relative_to(root / "brain").parts:
            continue  # the note template's example frontmatter is not a note
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if not text.startswith("---\n"):
            continue
        try:
            meta = yaml.safe_load(text.split("\n---", 2)[0][4:]) or {}
        except yaml.YAMLError:
            continue
        for tag in meta.get("requirements") or []:
            for requirement in resolve(str(tag).strip(), ids):
                trace.notes[requirement].add(path.stem)


def scan_inspection(root: Path, ids: Sequence[str], trace: Trace) -> None:
    path = root / INSPECTION
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if not (match := _INSPECTION_ROW.match(line.strip())):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        words = cells[3].split() if len(cells) > 3 else []
        status = words[0].rstrip(":,.;") if words else ""
        if status not in STATUSES:
            trace.bad_status[match[1]] = status
            continue
        for requirement in resolve(match[1], ids):
            previous = trace.inspected.get(requirement, status)
            trace.inspected[requirement] = min(previous, status, key=STATUSES.index)


def build(root: Path = ROOT) -> tuple[list[str], Trace]:
    ids = read_requirements(root)
    trace = Trace()
    scan_tests(root, ids, trace)
    scan_git(root, ids, trace)
    scan_brain(root, ids, trace)
    scan_inspection(root, ids, trace)
    return ids, trace


# ---- output


def _tests_cell(nodes: Iterable[str]) -> str:
    by_file: dict[str, list[str]] = defaultdict(list)
    for node in sorted(nodes):
        file, _, name = node.partition("::")
        by_file[file].append(name)
    return "<br>".join(f"`{file}`: {', '.join(names)}" for file, names in by_file.items())


def _pr_key(ref: str) -> tuple[int, int | str]:
    return (0, int(ref[1:])) if ref.startswith("#") else (1, ref)


def uncovered(ids: Sequence[str], trace: Trace) -> list[str]:
    return [i for i in ids if not trace.tests.get(i) and i not in trace.inspected]


def outstanding(ids: Sequence[str], trace: Trace) -> list[str]:
    """IDs whose inspection evidence is not yet complete (Partial or Pending), in requirements order."""
    return [i for i in ids if trace.inspected.get(i, "Verified") != "Verified"]


def _outstanding_text(ids: Sequence[str], trace: Trace) -> str:
    return ", ".join(f"{i} ({trace.inspected[i]})" for i in outstanding(ids, trace))


def render(ids: Sequence[str], trace: Trace) -> str:
    missing = uncovered(ids, trace)
    tested = sum(1 for i in ids if trace.tests.get(i))
    only = [i for i in ids if not trace.tests.get(i) and i in trace.inspected]
    counts = {s: sum(1 for i in only if trace.inspected[i] == s) for s in STATUSES}
    split = f"{counts['Verified']} verified, {counts['Partial']} partial, {counts['Pending']} pending"
    pending = outstanding(ids, trace)
    lines = [
        "# Traceability matrix",
        "",
        "Generated by `uv run python scripts/gen_traceability.py`; do not edit by hand (SE-5). CI runs it",
        "with `--check`, which fails if a requirement has neither a test nor an inspection record, or if",
        "this file is out of date. Tests carry `@pytest.mark.req(...)`, commits end in `[IDs]`, brain notes",
        "list `requirements:`, and inspection records are in",
        "[verification-by-inspection.md](verification-by-inspection.md).",
        "",
        f"**{len(ids)} requirements: {tested} verified by tests, {len(only)} by inspection records only "
        f"({split}), {len(missing)} uncovered.**",
        "",
        "The Inspection column shows each record's status. **Partial** and **Pending** records count as",
        "covered for `--check`, but their evidence is not complete yet.",
        "",
        f"**Outstanding inspection evidence ({len(pending)}):** {_outstanding_text(ids, trace) or 'none'}.",
        "",
        "| Req | Tests | Commits/PRs | Brain notes | Inspection |",
        "|---|---|---|---|---|",
    ]
    for requirement in ids:
        commits = ", ".join(sorted(trace.commits.get(requirement, ()), key=_pr_key))
        notes = ", ".join(f"[[{n}]]" for n in sorted(trace.notes.get(requirement, ())))
        status = trace.inspected.get(requirement)
        inspection = f"[{status}](verification-by-inspection.md)" if status else ""
        tests = _tests_cell(trace.tests.get(requirement, ()))
        lines.append(f"| {requirement} | {tests} | {commits} | {notes} | {inspection} |")
    return "\n".join(lines) + "\n"


def _comparable(text: str) -> list[str]:
    """The file without its Commits/PRs column (git history differs between clones and after every merge)."""
    rows = []
    for line in text.replace("\r\n", "\n").splitlines():
        cells = line.split(" | ")
        if line.startswith("| ") and len(cells) == 5:
            del cells[2]
        rows.append(" | ".join(cells))
    return rows


def main(argv: Sequence[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--check", action="store_true", help="fail on uncovered IDs or a stale matrix")
    args = parser.parse_args(argv)

    ids, trace = build(root)
    text = render(ids, trace)
    output = root / OUTPUT
    if not args.check:
        output.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {OUTPUT.as_posix()}")
        return 0

    failed = False
    if missing := uncovered(ids, trace):
        print(f"{len(missing)} requirement(s) have no test and no inspection record: {', '.join(missing)}")
        print(
            f"Add @pytest.mark.req(...) to the test that verifies each, or a row in {INSPECTION.as_posix()}."
        )
        failed = True
    for row, status in trace.bad_status.items():
        print(
            f"{INSPECTION.as_posix()}: {row} has status {status or '(empty)'!r}; "
            f"it must start with {', '.join(STATUSES)}."
        )
        failed = True
    current = output.read_text(encoding="utf-8") if output.exists() else ""
    if _comparable(current) != _comparable(text):
        print(f"{OUTPUT.as_posix()} is out of date: run uv run python scripts/gen_traceability.py")
        failed = True
    if not failed:
        print(f"gen_traceability: OK ({len(ids)} requirements covered)")
    if remaining := outstanding(ids, trace):
        print(f"Outstanding inspection evidence ({len(remaining)}): {_outstanding_text(ids, trace)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
