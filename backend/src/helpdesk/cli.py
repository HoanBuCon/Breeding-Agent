"""``helpdesk-admin``: database administration, the worker and the terminal chat."""

import io
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated

import typer
from pydantic import ValidationError
from sqlalchemy import Engine
from sqlalchemy.exc import ProgrammingError, SQLAlchemyError
from sqlalchemy.orm import Session

from agent67.checkpoint import setup_checkpoint_tables
from agent67.knowledge.ingest import (
    IngestReport,
    embed_chunks,
    has_knowledge_sources,
    ingest_knowledge,
)
from agent67.knowledge.onnx_models import (
    ModelUnavailable,
    cache_dir,
    configured_specs,
    fetch_files,
    load_retrieval_models,
)
from agent67.models.schema import AGENT_TABLES
from helpdesk import assembly
from helpdesk.chat.console import run_console
from helpdesk.core import db_admin
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import (
    DatabaseRole,
    DatabaseSide,
    IdentityProvider,
    Settings,
    TicketDesk,
)
from helpdesk.core.db import (
    WorkerLock,
    make_engine,
    make_session_factory,
    other_application_sessions,
)
from helpdesk.core.errors import DomainError
from helpdesk.core.integrations import CheckOutcome, CheckResult
from helpdesk.core.logging import configure_logging
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.core.rng import SystemRng
from helpdesk.core.run_context import build_run_context
from helpdesk.integrations import build_directory
from helpdesk.integrations.glpi import GlpiTicketSink
from helpdesk.integrations.keycloak import KeycloakDirectory
from helpdesk.integrations.keycloak_client import KeycloakClient
from helpdesk.integrations.keycloak_permissions import PermissionTargets, verify_permissions
from helpdesk.jobs import run_ticket_lifecycle
from helpdesk.models.schema import CORE_TABLES, read_data_code
from helpdesk.models.upgrade import upgrade_database, upgrade_group
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.preflight import (
    DATABASE_CHECKS,
    NotReadyError,
    check_schema_revision,
    portal_problem,
    require_directory,
    require_ready,
    revision_problem,
)
from helpdesk.seed import DEMO_PASSWORD, populate
from helpdesk.seed.activity import add_activity
from helpdesk.seed.demo import demo_accounts
from helpdesk.services.integration import portal_login
from helpdesk.services.integration.identity_switch import IdentitySwitch, IdentitySwitchReport
from helpdesk.services.integration.switch import DeskSwitch, SwitchReport
from helpdesk.services.people.directory import reference_codes
from helpdesk.services.requests.access import list_group_codes
from helpdesk.worker import (
    Worker,
    WorkerBusyError,
    WorkerLockLostError,
    configured_jobs,
)

app = typer.Typer(no_args_is_help=True, help="Helpdesk administration.")

_EmptyOption = Annotated[
    bool, typer.Option("--empty", help="Create the schema only, without sample data")
]


def _use_utf8_console() -> None:
    """Vietnamese text on legacy Windows consoles."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")


def _load_settings() -> Settings:
    """Exit with 2 and the names of the wrong variables; their values are never printed."""
    try:
        return Settings()  # pyright: ignore[reportCallIssue]
    except ValidationError as error:
        _use_utf8_console()
        typer.echo(f"Cấu hình không hợp lệ: {error}", err=True)
        raise typer.Exit(code=2) from error


def _describe_database_error(error: SQLAlchemyError) -> str:
    # The message of the driver names the server and the role, never the password.
    return f"không dùng được CSDL: {str(getattr(error, 'orig', None) or error).strip()}"


def _confirm(action: str, database: str, yes: bool) -> None:
    if not yes:
        typer.confirm(f"{action} database '{database}'? All its data is lost", abort=True)


def _require_database_passwords(settings: Settings, *roles: DatabaseRole) -> None:
    """Exit with 2 naming the variables an administration command lacks."""
    sides = (DatabaseSide.CORE, DatabaseSide.AGENT) if settings.agent_db_name else ()
    missing = [
        variable
        for side in sides or (DatabaseSide.CORE,)
        for variable in settings.missing_database_passwords(roles, side)
    ]
    if missing:
        _use_utf8_console()
        typer.echo(f"Thiếu biến trong .env: {', '.join(missing)}", err=True)
        raise typer.Exit(code=2)


def _core_database(settings: Settings, database: str | None) -> str:
    """The database a command works on. With two databases the names come from the settings,
    so that Core's cannot be changed without the one of Agent 67."""
    if settings.agent_db_name and database not in (None, settings.db_name):
        _use_utf8_console()
        typer.echo(
            "AGENT_DB_NAME đang đặt: hai CSDL đi cùng nhau, tên lấy từ DB_NAME và AGENT_DB_NAME. "
            "Bỏ --database.",
            err=True,
        )
        raise typer.Exit(code=2)
    return database or settings.db_name


