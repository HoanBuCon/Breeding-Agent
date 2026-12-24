"""A set of tables one service owns: what builds them, who may touch them and which Alembic chain
brings an existing database up to date. The database may hold one group or several."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, MetaData, text

from helpdesk.core import db_admin
from helpdesk.core.db_admin import Privilege

_DEFAULT_PRIVILEGES: tuple[Privilege, ...] = ("SELECT", "INSERT", "UPDATE")


@dataclass(frozen=True)
class TableGroup:
    metadata: MetaData
    # Tables not listed here get SELECT, INSERT and UPDATE
    privilege_overrides: Mapping[str, tuple[Privilege, ...]]
    migrations: Path
    version_table: str
    # Statements run after the grants; ``{app}`` stands for the application role
    row_security: Sequence[str] = field(default=())

    def app_privileges(self) -> dict[str, tuple[Privilege, ...]]:
        unknown = self.privilege_overrides.keys() - self.metadata.tables.keys()
        if unknown:
            raise RuntimeError(f"privilege overrides for unknown tables: {sorted(unknown)}")
        return {
            name: self.privilege_overrides.get(name, _DEFAULT_PRIVILEGES)
            for name in self.metadata.tables
        }

    def alembic_config(self, connection: Connection | None = None) -> Config:
        config = Config()
        config.set_main_option("script_location", self.migrations.as_posix())
        config.attributes["connection"] = connection
        config.attributes["version_table"] = self.version_table
        return config

    def head_revision(self) -> str:
        head = ScriptDirectory.from_config(self.alembic_config()).get_current_head()
        if head is None:
            raise RuntimeError("the migrations folder has no revision")
        return head

    def current_revision(self, connection: Connection) -> str | None:
        options = {"version_table": self.version_table}
        return MigrationContext.configure(connection, opts=options).get_current_revision()

    def is_known_revision(self, revision: str) -> bool:
        scripts = ScriptDirectory.from_config(self.alembic_config())
        return any(script.revision == revision for script in scripts.walk_revisions())

    def stamp(self, connection: Connection, revision: str) -> None:
        command.stamp(self.alembic_config(connection), revision)
        # The application checks the revision before it starts.
        connection.execute(text(f"GRANT SELECT ON {self.version_table} TO {db_admin.APP_ROLE}"))

    def upgrade(self, connection: Connection) -> None:
        command.upgrade(self.alembic_config(connection), "head")
