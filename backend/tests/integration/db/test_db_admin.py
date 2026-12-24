"""Database lifecycle: name allow-list, repeated reset, template cloning, CLI guard."""

import time

import psycopg
import pytest
from psycopg import sql
from sqlalchemy import text
from typer.testing import CliRunner

from helpdesk.assembly import TABLES
from helpdesk.cli import app
from helpdesk.core import db_admin
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.models import schema

# The tables of both sets of models and their two Alembic version tables
TABLE_COUNT = 34


def test_only_the_project_database_names_are_managed() -> None:
    for name in ("helpdesk", "helpdesk_test", "run_ab12"):
        db_admin.assert_managed_database(name)
    for name in ("postgres", "", "helpdesk_", "myhelpdesk", 'helpdesk"x', "run_x; DROP DATABASE x"):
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
    scratch = f"{test_database}_reset"
    try:
        for _ in range(2):
            schema.reset_database(settings, scratch, TABLES)
            owner = make_engine(settings, role="owner", database=scratch)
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
        _drop(settings, scratch)


@pytest.mark.db
def test_template_can_be_cloned_and_refuses_connections(
    settings: Settings, test_database: str
) -> None:
    template, clone_name = f"{test_database}_template", f"run_{test_database}_clone"
    try:
        schema.create_template(settings, template, TABLES)
        with pytest.raises(psycopg.OperationalError):
            db_admin.connect(settings, "app", template)
        started = time.perf_counter()
        with db_admin.connect(settings, "admin", "postgres") as conn:
            conn.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE {} OWNER {}").format(
                    sql.Identifier(clone_name),
                    sql.Identifier(template),
                    sql.Identifier(db_admin.OWNER_ROLE),
                )
            )
        print(f"clone took {time.perf_counter() - started:.2f}s")
        with db_admin.connect(settings, "app", clone_name) as clone:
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
        _drop(settings, clone_name)
        _drop(settings, template)


@pytest.mark.db
def test_cli_refuses_databases_outside_the_allow_list(settings: Settings) -> None:
    result = CliRunner().invoke(app, ["reset-db", "--database", "postgres", "--yes"])
    assert result.exit_code == 2
    assert "refusing" in result.output