def _ingest_documents(
    core_engine: Engine, agent_engine: Engine, settings: Settings, models: RetrievalModels
) -> tuple[IngestReport, int | None]:
    """Make the document tables match ``KNOWLEDGE_DIR``, then embed the chunks that lack a vector
    when an embedder is loaded (None means no embedder); needs the owner role."""
    with Session(core_engine) as session:
        departments, employees = reference_codes(session)
    with Session(agent_engine) as session, session.begin():
        report = ingest_knowledge(
            session,
            settings.knowledge_dir,
            clock=SystemClock(),
            department_codes=departments,
            employee_codes=employees,
        )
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


def _populate_hook(
    settings: Settings, database: str, empty: bool
) -> Callable[[Engine, Engine], None]:
    """Sample data and documents (unless ``empty``) and the checkpoint tables, as the owner
    roles. ``database`` is Core's; the checkpoint tables go where Agent 67's tables are.

    cli is the top module, so it is the one that composes seed and agent.checkpoint.
    """

    def hook(core_engine: Engine, agent_engine: Engine) -> None:
        if not empty:
            counts = populate(
                core_engine,
                clock=SystemClock(),
                secret=settings.app_secret_key.get_secret_value(),
            )
            typer.echo("seeded: " + ", ".join(f"{n} {kind}" for kind, n in counts.items()))
            if settings.knowledge_dir.is_dir() and has_knowledge_sources(settings.knowledge_dir):
                models = load_retrieval_models(settings)
                report = _ingest_documents(core_engine, agent_engine, settings, models)
                typer.echo(_describe(*report))
        setup_checkpoint_tables(settings, settings.agent_db_name or database)

    return hook


def _require_managed(database: str) -> None:
    """Exit with 2 for a database this project does not own."""
    try:
        db_admin.assert_managed_database(database)
    except ValueError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=2) from error


