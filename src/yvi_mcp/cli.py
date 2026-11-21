"""Root command-line interface (IR-5).

Sub-apps ``auth``, ``cache`` and ``quota`` are owned by PK and filled in on Days 4-5.
The ``serve`` command arrives on Day 2.
"""

# Owner: MS, Day 1

import typer

from yvi_mcp import __version__
from yvi_mcp.auth.cli import app as auth_app
from yvi_mcp.cache.cli import app as cache_app
from yvi_mcp.quota.cli import app as quota_app

app = typer.Typer(
    name="yvi-mcp",
    help="YouTube Video Intelligence MCP server.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(auth_app, name="auth")
app.add_typer(cache_app, name="cache")
app.add_typer(quota_app, name="quota")


@app.command()
def version() -> None:
    """Print the installed version."""
    typer.echo(__version__)


@app.command()
def serve() -> None:
    """Start the MCP server on stdio (used by Claude Desktop, MCP Inspector, Claude Code)."""
    # Imported here so `yvi-mcp version` and the auth/cache/quota commands stay fast.
    from yvi_mcp.config import Settings
    from yvi_mcp.logging_setup import configure_logging
    from yvi_mcp.server.app import create_app

    # IR-19: stdout carries only MCP messages; our JSON logs and FastMCP's go to stderr.
    settings = Settings()
    configure_logging(settings)
    create_app(settings).run(transport="stdio")


if __name__ == "__main__":  # pragma: no cover
    app()
