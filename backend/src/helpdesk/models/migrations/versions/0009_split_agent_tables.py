"""Cut the ties between the Core tables and the Agent 67 tables (ADR-022).

Core keeps its own copy of what people typed, filled here from the message history.
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

_CROSS_KEYS = (
    ("messages", "fk_messages_conversation_id_conversations"),
    ("llm_calls", "fk_llm_calls_conversation_id_conversations"),
    ("tool_invocations", "fk_tool_invocations_message_id_messages"),
    ("documents", "fk_documents_owner_employee_id_employees"),
)


def upgrade() -> None:
    op.create_table(
        "requester_messages",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("conversation_id", sa.BigInteger(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_requester_messages"),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name="fk_requester_messages_conversation_id_conversations",
        ),
    )
    op.create_index(
        "ix_requester_messages_conversation", "requester_messages", ["conversation_id", "id"]
    )
    op.execute("GRANT SELECT, INSERT ON requester_messages TO helpdesk_app")
    op.execute(
        "INSERT INTO requester_messages (conversation_id, content, created_at) "
        "SELECT conversation_id, content, created_at FROM messages WHERE role = 'user' "
        "ORDER BY conversation_id, seq"
    )
    for table, key in _CROSS_KEYS:
        op.drop_constraint(key, table, type_="foreignkey")
    op.add_column("documents", sa.Column("owner_code", sa.Text()))
    op.execute(
        "UPDATE documents SET owner_code = employees.code FROM employees "
        "WHERE employees.id = documents.owner_employee_id"
    )
    op.drop_column("documents", "owner_employee_id")
