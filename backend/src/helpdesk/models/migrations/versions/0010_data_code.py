"""A mark of this data, shared with Agent 67 to detect two databases that do not belong together."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("integration_state", sa.Column("data_code", sa.Text()))
    op.execute("UPDATE integration_state SET data_code = gen_random_uuid()::text")
