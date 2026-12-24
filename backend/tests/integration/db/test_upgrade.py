"""FR-PLT-01: a database of release 0.3.0 is upgraded in place to what ``reset-db`` builds."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from psycopg import sql
from sqlalchemy import Engine, text
from typer.testing import CliRunner

from agent67.checkpoint import setup_checkpoint_tables
from agent67.models.schema import AGENT_TABLES
from helpdesk.assembly import TABLES
from helpdesk.cli import app
from helpdesk.core import db_admin
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.errors import DomainError
from helpdesk.models import schema
from helpdesk.models.schema import CORE_TABLES
from helpdesk.models.upgrade import UpgradeResult, upgrade_database

pytestmark = pytest.mark.db

SCHEMA_V030 = Path(__file__).resolve().parents[2] / "fixtures" / "schema_v0_3_0.sql"

SCHEMA_QUERIES = {
    "schemas": "SELECT nspname, pg_get_userbyid(nspowner), "
    "(SELECT array_agg(a::text ORDER BY a::text) FROM unnest(nspacl) a) "
    "FROM pg_namespace WHERE nspname IN ('public', 'lg')",
    "relations": "SELECT n.nspname, c.relname, c.relkind, pg_get_userbyid(c.relowner), "
    "c.relrowsecurity, c.relforcerowsecurity, "
    "(SELECT array_agg(a::text ORDER BY a::text) FROM unnest(c.relacl) a) "
    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
    "WHERE n.nspname IN ('public', 'lg')",
    "columns": "SELECT n.nspname, c.relname, a.attname, format_type(a.atttypid, a.atttypmod), "
    "a.attnotnull, a.attidentity, a.attgenerated, pg_get_expr(d.adbin, d.adrelid), "
    "a.attacl::text "
    "FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum "
    "WHERE n.nspname IN ('public', 'lg') AND c.relkind = 'r' AND a.attnum > 0 "
    "AND NOT a.attisdropped",
    "constraints": "SELECT n.nspname, c.relname, o.conname, pg_get_constraintdef(o.oid) "
    "FROM pg_constraint o JOIN pg_class c ON c.oid = o.conrelid "
    "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname IN ('public', 'lg')",
    "indexes": "SELECT schemaname, tablename, indexname, indexdef FROM pg_indexes "
    "WHERE schemaname IN ('public', 'lg')",
    "sequences": "SELECT schemaname, sequencename, data_type::text, start_value, min_value, "
    "max_value, increment_by, cycle, cache_size FROM pg_sequences "
    "WHERE schemaname IN ('public', 'lg')",
    "policies": "SELECT schemaname, tablename, policyname, permissive, roles::text, cmd, qual, "
    "with_check FROM pg_policies",
    "default_privileges": "SELECT pg_get_userbyid(defaclrole), n.nspname, defaclobjtype, "
    "defaclacl::text FROM pg_default_acl d LEFT JOIN pg_namespace n "
    "ON n.oid = d.defaclnamespace",
}


@pytest.fixture
def database(settings: Settings, test_database: str) -> Iterator[str]:
    name = f"{test_database}_upgrade"
    yield name
    with db_admin.connect(settings, "admin", "postgres") as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


def _build_v030(settings: Settings, name: str) -> None:
    db_admin.recreate_database(settings, name)
    # A new database already has the public schema the dump would create.
    script = SCHEMA_V030.read_text(encoding="utf-8").replace("CREATE SCHEMA public;", "")
    with db_admin.connect(settings, "admin", name) as conn:
        conn.execute("CREATE EXTENSION vector")
        conn.execute(script)  # pyright: ignore[reportArgumentType, reportCallIssue]


def _upgrade(settings: Settings, name: str) -> UpgradeResult:
    return upgrade_database(settings, name, CORE_TABLES, [AGENT_TABLES])


# A release 0.3.0 database in use: a conversation with a typed message and an answer, and a
# document with an owner.
DATA_V030 = (
    "INSERT INTO departments (code, name) VALUES ('IT', 'IT'), ('HR', 'HR')",
    "INSERT INTO employees (code, full_name, email, department_id, title, role, "
    "employment_status) SELECT 'NV0001', 'A', 'a@example.test', id, 'x', 'employee', 'active' "
    "FROM departments WHERE code = 'IT'",
    "INSERT INTO conversations (public_id, access_token_hash, source_key, status, "
    "agent_config, started_at) VALUES ('c-1', 'h', 's', 'active', 'A1', now())",
    "INSERT INTO messages (conversation_id, seq, role, content, created_at) "
    "SELECT id, 1, 'user', 'máy in hỏng', now() FROM conversations",
    "INSERT INTO messages (conversation_id, seq, role, content, created_at) "
    "SELECT id, 2, 'assistant', 'đã ghi nhận', now() FROM conversations",
    "INSERT INTO documents (code, title, kind, visibility, owner_employee_id, version, "
    "effective_date, source_path, source_format, content_hash, ingested_at) "
    "SELECT 'CS-001', 't', 'policy', 'public', id, '1', '2026-01-01', 'CS-001.md', 'md', 'h', "
    "now() FROM employees",
    "INSERT INTO lg.checkpoint_migrations (v) VALUES (0)",
    "SELECT nextval('ticket_number_inc_seq')",
)


def _run(engine: Engine, *statements: str) -> None:
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


def _rows(engine: Engine, query: str) -> list[str]:
    with engine.connect() as conn:
        return sorted(repr(tuple(row)) for row in conn.execute(text(query)))


def _snapshot(settings: Settings, name: str) -> dict[str, list[str]]:
    engine = make_engine(settings, role="admin", database=name)
    try:
        return {part: _rows(engine, query) for part, query in SCHEMA_QUERIES.items()}
    finally:
        engine.dispose()


def _row_counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        tables = conn.execute(
            text(
                "SELECT schemaname || '.' || tablename FROM pg_tables "
                "WHERE schemaname IN ('public', 'lg')"
            )
        ).scalars()
        return {
            table: conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()  # noqa: S608
            for table in tables.all()
        }


def test_an_upgraded_release_keeps_its_data_and_matches_a_new_database(
    settings: Settings, database: str
) -> None:
    _build_v030(settings, database)
    engine = make_engine(settings, role="owner", database=database)
    try:
        _run(engine, *DATA_V030)
        before = _row_counts(engine)

        result = _upgrade(settings, database)

        after = _row_counts(engine)
        assert (result.previous, result.current) == (None, CORE_TABLES.head_revision())
        assert {table: after[table] for table in before} == before
        assert after.keys() - before.keys() == {
            "public.agent67_alembic_version",
            "public.alembic_version",
            "public.data_mark",
            "public.external_operations",
            "public.integration_state",
            "public.requester_messages",
            "public.ticket_comment_sync",
            "public.ticket_sync",
            "public.ticket_sync_conflicts",
            "public.worker_job_state",
        }
        assert _rows(engine, "SELECT last_value FROM ticket_number_inc_seq") == ["(1,)"]
        state = "SELECT id, ticket_desk, identity_provider FROM integration_state"
        assert _rows(engine, state) == ["(1, 'core', 'simulated')"]
        copied = "SELECT content FROM requester_messages"
        assert _rows(engine, copied) == ["('máy in hỏng',)"]
        assert _rows(engine, "SELECT owner_code FROM documents") == ["('NV0001',)"]
        # Both sides of the service split carry the same mark of the data.
        marks = _rows(engine, "SELECT code FROM data_mark")
        assert marks == _rows(engine, "SELECT data_code FROM integration_state") != ["(None,)"]

        upgraded = _snapshot(settings, database)
        stamped = _rows(engine, "SELECT xmin::text, version_num FROM alembic_version")
        again = _upgrade(settings, database)
        assert (again.previous, again.current) == (
            CORE_TABLES.head_revision(),
            CORE_TABLES.head_revision(),
        )
        assert _rows(engine, "SELECT xmin::text, version_num FROM alembic_version") == stamped
    finally:
        engine.dispose()

    schema.reset_database(
        settings,
        database,
        TABLES,
        populate=lambda _engine: setup_checkpoint_tables(settings, database),
    )
    built = _snapshot(settings, database)
    for part in SCHEMA_QUERIES:
        assert upgraded[part] == built[part], part
    engine = make_engine(settings, role="owner", database=database)
    try:
        assert _rows(engine, state) == ["(1, 'core', 'simulated')"]
        assert _rows(engine, "SELECT version_num FROM alembic_version") == [
            repr((CORE_TABLES.head_revision(),))
        ]
    finally:
        engine.dispose()


def test_a_database_that_is_not_release_0_3_0_is_refused_untouched(
    settings: Settings, database: str
) -> None:
    _build_v030(settings, database)
    engine = make_engine(settings, role="owner", database=database)
    try:
        _run(engine, "ALTER TABLE departments ADD COLUMN extra text")
        before = _snapshot(settings, database)

        with pytest.raises(DomainError, match=r"v0\.3\.0"):
            _upgrade(settings, database)

        assert _snapshot(settings, database) == before
    finally:
        engine.dispose()


def test_a_failing_migration_leaves_the_database_as_it_was(
    settings: Settings, database: str
) -> None:
    _build_v030(settings, database)
    engine = make_engine(settings, role="owner", database=database)
    try:
        # A type of the same name passes the table check and makes CREATE TABLE fail, after the
        # baseline has already been stamped in the same transaction.
        _run(engine, "CREATE TYPE integration_state AS ENUM ('x')")
        before = _snapshot(settings, database)

        result = CliRunner().invoke(app, ["upgrade-db", "--database", database])

        assert result.exit_code == 1
        assert "integration_state" in result.output
        assert _snapshot(settings, database) == before
    finally:
        engine.dispose()


def test_the_application_role_only_reads_the_revision_and_the_state(
    settings: Settings, database: str
) -> None:
    schema.reset_database(settings, database, TABLES)
    app_engine = make_engine(settings, role="app", database=database)
    owner_engine = make_engine(settings, role="owner", database=database)
    try:
        for table in ("alembic_version", "integration_state"):
            assert _rows(app_engine, f"SELECT count(*) FROM {table}") == ["(1,)"]  # noqa: S608
            for statement in (f"DELETE FROM {table}", f"INSERT INTO {table} DEFAULT VALUES"):  # noqa: S608
                with pytest.raises(Exception, match="permission denied"):
                    _run(app_engine, statement)
        for statement, constraint in (
            ("INSERT INTO integration_state (id) VALUES (2)", "single_row"),
            ("UPDATE integration_state SET ticket_desk = 'x'", "ticket_desk_valid"),
            ("UPDATE integration_state SET identity_provider = 'x'", "identity_provider_valid"),
        ):
            with pytest.raises(Exception, match=constraint):
                _run(owner_engine, statement)
    finally:
        app_engine.dispose()
        owner_engine.dispose()


def test_a_database_behind_at_a_known_revision_is_brought_forward(
    settings: Settings, database: str
) -> None:
    _build_v030(settings, database)
    engine = make_engine(settings, role="owner", database=database)
    try:
        with engine.begin() as connection:
            CORE_TABLES.stamp(connection, "0001")

        result = _upgrade(settings, database)

        assert (result.previous, result.current) == ("0001", CORE_TABLES.head_revision())
        assert _rows(engine, "SELECT count(*) FROM integration_state") == ["(1,)"]
    finally:
        engine.dispose()
