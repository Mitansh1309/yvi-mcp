"""``yvi-mcp quota`` sub-commands (IR-5). Stub until Day 5."""

# Owner: PK, Day 5

import typer

app = typer.Typer(help="Show YouTube API quota usage.", no_args_is_help=True)


def _not_implemented() -> None:
    typer.echo("not implemented yet", err=True)
    raise typer.Exit(code=2)


@app.command()
def status() -> None:
    """Show used, remaining and reserved quota."""
    _not_implemented()
