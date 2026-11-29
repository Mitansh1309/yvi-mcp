"""Check that YVI-MCP builds, passes its tests, starts and answers, on this machine (SK-2).

Usage (from the repository root):
    uv run python skills/local-check/scripts/local_check.py [--mode fixture|live] [--json]

Steps, in order; a failing step stops the ones after it:
    build  uv sync --locked
    test   uv run pytest -q
    start  launch `uv run yvi-mcp serve` through the MCP stdio client and initialize
    fetch  get_video_details for LA000000001 (fixture) or YVI_LIVE_VIDEO_ID (live, only if YVI_API_KEY is set)
    stop   the server is always shut down; this step fails if any of its processes is still running

Prints a PASS/FAIL table with seconds per step (or JSON with --json). Exits 0 when nothing failed, 1 if any
step failed. Uses only subprocess, time and the MCP stdio client, so it runs the same on Windows, macOS and
Linux.
"""

# Owner: MS, Day 8

from __future__ import annotations

import argparse
import json
import os
import subprocess  # noqa: S404 - running the build and test commands is this script's job
import sys
import tempfile
import time
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
FIXTURE_VIDEO = "LA000000001"
DEFAULT_LIVE_VIDEO = "dQw4w9WgXcQ"
STEPS = ("build", "test", "start", "fetch", "stop")
COMMANDS = {
    "build": ["uv", "sync", "--locked"],
    "test": ["uv", "run", "pytest", "-q"],
}
SERVER = ["uv", "run", "yvi-mcp", "serve"]
TIMEOUTS = {"build": 600, "test": 1200, "start": 60, "fetch": 60}
STOP_WAIT_S = 10


@dataclass
class Result:
    step: str
    status: str  # PASS | FAIL | SKIP
    seconds: float = 0.0
    detail: str = ""


# --------------------------------------------------------------------------- processes


def process_table(popen: Callable[..., Any] = subprocess.Popen) -> dict[int, int]:
    """``{pid: parent pid}`` for every process except the lister itself (``ps`` or ``Get-CimInstance``)."""
    if os.name == "nt":
        command = [
            "powershell",
            "-NoProfile",
            "-Command",
            'Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId) $($_.ParentProcessId)" }',
        ]
    else:
        command = ["ps", "-A", "-o", "pid=", "-o", "ppid="]
    lister = popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)  # noqa: S603
    out, _ = lister.communicate(timeout=60)
    table = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            table[int(parts[0])] = int(parts[1])
    for pid in descendants(table, lister.pid) | {lister.pid}:
        table.pop(pid, None)
    return table


def descendants(table: dict[int, int], root: int) -> set[int]:
    """All processes below ``root`` in ``table``."""
    children: dict[int, list[int]] = {}
    for pid, parent in table.items():
        if pid != parent:
            children.setdefault(parent, []).append(pid)
    found: set[int] = set()
    stack = list(children.get(root, []))
    while stack:
        pid = stack.pop()
        if pid not in found:
            found.add(pid)
            stack.extend(children.get(pid, []))
    return found


# --------------------------------------------------------------------------- steps


def run_command(step: str, run: Callable[..., Any] = subprocess.run) -> Result:
    started = time.perf_counter()
    try:
        proc = run(  # noqa: S603 - fixed commands
            COMMANDS[step], cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUTS[step], check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return Result(step, "FAIL", time.perf_counter() - started, f"{type(exc).__name__}: {exc}")
    seconds = time.perf_counter() - started
    if proc.returncode != 0:
        tail = (proc.stdout + proc.stderr).strip().splitlines()[-5:]
        return Result(step, "FAIL", seconds, " / ".join(tail)[:500] or f"exit code {proc.returncode}")
    return Result(step, "PASS", seconds)


def server_env(mode: str, data_dir: str) -> dict[str, str]:
    env = dict(os.environ)
    env["YVI_MODE"] = mode
    env["PYTHONUTF8"] = "1"
    if mode == "fixture":
        env["YVI_DATA_DIR"] = data_dir  # a throwaway cache and ledger; live mode keeps the real ones
    return env


def open_server(mode: str, data_dir: str, errlog) -> AbstractAsyncContextManager:
    """An initialized MCP session to ``uv run yvi-mcp serve`` over stdio."""
    from contextlib import asynccontextmanager

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=SERVER[0], args=SERVER[1:], env=server_env(mode, data_dir), cwd=str(ROOT)
    )

    @asynccontextmanager
    async def session():
        import anyio

        async with stdio_client(params, errlog=errlog) as (read, write):
            async with ClientSession(read, write) as client:
                with anyio.fail_after(TIMEOUTS["start"]):
                    await client.initialize()
                yield client

    return session()


def fetch_target(mode: str) -> tuple[str | None, str]:
    """The video to fetch, or None with the reason the fetch is skipped."""
    if mode == "fixture":
        return FIXTURE_VIDEO, ""
    if not os.environ.get("YVI_API_KEY"):
        return None, "YVI_API_KEY is not set"
    return os.environ.get("YVI_LIVE_VIDEO_ID") or DEFAULT_LIVE_VIDEO, ""


