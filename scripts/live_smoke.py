"""Manual live smoke run against the real YouTube API (TQ-5, Appendix D4).

Usage:
    uv run python scripts/live_smoke.py                   # the 5 read tools of tests/live, 4 searches at most
    uv run python scripts/live_smoke.py --oauth           # also recommend_videos and analyse_engagement
    uv run python scripts/live_smoke.py --oauth --perf    # Day 10 live performance (NFR-PERF-2)

Reads ``YVI_API_KEY`` from the environment or ``.env``. Without ``--oauth`` it uses a temporary data dir, so
nothing is served from your cache. With ``--oauth`` it uses your normal data dir and sign-in
(``yvi-mcp auth login``). It never writes to YouTube: the server runs read-only.

``--perf`` times the four heavy tools (find_similar_videos, find_similar_channels, recommend_videos,
plan_playlist) with a cold cache: the response cache is emptied before every run. One run costs at most
14 searches (B7 upper bounds 3 + 3 + 3 + 5), so ``--runs`` defaults to 1, which fits one member's half of the
Day 10 live budget. analyse_engagement runs once, then get_quota_status. The budget defaults to the Day 10
team budget (30 searches, 3,000 units) and counts everything this install already used today.
"""

# Owner: PK, Day 7 (perf mode Day 10)

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

import anyio
from mcp.shared.memory import create_connected_server_and_client_session

from yvi_mcp.cache.store import CacheStore
from yvi_mcp.config import Settings
from yvi_mcp.server.app import create_app

SMOKE_BUDGET = (5, 500)  # searches, units
PERF_BUDGET = (30, 3000)  # Day 10 live budget for the team (Appendix D4)
PERF_TARGET_MS = 10_000  # NFR-PERF-2: p95 at most 10 s
PERF_SEARCHES_PER_RUN = 14  # B7 upper bounds: 3 + 3 + 3 + 5
PLAN_REQUEST = "1 hour of linear algebra, no video over 10 minutes, in English"
PERF_CHANNEL = "@3blue1brown"


def read_calls(video_id: str) -> list[tuple[str, dict]]:
    return [
        ("get_video_details", {"refs": [video_id]}),
        ("resolve_input", {"ref": "@YouTube"}),
        ("search_videos", {"query": "linear algebra", "max_results": 5}),
        ("find_similar_videos", {"video_ref": video_id, "max_results": 5}),
        ("get_quota_status", {}),
    ]


OAUTH_CALLS: list[tuple[str, dict]] = [
    ("recommend_videos", {"max_results": 5}),
    ("analyse_engagement", {}),
]


