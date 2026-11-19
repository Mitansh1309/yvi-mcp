"""Validate the second-brain vault in brain/ (B12 rules).

Owner: SH, Day 1. Requirements: SB-1, SB-3.

Rules:
  * frontmatter keys present, type allowed, author in the four codes
  * every [[link]] resolves to a note's file stem anywhere in brain/ or docs/adr/
  * file names are kebab-case
  * index.md and log.md are exempt from frontmatter

Usage: python scripts/validate_brain.py [ROOT]   (ROOT defaults to the repository root)
Prints ``path:line: message`` for each problem and exits 1 if there is any.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

REQUIRED_KEYS = ("title", "type", "date", "author", "tags", "requirements", "sources")
ALLOWED_TYPES = frozenset({"research", "decision", "ai-session", "review", "summary", "howto", "moc"})
AUTHORS = frozenset({"MS", "PK", "SS", "SH"})
FRONTMATTER_EXEMPT = frozenset({"index.md", "log.md"})
TEMPLATES_DIR = "templates"  # the note template is not a note

KEBAB_MD_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
LINK_RE = re.compile(r"\[\[([^\[\]]+?)\]\]")


@dataclass(frozen=True)
class Problem:
    path: Path
    line: int
    message: str

    def render(self, root: Path) -> str:
        try:
            shown = self.path.relative_to(root).as_posix()
        except ValueError:
            shown = self.path.as_posix()
        return f"{shown}:{self.line}: {self.message}"


def link_target(raw: str) -> str:
    """Return the note stem a ``[[raw]]`` link points to (drops ``|alias`` and ``#heading``)."""
    return raw.split("|", 1)[0].split("#", 1)[0].strip()


def iter_links(text: str) -> list[tuple[int, str]]:
    """Return ``(line_number, target)`` for each wiki link."""
    return [
        (number, link_target(match.group(1)))
        for number, line in enumerate(text.splitlines(), start=1)
        for match in LINK_RE.finditer(line)
    ]


def known_stems(root: Path) -> set[str]:
    """File stems a link may resolve to: every note in brain/ and every ADR in docs/adr/."""
    stems: set[str] = set()
    for folder in (root / "brain", root / "docs" / "adr"):
        if folder.is_dir():
            stems.update(p.stem for p in folder.rglob("*.md"))
    return stems


def split_frontmatter(text: str) -> tuple[str, int] | None:
    """Return the frontmatter block and the line where it ends, or None if there is none."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return "\n".join(lines[1:index]), index + 1
    return None


def check_frontmatter(path: Path, text: str) -> list[Problem]:
    block = split_frontmatter(text)
    if block is None:
        return [Problem(path, 1, "missing frontmatter (file must start with a '---' block)")]
    try:
        data = yaml.safe_load(block[0])
    except yaml.YAMLError as exc:
        return [Problem(path, 1, f"frontmatter is not valid YAML: {exc}")]
    if not isinstance(data, dict):
        return [Problem(path, 1, "frontmatter must be a mapping of keys to values")]
    problems = [
        Problem(path, 1, f"missing frontmatter key '{key}'") for key in REQUIRED_KEYS if key not in data
    ]
    if "type" in data and data["type"] not in ALLOWED_TYPES:
        allowed = ", ".join(sorted(ALLOWED_TYPES))
        problems.append(Problem(path, 1, f"type '{data['type']}' is not allowed (use one of: {allowed})"))
    if "author" in data and data["author"] not in AUTHORS:
        problems.append(Problem(path, 1, f"author '{data['author']}' is not one of MS, PK, SS, SH"))
    return problems


def validate(root: Path) -> list[Problem]:
    brain = root / "brain"
    if not brain.is_dir():
        return [Problem(brain, 0, "brain/ folder not found")]
    stems = known_stems(root)
    problems: list[Problem] = []
    for path in sorted(brain.rglob("*.md")):
        if not KEBAB_MD_RE.match(path.name):
            problems.append(Problem(path, 1, f"file name '{path.name}' is not kebab-case"))
        if path.relative_to(brain).parts[0] == TEMPLATES_DIR:
            continue
        text = path.read_text(encoding="utf-8")
        if path.parent != brain or path.name not in FRONTMATTER_EXEMPT:
            problems.extend(check_frontmatter(path, text))
        for line, target in iter_links(text):
            if target not in stems:
                problems.append(Problem(path, line, f"unresolved link [[{target}]]"))
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parent.parent
    problems = validate(root)
    for problem in problems:
        print(problem.render(root))
    if problems:
        print(f"validate_brain: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print("validate_brain: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
