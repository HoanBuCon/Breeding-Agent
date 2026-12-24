"""FR-PLT-01, 03, 04: nothing starts on an outdated schema or on another combination of systems."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi import FastAPI
from psycopg import sql
from sqlalchemy import Engine, text
from typer.testing import CliRunner

from helpdesk import cli, server
from helpdesk.agent.bootstrap import build_configured_run_context
from helpdesk.api import app as api_app
from helpdesk.api.config import ApiSettings
from helpdesk.core import db_admin
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import IdentityProvider, Settings
from helpdesk.core.db import WorkerLock, make_engine, make_session_factory
from helpdesk.core.run_context import build_run_context
from helpdesk.integrations.keycloak import KeycloakDirectory
from helpdesk.models import schema
from helpdesk.models.upgrade import head_revision
from helpdesk.preflight import NotReadyError, require_ready
from helpdesk.services.integration.cycle import JOB_NAME
from helpdesk.worker import Worker, configured_jobs

pytestmark = pytest.mark.db

RESTORE = (
    "UPDATE integration_state SET ticket_desk = 'core', identity_provider = 'simulated'",
    "INSERT INTO integration_state DEFAULT VALUES ON CONFLICT DO NOTHING",
    "DELETE FROM alembic_version",
)
BROKEN = {
    "outdated": ("UPDATE alembic_version SET version_num = '0001'", "upgrade-db"),
    "unversioned": ("DELETE FROM alembic_version", "upgrade-db"),
    "newer": ("UPDATE alembic_version SET version_num = '9999'", "9999"),
    "no_state": ("DELETE FROM integration_state", "integration_state"),
    "desk": ("UPDATE integration_state SET ticket_desk = 'glpi'", "switch-desk"),
    "identity": (
        "UPDATE integration_state SET identity_provider = 'keycloak'",
        "switch-identity",
    ),
}


@pytest.fixture(scope="module")
def database(settings: Settings, test_database: str) -> Iterator[str]:
    name = f"{test_database}_preflight"
    schema.reset_database(settings, name)
    yield name
    with db_admin.connect(settings, "admin", "postgres") as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


GLPI_ENVIRONMENT = {
    "TICKET_DESK": "glpi",
    "GLPI_BASE_URL": "http://127.0.0.1:1",
    "GLPI_CLIENT_ID": "client",
    "GLPI_CLIENT_SECRET": "secret",
    "GLPI_USERNAME": "svc",
    "GLPI_PASSWORD": "password",
}


def _run(engine: Engine, *statements: str) -> None:
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


@pytest.fixture
def owner(settings: Settings, database: str) -> Iterator[Engine]:
    engine = make_engine(settings, role="owner", database=database)
    yield engine
    _run(engine, *RESTORE)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO alembic_version VALUES (:head)"), {"head": head_revision()})
    engine.dispose()


@pytest.fixture
def app_side(settings: Settings, database: str) -> Iterator[Engine]:
    engine = make_engine(settings, role="app", database=database)
    yield engine
    engine.dispose()


@pytest.fixture
def cli_database(database: str, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("DB_NAME", database)
    # The real one would replace the log handlers of the test process.
    monkeypatch.setattr(cli, "configure_logging", lambda: None)
    return database


def test_a_new_database_is_ready(settings: Settings, app_side: Engine) -> None:
    require_ready(app_side, settings)


@pytest.mark.parametrize("case", BROKEN)
def test_what_is_wrong_is_named(
    settings: Settings, owner: Engine, app_side: Engine, case: str
) -> None:
    statement, expected = BROKEN[case]
    _run(owner, statement)

    with pytest.raises(NotReadyError, match=expected):
        require_ready(app_side, settings)


def test_a_mismatch_names_the_way_to_switch(
    settings: Settings, owner: Engine, app_side: Engine
) -> None:
    _run(owner, BROKEN["desk"][0], BROKEN["identity"][0])

    with pytest.raises(NotReadyError) as caught:
        require_ready(app_side, settings)

    message = caught.value.message
    assert "TICKET_DESK=glpi nhưng cấu hình là core" in message
    assert "IDENTITY_PROVIDER=keycloak nhưng cấu hình là simulated" in message
    assert "helpdesk-admin switch-desk --to core" in message
    assert "helpdesk-admin switch-identity --to simulated" in message
    assert settings.db_app_password.get_secret_value() not in message


def test_the_api_does_not_start_on_the_wrong_database(
    settings: Settings, database: str, owner: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(owner, BROKEN["desk"][0])
    rc = build_run_context(settings, database=database)
    opened: list[object] = []

    @contextmanager
    def runtime(_rc):
        opened.append(_rc)
        yield

    monkeypatch.setattr(api_app, "configure_logging", lambda: None)
    monkeypatch.setattr(api_app, "build_configured_run_context", lambda: rc)
    monkeypatch.setattr(api_app, "open_configured_runtime", runtime)

    async def start() -> None:
        async with api_app._production_core_lifespan(ApiSettings())(FastAPI()):
            pass

    with pytest.raises(NotReadyError, match="switch-desk"):
        asyncio.run(start())
    assert opened == []


def test_the_api_does_not_start_while_the_portal_cannot_sign_in(
    settings: Settings, database: str, owner: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(owner, BROKEN["identity"][0])
    keycloak = settings.model_copy(update={"identity_provider": IdentityProvider.KEYCLOAK})
    rc = build_run_context(keycloak, database=database)

    monkeypatch.setattr(api_app, "configure_logging", lambda: None)
    monkeypatch.setattr(api_app, "build_configured_run_context", lambda: rc)
    monkeypatch.setattr(
        api_app, "open_configured_runtime", lambda _rc: pytest.fail("the runtime was opened")
    )

    async def start() -> None:
        async with api_app._production_core_lifespan(ApiSettings())(FastAPI()):
            pass

    with pytest.raises(NotReadyError, match="PORTAL_PUBLIC_URL"):
        asyncio.run(start())


def test_the_chat_does_not_start_on_the_wrong_database(
    cli_database: str, owner: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(owner, BROKEN["outdated"][0])
    monkeypatch.setattr(
        cli, "open_configured_runtime", lambda _rc: pytest.fail("the runtime was opened")
    )

    result = CliRunner().invoke(cli.app, ["chat"])

    assert result.exit_code == 1
    assert "upgrade-db" in result.output


def test_integration_check_passes_and_changes_nothing(cli_database: str, owner: Engine) -> None:
    version = "SELECT xmin::text FROM integration_state"
    with owner.connect() as conn:
        before = conn.execute(text(version)).scalar_one()

    result = CliRunner().invoke(cli.app, ["integration-check"])

    assert result.exit_code == 0, result.output
    assert result.output.count("đạt") == 4
    assert "hỏng" not in result.output
    with owner.connect() as conn:
        assert conn.execute(text(version)).scalar_one() == before


@pytest.mark.parametrize(
    ("case", "failing_item", "passed"),
    [("outdated", "schema", 2), ("desk", "trạng thái tích hợp", 3)],
)
def test_integration_check_names_the_failing_item(
    cli_database: str, owner: Engine, case: str, failing_item: str, passed: int
) -> None:
    _run(owner, BROKEN[case][0])

    result = CliRunner().invoke(cli.app, ["integration-check"])

    assert result.exit_code == 1
    assert f"hỏng  {failing_item}: " in result.output
    assert result.output.count("đạt ") == passed


def test_integration_check_reports_an_unreachable_database(
    cli_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DB_PORT", "1")
    monkeypatch.setenv("DB_APP_PASSWORD", "canary-app-password")

    result = CliRunner().invoke(cli.app, ["integration-check"])

    assert result.exit_code == 1
    assert "hỏng  kết nối CSDL" in result.output
    assert "canary" not in result.output


def test_integration_check_asks_the_selected_ticket_desk_and_fails_when_it_is_down(
    cli_database: str, owner: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(owner, "UPDATE integration_state SET ticket_desk = 'glpi'")
    for name, value in {**GLPI_ENVIRONMENT, "GLPI_PASSWORD": "canary-glpi-password"}.items():
        monkeypatch.setenv(name, value)

    result = CliRunner().invoke(cli.app, ["integration-check"])

    assert result.exit_code == 1
    assert "hỏng  kết nối GLPI: " in result.output
    assert result.output.count("đạt ") == 4
    assert "canary" not in result.output


def test_the_worker_has_the_push_job_only_when_glpi_is_the_ticket_desk(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, app_side: Engine
) -> None:
    factory = make_session_factory(app_side)
    assert not configured_jobs(settings, factory, SystemClock())
    for name, value in GLPI_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)

    jobs = configured_jobs(Settings(), factory, SystemClock())  # pyright: ignore[reportCallIssue]

    assert [job.name for job in jobs] == [JOB_NAME]


@pytest.mark.parametrize(
    ("command", "exit_code"), [("integration-check", 1), ("run-worker", 2), ("upgrade-db", 2)]
)
def test_commands_name_missing_settings_without_values(
    cli_database: str, monkeypatch: pytest.MonkeyPatch, command: str, exit_code: int
) -> None:
    monkeypatch.setenv("TICKET_DESK", "glpi")
    for name in ("GLPI_BASE_URL", "GLPI_CLIENT_ID", "GLPI_CLIENT_SECRET", "GLPI_USERNAME"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("GLPI_PASSWORD", "canary-glpi-password")

    result = CliRunner().invoke(cli.app, [command])

    assert result.exit_code == exit_code
    assert "GLPI_CLIENT_SECRET" in result.output
    assert "canary" not in result.output


def test_run_worker_once_works_on_a_ready_database(cli_database: str) -> None:
    result = CliRunner().invoke(cli.app, ["run-worker", "--once"])

    assert result.exit_code == 0, result.output


def test_run_worker_once_leaves_when_another_worker_runs(
    cli_database: str, app_side: Engine
) -> None:
    holder = WorkerLock(app_side)
    assert holder.try_acquire()
    try:
        result = CliRunner().invoke(cli.app, ["run-worker", "--once"])
    finally:
        holder.release()

    assert result.exit_code == 1
    assert "worker khác" in result.output


@pytest.mark.parametrize("arguments", [["run-worker"], ["run-worker", "--once"]])
def test_run_worker_refuses_the_wrong_database(
    cli_database: str, owner: Engine, arguments: list[str]
) -> None:
    _run(owner, BROKEN["identity"][0])

    result = CliRunner().invoke(cli.app, arguments)

    assert result.exit_code == 1
    assert "switch-identity" in result.output


def test_ctrl_c_stops_the_worker_cleanly(
    cli_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(_worker) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(Worker, "run_forever", interrupted)

    result = CliRunner().invoke(cli.app, ["run-worker"])

    assert result.exit_code == 0
    assert "worker đã dừng" in result.output


KEYCLOAK_ENVIRONMENT = {
    "IDENTITY_PROVIDER": "keycloak",
    "KEYCLOAK_BASE_URL": "http://127.0.0.1:1",
    "KEYCLOAK_REALM": "lab",
    "KEYCLOAK_RECOVERY_CLIENT_ID": "svc-recovery",
    "KEYCLOAK_RECOVERY_CLIENT_SECRET": "canary-recovery-secret",
    "KEYCLOAK_LIFECYCLE_CLIENT_ID": "svc-lifecycle",
    "KEYCLOAK_LIFECYCLE_CLIENT_SECRET": "canary-lifecycle-secret",
    "KEYCLOAK_READONLY_CLIENT_ID": "svc-readonly",
    "KEYCLOAK_READONLY_CLIENT_SECRET": "canary-readonly-secret",
}


@pytest.fixture
def on_keycloak(cli_database: str, owner: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    _run(owner, BROKEN["identity"][0])
    for name, value in KEYCLOAK_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)


def test_a_process_without_an_adapter_is_not_built_for_keycloak(on_keycloak: None) -> None:
    with pytest.raises(NotReadyError, match=r"helpdesk\.server"):
        build_configured_run_context()


def test_the_server_brings_the_adapter_and_still_stops_at_sign_in(
    on_keycloak: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api_app, "configure_logging", lambda: None)

    async def start() -> None:
        async with server.app.router.lifespan_context(server.app):
            pass

    with pytest.raises(NotReadyError, match="PORTAL_PUBLIC_URL"):
        asyncio.run(start())


def test_the_chat_is_given_the_adapter(on_keycloak: None, monkeypatch: pytest.MonkeyPatch) -> None:
    given: list[object] = []

    @contextmanager
    def runtime(rc):
        given.append(rc.directory)
        yield

    monkeypatch.setattr(cli, "open_configured_runtime", runtime)
    monkeypatch.setattr(cli, "run_console", lambda *_args, **_kwargs: None)

    result = CliRunner().invoke(cli.app, ["chat"])

    assert result.exit_code == 0, result.output
    assert [type(directory) for directory in given] == [KeycloakDirectory]


def test_the_worker_is_given_the_adapter(
    on_keycloak: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    given: list[object] = []

    def jobs(*_args, **kwargs):
        given.append(kwargs["directory"])
        return []

    monkeypatch.setattr(cli, "configured_jobs", jobs)

    result = CliRunner().invoke(cli.app, ["run-worker", "--once"])

    assert result.exit_code == 0, result.output
    assert [type(directory) for directory in given] == [KeycloakDirectory]


def test_integration_check_asks_keycloak_and_warns_about_the_portal(on_keycloak: None) -> None:
    result = CliRunner().invoke(cli.app, ["integration-check"])

    assert result.exit_code == 1
    assert "hỏng  Keycloak: đọc người dùng: " in result.output
    assert "cổng web: IDENTITY_PROVIDER=keycloak" in result.output
    assert "canary" not in result.output


VERIFY = [
    "verify-keycloak-permissions",
    "--user=annv",
    "--privileged-id=id-boss",
    "--privileged-group=GRP-A",
]


def test_the_permission_check_fails_when_a_probe_fails(on_keycloak: None) -> None:
    result = CliRunner().invoke(cli.app, VERIFY)

    assert result.exit_code == 1
    assert "hỏng  " in result.output
    assert "canary" not in result.output


def test_the_permission_check_is_only_for_keycloak(cli_database: str) -> None:
    result = CliRunner().invoke(cli.app, VERIFY)

    assert result.exit_code == 2
    assert "IDENTITY_PROVIDER=keycloak" in result.output
