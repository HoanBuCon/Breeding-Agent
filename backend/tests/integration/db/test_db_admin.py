"""Database lifecycle: name allow-list, repeated reset, template cloning, CLI guard."""

import time

import psycopg
import pytest
from psycopg import sql
from sqlalchemy import text
from typer.testing import CliRunner

from helpdesk.cli import app
from helpdesk.core import db_admin
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.models import schema

CLONE = "run_clone_check"
SCRATCH = "helpdesk_reset_check"
TEMPLATE = "helpdesk_template_check"
# The tables of the models and alembic_version
TABLE_COUNT = 30


@pytest.mark.parametrize(
    "name", ["helpdesk", "helpdesk_test", "helpdesk_seed", "run_ab12", "run_1"]
)
def test_managed_names_are_accepted(name: str) -> None:
    db_admin.assert_managed_database(name)


@pytest.mark.parametrize(
    "name",
    [
        "postgres",
        "template0",
        "template1",
        "",
        "run_",
        "helpdesk_",
        "Helpdesk",
        "myhelpdesk",
        "helpdesk-x",
        "run_x; DROP DATABASE postgres",
        'helpdesk"x',
        "helpdesk_" + "a" * 60,
    ],
)
def test_other_names_are_refused(name: str) -> None:
    with pytest.raises(ValueError, match="refusing"):
        db_admin.assert_managed_database(name)


def _drop(settings: Settings, name: str) -> None:
    with db_admin.connect(settings, "admin", "postgres") as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


@pytest.mark.db
def test_reset_twice_gives_an_empty_working_database(
    settings: Settings, test_database: str
) -> None:
    try:
        for _ in range(2):
            schema.reset_database(settings, SCRATCH)
            owner = make_engine(settings, role="owner", database=SCRATCH)
            try:
                with owner.begin() as conn:
                    tables = conn.execute(
                        text("SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")
                    ).scalar()
                    assert tables == TABLE_COUNT
                    # a row written in round 1 must be gone in round 2
                    assert conn.execute(text("SELECT count(*) FROM departments")).scalar() == 0
                    conn.execute(text("INSERT INTO departments (code, name) VALUES ('IT', 'IT')"))
            finally:
                owner.dispose()
    finally:
        _drop(settings, SCRATCH)


@pytest.mark.db
def test_reset_refuses_foreign_database_names(settings: Settings, test_database: str) -> None:
    with pytest.raises(ValueError, match="refusing"):
        schema.reset_database(settings, "postgres")


@pytest.mark.db
def test_roles_are_recreated_idempotently_and_can_log_in(
    settings: Settings, test_database: str
) -> None:
    db_admin.ensure_roles(settings)
    db_admin.ensure_roles(settings)
    for role in ("owner", "app"):
        db_admin.connect(settings, role, test_database).close()  # pyright: ignore[reportArgumentType]


@pytest.mark.db
def test_template_can_be_cloned_and_refuses_connections(
    settings: Settings, test_database: str
) -> None:
    try:
        schema.create_template(settings, TEMPLATE)
        with pytest.raises(psycopg.OperationalError):
            db_admin.connect(settings, "app", TEMPLATE)
        started = time.perf_counter()
        with db_admin.connect(settings, "admin", "postgres") as conn:
            conn.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE {} OWNER {}").format(
                    sql.Identifier(CLONE),
                    sql.Identifier(TEMPLATE),
                    sql.Identifier(db_admin.OWNER_ROLE),
                )
            )
        print(f"clone took {time.perf_counter() - started:.2f}s")
        with db_admin.connect(settings, "app", CLONE) as clone:
            tables = clone.execute(
                "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
            ).fetchone()
            rls = clone.execute(
                "SELECT count(*) FROM pg_class WHERE relname IN ('documents', 'document_chunks') "
                "AND relrowsecurity"
            ).fetchone()
        assert tables == (TABLE_COUNT,)
        assert rls == (2,)
    finally:
        _drop(settings, CLONE)
        _drop(settings, TEMPLATE)


@pytest.mark.db
def test_cli_refuses_databases_outside_the_allow_list(settings: Settings) -> None:
    result = CliRunner().invoke(app, ["reset-db", "--database", "postgres", "--yes"])
    assert result.exit_code == 2
    assert "refusing" in result.output
    result = CliRunner().invoke(app, ["create-template", "--database", "template1", "--yes"])
    assert result.exit_code == 2
