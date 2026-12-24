"""Database administration: roles, database lifecycle, extension, privileges, row-level security.

This module knows nothing about the models (layering): the table-level grants are passed in by
``helpdesk.models.schema``. It talks to PostgreSQL through plain psycopg because CREATE/DROP
DATABASE cannot run inside a transaction and DDL does not accept bind parameters; every
identifier and literal is composed with ``psycopg.sql``.
"""

import re
from collections.abc import Mapping, Sequence
from typing import Any, Literal

import psycopg
from psycopg import sql

from helpdesk.core.config import Settings

OWNER_ROLE = "helpdesk_owner"
APP_ROLE = "helpdesk_app"
TEMPLATE_DATABASE = "helpdesk_seed"
TEST_DATABASE = "helpdesk_test"
CHECKPOINT_SCHEMA = "lg"

# reset-db DROPs databases, so only names of this shape may ever be touched.
_MANAGED_NAME = re.compile(r"helpdesk|helpdesk_[a-z0-9_]+|run_[a-z0-9_]+")
_MAX_NAME_LENGTH = 63

Privilege = Literal["SELECT", "INSERT", "UPDATE", "DELETE"]

# Row-level security (ERD section 4). Session variables are read through NULLIF because after a
# SET LOCAL ends on a pooled connection current_setting(..., true) returns '' rather than NULL;
# NULL never equals anything, so a missing or emptied variable fails closed.
_DOCUMENTS_POLICY = """
CREATE POLICY doc_visible ON documents FOR SELECT TO {app} USING (
  visibility = 'public'
  OR (NULLIF(current_setting('app.authenticated', true), '') = 'true' AND (
        visibility = 'internal'
        OR (visibility = 'restricted' AND EXISTS (
              SELECT 1 FROM document_acl a WHERE a.document_id = documents.id AND (
                (a.principal_type = 'department'
                  AND a.principal_value = NULLIF(current_setting('app.department', true), ''))
                OR (a.principal_type = 'role'
                  AND a.principal_value = NULLIF(current_setting('app.role', true), ''))
              ))))))
"""
# The subquery on documents is itself subject to the documents policy, so chunks inherit it.
_CHUNKS_POLICY = """
CREATE POLICY chunk_visible ON document_chunks FOR SELECT TO {app} USING (
  EXISTS (SELECT 1 FROM documents d WHERE d.id = document_chunks.document_id)
)
"""


def assert_managed_database(name: str) -> None:
    if len(name) > _MAX_NAME_LENGTH or not _MANAGED_NAME.fullmatch(name):
        raise ValueError(
            f"refusing to manage database {name!r}: allowed names are 'helpdesk', 'helpdesk_*' "
            "and 'run_*' (lower case letters, digits, underscore)"
        )


def connect(
    settings: Settings, role: Literal["admin", "owner", "app"], database: str
) -> psycopg.Connection[Any]:
    """Autocommit connection; the caller closes it."""
    url = settings.db_url(role, database)
    return psycopg.connect(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        dbname=url.database,
        autocommit=True,
        connect_timeout=5,
    )


def ensure_roles(settings: Settings) -> None:
    """Create or update the two login roles. Passwords come from settings and are never logged."""
    roles = (
        (OWNER_ROLE, settings.db_owner_password.get_secret_value()),
        (APP_ROLE, settings.db_app_password.get_secret_value()),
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


def recreate_database(settings: Settings, database: str) -> None:
    """DROP (with FORCE: disconnects sessions) and CREATE the database, owned by the owner role."""
    assert_managed_database(database)
    with connect(settings, "admin", "postgres") as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database))
        )
        conn.execute(
            sql.SQL("CREATE DATABASE {} OWNER {}").format(
                sql.Identifier(database), sql.Identifier(OWNER_ROLE)
            )
        )
        conn.execute(
            sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database))
        )
        conn.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}, {}").format(
                sql.Identifier(database), sql.Identifier(OWNER_ROLE), sql.Identifier(APP_ROLE)
            )
        )


def prepare_database(settings: Settings, database: str) -> None:
    """Superuser-only steps on an empty database: extension, schemas and privilege defaults."""
    assert_managed_database(database)
    app, owner, lg = (sql.Identifier(x) for x in (APP_ROLE, OWNER_ROLE, CHECKPOINT_SCHEMA))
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
    settings: Settings, database: str, table_privileges: Mapping[str, Sequence[Privilege]]
) -> None:
    """Grant the app role its per-table privileges, then enable row-level security."""
    assert_managed_database(database)
    app = sql.Identifier(APP_ROLE)
    with connect(settings, "owner", database) as conn:
        for table, privileges in table_privileges.items():
            conn.execute(
                sql.SQL("GRANT {} ON {} TO {}").format(
                    sql.SQL(", ").join(sql.SQL(p) for p in privileges), sql.Identifier(table), app
                )
            )
        for table in ("documents", "document_chunks"):
            conn.execute(
                sql.SQL("ALTER TABLE {} ENABLE ROW LEVEL SECURITY").format(sql.Identifier(table))
            )
        for policy in (_DOCUMENTS_POLICY, _CHUNKS_POLICY):
            conn.execute(sql.SQL(policy).format(app=app))


def seal_template(settings: Settings, database: str) -> None:
    """Refuse new connections so nothing can block CREATE DATABASE ... TEMPLATE (ERD section 4)."""
    assert_managed_database(database)
    with connect(settings, "admin", "postgres") as conn:
        conn.execute(
            sql.SQL("ALTER DATABASE {} WITH ALLOW_CONNECTIONS false").format(
                sql.Identifier(database)
            )
        )
