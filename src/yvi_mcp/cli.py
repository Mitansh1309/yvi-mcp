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


if __name__ == "__main__":  # pragma: no cover
    app()
