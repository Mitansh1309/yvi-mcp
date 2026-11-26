"""``yvi-mcp cache`` sub-commands (IR-5, NFR-SEC-6)."""

# Owner: PK, Day 5

from __future__ import annotations

import typer

from yvi_mcp.cache.store import CacheStore
from yvi_mcp.config import Settings

app = typer.Typer(help="Manage the local response cache.", no_args_is_help=True)


@app.command()
def clear(
    user_only: bool = typer.Option(
        False, "--user-only", help="Only delete your personal data (likes, subscriptions, playlists)."
    ),
) -> None:
    """Delete cached responses and print how many were removed."""
    store = CacheStore(Settings())
    try:
        removed = store.purge_user_data() if user_only else store.clear()
    finally:
        store.close()
    kind = "personal " if user_only else ""
    typer.echo(f"Removed {removed} cached {kind}response{'' if removed == 1 else 's'}.")
