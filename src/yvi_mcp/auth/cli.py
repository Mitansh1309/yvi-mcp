"""``yvi-mcp auth`` commands: login, status, logout (IR-5, FR-6.1, FR-6.4, FR-6.5)."""

# Owner: PK, Day 4

from __future__ import annotations

import typer

from yvi_mcp.config import Settings
from yvi_mcp.errors import YviError
from yvi_mcp.server.schemas import AuthStatus

app = typer.Typer(help="Sign in to YouTube, check status, sign out.", no_args_is_help=True)

SCOPE_PREFIX = "https://www.googleapis.com/auth/"


def get_manager(settings: Settings):
    """The token manager for this mode (patched in tests)."""
    from yvi_mcp.providers.base import SystemClock
    from yvi_mcp.server.context import build_token_manager

    return build_token_manager(settings, SystemClock())


def check_channel(settings: Settings, manager) -> bool | None:
    """One channels.list mine=true call (1 unit, recorded in the ledger) to learn if a channel exists."""
    from yvi_mcp.server.context import build_context

    ctx = build_context(settings, token_manager=manager)
    return ctx.provider.my_channel() is not None


def purge_user_cache(settings: Settings) -> int:
    """Delete cached per-user responses (FR-6.5, NFR-SEC-6); returns how many were removed."""
    from yvi_mcp.cache.store import CacheStore

    store = CacheStore(settings)
    try:
        return store.purge_user_data()
    finally:
        store.close()


def _fail(err: YviError) -> None:
    typer.echo(str(err), err=True)
    raise typer.Exit(code=1)


def format_status(status: AuthStatus) -> str:
    channel = {True: "yes", False: "no", None: "unknown"}[status.has_channel]
    scopes = ", ".join(s.removeprefix(SCOPE_PREFIX) for s in status.scopes) or "-"
    expiry = f"{status.token_expiry:%Y-%m-%d %H:%M} UTC" if status.token_expiry else "-"
    rows = [
        ("Mode", status.mode),
        ("Signed in", "yes" if status.authorised else "no"),
        ("Scopes", scopes),
        ("YouTube channel", channel if status.authorised else "-"),
        ("Access token expires", expiry),
        ("Token storage", status.storage),
    ]
    return "\n".join(f"{label:<22}{value}" for label, value in rows)


@app.command()
def login(
    write: bool = typer.Option(False, "--write", help="Also allow creating playlists (youtube scope)."),
) -> None:
    """Sign in with Google (read-only scope; --write adds playlist creation)."""
    settings = Settings()
    manager = get_manager(settings)
    if settings.mode == "live":
        typer.echo("Opening your browser for Google sign-in (waiting up to 2 minutes)...")
    try:
        manager.login(write=write)
    except YviError as err:
        _fail(err)
    try:
        manager.set_has_channel(check_channel(settings, manager))
    except YviError as err:
        typer.echo(f"Signed in, but could not check for a YouTube channel: {err}", err=True)
    typer.echo(format_status(manager.status()))


@app.command()
def status() -> None:
    """Show whether you are signed in, with which scopes (never shows tokens)."""
    settings = Settings()
    typer.echo(format_status(get_manager(settings).status()))


@app.command()
def logout() -> None:
    """Revoke the token with Google, delete it locally and purge cached personal data."""
    settings = Settings()
    result = get_manager(settings).logout(purge=lambda: purge_user_cache(settings))
    if not result["had_token"]:
        typer.echo("You were not signed in. Local token storage is clear.")
        return
    revoked = (
        "revoked with Google" if result["revoked"] else "could not reach Google to revoke (it will expire)"
    )
    typer.echo(
        f"Signed out: token {revoked}, deleted locally, {result['purged']} cached personal items purged."
    )
