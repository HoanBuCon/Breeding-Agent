"""The person's own name and pin for a conversation in their list."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("title", sa.Text()))
    op.add_column("conversations", sa.Column("pinned_at", sa.DateTime(timezone=True)))
