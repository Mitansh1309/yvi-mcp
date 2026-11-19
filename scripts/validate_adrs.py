"""Validate the architecture decision records in docs/adr/ (B12 rules).

Owner: SH, Day 1. Requirements: SE-3, SB-3.

Rules:
  * file docs/adr/NNNN-kebab-title.md
  * headings Status, Context, Decision, Consequences, Brain sources; the last has at least one resolving link

Usage: python scripts/validate_adrs.py [ROOT]   (ROOT defaults to the repository root)
Prints ``path:line: message`` for each problem and exits 1 if there is any.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from validate_brain import Problem, known_stems
from validate_skills import check_brain_sources

ADR_NAME_RE = re.compile(r"^\d{4}-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
REQUIRED_HEADINGS = ("Status", "Context", "Decision", "Consequences")


def check_adr(path: Path, stems: set[str]) -> list[Problem]:
    problems: list[Problem] = []
    if not ADR_NAME_RE.match(path.name):
        problems.append(Problem(path, 1, f"file name '{path.name}' must be NNNN-kebab-title.md"))
    text = path.read_text(encoding="utf-8")
    headings = {line[3:].strip() for line in text.splitlines() if line.startswith("## ")}
    for heading in REQUIRED_HEADINGS:
        if heading not in headings:
            problems.append(Problem(path, 1, f"missing heading '## {heading}'"))
    problems.extend(check_brain_sources(path, text, stems))
    return problems


def validate(root: Path) -> list[Problem]:
    adr_dir = root / "docs" / "adr"
    if not adr_dir.is_dir():
        return []
    stems = known_stems(root)
    problems: list[Problem] = []
    for path in sorted(adr_dir.glob("*.md")):
        problems.extend(check_adr(path, stems))
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parent.parent
    problems = validate(root)
    for problem in problems:
        print(problem.render(root))
    if problems:
        print(f"validate_adrs: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print("validate_adrs: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
