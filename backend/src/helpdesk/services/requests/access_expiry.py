"""Taking away access whose time ran out (FR-ACCESS-05). Runs on the ``system`` channel, one
savepoint per membership; it locks that membership row only.

With an external account system ``expire_access`` only reports: the worker removes them over there
(``services/integration/external_expiry.py``) and ``record_expiry`` writes each one down.
"""

import logging
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.config import IdentityProvider
from helpdesk.core.errors import ForbiddenError
from helpdesk.models.access import Group, GroupMembership, Resource
from helpdesk.models.org import Account, Employee
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView, stored_identity_provider

logger = logging.getLogger(__name__)


def expired_access(session: Session, now: datetime) -> Sequence[Row[int, int, str, str]]:
    """Membership id, employee id and code, and resource code, oldest first, unlocked."""
    return session.execute(
        select(
            GroupMembership.id,
            Employee.id.label("employee_id"),
            Employee.code,
            Resource.code.label("resource_code"),
        )
        .join(Account, Account.id == GroupMembership.account_id)
        .join(Employee, Employee.id == Account.employee_id)
        .join(Resource, Resource.access_group_id == GroupMembership.group_id)
        .where(GroupMembership.expires_at <= now)
        .order_by(GroupMembership.expires_at, GroupMembership.id)
    ).all()


def _remove(
    session: Session,
    ctx: ActionContext,
    membership_id: int,
    decision: Decision,
    clock: Clock,
) -> bool:
    """False when somebody else removed it meanwhile."""
    membership = session.scalars(
        select(GroupMembership)
        .where(GroupMembership.id == membership_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    if membership is None:
        return False
    account = session.get_one(Account, membership.account_id)
    resource = session.scalars(
        select(Resource)
        .join(Group, Group.id == Resource.access_group_id)
        .where(Group.id == membership.group_id)
    ).one()
    assert membership.expires_at is not None  # noqa: S101 - selected by it
    record_expiry(
        session, ctx, clock, decision, resource, account, local_iso(membership.expires_at)
    )
    return True


def record_expiry(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    resource: Resource,
    account: Account,
    expired_at: str,
) -> ServiceResult:
    """Write down an allowed removal: the membership and the audit row. The membership may already
    be gone from the copy of an external system."""
    session.execute(
        delete(GroupMembership).where(
            GroupMembership.group_id == resource.access_group_id,
            GroupMembership.account_id == account.id,
        )
    )
    employee = session.get_one(Employee, account.employee_id)
    audit.succeed(
        session,
        clock,
        ctx,
        ActionType.EXPIRE_ACCESS,
        decision,
        audit.AuditTarget("resource", resource.id),
        details={
            "resource_code": resource.code,
            "employee_code": employee.code,
            "expired_at": expired_at,
        },
    )
    return ServiceResult(decision, {"resource_code": resource.code})


def expire_access(
    session: Session, ctx: ActionContext, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """Safe to repeat. ``data`` lists ``employee:resource`` under ``revoked``, ``overdue`` (left
    for the external account system) and ``skipped`` (failed, rolled back and logged)."""
    if ctx.channel != "system":
        raise ForbiddenError("system_only", "Chỉ tác vụ hệ thống mới gỡ quyền hết hạn.")
    action = Action(type=ActionType.EXPIRE_ACCESS)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return audit.deny(
            session, clock, ctx, action.type, decision, audit.AuditTarget("resource", None)
        )
    external = stored_identity_provider(session) != IdentityProvider.SIMULATED.value
    report: dict[str, list[str]] = {"revoked": [], "overdue": [], "skipped": []}
    for row in expired_access(session, clock.now()):
        name = f"{row.code}:{row.resource_code}"
        if external:
            logger.warning("access past its expiry waits for the worker: %s", name)
            report["overdue"].append(name)
            continue
        try:
            with session.begin_nested():
                if _remove(session, ctx, row.id, decision=decision, clock=clock):
                    report["revoked"].append(name)
        except Exception as error:  # one bad row must not stop the job
            logger.error("access expiry skipped %s: %s", name, type(error).__name__)
            report["skipped"].append(name)
    return ServiceResult(decision, report)
