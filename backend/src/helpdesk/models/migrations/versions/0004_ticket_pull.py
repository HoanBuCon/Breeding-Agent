"""What the changes read back from the external ticket system need (FR-INT-05..09, 12, 14)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

_EVENT_TYPES = (
    "created",
    "status_changed",
    "assigned",
    "escalated",
    "priority_changed",
    "comment",
    "approval_requested",
    "approval_decided",
    "sla_paused",
    "sla_resumed",
    "sla_breached",
    "linked",
    "reopened",
    "cancelled",
    "auto_closed",
    "external_comment",
    "requester_reply",
)
_SYNC_STATES = ("pending", "synced", "failed", "conflict", "skipped")
_CONFLICT_KINDS = (
    "both_changed",
    "reopened_here_wins",
    "ended_here_wins",
    "changed_after_end",
    "waiting_for_approval",
    "closed_before_decision",
    "deleted_over_there",
)


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(f"'{value}'" for value in values)})"


def _replace_check(table: str, column: str, values: tuple[str, ...]) -> None:
    name = f"ck_{table}_{column}_valid"
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, _one_of(column, values))


def upgrade() -> None:
    _replace_check("ticket_events", "event_type", _EVENT_TYPES)
    _replace_check("ticket_sync", "state", _SYNC_STATES)
    op.add_column(
        "ticket_sync",
        sa.Column("seen", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
    )
    op.add_column("ticket_sync", sa.Column("external_url", sa.Text()))
    op.add_column("ticket_sync", sa.Column("checked_at", sa.DateTime(timezone=True)))
    op.add_column("ticket_sync", sa.Column("pull_error", sa.Text()))
    op.add_column("worker_job_state", sa.Column("cursor", sa.DateTime(timezone=True)))
    op.create_table(
        "ticket_sync_conflicts",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("ticket_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("core_value", sa.Text()),
        sa.Column("external_value", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_ticket_sync_conflicts"),
        sa.ForeignKeyConstraint(
            ["ticket_id"], ["tickets.id"], name="fk_ticket_sync_conflicts_ticket_id_tickets"
        ),
        sa.CheckConstraint(
            _one_of("kind", _CONFLICT_KINDS), name=op.f("ck_ticket_sync_conflicts_kind_valid")
        ),
    )
    op.execute("GRANT SELECT, INSERT ON ticket_sync_conflicts TO helpdesk_app")
