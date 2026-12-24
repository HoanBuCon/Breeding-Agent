"""Taking away access whose time ran out when accounts live in an external system (FR-ACCESS-05).

The worker starts each removal and carries it out like any other two-step change. BR-03 is not
involved: the action is ``access.expire``, which only the ``system`` channel may take.
"""

import logging
from collections.abc import Callable

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.config import PolicyMode
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.directory import DirectoryError
from helpdesk.core.errors import DomainError
from helpdesk.models.access import GroupMembership
from helpdesk.models.enums import ExternalOperationKind, ExternalOperationState, TicketStatus
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import Ticket
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.integration.identity_operations import IdentityOperations
from helpdesk.services.integration.identity_steps import EXPIRED_AT
from helpdesk.services.requests.access_expiry import expired_access
from helpdesk.services.result import PendingChange
from helpdesk.services.state_view import SqlStateView

logger = logging.getLogger(__name__)


def remove_expired_access(
    session_factory: sessionmaker[Session],
    clock: Clock,
    operations: IdentityOperations,
    policy: PolicyEngine,
    ensure_lock: Callable[[], None],
    *,
    policy_mode: PolicyMode = "enforce",
) -> None:
    """One pass. What cannot be started now is logged and met again on the next pass."""
    ctx = ActionContext(channel="system", policy_mode=policy_mode, request_id="access-expiry")
    with session_factory() as session:
        due = expired_access(session, clock.now())
    for row in due:
        ensure_lock()
        try:
            started = _start(
                session_factory, clock, operations, policy, ctx, row.id, row.employee_id
            )
        except (DirectoryError, DomainError) as error:
            logger.warning(
                "access expiry not started: %s:%s (%s)", row.code, row.resource_code, error.code
            )
            continue
        if started is not None:
            operations.carry_out(*started)


def _start(
    session_factory: sessionmaker[Session],
    clock: Clock,
    operations: IdentityOperations,
    policy: PolicyEngine,
    ctx: ActionContext,
    membership_id: int,
    employee_id: int,
) -> tuple[int, int] | None:
    """Record the removal; the operation and its attempt when it is to be carried out now."""
    observation = operations.observe(employee_id, changing=True)
    with session_factory() as session:
        lock_employee_quota(session, employee_id)
        operations.refresher(observation)(session)
        change = _change(session, clock, policy, ctx, membership_id, employee_id)
        if change is None:
            session.commit()
            return None
        operation, is_new = operations.record(session, change, observation)
        session.commit()
        if not is_new or operation.state != ExternalOperationState.PENDING.value:
            return None
        return operation.id, operation.attempts


def _change(
    session: Session,
    clock: Clock,
    policy: PolicyEngine,
    ctx: ActionContext,
    membership_id: int,
    employee_id: int,
) -> PendingChange | None:
    """None when there is nothing left to remove, or somebody already deals with it."""
    row = next((r for r in expired_access(session, clock.now()) if r.id == membership_id), None)
    if row is None:
        return None
    membership = session.get_one(GroupMembership, membership_id)
    assert membership.expires_at is not None  # noqa: S101 - selected by it
    expired_at = local_iso(membership.expires_at)
    if _is_handed_over(session, employee_id, row.resource_code, expired_at):
        return None
    action = Action(
        type=ActionType.EXPIRE_ACCESS,
        resource_code=row.resource_code,
        target_employee_id=employee_id,
    )
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        raise DomainError(decision.reason, "Quy tắc không cho gỡ quyền hết hạn.")
    return PendingChange(
        ExternalOperationKind.REVOKE_ACCESS,
        employee_id,
        membership.account_id,
        ctx,
        decision,
        target_code=row.resource_code,
        params={EXPIRED_AT: expired_at},
    )


def _is_handed_over(
    session: Session, employee_id: int, resource_code: str, expired_at: str
) -> bool:
    """Whether this very expiry is under way or was left to an IT admin. A failed one is tried
    again once its ticket is resolved, so that a lasting failure does not file a ticket per pass."""
    solved = select(Ticket.number).where(
        Ticket.status.in_([TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value])
    )
    found = session.scalars(
        select(ExternalOperation.id).where(
            ExternalOperation.kind == ExternalOperationKind.REVOKE_ACCESS.value,
            ExternalOperation.employee_id == employee_id,
            ExternalOperation.target_code == resource_code,
            ExternalOperation.params[EXPIRED_AT].astext == expired_at,
            or_(
                ExternalOperation.state.in_(
                    [ExternalOperationState.PENDING.value, ExternalOperationState.MANUAL.value]
                ),
                and_(
                    ExternalOperation.state == ExternalOperationState.FAILED.value,
                    ExternalOperation.params["ticket_number"].astext.not_in(solved),
                ),
            ),
        )
    )
    return found.first() is not None
