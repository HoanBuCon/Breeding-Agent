"""The account of the external system an account is tied to at its first sign-in (FR-IDP-08)."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("external_subject", sa.Text(), nullable=True))
    op.create_unique_constraint(
        op.f("uq_accounts_external_subject"), "accounts", ["external_subject"]
    )
