"""``helpdesk-admin``: database administration and the terminal chat."""

import io
import sys
from typing import Annotated

import typer
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from helpdesk.agent.bootstrap import build_configured_run_context, open_configured_runtime
from helpdesk.agent.checkpoint import setup_checkpoint_tables
from helpdesk.agent.console import run_console
from helpdesk.agent.housekeeping import run_ticket_lifecycle
from helpdesk.core import db_admin
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.errors import DomainError
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.core.run_context import build_run_context
from helpdesk.models import schema
from helpdesk.policy.engine import PolicyEngine
from helpdesk.seed import DEMO_PASSWORD, populate
from helpdesk.seed.demo import demo_accounts
from helpdesk.services.knowledge.ingest import (
    IngestReport,
    embed_chunks,
    has_knowledge_sources,
    ingest_knowledge,
)
from helpdesk.services.knowledge.onnx_models import (
    ModelUnavailable,
    cache_dir,
    configured_specs,
    fetch_files,
    load_retrieval_models,
)

app = typer.Typer(no_args_is_help=True, help="Helpdesk administration.")

_EmptyOption = Annotated[
    bool, typer.Option("--empty", help="Create the schema only, without sample data")
]


def _use_utf8_console() -> None:
    """Vietnamese text on legacy Windows consoles."""
    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")


def _confirm(action: str, database: str, yes: bool) -> None:
    if not yes:
        typer.confirm(f"{action} database '{database}'? All its data is lost", abort=True)


def _ingest_documents(
    engine: Engine, settings: Settings, models: RetrievalModels
) -> tuple[IngestReport, int | None]:
    """Make the document tables match ``KNOWLEDGE_DIR``, then embed the chunks that lack a vector
    when an embedder is loaded (None means no embedder); needs the owner role."""
    with Session(engine) as session, session.begin():
        report = ingest_knowledge(session, settings.knowledge_dir, clock=SystemClock())
        embedded = embed_chunks(session, models.embedder) if models.embedder else None
        return report, embedded


def _describe(report: IngestReport, embedded: int | None) -> str:
    text = (
        f"documents: {len(report.created)} created, {len(report.updated)} updated, "
        f"{len(report.unchanged)} unchanged, {len(report.removed)} removed"
    )
    if embedded is not None:
        text += f"; {embedded} chunk(s) embedded"
    return text


def _populate_hook(settings: Settings, database: str, empty: bool) -> schema.PopulateHook:
    """Sample data and documents (unless ``empty``) and the checkpoint tables, as the owner role.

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
            if settings.knowledge_dir.is_dir() and has_knowledge_sources(settings.knowledge_dir):
                models = load_retrieval_models(settings)
                typer.echo(_describe(*_ingest_documents(engine, settings, models)))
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


@app.command("ingest-docs")
def ingest_docs(
    database: Annotated[
        str | None, typer.Option(help="Database to load into; default DB_NAME from the settings")
    ] = None,
) -> None:
    """Load knowledge/ (Markdown, Word, PDF) into the database; skips unchanged, removes deleted."""
    settings = Settings()  # pyright: ignore[reportCallIssue]
    name = database or settings.db_name
    try:
        db_admin.assert_managed_database(name)
        models = load_retrieval_models(settings)
        engine = make_engine(settings, role="owner", database=name)
        try:
            report, embedded = _ingest_documents(engine, settings, models)
        finally:
            engine.dispose()
    except (ValueError, DomainError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=2) from error
    typer.echo(_describe(report, embedded))


@app.command("fetch-models")
def fetch_models(
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask for confirmation")] = False,
) -> None:
    """Download the embedding and reranker models named in the settings into the local cache.

    The only command that fetches models from the network (ADR-019); needs the rag group.
    """
    settings = Settings()  # pyright: ignore[reportCallIssue]
    specs = configured_specs(settings, "hybrid_rerank")
    for spec in specs:
        for file in spec.files:
            typer.echo(
                f"{spec.repo} @ {spec.revision[:7]}: {file.name} ({file.size_bytes / 1e6:.0f} MB)"
            )
    if not yes:
        typer.confirm("Download these files", abort=True)
    try:
        for spec in specs:
            for path in fetch_files(spec, cache_dir(settings)):
                typer.echo(f"ready: {path}")
    except ModelUnavailable as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=2) from error


@app.command("demo-accounts")
def demo_accounts_command() -> None:
    """List the persona accounts with their phone-page tokens (demo mode only)."""
    settings = Settings()  # pyright: ignore[reportCallIssue]
    if not settings.demo_mode:
        typer.echo("demo-accounts needs DEMO_MODE=true: it prints phone-page tokens", err=True)
        raise typer.Exit(code=2)
    _use_utf8_console()
    accounts = demo_accounts(settings.app_secret_key.get_secret_value())
    typer.echo(f"Shared demo password for every account: {DEMO_PASSWORD}\n")
    typer.echo(f"{'code':8} {'username':12} {'role':10} phone-page token")
    for account in accounts:
        typer.echo(
            f"{account.code:8} {account.username:12} {account.role:10} "
            f"{account.phone_token or '(no active device)'}"
        )
        typer.echo(f"         {account.purpose}")


@app.command("close-resolved-tickets")
def close_resolved_tickets_command(
    database: Annotated[
        str | None, typer.Option(help="Database to work on; default DB_NAME from the settings")
    ] = None,
) -> None:
    """Close resolved tickets whose reopen window has ended and resolve the ones that waited too
    long for the requester (FR-TKT-08, SRS A7). Also flags tickets past their deadline
    (FR-TKT-07), expires overdue approvals and replaces approvers who left (FR-APR-04). Exits
    with 1 when something had to be skipped or an approval has no eligible approver."""
    settings = Settings()  # pyright: ignore[reportCallIssue]
    name = database or settings.db_name
    try:
        db_admin.assert_managed_database(name)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=2) from error
    rc = build_run_context(settings, database=name)
    try:
        report = run_ticket_lifecycle(rc, PolicyEngine(rc.clock))
    finally:
        rc.close()
    for kind in ("closed", "resolved", "overdue"):
        numbers = report[kind]
        typer.echo(
            f"{kind} {len(numbers)} ticket(s)" + (": " + ", ".join(numbers) if numbers else "")
        )
    for kind in ("expired", "reassigned"):
        typer.echo(f"{kind} {len(report[kind])} approval(s): {', '.join(report[kind]) or '-'}")
    if report["unrouted"]:
        typer.echo("no eligible approver: " + ", ".join(report["unrouted"]), err=True)
    if report["skipped"]:
        typer.echo("skipped (see the log): " + ", ".join(report["skipped"]), err=True)
    if report["unrouted"] or report["skipped"]:
        raise typer.Exit(code=1)


@app.command("chat")
def chat(
    login: Annotated[
        str | None,
        typer.Option(help="Employee code to log in as (demo mode); empty for anonymous"),
    ] = None,
    phone: Annotated[
        str | None, typer.Option(help="Show the simulated phone of this employee (demo mode)")
    ] = None,
) -> None:
    """Talk to the agent in the terminal. Calls the configured LLM, which costs money."""
    _use_utf8_console()
    rc = build_configured_run_context()
    try:
        with open_configured_runtime(rc) as runtime:
            run_console(runtime, rc, login_code=login, phone_of=phone)
    finally:
        rc.close()
