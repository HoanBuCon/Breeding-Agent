"""Bring an existing database to the schema of this code without losing its data (FR-PLT-01)."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Connection, inspect

from helpdesk.core import db_admin
from helpdesk.core.config import AgentSettings, DatabaseSide
from helpdesk.core.db import make_engine
from helpdesk.core.errors import DomainError
from helpdesk.core.table_group import TableGroup
from helpdesk.models.migrations.schema_v0_3_0 import V030_COLUMNS

BASELINE_REVISION = "0001"


@dataclass(frozen=True)
class UpgradeResult:
    """``previous`` is None for a database that had no revision table yet (release 0.3.0)."""

    previous: str | None
    current: str


def _difference_from_v030(connection: Connection) -> list[str]:
    inspector = inspect(connection)
    found = {
        table: {column["name"] for column in inspector.get_columns(table, schema="public")}
        for table in inspector.get_table_names(schema="public")
    }
    expected = {table: set(columns.split()) for table, columns in V030_COLUMNS.items()}
    return sorted(
        table for table in found.keys() | expected.keys() if found.get(table) != expected.get(table)
    )


def _require_upgradable(connection: Connection, group: TableGroup, revision: str | None) -> None:
    if revision is None:
        different = _difference_from_v030(connection)
        if different:
            raise DomainError(
                "schema_not_recognised",
                "CSDL không có số phiên bản và không đúng schema v0.3.0, khác ở bảng: "
                f"{', '.join(different)}. Không đổi gì.",
            )
    elif not group.is_known_revision(revision):
        _refuse_newer(revision)


def _refuse_newer(revision: str) -> None:
    raise DomainError(
        "schema_newer_than_code",
        f"CSDL ở revision {revision} mà bản mã này không biết. Cập nhật mã nguồn. Không đổi gì.",
    )


def upgrade_database(
    settings: AgentSettings, database: str, core: TableGroup, others: Sequence[TableGroup] = ()
) -> UpgradeResult:
    """Upgrade ``database`` to the head revisions as the owner role, in one transaction. Refuses,
    changing nothing, a database that is neither at a known revision nor exactly v0.3.0.

    ``others`` are groups whose tables the database also holds: one without a revision is at its
    baseline once ``core`` is up to date. The result tells the revisions of ``core``."""
    db_admin.assert_managed_database(database)
    head = core.head_revision()
    engine = make_engine(settings, role="owner", database=database)
    try:
        with engine.begin() as connection:
            previous = core.current_revision(connection)
            if previous != head:
                _require_upgradable(connection, core, previous)
                if previous is None:
                    core.stamp(connection, BASELINE_REVISION)
                core.upgrade(connection)
            for group in others:
                _upgrade_other(connection, group)
    finally:
        engine.dispose()
    return UpgradeResult(previous, head)


def upgrade_group(
    settings: AgentSettings, database: str, group: TableGroup, side: DatabaseSide
) -> None:
    """Upgrade a database that holds ``group`` alone. Refuses one that records no revision."""
    db_admin.assert_managed_database(database)
    engine = make_engine(settings, role="owner", database=database, side=side)
    try:
        with engine.begin() as connection:
            if group.current_revision(connection) is None:
                raise DomainError(
                    "schema_not_recognised",
                    f"CSDL '{database}' không có số phiên bản. Tạo bằng reset-db. Không đổi gì.",
                )
            _upgrade_other(connection, group, settings.database_roles(side).app)
    finally:
        engine.dispose()


def _upgrade_other(
    connection: Connection, group: TableGroup, app_role: str = db_admin.APP_ROLE
) -> None:
    revision = group.current_revision(connection)
    if revision is None:
        group.stamp(connection, group.base_revision(), app_role)
    elif not group.is_known_revision(revision):
        _refuse_newer(revision)
    group.upgrade(connection, app_role)
