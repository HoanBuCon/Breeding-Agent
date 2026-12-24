"""Build and rebuild whole databases from the models. A database that keeps its data is changed
by the migrations instead (``helpdesk.models.upgrade``)."""

from collections.abc import Callable, Sequence
from pathlib import Path

from sqlalchemy import DDL, Engine, event, select, update
from sqlalchemy import Sequence as DbSequence

import helpdesk.models  # noqa: F401  # registers every table on Base.metadata
from helpdesk.core import db_admin
from helpdesk.core.config import AgentSettings, DatabaseSide
from helpdesk.core.db import make_engine
from helpdesk.core.db_admin import Privilege
from helpdesk.core.table_group import TableGroup
from helpdesk.models.base import Base
from helpdesk.models.integration import IntegrationState

# Append-only tables never see UPDATE; memberships are the one place rows are removed.
_OVERRIDES: dict[str, tuple[Privilege, ...]] = {
    "audit_log": ("SELECT", "INSERT"),
    "ticket_events": ("SELECT", "INSERT"),
    "requester_messages": ("SELECT", "INSERT"),
    "group_memberships": ("SELECT", "INSERT", "UPDATE", "DELETE"),
    "integration_state": ("SELECT",),
    "ticket_comment_sync": ("SELECT", "INSERT"),
    "ticket_sync_conflicts": ("SELECT", "INSERT"),
}
CORE_TABLES = TableGroup(
    Base.metadata, _OVERRIDES, Path(__file__).with_name("migrations"), "alembic_version"
)

# One number sequence per ticket prefix and one for approvals (ERD 2.4). A sequence never blocks
# concurrent creators; the app role may only draw numbers from it, it cannot create or alter it.
TICKET_NUMBER_SEQUENCES: dict[str, DbSequence] = {
    prefix: DbSequence(f"ticket_number_{prefix.lower()}_seq", metadata=Base.metadata)
    for prefix in ("INC", "REQ", "INQ")
}
APPROVAL_NUMBER_SEQUENCE = DbSequence("approval_number_seq", metadata=Base.metadata)
for _sequence in (*TICKET_NUMBER_SEQUENCES.values(), APPROVAL_NUMBER_SEQUENCE):
    event.listen(
        _sequence,
        "after_create",
        DDL(f"GRANT USAGE ON SEQUENCE {_sequence.name} TO {db_admin.APP_ROLE}"),
    )

# Called with an engine for the owner role once tables exist, e.g. to seed data.
PopulateHook = Callable[[Engine], None]


def reset_database(
    settings: AgentSettings,
    database: str,
    groups: Sequence[TableGroup],
    *,
    populate: PopulateHook | None = None,
    side: DatabaseSide = DatabaseSide.CORE,
) -> None:
    """Drop and recreate ``database`` completely: roles, extension, schemas, the tables of
    ``groups``, grants, row-level security. ``side`` says whose roles own and use it."""
    db_admin.assert_managed_database(database)
    db_admin.ensure_roles(settings, side)
    db_admin.recreate_database(settings, database, side)
    db_admin.prepare_database(settings, database, side)
    app_role = settings.database_roles(side).app
    owner_engine = make_engine(settings, role="owner", database=database, side=side)
    try:
        for group in groups:
            group.metadata.create_all(owner_engine)
            db_admin.apply_privileges(
                settings, database, group.app_privileges(), group.row_security, side
            )
        with owner_engine.begin() as connection:
            for group in groups:
                group.stamp(connection, group.head_revision(), app_role)
        if populate is not None:
            populate(owner_engine)
    finally:
        owner_engine.dispose()


def create_template(
    settings: AgentSettings,
    database: str,
    groups: Sequence[TableGroup],
    *,
    populate: PopulateHook | None = None,
) -> None:
    """Build the database that evaluation runs clone (``CREATE DATABASE run_x TEMPLATE ...``)."""
    reset_database(settings, database, groups, populate=populate)
    db_admin.seal_template(settings, database)


def write_data_code(owner_engine: Engine, code: str) -> None:
    """Mark Core's data; Agent 67 must hold the same mark (SERVICE_SPLIT section 5)."""
    with owner_engine.begin() as connection:
        connection.execute(update(IntegrationState).values(data_code=code))


def read_data_code(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return connection.scalar(select(IntegrationState.data_code))
