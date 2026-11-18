"""``yvi-mcp auth`` sub-commands (IR-5). Stub until Day 4."""

# Owner: PK, Day 4

import typer

app = typer.Typer(help="Sign in to YouTube, check status, sign out.", no_args_is_help=True)


def _not_implemented() -> None:
    typer.echo("not implemented yet", err=True)
    raise typer.Exit(code=2)


@app.command()
def login() -> None:
    """Sign in with Google (read-only scope)."""
    _not_implemented()


@app.command()
def status() -> None:
    """Show authorisation status."""
    _not_implemented()


@app.command()
def logout() -> None:
    """Revoke and delete tokens, purge personal cache."""
    _not_implemented()
