"""Run the evening Day Gate checks and print a PASS/FAIL/SKIP table (docs/contracts.md B13).

Usage:
    uv run python scripts/day_gate.py --day N [--release]

Checks run in order. A check whose script does not exist yet prints SKIP. Exit code is 1 if any check FAILs.
"""

# Owner: MS, Day 1

from __future__ import annotations

import argparse
import subprocess  # noqa: S404 - this script's job is to run the project's check commands
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Check:
    name: str
    command: list[str]
    requires: str | None = None  # repo-relative path that must exist, else SKIP
    prepare: list[str] | None = None  # run first; if it fails, the check fails and the command does not run


# pip-audit with no input audits the environment it runs in (its own, under uvx), not the project. The
# release audit reads the locked dependencies instead, exactly like CI's audit job (B13, NFR-SEC-7).
# build/ is git-ignored.
AUDIT_REQUIREMENTS = "build/requirements-audit.txt"


def _audit_check() -> Check:
    export = ["uv", "export", "--locked", "--no-hashes", "--no-emit-project", "--format", "requirements-txt"]
    return Check(
        "pip-audit",
        ["uvx", "pip-audit", "-r", AUDIT_REQUIREMENTS, "--no-deps", "--disable-pip"],
        prepare=[*export, "--output-file", AUDIT_REQUIREMENTS],
    )


@dataclass(frozen=True)
class Result:
    name: str
    status: str  # PASS | FAIL | SKIP
    seconds: float
    output: str = ""


def _script(name: str, *args: str) -> Check:
    path = f"scripts/{name}"
    return Check(name, ["uv", "run", "python", path, *args], requires=path)


def build_checks(day: int, release: bool = False) -> list[Check]:
    checks = [
        Check("uv lock --check", ["uv", "lock", "--check"]),
        Check("ruff check", ["uv", "run", "ruff", "check", "."]),
        Check("ruff format --check", ["uv", "run", "ruff", "format", "--check", "."]),
        Check(
            "pytest", ["uv", "run", "pytest", "-q", "-m", "not live", "--cov=yvi_mcp", "--cov-report=json"]
        ),
    ]
    if day >= 8:
        checks.append(_script("check_coverage.py", "--day", str(day)))
    checks += [
        _script("validate_brain.py"),
        _script("validate_skills.py"),
        _script("validate_adrs.py"),
        _script("make_corpus.py", "--check"),
    ]
    if day >= 7:
        checks.append(_script("gen_tool_reference.py", "--check"))
    if day >= 9:
        checks.append(_script("gen_traceability.py", "--check"))
    if release:
        checks.append(_audit_check())
        checks.append(_script("package_skills.py"))
    return checks


Runner = Callable[[list[str], Path], tuple[int, str]]


def subprocess_runner(command: list[str], cwd: Path) -> tuple[int, str]:
    proc = subprocess.run(command, cwd=cwd, capture_output=True, text=True)  # noqa: S603
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def run_checks(
    checks: Sequence[Check], root: Path = ROOT, runner: Runner = subprocess_runner
) -> list[Result]:
    results = []
    for check in checks:
        if check.requires and not (root / check.requires).exists():
            results.append(Result(check.name, "SKIP", 0.0))
            continue
        start = time.perf_counter()
        try:
            code, output = runner(check.prepare, root) if check.prepare else (0, "")
            if code == 0:
                code, output = runner(check.command, root)
        except FileNotFoundError as exc:  # e.g. uv not on PATH
            code, output = 127, str(exc)
        status = "PASS" if code == 0 else "FAIL"
        results.append(Result(check.name, status, time.perf_counter() - start, output))
    return results


def format_table(results: Sequence[Result]) -> str:
    width = max([len("check"), *(len(r.name) for r in results)])
    lines = [f"| {'check':<{width}} | result | seconds |", f"|{'-' * (width + 2)}|--------|---------|"]
    for r in results:
        lines.append(f"| {r.name:<{width}} | {r.status:<6} | {r.seconds:7.1f} |")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None, root: Path = ROOT, runner: Runner = subprocess_runner) -> int:
    parser = argparse.ArgumentParser(description="Run the Day Gate checks.")
    parser.add_argument("--day", type=int, required=True, help="day number, 1 to 11")
    parser.add_argument("--release", action="store_true", help="also run pip-audit and package_skills.py")
    args = parser.parse_args(argv)

    results = run_checks(build_checks(args.day, args.release), root, runner)
    print(f"Day {args.day:02d} gate{' (release)' if args.release else ''}")
    print(format_table(results))
    failed = [r for r in results if r.status == "FAIL"]
    for r in failed:
        print(f"\n--- {r.name} output (last 40 lines) ---")
        print("\n".join(r.output.splitlines()[-40:]))
    print(
        f"\n{'FAIL' if failed else 'PASS'}: {len(failed)} failed, "
        f"{sum(r.status == 'SKIP' for r in results)} skipped"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
