"""``yvi-mcp cache`` sub-commands (IR-5). Stub until Day 5."""

# Owner: PK, Day 5

import typer

app = typer.Typer(help="Manage the local response cache.", no_args_is_help=True)


def _not_implemented() -> None:
    typer.echo("not implemented yet", err=True)
    raise typer.Exit(code=2)


@app.command()
def clear() -> None:
    """Delete cached responses."""
    _not_implemented()
