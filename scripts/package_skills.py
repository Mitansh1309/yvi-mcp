"""Zip each skill folder for upload to Claude apps: ``skills/<name>/`` -> ``dist/skills/<name>.zip``.

Each zip holds the skill folder at its root (``<name>/SKILL.md``, ``<name>/evals/...``), the layout the apps
expect. Caches and hidden files are left out. Files are added in sorted order with a fixed timestamp, so
the same sources always give the same zip.

Usage: ``uv run python scripts/package_skills.py [--skills-dir skills] [--out dist/skills] [name ...]``
"""

# Owner: SH, Day 8

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXED_TIME = (2026, 1, 1, 0, 0, 0)
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache"}


def skill_files(skill_dir: Path) -> list[Path]:
    """Every file to ship, sorted; skips hidden files and cache folders."""
    files = []
    for path in sorted(skill_dir.rglob("*")):
        rel = path.relative_to(skill_dir)
        if not path.is_file() or any(part.startswith(".") or part in SKIP_DIRS for part in rel.parts):
            continue
        if path.suffix in (".pyc", ".pyo"):
            continue
        files.append(path)
    return files


def package_skill(skill_dir: Path, out_dir: Path) -> Path:
    """Write ``out_dir/<name>.zip`` with the folder at the zip root and return its path."""
    if not (skill_dir / "SKILL.md").is_file():
        raise ValueError(f"{skill_dir} has no SKILL.md")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{skill_dir.name}.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in skill_files(skill_dir):
            arcname = f"{skill_dir.name}/{path.relative_to(skill_dir).as_posix()}"
            info = zipfile.ZipInfo(arcname, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skills-dir", type=Path, default=ROOT / "skills")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / "skills")
    parser.add_argument("names", nargs="*", help="skill names to package (default: all)")
    args = parser.parse_args(argv)

    available = sorted(p for p in args.skills_dir.iterdir() if (p / "SKILL.md").is_file())
    wanted = set(args.names)
    unknown = wanted - {p.name for p in available}
    if unknown:
        print(f"unknown skill(s): {', '.join(sorted(unknown))}", file=sys.stderr)
        return 1
    for skill_dir in available:
        if wanted and skill_dir.name not in wanted:
            continue
        target = package_skill(skill_dir, args.out)
        print(f"{skill_dir.name}: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
