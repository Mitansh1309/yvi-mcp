"""Manual live smoke run against the real YouTube API (TQ-5, Appendix D4).

Usage:
    uv run python scripts/live_smoke.py            # the 5 read tools of tests/live, 4 searches at most
    uv run python scripts/live_smoke.py --oauth    # also recommend_videos and analyse_engagement (signed in)
    uv run python scripts/live_smoke.py --perf     # each read tool 3 times, prints p50/p95 (Day 10, NFR-PERF)

Reads ``YVI_API_KEY`` from the environment or ``.env``. The run is held to 5 searches and 500 units
(``--budget-search``/``--budget-units`` to change). Without ``--oauth`` it uses a temporary data dir, so
nothing is served from your cache. With ``--oauth`` it uses your normal data dir and sign-in
(``yvi-mcp auth login``). It never writes to YouTube: the server runs read-only.
"""

# Owner: PK, Day 7

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

import anyio
from mcp.shared.memory import create_connected_server_and_client_session

from yvi_mcp.config import Settings
from yvi_mcp.server.app import create_app

PERF_RUNS = 3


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


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile; with 3 runs p50 is the median and p95 the slowest."""
    ordered = sorted(values)
    rank = max(1, min(len(ordered), round(pct / 100 * len(ordered) + 0.5)))
    return ordered[rank - 1]


def build_settings(args: argparse.Namespace) -> Settings:
    base = Settings(mode="live", read_only=True)  # .env and YVI_* still apply
    if not base.api_key:
        raise SystemExit("YVI_API_KEY is not set (environment or .env).")
    updates: dict = {"budget_search": args.budget_search, "budget_units": args.budget_units}
    if not args.oauth:
        updates["data_dir"] = Path(tempfile.mkdtemp(prefix="yvi-live-"))
    return base.model_copy(update=updates)


async def run(args: argparse.Namespace) -> int:
    settings = build_settings(args)
    app = create_app(settings)
    calls = read_calls(settings.live_video_id) + (OAUTH_CALLS if args.oauth else [])
    runs = PERF_RUNS if args.perf else 1
    rows: list[tuple[str, str, list[float], int, int, bool]] = []
    failures = 0
    async with create_connected_server_and_client_session(app._mcp_server) as client:
        registered = {tool.name for tool in (await client.list_tools()).tools}
        for name, tool_args in calls:
            if name not in registered:
                rows.append((name, "SKIP (not registered)", [], 0, 0, False))
                continue
            times: list[float] = []
            units = searches = 0
            cache_hit = False
            status = "ok"
            for _ in range(runs):
                started = time.perf_counter()
                result = await client.call_tool(name, tool_args)
                times.append((time.perf_counter() - started) * 1000)
                if result.isError:
                    status = result.content[0].text.split(":", 1)[0] if result.content else "error"
                    failures += 1
                    break
                quota = (result.structuredContent or {}).get("quota") or {}
                units += quota.get("units", 0)
                searches += quota.get("search_calls", 0)
                cache_hit = cache_hit or quota.get("cache_hits", 0) > 0
            rows.append((name, status, times, units, searches, cache_hit))

    if args.perf:
        print("| tool | result | p50 ms | p95 ms | units | searches | cache hit |")
        print("|---|---|---|---|---|---|---|")
        for name, status, times, units, searches, hit in rows:
            p50 = f"{percentile(times, 50):.0f}" if times else "-"
            p95 = f"{percentile(times, 95):.0f}" if times else "-"
            print(f"| {name} | {status} | {p50} | {p95} | {units} | {searches} | {hit} |")
    else:
        print("| tool | result | ms | units | searches | cache hit |")
        print("|---|---|---|---|---|---|")
        for name, status, times, units, searches, hit in rows:
            ms = f"{times[0]:.0f}" if times else "-"
            print(f"| {name} | {status} | {ms} | {units} | {searches} | {hit} |")
    total_units = sum(r[3] for r in rows)
    total_search = sum(r[4] for r in rows)
    print(f"\nQuota used this run: {total_search} searches, {total_units} units. Failures: {failures}.")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--oauth", action="store_true", help="add the signed-in tools")
    parser.add_argument(
        "--perf", action="store_true", help=f"repeat each tool {PERF_RUNS} times, print p50/p95"
    )
    parser.add_argument("--budget-search", type=int, default=5)
    parser.add_argument("--budget-units", type=int, default=500)
    args = parser.parse_args(argv)
    return anyio.run(run, args)


if __name__ == "__main__":
    sys.exit(main())
