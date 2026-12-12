"""Build and rebuild whole databases from the models (no migrations yet: ADR-015 item 9)."""

from collections.abc import Callable

from sqlalchemy import Engine

import helpdesk.models  # noqa: F401  # registers every table on Base.metadata
from helpdesk.core import db_admin
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.db_admin import Privilege
from helpdesk.models.base import Base

_DEFAULT: tuple[Privilege, ...] = ("SELECT", "INSERT", "UPDATE")
# Everything not listed here gets _DEFAULT. Append-only tables never see UPDATE; documents are
# written only by the owner role (ingestion); memberships are the one place rows are removed.
_OVERRIDES: dict[str, tuple[Privilege, ...]] = {
    "audit_log": ("SELECT", "INSERT"),
    "ticket_events": ("SELECT", "INSERT"),
    "messages": ("SELECT", "INSERT"),
    "llm_calls": ("SELECT", "INSERT"),
    "documents": ("SELECT",),
    "document_acl": ("SELECT",),
    "document_chunks": ("SELECT",),
    "group_memberships": ("SELECT", "INSERT", "UPDATE", "DELETE"),
}

# Called with an engine for the owner role once tables exist, e.g. to seed data.
PopulateHook = Callable[[Engine], None]


def app_table_privileges() -> dict[str, tuple[Privilege, ...]]:
    unknown = _OVERRIDES.keys() - Base.metadata.tables.keys()
    if unknown:
        raise RuntimeError(f"privilege overrides for unknown tables: {sorted(unknown)}")
    return {name: _OVERRIDES.get(name, _DEFAULT) for name in Base.metadata.tables}


def reset_database(
    settings: Settings, database: str, *, populate: PopulateHook | None = None
) -> None:
    """Drop and recreate ``database`` completely: roles, extension, schemas, tables, RLS."""
    db_admin.assert_managed_database(database)
    db_admin.ensure_roles(settings)
    db_admin.recreate_database(settings, database)
    db_admin.prepare_database(settings, database)
    owner_engine = make_engine(settings, role="owner", database=database)
    try:
        Base.metadata.create_all(owner_engine)
        db_admin.apply_privileges(settings, database, app_table_privileges())
        if populate is not None:
            populate(owner_engine)
    finally:
        owner_engine.dispose()


def create_template(
    settings: Settings,
    database: str = db_admin.TEMPLATE_DATABASE,
    *,
    populate: PopulateHook | None = None,
) -> None:
    """Build the database that evaluation runs clone (``CREATE DATABASE run_x TEMPLATE ...``)."""
    reset_database(settings, database, populate=populate)
    db_admin.seal_template(settings, database)
