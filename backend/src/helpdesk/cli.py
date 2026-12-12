"""``helpdesk-admin``: database administration commands."""

import io
import sys
from typing import Annotated

import typer
from sqlalchemy import Engine

from helpdesk.agent.checkpoint import setup_checkpoint_tables
from helpdesk.core import db_admin
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk.models import schema
from helpdesk.seed import DEMO_PASSWORD, populate
from helpdesk.seed.demo import demo_accounts

app = typer.Typer(no_args_is_help=True, help="Helpdesk administration.")

_EmptyOption = Annotated[
    bool, typer.Option("--empty", help="Create the schema only, without sample data")
]


def _confirm(action: str, database: str, yes: bool) -> None:
    if not yes:
        typer.confirm(f"{action} database '{database}'? All its data is lost", abort=True)


def _populate_hook(settings: Settings, database: str, empty: bool) -> schema.PopulateHook:
    """Sample data (unless ``empty``) and the LangGraph checkpoint tables, as the owner role.

    cli is the top module, so it is the one that composes seed and agent.checkpoint.
    """

    def hook(engine: Engine) -> None:
        if not empty:
            counts = populate(
                engine,
                clock=SystemClock(),
                secret=settings.app_secret_key.get_secret_value(),
            )
            typer.echo("seeded: " + ", ".join(f"{n} {kind}" for kind, n in counts.items()))
        setup_checkpoint_tables(settings, database)

    return hook


@app.command("reset-db")
def reset_db(
    database: Annotated[
        str | None, typer.Option(help="Database to rebuild; default DB_NAME from the settings")
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask for confirmation")] = False,
    empty: _EmptyOption = False,
) -> None:
    """Drop and recreate a database: schemas, roles, tables, grants, RLS, checkpoint, data."""
    settings = Settings()  # pyright: ignore[reportCallIssue]
    name = database or settings.db_name
    try:
        db_admin.assert_managed_database(name)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=2) from error
    _confirm("Drop and recreate", name, yes)
    schema.reset_database(settings, name, populate=_populate_hook(settings, name, empty))
    typer.echo(f"database '{name}' recreated")


@app.command("create-template")
def create_template(
    database: Annotated[
        str, typer.Option(help="Template database name")
    ] = db_admin.TEMPLATE_DATABASE,
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask for confirmation")] = False,
    empty: _EmptyOption = False,
) -> None:
    """Build the template database that evaluation runs clone, from scratch."""
    settings = Settings()  # pyright: ignore[reportCallIssue]
    try:
        db_admin.assert_managed_database(database)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=2) from error
    _confirm("Drop and recreate", database, yes)
    schema.create_template(settings, database, populate=_populate_hook(settings, database, empty))
    typer.echo(f"template database '{database}' created")


@app.command("demo-accounts")
def demo_accounts_command() -> None:
    """List the persona accounts with their phone-page tokens (demo mode only)."""
    settings = Settings()  # pyright: ignore[reportCallIssue]
    if not settings.demo_mode:
        typer.echo("demo-accounts needs DEMO_MODE=true: it prints phone-page tokens", err=True)
        raise typer.Exit(code=2)
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # Vietnamese text on legacy consoles
    accounts = demo_accounts(settings.app_secret_key.get_secret_value())
    typer.echo(f"Shared demo password for every account: {DEMO_PASSWORD}\n")
    typer.echo(f"{'code':8} {'username':12} {'role':10} phone-page token")
    for account in accounts:
        typer.echo(
            f"{account.code:8} {account.username:12} {account.role:10} "
            f"{account.phone_token or '(no active device)'}"
        )
        typer.echo(f"         {account.purpose}")
