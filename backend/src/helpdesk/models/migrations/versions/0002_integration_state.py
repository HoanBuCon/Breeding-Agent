"""Table ``integration_state`` with its single default row (FR-PLT-03)."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    table = op.create_table(
        "integration_state",
        sa.Column(
            "id",
            sa.SmallInteger(),
            server_default=sa.text("1"),
            nullable=False,
            autoincrement=False,
        ),
        sa.Column("ticket_desk", sa.Text(), server_default=sa.text("'core'"), nullable=False),
        sa.Column(
            "identity_provider", sa.Text(), server_default=sa.text("'simulated'"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_integration_state"),
        sa.CheckConstraint("id = 1", name="ck_integration_state_single_row"),
        sa.CheckConstraint(
            "ticket_desk IN ('core', 'glpi')", name="ck_integration_state_ticket_desk_valid"
        ),
        sa.CheckConstraint(
            "identity_provider IN ('simulated', 'keycloak')",
            name="ck_integration_state_identity_provider_valid",
        ),
    )
    op.execute(sa.insert(table))
    op.execute("GRANT SELECT ON integration_state TO helpdesk_app")