def perf_calls(video_id: str) -> list[tuple[str, dict]]:
    """The four heavy tools of NFR-PERF-2, with small parameters (Appendix D4)."""
    return [
        ("find_similar_videos", {"video_ref": video_id, "max_results": 5}),
        ("find_similar_channels", {"channel_ref": PERF_CHANNEL, "max_results": 5}),
        ("recommend_videos", {"max_results": 5}),
        ("plan_playlist", {"request": PLAN_REQUEST}),
    ]


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile; with 3 runs p50 is the median and p95 the slowest."""
    ordered = sorted(values)
    rank = max(1, min(len(ordered), round(pct / 100 * len(ordered) + 0.5)))
    return ordered[rank - 1]


def build_settings(args: argparse.Namespace) -> Settings:
    base = Settings(mode="live", read_only=True)  # .env and YVI_* still apply
    if not base.api_key:
        raise SystemExit("YVI_API_KEY is not set (environment or .env).")
    default_search, default_units = PERF_BUDGET if args.perf else SMOKE_BUDGET
    search = args.budget_search if args.budget_search is not None else default_search
    units = args.budget_units if args.budget_units is not None else default_units
    updates: dict = {"budget_search": search, "budget_units": units}
    if not args.oauth:
        updates["data_dir"] = Path(tempfile.mkdtemp(prefix="yvi-live-"))
    return base.model_copy(update=updates)


class Row:
    def __init__(self, name: str) -> None:
        self.name = name
        self.status = "ok"
        self.times: list[float] = []
        self.units = 0
        self.searches = 0
        self.cache_hit = False


async def _call(client, row: Row, tool_args: dict) -> bool:
    """One timed call, added to ``row``. Returns False on a tool error."""
    started = time.perf_counter()
    result = await client.call_tool(row.name, tool_args)
    elapsed = (time.perf_counter() - started) * 1000
    if result.isError:
        row.status = result.content[0].text.split(":", 1)[0] if result.content else "error"
        return False
    row.times.append(elapsed)
    quota = (result.structuredContent or {}).get("quota") or {}
    row.units += quota.get("units", 0)
    row.searches += quota.get("search_calls", 0)
    row.cache_hit = row.cache_hit or quota.get("cache_hits", 0) > 0
    return True


def clear_cache(settings: Settings) -> int:
    store = CacheStore(settings)
    try:
        return store.clear()
    finally:
        store.close()


async def run_smoke(client, calls: list[tuple[str, dict]], registered: set[str]) -> list[Row]:
    rows = []
    for name, tool_args in calls:
        row = Row(name)
        if name not in registered:
            row.status = "SKIP (not registered)"
        else:
            await _call(client, row, tool_args)
        rows.append(row)
    return rows


async def run_perf(client, settings: Settings, runs: int, registered: set[str]) -> list[Row]:
    rows = {name: Row(name) for name, _ in perf_calls(settings.live_video_id)}
    for _ in range(runs):
        clear_cache(settings)  # cold cache for every run (NFR-PERF-2)
        for name, tool_args in perf_calls(settings.live_video_id):
            row = rows[name]
            if name not in registered:
                row.status = "SKIP (not registered)"
            elif row.status == "ok":
                await _call(client, row, tool_args)
    tail = await run_smoke(client, [("analyse_engagement", {}), ("get_quota_status", {})], registered)
    return [*rows.values(), *tail]


def print_rows(rows: list[Row], perf: bool) -> None:
    if perf:
        print(f"| tool | result | runs | p50 ms | p95 ms | p95 <= {PERF_TARGET_MS} ms | units | searches |")
        print("|---|---|---|---|---|---|---|---|")
        for r in rows:
            p50 = f"{percentile(r.times, 50):.0f}" if r.times else "-"
            p95 = percentile(r.times, 95) if r.times else None
            target = "-" if p95 is None else ("yes" if p95 <= PERF_TARGET_MS else "NO")
            p95_text = "-" if p95 is None else f"{p95:.0f}"
            print(
                f"| {r.name} | {r.status} | {len(r.times)} | {p50} | {p95_text} | {target} "
                f"| {r.units} | {r.searches} |"
            )
    else:
        print("| tool | result | ms | units | searches | cache hit |")
        print("|---|---|---|---|---|---|")
        for r in rows:
            ms = f"{r.times[0]:.0f}" if r.times else "-"
            print(f"| {r.name} | {r.status} | {ms} | {r.units} | {r.searches} | {r.cache_hit} |")


async def run(args: argparse.Namespace) -> int:
    settings = build_settings(args)
    app = create_app(settings)
    async with create_connected_server_and_client_session(app._mcp_server) as client:
        registered = {tool.name for tool in (await client.list_tools()).tools}
        if args.perf:
            rows = await run_perf(client, settings, args.runs, registered)
        else:
            calls = read_calls(settings.live_video_id) + (OAUTH_CALLS if args.oauth else [])
            rows = await run_smoke(client, calls, registered)
    print_rows(rows, args.perf)
    failures = sum(1 for r in rows if r.status != "ok")
    total_units = sum(r.units for r in rows)
    total_search = sum(r.searches for r in rows)
    print(f"\nQuota used this run: {total_search} searches, {total_units} units. Failures: {failures}.")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--oauth", action="store_true", help="add the signed-in tools")
    parser.add_argument(
        "--perf", action="store_true", help="time the 4 heavy tools with a cold cache (needs --oauth)"
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=1,
        help=f"cold runs for --perf; each costs up to {PERF_SEARCHES_PER_RUN} searches (default 1)",
    )
    parser.add_argument("--budget-search", type=int, default=None, help="default 5, or 30 with --perf")
    parser.add_argument("--budget-units", type=int, default=None, help="default 500, or 3000 with --perf")
    args = parser.parse_args(argv)
    if args.perf and not args.oauth:
        parser.error("--perf needs --oauth (recommend_videos uses your sign-in)")
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    return anyio.run(run, args)


if __name__ == "__main__":
    sys.exit(main())
