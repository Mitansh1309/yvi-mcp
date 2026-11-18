"""Validate every skills/<name>/SKILL.md (B12 rules).

Owner: SH, Day 1. Requirements: SK-6, SB-3.

Rules:
  * folder name equals name
  * name matches ^[a-z0-9-]{1,64}$ and does not contain "claude" or "anthropic"
  * description is 1-1024 chars
  * the body has a ## Brain sources section with at least one resolving [[link]]

Usage: python scripts/validate_skills.py [ROOT]   (ROOT defaults to the repository root)
Prints ``path:line: message`` for each problem and exits 1 if there is any.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml
from validate_brain import Problem, iter_links, known_stems, split_frontmatter

NAME_RE = re.compile(r"^[a-z0-9-]{1,64}$")
RESERVED_WORDS = ("claude", "anthropic")
MAX_DESCRIPTION = 1024
BRAIN_SOURCES_RE = re.compile(r"^##\s+Brain sources\s*$")
HEADING_RE = re.compile(r"^#{1,2}\s")


def brain_sources_section(text: str) -> tuple[int, str] | None:
    """Return ``(heading_line_number, section_text)`` of the ``## Brain sources`` section, or None."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if BRAIN_SOURCES_RE.match(line.strip()):
            body: list[str] = []
            for following in lines[index + 1 :]:
                if HEADING_RE.match(following):
                    break
                body.append(following)
            return index + 1, "\n".join(body)
    return None


def check_brain_sources(path: Path, text: str, stems: set[str]) -> list[Problem]:
    section = brain_sources_section(text)
    if section is None:
        return [Problem(path, 1, "missing '## Brain sources' section")]
    line, body = section
    if not any(target in stems for _, target in iter_links(body)):
        return [Problem(path, line, "'## Brain sources' has no resolving [[link]]")]
    return []


def check_skill(skill_md: Path, stems: set[str]) -> list[Problem]:
    text = skill_md.read_text(encoding="utf-8")
    block = split_frontmatter(text)
    if block is None:
        return [Problem(skill_md, 1, "missing frontmatter (file must start with a '---' block)")]
    try:
        data = yaml.safe_load(block[0])
    except yaml.YAMLError as exc:
        return [Problem(skill_md, 1, f"frontmatter is not valid YAML: {exc}")]
    if not isinstance(data, dict):
        return [Problem(skill_md, 1, "frontmatter must be a mapping of keys to values")]

    problems: list[Problem] = []
    name = data.get("name")
    folder = skill_md.parent.name
    if not isinstance(name, str) or not name:
        problems.append(Problem(skill_md, 1, "missing frontmatter key 'name'"))
    else:
        if not NAME_RE.match(name):
            problems.append(Problem(skill_md, 1, f"name '{name}' must match ^[a-z0-9-]{{1,64}}$"))
        for word in RESERVED_WORDS:
            if word in name.lower():
                problems.append(Problem(skill_md, 1, f"name '{name}' must not contain '{word}'"))
        if name != folder:
            problems.append(Problem(skill_md, 1, f"name '{name}' does not match folder name '{folder}'"))

    description = data.get("description")
    if not isinstance(description, str) or not description:
        problems.append(Problem(skill_md, 1, "missing frontmatter key 'description'"))
    elif len(description) > MAX_DESCRIPTION:
        problems.append(
            Problem(skill_md, 1, f"description is {len(description)} characters (max {MAX_DESCRIPTION})")
        )

    problems.extend(check_brain_sources(skill_md, text, stems))
    return problems


def validate(root: Path) -> list[Problem]:
    skills = root / "skills"
    if not skills.is_dir():
        return []
    stems = known_stems(root)
    problems: list[Problem] = []
    for folder in sorted(p for p in skills.iterdir() if p.is_dir()):
        skill_md = folder / "SKILL.md"
        if not skill_md.is_file():
            problems.append(Problem(folder, 0, "skill folder has no SKILL.md"))
            continue
        problems.extend(check_skill(skill_md, stems))
    return problems


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parent.parent
    problems = validate(root)
    for problem in problems:
        print(problem.render(root))
    if problems:
        print(f"validate_skills: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print("validate_skills: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
