"""The table group of Agent 67."""

from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from agent67.models import Base
from agent67.models.data_mark import DataMark
from agent67.models.row_security import DOCUMENT_ROW_SECURITY
from helpdesk.core.db_admin import Privilege
from helpdesk.core.table_group import TableGroup

# The history is append-only; documents are written only by the owner role (ingestion).
_OVERRIDES: dict[str, tuple[Privilege, ...]] = {
    "messages": ("SELECT", "INSERT"),
    "llm_calls": ("SELECT", "INSERT"),
    "documents": ("SELECT",),
    "document_acl": ("SELECT",),
    "document_chunks": ("SELECT",),
    "data_mark": ("SELECT",),
}

AGENT_TABLES = TableGroup(
    Base.metadata,
    _OVERRIDES,
    Path(__file__).with_name("migrations"),
    "agent67_alembic_version",
    DOCUMENT_ROW_SECURITY,
)


def write_data_code(owner_engine: Engine, code: str) -> None:
    """Mark Agent 67's data with the value Core holds (SERVICE_SPLIT section 5)."""
    with Session(owner_engine) as session, session.begin():
        session.merge(DataMark(id=1, code=code))


def read_data_code(session: Session) -> str | None:
    return session.scalar(select(DataMark.code))
