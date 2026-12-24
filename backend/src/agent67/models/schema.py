"""The table group of Agent 67."""

from pathlib import Path

from agent67.models import Base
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
}

AGENT_TABLES = TableGroup(
    Base.metadata,
    _OVERRIDES,
    Path(__file__).with_name("migrations"),
    "agent67_alembic_version",
    DOCUMENT_ROW_SECURITY,
)
