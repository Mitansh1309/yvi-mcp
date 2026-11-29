"""Apply the B11 coverage gates to coverage.json (NFR-QUAL-2).

Usage:
    uv run pytest --cov=yvi_mcp --cov-report=json
    uv run python scripts/check_coverage.py --day N        # or set YVI_GATE_DAY=N (CI does)

Gates by day (docs/contracts.md B11):
    before Day 8  none (prints the numbers only)
    Day 8         overall >= 70%
    Day 9 on      overall >= 80%, and >= 90% for each of the five critical modules below

Prints a table and exits 1 if a gate fails or coverage.json is missing.
"""

# Owner: MS, Day 8

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRITICAL = (
    "services/similarity.py",
    "parsing/durations.py",
    "services/playlist_planner.py",
    "quota/ledger.py",
    "quota/guard.py",
)


@dataclass(frozen=True)
class Gate:
    target: str  # "overall" or a module path under src/yvi_mcp/
    minimum: float


def gates_for(day: int) -> list[Gate]:
    if day >= 9:
        return [Gate("overall", 80.0), *(Gate(path, 90.0) for path in CRITICAL)]
    if day >= 8:
        return [Gate("overall", 70.0)]
    return []


def _module_percent(files: dict, module: str) -> float | None:
    for name, data in files.items():
        if name.replace("\\", "/").endswith(f"yvi_mcp/{module}"):
            return float(data["summary"]["percent_covered"])
    return None


def evaluate(report: dict, day: int) -> list[tuple[str, float | None, float, bool]]:
    """``(target, percent, minimum, passed)`` per gate. A module missing from the report fails."""
    rows = []
    for gate in gates_for(day):
        if gate.target == "overall":
            percent = float(report["totals"]["percent_covered"])
        else:
            percent = _module_percent(report.get("files", {}), gate.target)
        rows.append((gate.target, percent, gate.minimum, percent is not None and percent >= gate.minimum))
    return rows


def resolve_day(cli_day: int | None, env: dict[str, str] | None = None) -> int:
    env = os.environ if env is None else env
    if cli_day is not None:
        return cli_day
    raw = env.get("YVI_GATE_DAY", "").strip()
    if not raw.isdigit():
        raise SystemExit("check_coverage: give --day N or set YVI_GATE_DAY to the gate day (e.g. 8)")
    return int(raw)


def format_rows(rows, total: float) -> str:
    lines = ["| target | coverage | minimum | result |", "|---|---|---|---|"]
    for target, percent, minimum, passed in rows:
        shown = "missing" if percent is None else f"{percent:.1f}%"
        lines.append(f"| {target} | {shown} | {minimum:.0f}% | {'PASS' if passed else 'FAIL'} |")
    if not rows:
        lines.append(f"| overall | {total:.1f}% | - | no gate yet |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--day", type=int, help="gate day (default: YVI_GATE_DAY)")
    parser.add_argument("--report", type=Path, default=ROOT / "coverage.json", help="coverage JSON report")
    args = parser.parse_args(argv)
    day = resolve_day(args.day)
    if not args.report.is_file():
        print(
            f"check_coverage: {args.report.name} not found. "
            "Run: uv run pytest --cov=yvi_mcp --cov-report=json"
        )
        return 1
    report = json.loads(args.report.read_text(encoding="utf-8"))
    rows = evaluate(report, day)
    print(f"Coverage gate, Day {day}")
    print(format_rows(rows, float(report["totals"]["percent_covered"])))
    failed = [target for target, _, _, passed in rows if not passed]
    print(f"FAIL: {', '.join(failed)}" if failed else "PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
