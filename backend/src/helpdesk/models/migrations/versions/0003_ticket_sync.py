"""Tables of the one-way ticket sync: ``ticket_sync``, ``ticket_comment_sync`` and
``worker_job_state`` (FR-INT-01)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False)


def _moment(name: str, *, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _ticket_key(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["ticket_id"], ["tickets.id"], name=f"fk_{table}_ticket_id_tickets"
    )


def upgrade() -> None:
    op.create_table(
        "ticket_sync",
        _id(),
        sa.Column("ticket_id", sa.BigInteger(), nullable=False),
        sa.Column("external_id", sa.Text()),
        sa.Column("state", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("snapshot", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("last_event_id", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "requester_attached", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        _moment("requester_check_at"),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        _moment("next_attempt_at"),
        sa.Column("last_error", sa.Text()),
        _moment("synced_at"),
        sa.PrimaryKeyConstraint("id", name="pk_ticket_sync"),
        _ticket_key("ticket_sync"),
        sa.UniqueConstraint("ticket_id", name="uq_ticket_sync_ticket_id"),
        sa.UniqueConstraint("external_id", name="uq_ticket_sync_external_id"),
        sa.CheckConstraint(
            "state IN ('pending', 'synced', 'failed', 'conflict')",
            name="ck_ticket_sync_state_valid",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_ticket_sync_attempts_non_negative"),
    )
    op.create_table(
        "ticket_comment_sync",
        _id(),
        sa.Column("ticket_id", sa.BigInteger(), nullable=False),
        sa.Column("event_id", sa.BigInteger(), nullable=False),
        sa.Column("external_comment_id", sa.Text(), nullable=False),
        _moment("created_at", nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ticket_comment_sync"),
        _ticket_key("ticket_comment_sync"),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["ticket_events.id"],
            name="fk_ticket_comment_sync_event_id_ticket_events",
        ),
        sa.UniqueConstraint("event_id", name="uq_ticket_comment_sync_event_id"),
        sa.UniqueConstraint(
            "external_comment_id", name="uq_ticket_comment_sync_external_comment_id"
        ),
    )
    op.create_table(
        "worker_job_state",
        _id(),
        sa.Column("name", sa.Text(), nullable=False),
        _moment("started_at", nullable=False),
        _moment("finished_at"),
        sa.Column("error", sa.Text()),
        sa.PrimaryKeyConstraint("id", name="pk_worker_job_state"),
        sa.UniqueConstraint("name", name="uq_worker_job_state_name"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON ticket_sync, worker_job_state TO helpdesk_app")
    op.execute("GRANT SELECT, INSERT ON ticket_comment_sync TO helpdesk_app")
