"""Changes of an external account system, carried out in two steps (FR-EXE-01..07)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_KINDS = ("unlock_account", "reset_password", "grant_access", "execute_approval")
_STATES = ("pending", "done", "failed")
_GRANTED_VIA = ("seed", "self_service", "approval", "jml", "portal", "directory")
_INVOCATION_STATES = ("started", "waiting", "done")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(f"'{value}'" for value in values)})"


def _replace_check(table: str, column: str, values: tuple[str, ...]) -> None:
    name = f"ck_{table}_{column}_valid"
    op.drop_constraint(op.f(name), table, type_="check")
    op.create_check_constraint(op.f(name), table, _one_of(column, values))


def upgrade() -> None:
    _replace_check("group_memberships", "granted_via", _GRANTED_VIA)
    _replace_check("tool_invocations", "state", _INVOCATION_STATES)
    op.create_table(
        "external_operations",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("employee_id", sa.BigInteger(), nullable=False),
        sa.Column("account_id", sa.BigInteger(), nullable=False),
        sa.Column("target_code", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("params", JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("context", JSONB(), nullable=False),
        sa.Column("decision", JSONB(), nullable=False),
        sa.Column("state", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_error", sa.Text()),
        sa.Column("command_sent", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("tool_invocation_id", sa.BigInteger()),
        sa.Column("approval_id", sa.BigInteger()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_external_operations"),
        sa.ForeignKeyConstraint(
            ["employee_id"],
            ["employees.id"],
            name="fk_external_operations_employee_id_employees",
        ),
        sa.ForeignKeyConstraint(
            ["account_id"], ["accounts.id"], name="fk_external_operations_account_id_accounts"
        ),
        sa.ForeignKeyConstraint(
            ["tool_invocation_id"],
            ["tool_invocations.id"],
            name="fk_external_operations_tool_invocation_id_tool_invocations",
        ),
        sa.ForeignKeyConstraint(
            ["approval_id"],
            ["approval_requests.id"],
            name="fk_external_operations_approval_id_approval_requests",
        ),
        sa.UniqueConstraint("tool_invocation_id", name="uq_external_operations_tool_invocation_id"),
        sa.UniqueConstraint("approval_id", name="uq_external_operations_approval_id"),
        sa.CheckConstraint(_one_of("kind", _KINDS), name=op.f("ck_external_operations_kind_valid")),
        sa.CheckConstraint(
            _one_of("state", _STATES), name=op.f("ck_external_operations_state_valid")
        ),
        sa.CheckConstraint(
            "attempts >= 0", name=op.f("ck_external_operations_attempts_non_negative")
        ),
    )
    op.create_index(
        "uq_external_operations_pending",
        "external_operations",
        ["kind", "employee_id", "target_code"],
        unique=True,
        postgresql_where=sa.text("state = 'pending'"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON external_operations TO helpdesk_app")