async def server_steps(
    mode: str,
    open_session: Callable[..., AbstractAsyncContextManager] = open_server,
    table: Callable[[], dict[int, int]] = process_table,
) -> list[Result]:
    """start, fetch and stop. Leaving the session shuts the server down, also after a failed fetch."""
    results: list[Result] = []
    server_pids: set[int] = set()
    video_id, skip_reason = fetch_target(mode)
    started = stopping = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="yvi-local-check-", ignore_cleanup_errors=True) as tmp:
        errlog_path = Path(tmp) / "server-stderr.log"
        with errlog_path.open("w", encoding="utf-8") as errlog:
            try:
                async with open_session(mode, str(Path(tmp) / "data"), errlog) as client:
                    results.append(Result("start", "PASS", time.perf_counter() - started))
                    server_pids = descendants(table(), os.getpid())
                    results.append(await _fetch(client, video_id, skip_reason))
                    stopping = time.perf_counter()
            except Exception as exc:  # noqa: BLE001 - every failure is reported, none is raised
                if not results:
                    results.append(
                        Result("start", "FAIL", time.perf_counter() - started, _short(exc, errlog_path))
                    )
                    return results
                results.append(
                    Result("stop", "FAIL", time.perf_counter() - stopping, _short(exc, errlog_path))
                )
                return results
        results.append(_verify_stopped(server_pids, table, stopping))
    return results


async def _fetch(client, video_id: str | None, skip_reason: str) -> Result:
    import anyio

    if video_id is None:
        return Result("fetch", "SKIP", 0.0, skip_reason)
    started = time.perf_counter()
    try:
        with anyio.fail_after(TIMEOUTS["fetch"]):
            result = await client.call_tool("get_video_details", {"refs": [video_id]})
    except Exception as exc:  # noqa: BLE001 - reported as a FAIL row
        return Result("fetch", "FAIL", time.perf_counter() - started, _short(exc, None))
    seconds = time.perf_counter() - started
    if result.isError:
        text = result.content[0].text if result.content else "error"
        return Result("fetch", "FAIL", seconds, text[:300])
    videos = (result.structuredContent or {}).get("videos") or []
    if not videos or videos[0].get("id") != video_id:
        return Result("fetch", "FAIL", seconds, f"{video_id} not in the result")
    return Result("fetch", "PASS", seconds, videos[0].get("title", "")[:60])


def _verify_stopped(server_pids: set[int], table: Callable[[], dict[int, int]], started: float) -> Result:
    if not server_pids:
        return Result("stop", "PASS", time.perf_counter() - started, "server closed")
    deadline = time.perf_counter() + STOP_WAIT_S
    left = server_pids & set(table())
    while left and time.perf_counter() < deadline:
        time.sleep(0.5)
        left = server_pids & set(table())
    seconds = time.perf_counter() - started
    if left:
        return Result("stop", "FAIL", seconds, f"processes still running: {sorted(left)}")
    return Result("stop", "PASS", seconds, f"{len(server_pids)} server processes ended")


def _short(exc: BaseException, errlog_path: Path | None) -> str:
    text = f"{type(exc).__name__}: {exc}".strip()
    if errlog_path is not None and errlog_path.exists():
        tail = errlog_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-3:]
        if tail:
            text += " | server: " + " / ".join(tail)
    return text[:500]


# --------------------------------------------------------------------------- report


def run_all(
    mode: str,
    command: Callable[[str], Result] = run_command,
    server: Callable[[str], list[Result]] | None = None,
) -> list[Result]:
    """Every step in order; after the first FAIL, the remaining steps are SKIP."""
    import anyio

    server = server or (lambda m: anyio.run(server_steps, m))
    results: list[Result] = []
    for step in ("build", "test"):
        results.append(command(step))
        if results[-1].status == "FAIL":
            return _skip_rest(results)
    results += server(mode)
    return _skip_rest(results)


def _skip_rest(results: list[Result]) -> list[Result]:
    done = {r.step for r in results}
    failed = next((r.step for r in results if r.status == "FAIL"), None)
    reason = f"skipped: {failed} failed" if failed else "skipped"
    return results + [Result(step, "SKIP", 0.0, reason) for step in STEPS if step not in done]


def format_table(results: list[Result], mode: str) -> str:
    rows = [
        f"YVI-MCP local check ({mode} mode, {sys.platform}, Python {sys.version.split()[0]})",
        "",
        "| step  | result | seconds | detail |",
        "|-------|--------|---------|--------|",
    ]
    rows += [
        f"| {r.step:<5} | {r.status:<6} | {r.seconds:7.1f} | {r.detail.replace('|', '/')} |" for r in results
    ]
    failed = [r.step for r in results if r.status == "FAIL"]
    rows += ["", f"FAIL: {', '.join(failed)}" if failed else "PASS"]
    return "\n".join(rows)


def exit_code(results: list[Result]) -> int:
    return 1 if any(r.status == "FAIL" for r in results) else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--mode", choices=("fixture", "live"), default="fixture")
    parser.add_argument("--json", action="store_true", help="print the results as JSON")
    args = parser.parse_args(argv)
    results = run_all(args.mode)
    if args.json:
        print(
            json.dumps(
                {"mode": args.mode, "results": [asdict(r) for r in results], "ok": not exit_code(results)}
            )
        )
    else:
        print(format_table(results, args.mode))
    return exit_code(results)


if __name__ == "__main__":
    sys.exit(main())
