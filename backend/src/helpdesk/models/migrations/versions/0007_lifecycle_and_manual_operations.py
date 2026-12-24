"""Joiner, mover, leaver and the administrator's unlock as changes of an external account system
(SV-09..11, BR-04), and changes that an IT admin makes by hand (FR-IDP-14)."""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

_CHECKS = {
    "kind": (
        "unlock_account",
        "reset_password",
        "grant_access",
        "execute_approval",
        "revoke_access",
        "onboard",
        "transfer",
        "offboard",
        "admin_unlock",
    ),
    "state": ("pending", "done", "failed", "manual"),
}


def upgrade() -> None:
    for column, allowed in _CHECKS.items():
        name = f"ck_external_operations_{column}_valid"
        values = ", ".join(f"'{value}'" for value in allowed)
        op.drop_constraint(op.f(name), "external_operations", type_="check")
        op.create_check_constraint(op.f(name), "external_operations", f"{column} IN ({values})")
