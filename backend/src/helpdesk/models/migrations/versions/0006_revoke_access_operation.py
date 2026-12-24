"""Giving up one's own access as a change of an external account system (SV-05)."""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

_KINDS = (
    "unlock_account",
    "reset_password",
    "grant_access",
    "execute_approval",
    "revoke_access",
)
_CONSTRAINT = "ck_external_operations_kind_valid"


def upgrade() -> None:
    values = ", ".join(f"'{kind}'" for kind in _KINDS)
    op.drop_constraint(op.f(_CONSTRAINT), "external_operations", type_="check")
    op.create_check_constraint(op.f(_CONSTRAINT), "external_operations", f"kind IN ({values})")
