"""``yvi-mcp quota`` sub-commands (IR-5, FR-7.6)."""

# Owner: PK, Day 5

from __future__ import annotations

import typer

from yvi_mcp.config import Settings

app = typer.Typer(help="Show YouTube API quota usage.", no_args_is_help=True)


@app.command()
def status() -> None:
    """Show used, remaining and reserved quota (the same table as the get_quota_status tool)."""
    from yvi_mcp.server.context import build_context
    from yvi_mcp.server.formatting import quota_summary
    from yvi_mcp.services.quota_status import get_quota_status

    ctx = build_context(Settings())  # reading the ledger makes no API call
    try:
        typer.echo(quota_summary(get_quota_status(ctx)))
    finally:
        ctx.ledger.close()
