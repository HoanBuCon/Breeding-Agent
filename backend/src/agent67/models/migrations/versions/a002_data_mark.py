"""The mark of the Core database this data belongs to (SERVICE_SPLIT section 5)."""

import sqlalchemy as sa
from alembic import context, op

revision = "a002"
down_revision = "a001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "data_mark",
        sa.Column("id", sa.SmallInteger(), autoincrement=False, nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_data_mark"),
        sa.CheckConstraint("id = 1", name=op.f("ck_data_mark_single_row")),
    )
    op.execute(f"GRANT SELECT ON data_mark TO {context.config.attributes['app_role']}")
    # A merged database: Core has just marked it, and the two halves belong together.
    if op.get_bind().execute(sa.text("SELECT to_regclass('public.integration_state')")).scalar():
        op.execute(
            "INSERT INTO data_mark (id, code) "
            "SELECT 1, data_code FROM integration_state WHERE data_code IS NOT NULL"
        )
