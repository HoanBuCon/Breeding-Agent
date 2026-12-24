"""Baseline: the tables as they are once Core revision 0009 has cut their ties with Core.

A new database is built from the models and a merged one already has the tables, so both are
only stamped with this revision.
"""

revision = "a001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass
