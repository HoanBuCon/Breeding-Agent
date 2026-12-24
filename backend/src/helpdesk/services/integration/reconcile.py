"""Who holds something in the external account system that nothing here explains (FR-IDP-12).
Reports only; it never takes anything away.

A finding is one audit row when it appears and one when it is gone, so the same thing is not
reported again while it lasts. The audit log is also where ``it_admin`` reads them.
"""

import logging
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock
from helpdesk.core.directory import DirectoryAdapter
from helpdesk.models.access import Group, GroupMembership
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import (
    AuditOutcome,
    ExternalOperationState,
    GrantedVia,
    TicketStatus,
)
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account
from helpdesk.policy.context import ActionContext
from helpdesk.services import audit
from helpdesk.services.integration.identity_steps import step_of

FOUND_ACTION = "integration.access_unexplained"
GONE_ACTION = "integration.access_explained"
ADMIN_FINDING = "administrator_not_privileged"
_CONTEXT = ActionContext(channel="system")
_GIVEN_UP = (TicketStatus.CANCELLED.value, TicketStatus.REJECTED.value)

logger = logging.getLogger(__name__)

# (casefolded username, group code or ADMIN_FINDING)
Finding = tuple[str, str]


def reconcile(
    sessions: sessionmaker[Session],
    clock: Clock,
    directory: DirectoryAdapter,
    ensure_lock: Callable[[], None],
) -> list[Finding]:
    """One pass; returns what is newly reported. Raises ``DirectoryError``, and then reports
    nothing: a part read in full could not be told from a part that is gone."""
    with sessions() as session:
        known = frozenset(session.scalars(select(Group.code)))
    # Over there first: a change made here is recorded before it is sent.
    held = directory.group_members(known)
    found = {(username, code) for username, codes in held.items() for code in codes}
    found |= {(name, ADMIN_FINDING) for name in directory.administrators_outside_privileged()}
    with sessions() as session:
        found -= _explained(session)
    if any(code != ADMIN_FINDING for _name, code in found):
        # A removal may have been completed between the two reads.
        again = directory.group_members(known)
        found = {
            (name, code)
            for name, code in found
            if code == ADMIN_FINDING or code in again.get(name, frozenset())
        }
    ensure_lock()
    with sessions() as session:
        reported = _open_findings(session)
        new = sorted(found - reported)
        for action, findings in ((FOUND_ACTION, new), (GONE_ACTION, sorted(reported - found))):
            for username, code in findings:
                _write(session, clock, action, username, code)
        session.commit()
    for username, code in new:
        logger.warning("unexplained access", extra={"account": username, "finding": code})
    return new


def _explained(session: Session) -> set[Finding]:
    """Memberships with a recorded reason, and what an unfinished operation is about to add."""
    rows = session.execute(
        select(Account.username, Group.code)
        .join(GroupMembership, GroupMembership.account_id == Account.id)
        .join(Group, Group.id == GroupMembership.group_id)
        .where(GroupMembership.granted_via != GrantedVia.DIRECTORY.value)
    )
    explained = {(username.casefold(), code) for username, code in rows}
    unfinished = session.scalars(
        select(ExternalOperation).where(
            ExternalOperation.state.in_(
                [ExternalOperationState.PENDING.value, ExternalOperationState.MANUAL.value]
            )
        )
    ).all()
    for operation in unfinished:
        if operation.state == ExternalOperationState.MANUAL.value and _given_up(session, operation):
            continue
        username = session.get_one(Account, operation.account_id).username.casefold()
        explained |= {(username, code) for code in step_of(operation).adding(session, operation)}
    return explained


def _given_up(session: Session, operation: ExternalOperation) -> bool:
    number = operation.params.get("ticket_number")
    status = session.scalars(select(Ticket.status).where(Ticket.number == number)).first()
    return status in _GIVEN_UP


def _open_findings(session: Session) -> set[Finding]:
    rows = session.scalars(
        select(AuditLog)
        .where(AuditLog.action.in_([FOUND_ACTION, GONE_ACTION]))
        .order_by(AuditLog.id)
    )
    state: dict[Finding, str] = {}
    for row in rows:
        state[(row.details["account"], row.details["finding"])] = row.action
    return {finding for finding, action in state.items() if action == FOUND_ACTION}


def _write(session: Session, clock: Clock, action: str, username: str, code: str) -> None:
    # None: nobody here has that user name
    employee_id = session.scalars(
        select(Account.employee_id).where(Account.username == username)
    ).first()
    audit.record(
        session,
        clock,
        _CONTEXT,
        action=action,
        target_type="account",
        target_id=employee_id,
        outcome=AuditOutcome.ERROR if action == FOUND_ACTION else AuditOutcome.SUCCESS,
        details={"account": username, "finding": code},
    )
