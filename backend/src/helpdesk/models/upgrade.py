"""Bring an existing database to the schema of this code without losing its data (FR-PLT-01)."""

from dataclasses import dataclass
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, inspect, text

from helpdesk.core import db_admin
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.errors import DomainError
from helpdesk.models.migrations.schema_v0_3_0 import V030_COLUMNS

BASELINE_REVISION = "0001"
_SCRIPTS = Path(__file__).with_name("migrations")


@dataclass(frozen=True)
class UpgradeResult:
    """``previous`` is None for a database that had no revision table yet (release 0.3.0)."""

    previous: str | None
    current: str


def _alembic_config(connection: Connection | None = None) -> Config:
    config = Config()
    config.set_main_option("script_location", _SCRIPTS.as_posix())
    config.attributes["connection"] = connection
    return config


def head_revision() -> str:
    head = ScriptDirectory.from_config(_alembic_config()).get_current_head()
    if head is None:
        raise RuntimeError("the migrations folder has no revision")
    return head


def current_revision(connection: Connection) -> str | None:
    return MigrationContext.configure(connection).get_current_revision()


def is_known_revision(revision: str) -> bool:
    scripts = ScriptDirectory.from_config(_alembic_config())
    return any(script.revision == revision for script in scripts.walk_revisions())


def _stamp(connection: Connection, revision: str) -> None:
    command.stamp(_alembic_config(connection), revision)
    # The application checks the revision before it starts.
    connection.execute(text(f"GRANT SELECT ON alembic_version TO {db_admin.APP_ROLE}"))


def stamp_head(connection: Connection) -> None:
    """Record that a database just built from the models is already at the latest revision."""
    _stamp(connection, head_revision())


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


def _require_upgradable(connection: Connection, revision: str | None) -> None:
    if revision is None:
        different = _difference_from_v030(connection)
        if different:
            raise DomainError(
                "schema_not_recognised",
                "CSDL không có số phiên bản và không đúng schema v0.3.0, khác ở bảng: "
                f"{', '.join(different)}. Không đổi gì.",
            )
    elif not is_known_revision(revision):
        raise DomainError(
            "schema_newer_than_code",
            f"CSDL ở revision {revision} mà bản mã này không biết. Cập nhật mã nguồn. "
            "Không đổi gì.",
        )


def upgrade_database(settings: Settings, database: str) -> UpgradeResult:
    """Upgrade ``database`` to the head revision as the owner role, in one transaction. Refuses,
    changing nothing, a database that is neither at a known revision nor exactly v0.3.0."""
    db_admin.assert_managed_database(database)
    head = head_revision()
    engine = make_engine(settings, role="owner", database=database)
    try:
        with engine.begin() as connection:
            previous = current_revision(connection)
            if previous != head:
                _require_upgradable(connection, previous)
                if previous is None:
                    _stamp(connection, BASELINE_REVISION)
                command.upgrade(_alembic_config(connection), "head")
    finally:
        engine.dispose()
    return UpgradeResult(previous, head)
