"""Who a sign-in at the external system is, for the web portal (FR-IDP-08). Services never commit.

The first sign-in ties the account over there to the employee whose code an administrator gave it;
from then on the code and the permanent id must both match. Never by email or user name; a user
name that differs only refuses, because account operations over there go by it. A refusal is a
return value so that its audit row is committed with the caller.

``unlink`` lets an administrator drop the tie when the account over there was made anew.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError, NotFoundError
from helpdesk.core.sign_in import ExternalIdentity
from helpdesk.models.enums import AccountStatus, AuditOutcome, EmploymentStatus
from helpdesk.models.org import Account, Employee
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.identity.authentication import password_stamp
from helpdesk.services.integration.identity_operations import IdentityOperations, Observation
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView

PortalLoginStatus = Literal["ok", "not_linked", "disabled", "locked", "denied"]


@dataclass(frozen=True)
class PortalLogin:
    status: PortalLoginStatus
    employee_id: int | None = None
    employee_code: str = ""
    password_stamp: int = 0


def sign_in(
    session: Session,
    ctx: ActionContext,
    *,
    subject: str,
    identity: ExternalIdentity,
    holders: frozenset[str],
    read_at: datetime,
    operations: IdentityOperations,
    policy: PolicyEngine,
    clock: Clock,
) -> PortalLogin:
    """``holders`` are the accounts over there that carry the employee code of this one;
    ``ctx`` is the anonymous portal context of the request."""
    found, problem = _match(session, subject, identity, holders)
    action = Action(type=ActionType.LOGIN, target_employee_id=found[1].id if found else None)
    decision = policy.check(action, ctx, SqlStateView(session))

    def finish(
        status: PortalLoginStatus, reason: str, actor: ActionContext = ctx, **details: bool
    ) -> None:
        audit.record(
            session,
            clock,
            actor,
            action=action.type.value,
            target_type="account",
            target_id=action.target_employee_id,
            outcome=AuditOutcome.SUCCESS if status == "ok" else AuditOutcome.DENIED,
            decision=decision,
            details={"result": reason, "network": ctx.source_key, **details},
        )

    if found is None or problem:
        finish("not_linked", problem)
        return PortalLogin("not_linked")
    account, employee = found
    if decision.outcome != "allow":
        finish("denied", "rule")
        return PortalLogin("denied")
    observation = Observation(employee.id, account.id, identity.account, read_at)
    operations.refresher(observation)(session)
    if (
        account.status == AccountStatus.DISABLED.value
        or employee.employment_status != EmploymentStatus.ACTIVE.value
    ):
        finish("disabled", "account_disabled")
        return PortalLogin("disabled")
    if account.status != AccountStatus.ACTIVE.value:
        finish("locked", "account_locked")
        return PortalLogin("locked")
    first_time = account.external_subject is None
    account.external_subject = subject
    session.flush()
    signed_in = ctx.model_copy(
        update={"actor_employee_id": employee.id, "authenticated_employee_id": employee.id}
    )
    finish("ok", "ok", signed_in, linked=first_time)
    return PortalLogin("ok", employee.id, employee.code, password_stamp(account))


def unlink(
    session: Session,
    ctx: ActionContext,
    employee_code: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """Forget which account over there is the employee's: the next sign-in ties one again. Open
    portal sessions are not touched. Raises ``DomainError`` when there is nothing to forget."""
    row = session.execute(
        select(Account, Employee)
        .join(Employee, Employee.id == Account.employee_id)
        .where(Employee.code == employee_code.strip().upper())
        .with_for_update(of=Account)
    ).first()
    if row is None:
        raise NotFoundError("account_not_found", "Không có tài khoản của mã nhân viên này.")
    account, employee = row[0], row[1]
    action = Action(type=ActionType.UNLINK_IDENTITY, target_employee_id=employee.id)
    decision = policy.check(action, ctx, SqlStateView(session))
    target = audit.AuditTarget("account", employee.id)
    if decision.outcome != "allow":
        return audit.deny(session, clock, ctx, action.type, decision, target)
    if account.external_subject is None:
        raise DomainError("not_linked", "Tài khoản này chưa gắn với tài khoản bên ngoài nào.")
    account.external_subject = None
    session.flush()
    audit.succeed(
        session,
        clock,
        ctx,
        action.type,
        decision,
        target,
        details={"employee_code": employee.code},
    )
    return ServiceResult(decision)


def _match(
    session: Session, subject: str, identity: ExternalIdentity, holders: frozenset[str]
) -> tuple[tuple[Account, Employee] | None, str]:
    """The account this sign-in belongs to, and why it must still be refused (else empty)."""
    if len(identity.employee_codes) != 1:
        return None, "no_single_employee_code"
    row = session.execute(
        select(Account, Employee)
        .join(Employee, Employee.id == Account.employee_id)
        .where(Employee.code == identity.employee_codes[0])
        .with_for_update(of=Account)
    ).first()
    if row is None:
        return None, "unknown_employee_code"
    found = row[0], row[1]
    account = row[0]
    if holders != {subject}:
        return found, "duplicate_employee_code"
    if account.external_subject not in (None, subject):
        return found, "subject_mismatch"
    tied_to = session.scalars(select(Account.id).where(Account.external_subject == subject)).first()
    if tied_to not in (None, account.id):
        return found, "subject_tied_to_another"
    if account.status == AccountStatus.NOT_PROVISIONED.value:
        return found, "account_not_provisioned"
    if identity.username.casefold() != account.username.casefold():
        return found, "username_mismatch"
    return found, ""
