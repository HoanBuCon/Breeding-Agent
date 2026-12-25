"""Database administration: roles, database lifecycle, extension, privileges.

This module knows nothing about the models (layering): grants and row-level security are passed
in by the caller. It talks to PostgreSQL through plain psycopg because CREATE/DROP
DATABASE cannot run inside a transaction and DDL does not accept bind parameters; every
identifier and literal is composed with ``psycopg.sql``.
"""

import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

import psycopg
from psycopg import sql

from helpdesk.core.config import (
    CORE_ROLES,
    AgentSettings,
    DatabaseRole,
    DatabaseSide,
)

OWNER_ROLE = CORE_ROLES.owner
APP_ROLE = CORE_ROLES.app
TEMPLATE_DATABASE = "helpdesk_seed"
TEST_DATABASE = "helpdesk_test"
DEMO_DATABASE = "helpdesk_demo"
DEMO_DATABASE_BUILDING = "helpdesk_demo_next"
CHECKPOINT_SCHEMA = "lg"

# reset-db DROPs databases, so only names of this shape may ever be touched.
_MANAGED_NAME = re.compile(r"helpdesk|helpdesk_[a-z0-9_]+|run_[a-z0-9_]+")
_MAX_NAME_LENGTH = 63

Privilege = Literal["SELECT", "INSERT", "UPDATE", "DELETE"]


def assert_managed_database(name: str) -> None:
    if len(name) > _MAX_NAME_LENGTH or not _MANAGED_NAME.fullmatch(name):
        raise ValueError(
            f"refusing to manage database {name!r}: allowed names are 'helpdesk', 'helpdesk_*' "
            "and 'run_*' (lower case letters, digits, underscore)"
        )


def connect(
    settings: AgentSettings,
    role: DatabaseRole,
    database: str,
    *,
    side: DatabaseSide = DatabaseSide.CORE,
) -> psycopg.Connection[Any]:
    """Autocommit connection; the caller closes it."""
    url = settings.db_url(role, database, side=side)
    return psycopg.connect(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        dbname=url.database,
        autocommit=True,
        connect_timeout=5,
    )


def ensure_roles(settings: AgentSettings, side: DatabaseSide = DatabaseSide.CORE) -> None:
    """Create or update the two login roles of one side. Passwords come from settings and are
    never logged."""
    names = settings.database_roles(side)
    roles = (
        (names.owner, settings.db_url("owner", side=side).password),
        (names.app, settings.db_url("app", side=side).password),
    )
    with connect(settings, "admin", "postgres") as conn:
        # Roles belong to the whole server: two resets at once would fail on each other's update.
        # The lock ends with the connection.
        conn.execute("SELECT pg_advisory_lock(hashtext('helpdesk_roles'))")
        for role, password in roles:
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
            verb = "ALTER" if exists else "CREATE"
            conn.execute(
                sql.SQL(
                    "{verb} ROLE {role} WITH LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB "
                    "NOCREATEROLE NOREPLICATION PASSWORD {password}"
                ).format(
                    verb=sql.SQL(verb), role=sql.Identifier(role), password=sql.Literal(password)
                )
            )


def database_exists(settings: AgentSettings, database: str) -> bool:
    with connect(settings, "admin", "postgres") as connection:
        row = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", (database,))
        return row.fetchone() is not None


def recreate_database(
    settings: AgentSettings, database: str, side: DatabaseSide = DatabaseSide.CORE
) -> None:
    """DROP (with FORCE: disconnects sessions) and CREATE the database, owned by the owner role.
    Only the two roles of ``side`` may connect to it."""
    assert_managed_database(database)
    roles = settings.database_roles(side)
    with connect(settings, "admin", "postgres") as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database))
        )
        conn.execute(
            sql.SQL("CREATE DATABASE {} OWNER {}").format(
                sql.Identifier(database), sql.Identifier(roles.owner)
            )
        )
        conn.execute(
            sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database))
        )
        conn.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(
                sql.Identifier(database), sql.Identifier(roles.owner), sql.Identifier(roles.app)
            )
        )


def replace_database(settings: AgentSettings, source: str, target: str) -> None:
    """Give ``source`` the name ``target`` and drop what had it, disconnecting its sessions."""
    assert_managed_database(source)
    assert_managed_database(target)
    with connect(settings, "admin", "postgres") as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(target))
        )
        conn.execute(
            sql.SQL("ALTER DATABASE {} RENAME TO {}").format(
                sql.Identifier(source), sql.Identifier(target)
            )
        )


def prepare_database(
    settings: AgentSettings, database: str, side: DatabaseSide = DatabaseSide.CORE
) -> None:
    """Superuser-only steps on an empty database: extension, schemas and privilege defaults."""
    assert_managed_database(database)
    roles = settings.database_roles(side)
    app, owner, lg = (sql.Identifier(x) for x in (roles.app, roles.owner, CHECKPOINT_SCHEMA))
    statements = [
        sql.SQL("CREATE EXTENSION IF NOT EXISTS vector"),
        sql.SQL("REVOKE CREATE ON SCHEMA public FROM PUBLIC"),
        sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(app),
        # The LangGraph checkpointer creates its tables here later, as the owner role; the app
        # role must be able to use whatever it creates.
        sql.SQL("CREATE SCHEMA IF NOT EXISTS {} AUTHORIZATION {}").format(lg, owner),
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(lg, app),
        sql.SQL(
            "ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA {lg} "
            "GRANT SELECT, INSERT, UPDATE ON TABLES TO {app}"
        ).format(owner=owner, lg=lg, app=app),
        sql.SQL(
            "ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA {lg} "
            "GRANT USAGE, SELECT ON SEQUENCES TO {app}"
        ).format(owner=owner, lg=lg, app=app),
    ]
    with connect(settings, "admin", database) as conn:
        for statement in statements:
            conn.execute(statement)


def apply_privileges(
    settings: AgentSettings,
    database: str,
    table_privileges: Mapping[str, Sequence[Privilege]],
    row_security: Sequence[str] = (),
    side: DatabaseSide = DatabaseSide.CORE,
) -> None:
    """Grant the app role its per-table privileges, then run the row-level security statements."""
    assert_managed_database(database)
    app = sql.Identifier(settings.database_roles(side).app)
    with connect(settings, "owner", database, side=side) as conn:
        for table, privileges in table_privileges.items():
            conn.execute(
                sql.SQL("GRANT {} ON {} TO {}").format(
                    sql.SQL(", ").join(sql.SQL(p) for p in privileges), sql.Identifier(table), app
                )
            )
        for statement in row_security:
            conn.execute(sql.SQL(statement).format(app=app))  # pyright: ignore[reportArgumentType]


def seal_template(settings: AgentSettings, database: str) -> None:
    """Refuse new connections so nothing can block CREATE DATABASE ... TEMPLATE (ERD section 4)."""
    assert_managed_database(database)
    with connect(settings, "admin", "postgres") as conn:
        conn.execute(
            sql.SQL("ALTER DATABASE {} WITH ALLOW_CONNECTIONS false").format(
                sql.Identifier(database)
            )
        )