@app.command("reset-db")
def reset_db(
    database: Annotated[
        str | None, typer.Option(help="Database to rebuild; default DB_NAME from the settings")
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask for confirmation")] = False,
    empty: _EmptyOption = False,
) -> None:
    """Drop and recreate a database: schemas, roles, tables, grants, RLS, checkpoint, data.
    With AGENT_DB_NAME set, both databases are recreated."""
    settings = _load_settings()
    name = _core_database(settings, database)
    names = [name, settings.agent_db_name] if settings.agent_db_name else [name]
    for each in names:
        _require_managed(each)
    _require_database_passwords(settings, "admin", "owner", "app")
    for each in names:
        _confirm("Drop and recreate", each, yes)
    assembly.reset_databases(settings, name, populate=_populate_hook(settings, name, empty))
    for each in names:
        typer.echo(f"database '{each}' recreated")


@app.command("create-template")
def create_template(
    database: Annotated[
        str, typer.Option(help="Template database name")
    ] = db_admin.TEMPLATE_DATABASE,
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask for confirmation")] = False,
    empty: _EmptyOption = False,
) -> None:
    """Build the template database that evaluation runs clone, from scratch."""
    # Evaluation runs keep everything in one database, whatever AGENT_DB_NAME says.
    settings = _load_settings().model_copy(update={"agent_db_name": ""})
    _require_managed(database)
    _require_database_passwords(settings, "admin", "owner", "app")
    _confirm("Drop and recreate", database, yes)
    assembly.create_template(settings, database, populate=_populate_hook(settings, database, empty))
    typer.echo(f"template database '{database}' created")


def _is_finished(settings: Settings, database: str) -> bool:
    """Whether the database was built to the end: its code is written last."""
    if not db_admin.database_exists(settings, database):
        return False
    engine = make_engine(settings, role="owner", database=database)
    try:
        return read_data_code(engine) is not None
    except ProgrammingError:  # stopped before the tables were there
        return False
    finally:
        engine.dispose()


@app.command("create-demo")
def create_demo(
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask for confirmation")] = False,
    if_missing: Annotated[
        bool, typer.Option("--if-missing", help="Keep a database that is already there")
    ] = False,
) -> None:
    """Build ``helpdesk_demo``, a database to try the system by hand: the sample people and
    documents, and two weeks of tickets and approvals. The database in DB_NAME is not touched."""
    database = db_admin.DEMO_DATABASE
    settings = _load_settings().model_copy(update={"agent_db_name": "", "db_name": database})
    _require_database_passwords(settings, "admin", "owner", "app")
    finished = _is_finished(settings, database)
    if finished and if_missing:
        typer.echo(f"database '{database}' already exists, kept as it is")
        return
    if finished:
        _confirm("Drop and recreate", database, yes)
    base = _populate_hook(settings, database, empty=False)

    def fill(core_engine: Engine, agent_engine: Engine) -> None:
        base(core_engine, agent_engine)
        secret = settings.app_secret_key.get_secret_value()
        counts = add_activity(core_engine, clock=SystemClock(), secret=secret)
        typer.echo("tickets: " + ", ".join(f"{n} {status}" for status, n in counts.items()))

    assembly.reset_databases(settings, database, populate=fill)
    typer.echo(f"database '{database}' created")


@app.command("upgrade-db")
def upgrade_db(
    database: Annotated[
        str | None, typer.Option(help="Database to upgrade; default DB_NAME from the settings")
    ] = None,
) -> None:
    """Bring the schema of a database to this version and keep its data (FR-PLT-01). With
    AGENT_DB_NAME set, both databases are upgraded."""
    settings = _load_settings()
    name = _core_database(settings, database)
    _require_managed(name)
    _require_database_passwords(settings, "owner")
    _use_utf8_console()
    apart = settings.agent_db_name
    try:
        result = upgrade_database(settings, name, CORE_TABLES, [] if apart else [AGENT_TABLES])
        if apart:
            upgrade_group(settings, apart, AGENT_TABLES, DatabaseSide.AGENT)
    except DomainError as error:
        typer.echo(error.message, err=True)
        raise typer.Exit(code=1) from error
    except SQLAlchemyError as error:
        typer.echo(_describe_database_error(error), err=True)
        raise typer.Exit(code=1) from error
    if result.previous == result.current:
        typer.echo(f"database '{name}' is already at revision {result.current}")
    else:
        before = result.previous or "v0.3.0"
        typer.echo(f"database '{name}' upgraded from {before} to revision {result.current}")
    if apart:
        typer.echo(f"database '{apart}' of Agent 67 is at revision {AGENT_TABLES.head_revision()}")


_CHECK_LABELS = {
    CheckOutcome.OK: "đạt   ",
    CheckOutcome.FAILED: "hỏng  ",
    CheckOutcome.WARNING: "cảnh báo  ",
    CheckOutcome.UNVERIFIED: "chưa kiểm  ",
}


def _check_agent_schema(settings: Settings) -> CheckResult:
    """The schema of Agent 67's own database, when this process may read it."""
    item = "schema của Agent 67"
    if settings.missing_database_passwords(("app",), DatabaseSide.AGENT):
        return CheckResult(item, CheckOutcome.UNVERIFIED, "không có AGENT_DB_APP_PASSWORD")
    engine = make_engine(settings, side=DatabaseSide.AGENT)
    try:
        with engine.connect() as connection:
            problem = revision_problem(connection, AGENT_TABLES)
    except SQLAlchemyError as error:
        problem = _describe_database_error(error)
    finally:
        engine.dispose()
    return CheckResult(item, CheckOutcome.OK if problem is None else CheckOutcome.FAILED, problem)


@app.command("integration-check")
def integration_check() -> None:
    """Report whether the settings and the database allow the system to start; changes nothing.
    Exits with 1 when an item fails (FR-PLT-04)."""
    _use_utf8_console()
    failed = False

    def show(result: CheckResult) -> None:
        nonlocal failed
        failed = failed or result.outcome is CheckOutcome.FAILED
        detail = f": {result.detail}" if result.detail else ""
        typer.echo(f"{_CHECK_LABELS[result.outcome]}{result.item}{detail}")

    def report(item: str, problem: str | None) -> None:
        outcome = CheckOutcome.OK if problem is None else CheckOutcome.FAILED
        show(CheckResult(item, outcome, problem))

    try:
        settings = Settings()  # pyright: ignore[reportCallIssue]
    except ValidationError as error:
        report("cấu hình", str(error))
        raise typer.Exit(code=1) from error
    report("cấu hình", None)

    engine = make_engine(settings)
    try:
        with engine.connect() as connection:
            report("kết nối CSDL", None)
            for item, check in DATABASE_CHECKS:
                problem = check(connection, settings)
                if item == "schema" and problem is None and not settings.agent_db_name:
                    problem = revision_problem(connection, AGENT_TABLES)
                report(item, problem)
                if problem:
                    # The later checks read what this one found missing.
                    break
    except SQLAlchemyError as error:
        report("kết nối CSDL", _describe_database_error(error))
    finally:
        engine.dispose()
    if settings.agent_db_name:
        show(_check_agent_schema(settings))
    if settings.ticket_desk is TicketDesk.GLPI:
        sink = GlpiTicketSink(settings)
        try:
            for result in sink.diagnose():
                show(result)
        finally:
            sink.close()
    if settings.identity_provider is IdentityProvider.KEYCLOAK:
        directory = KeycloakDirectory(settings)
        try:
            for result in directory.diagnose():
                show(result)
        finally:
            directory.close()
    if problem := portal_problem(settings):
        show(CheckResult("cổng web", CheckOutcome.WARNING, problem))
    if failed:
        raise typer.Exit(code=1)


@app.command("verify-keycloak-permissions")
def verify_keycloak_permissions(
    user: Annotated[str, typer.Option("--user", help="Username of a test user in agent67-managed")],
    privileged_id: Annotated[
        str, typer.Option("--privileged-id", help="Keycloak id of a test user in privileged")
    ],
    privileged_group: Annotated[
        str,
        typer.Option("--privileged-group", help="Business group the privileged user is already in"),
    ],
    managed_group_id: Annotated[
        str | None, typer.Option(help="Keycloak id of the group agent67-managed")
    ] = None,
    privileged_group_id: Annotated[
        str | None, typer.Option(help="Keycloak id of the group privileged")
    ] = None,
) -> None:
    """Try what the recovery service account can and cannot do on the running Keycloak, that the
    lifecycle account is refused privileged users, and that the read-only account sees them and
    changes nothing. Changes no password and no membership; ends the sessions and lock counters
    of the named test users. Run after installing and after every Keycloak upgrade; exits with 1
    when a check fails."""
    settings = _load_settings()
    _use_utf8_console()
    if settings.identity_provider is not IdentityProvider.KEYCLOAK:
        typer.echo("Lệnh này cần IDENTITY_PROVIDER=keycloak", err=True)
        raise typer.Exit(code=2)
    engine = make_engine(settings)
    clients = [
        KeycloakClient(settings, account=account)
        for account in ("recovery", "lifecycle", "readonly")
    ]
    try:
        with make_session_factory(engine)() as session:
            codes = list_group_codes(session)
        targets = PermissionTargets(
            user, privileged_id, privileged_group, managed_group_id, privileged_group_id
        )
        recovery, lifecycle, readonly = clients
        results = verify_permissions(
            recovery, targets, codes, lifecycle=lifecycle, readonly=readonly
        )
    except SQLAlchemyError as error:
        typer.echo(_describe_database_error(error), err=True)
        raise typer.Exit(code=1) from error
    finally:
        for client in clients:
            client.close()
        engine.dispose()
    for result in results:
        detail = f": {result.detail}" if result.detail else ""
        typer.echo(f"{_CHECK_LABELS[result.outcome]}{result.item}{detail}")
    failures = sum(result.outcome is CheckOutcome.FAILED for result in results)
    typer.echo(f"{len(results)} phép thử, {failures} phép hỏng")
    if failures:
        raise typer.Exit(code=1)


@app.command("run-worker")
def run_worker(
    once: Annotated[bool, typer.Option("--once", help="Run one cycle and exit")] = False,
) -> None:
    """Run the background worker until Ctrl+C. A second worker waits for the first to stop."""
    settings = _load_settings()
    _use_utf8_console()
    configure_logging()
    engine = make_engine(settings)
    jobs = configured_jobs(
        settings,
        make_session_factory(engine),
        SystemClock(),
        directory=build_directory(settings),
    )
    worker = Worker(engine, jobs, check_ready=lambda: require_ready(engine, settings))
    try:
        if once:
            failed = worker.run_once()
            if failed:
                typer.echo("việc bị lỗi (xem log): " + ", ".join(failed), err=True)
                raise typer.Exit(code=1)
        else:
            worker.run_forever()
    except DomainError as error:
        typer.echo(error.message, err=True)
        raise typer.Exit(code=1) from error
    except SQLAlchemyError as error:
        typer.echo(_describe_database_error(error), err=True)
        raise typer.Exit(code=1) from error
    except KeyboardInterrupt:
        typer.echo("worker đã dừng")
    finally:
        engine.dispose()


@app.command("switch-desk")
def switch_desk(
    to: Annotated[TicketDesk, typer.Option("--to", help="Where IT works on tickets from now on")],
    include_closed: Annotated[
        bool, typer.Option("--include-closed", help="Also copy tickets that already ended")
    ] = False,
    accept_conflicts: Annotated[
        bool,
        typer.Option(
            "--accept-conflicts",
            help="Switch although some tickets are held as conflicts; they stay as they are",
        ),
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", help="The API is stopped; do not ask")] = False,
) -> None:
    """Move the ticket desk, copying and comparing the tickets first (FR-INT-14). The API and the
    worker must be stopped. Nothing is recorded when a ticket differs."""
    settings = _load_settings()
    _use_utf8_console()
    configure_logging()
    if missing := settings.missing_glpi_settings():
        typer.echo(f"Thiếu biến trong .env: {', '.join(missing)}", err=True)
        raise typer.Exit(code=2)
    sink = GlpiTicketSink(settings)
    try:
        with _exclusive_use(settings, yes) as (engine, owner_engine, ensure_lock):
            if to is TicketDesk.GLPI:
                failed = [r for r in sink.diagnose() if r.outcome is CheckOutcome.FAILED]
                if failed:
                    problems = "; ".join(f"{r.item}: {r.detail}" for r in failed)
                    raise DomainError("external_not_ready", f"GLPI chưa dùng được. {problems}")
            report = DeskSwitch(
                make_session_factory(engine),
                make_session_factory(owner_engine),
                SystemClock(),
                sink,
                PolicyEngine(SystemClock()),
                ensure_lock,
                policy_mode=settings.policy_mode,
            ).run(to, include_closed=include_closed, accept_conflicts=accept_conflicts)
    except DomainError as error:
        typer.echo(error.message, err=True)
        raise typer.Exit(code=1) from error
    except SQLAlchemyError as error:
        typer.echo(_describe_database_error(error), err=True)
        raise typer.Exit(code=1) from error
    finally:
        sink.close()
    _show_switch(to, report)


@contextmanager
def _exclusive_use(
    settings: Settings, yes: bool
) -> Iterator[tuple[Engine, Engine, Callable[[], None]]]:
    """What a switch of systems needs: the application and owner engines, the worker lock (and
    the function that raises when it is lost), and no other application process."""
    engine = make_engine(settings)
    owner_engine = make_engine(settings, role="owner")
    lock = WorkerLock(engine)

    def ensure_lock() -> None:
        if not lock.is_held():
            raise WorkerLockLostError

    try:
        with engine.connect() as connection:
            if problem := check_schema_revision(connection, settings):
                raise NotReadyError(problem)
        if not lock.try_acquire():
            raise WorkerBusyError
        with owner_engine.connect() as connection:
            if other_application_sessions(connection, db_admin.APP_ROLE):
                raise DomainError(
                    "application_running",
                    "Còn tiến trình đang kết nối CSDL bằng tài khoản ứng dụng. Dừng API rồi chạy "
                    "lại.",
                )
        if not yes:
            typer.confirm(
                "Lệnh không tự biết chắc API đã dừng. API (và mọi worker) đã dừng hẳn?", abort=True
            )
        yield engine, owner_engine, ensure_lock
    finally:
        lock.release()
        engine.dispose()
        owner_engine.dispose()


def _show_switch(to: TicketDesk, report: SwitchReport) -> None:
    typer.echo(f"đã đối chiếu {report.compared} ticket, không đẩy {report.skipped} ticket đã đóng")
    for difference in report.accepted:
        typer.echo(f"giữ nguyên {difference.ticket_number}: {difference.reason}")
    if report.differences:
        for difference in report.differences:
            typer.echo(f"lệch {difference.ticket_number}: {difference.reason}", err=True)
        typer.echo("Chưa chuyển: nơi xử lý ticket vẫn như cũ.", err=True)
        raise typer.Exit(code=1)
    if not report.changed:
        typer.echo(f"CSDL đang dùng TICKET_DESK={to}, không cần chuyển")
        return
    typer.echo(f"đã chuyển. Đặt TICKET_DESK={to} trong .env rồi khởi động API và worker")


@app.command("switch-identity")
def switch_identity(
    to: Annotated[
        IdentityProvider, typer.Option("--to", help="Where the accounts are kept from now on")
    ],
    demo_password: Annotated[
        bool,
        typer.Option(
            "--demo-password",
            help="Demo data only: everybody gets the shared demo password instead of a "
            "temporary one",
        ),
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", help="The API is stopped; do not ask")] = False,
) -> None:
    """Move the accounts, loading or reading people and groups and comparing them first
    (FR-IDP-13). The API and the worker must be stopped. Nothing is recorded when a person
    differs. Everybody gets a new password."""
    settings = _load_settings()
    _use_utf8_console()
    configure_logging()
    if missing := settings.missing_keycloak_settings():
        typer.echo(f"Thiếu biến trong .env: {', '.join(missing)}", err=True)
        raise typer.Exit(code=2)
    if demo_password and not settings.demo_mode:
        typer.echo("--demo-password chỉ dùng được khi DEMO_MODE bật", err=True)
        raise typer.Exit(code=2)
    directory = KeycloakDirectory(settings)
    try:
        with _exclusive_use(settings, yes) as (engine, owner_engine, ensure_lock):
            report = IdentitySwitch(
                make_session_factory(engine),
                make_session_factory(owner_engine),
                SystemClock(),
                SystemRng(),
                directory,
                PolicyEngine(SystemClock()),
                ensure_lock,
                policy_mode=settings.policy_mode,
                demo_password=DEMO_PASSWORD if demo_password else None,
            ).run(to)
    except DomainError as error:
        typer.echo(error.message, err=True)
        raise typer.Exit(code=1) from error
    except SQLAlchemyError as error:
        typer.echo(_describe_database_error(error), err=True)
        raise typer.Exit(code=1) from error
    finally:
        directory.close()
    _show_identity_switch(to, report)


def _show_identity_switch(to: IdentityProvider, report: IdentitySwitchReport) -> None:
    if report.privileged:
        typer.echo(
            "tài khoản đặc quyền chỉ đối chiếu, mật khẩu do quản trị đặt tay ở hệ thống tài "
            "khoản: " + ", ".join(report.privileged)
        )
    for difference in report.differences:
        typer.echo(f"lệch {difference.who}: {difference.reason}", err=True)
    if not report.changed:
        if report.differences:
            typer.echo("Chưa chuyển: nơi giữ tài khoản vẫn như cũ.", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"CSDL đang dùng IDENTITY_PROVIDER={to}, không cần chuyển")
        return
    typer.echo(f"đã đối chiếu {report.compared} tài khoản")
    if report.without_password:
        typer.echo(
            "chưa có thiết bị nhận mật khẩu nên chưa đăng nhập được: "
            + ", ".join(report.without_password)
        )
    typer.echo(f"đã chuyển. Đặt IDENTITY_PROVIDER={to} trong .env rồi khởi động API và worker")


@app.command("unlink-identity")
def unlink_identity(
    employee_code: Annotated[str, typer.Argument(help="Employee code, for example NV0001")],
    yes: Annotated[bool, typer.Option("--yes", help="Do not ask for confirmation")] = False,
) -> None:
    """Forget which account of the external system is this employee's, after it was deleted and
    made anew there (FR-IDP-08). The next sign-in ties one again."""
    settings = _load_settings()
    _use_utf8_console()
    configure_logging()
    if not yes:
        typer.confirm(f"Gỡ liên kết tài khoản bên ngoài của {employee_code}?", abort=True)
    engine = make_engine(settings)
    try:
        with make_session_factory(engine)() as session:
            result = portal_login.unlink(
                session,
                ActionContext(channel="system", policy_mode=settings.policy_mode),
                employee_code,
                policy=PolicyEngine(SystemClock()),
                clock=SystemClock(),
            )
            session.commit()
    except DomainError as error:
        typer.echo(error.message, err=True)
        raise typer.Exit(code=1) from error
    except SQLAlchemyError as error:
        typer.echo(_describe_database_error(error), err=True)
        raise typer.Exit(code=1) from error
    finally:
        engine.dispose()
    if result.decision.outcome != "allow":
        typer.echo(result.decision.user_hint, err=True)
        raise typer.Exit(code=1)
    typer.echo("đã gỡ liên kết; phiên cổng đang mở, nếu có, không bị ngắt bởi lệnh này")


@app.command("ingest-docs")
def ingest_docs(
    database: Annotated[
        str | None, typer.Option(help="Database to load into; default DB_NAME from the settings")
    ] = None,
) -> None:
    """Load knowledge/ (Markdown, Word, PDF) into the database; skips unchanged, removes deleted."""
    settings = _load_settings()
    name = _core_database(settings, database)
    _require_database_passwords(settings, "owner")
    try:
        db_admin.assert_managed_database(name)
        models = load_retrieval_models(settings)
        engine = make_engine(settings, role="owner", database=name)
        agent_engine = make_engine(
            settings,
            role="owner",
            database=settings.agent_db_name or name,
            side=DatabaseSide.AGENT,
        )
        try:
            report, embedded = _ingest_documents(engine, agent_engine, settings, models)
        finally:
            engine.dispose()
            agent_engine.dispose()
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
    settings = _load_settings()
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
    settings = _load_settings()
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


@app.command("close-resolved-tickets", hidden=True)  # the name before 0.3
@app.command("run-housekeeping")
def run_housekeeping_command(
    database: Annotated[
        str | None, typer.Option(help="Database to work on; default DB_NAME from the settings")
    ] = None,
) -> None:
    """Close resolved tickets whose reopen window has ended and resolve the ones that waited too
    long for the requester (FR-TKT-08, SRS A7). Also flags tickets past their deadline
    (FR-TKT-07), expires overdue approvals and replaces approvers who left (FR-APR-04), and
    removes access that ran out (FR-ACCESS-05). Exits
    with 1 when something had to be skipped or an approval has no eligible approver."""
    settings = _load_settings()
    name = database or settings.db_name
    _require_managed(name)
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
    typer.echo(f"removed expired access: {', '.join(report['access_revoked']) or '-'}")
    if report["access_overdue"]:
        overdue_access = ", ".join(report["access_overdue"])
        typer.echo(f"expired access the worker still has to remove: {overdue_access}", err=True)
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
    settings = _load_settings()
    if settings.agent_base_url:
        # The other service would call back the API server, which did not open the turn.
        typer.echo("Chat trên terminal chỉ chạy khi AGENT_BASE_URL để trống.", err=True)
        raise typer.Exit(code=2)
    directory = build_directory(settings)
    try:
        require_directory(settings, directory is not None)
    except DomainError as error:
        typer.echo(error.message, err=True)
        raise typer.Exit(code=1) from error
    rc = build_run_context(settings, directory=directory)
    try:
        try:
            require_ready(rc.engine, rc.settings)
            with assembly.open_chat(rc) as service:
                run_console(service, rc, login_code=login, phone_of=phone)
        except NotReadyError as error:
            typer.echo(error.message, err=True)
            raise typer.Exit(code=1) from error
    finally:
        rc.close()
