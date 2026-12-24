"""What happens to the open requests of somebody who leaves (BR-12, BR-13): in the transaction
that offboards them, waiting approvals and catalogue requests are closed and nothing more is
granted or delivered. Incident tickets are left alone.

Lock order: quota lock of the person, their approval requests (``lock_requests_of``), then their
employee and account rows, the order ``approvals.decide`` uses.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.models.catalog import CatalogRequest
from helpdesk.models.enums import ApprovalStatus, CatalogRequestStatus, TicketStatus
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.policy.context import ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.services import audit
from helpdesk.services.context import system_context
from helpdesk.services.requests import approvals, catalog_state
from helpdesk.services.tickets import transitions

_LEFT = "requester_left"


def lock_requests_of(session: Session, employee_id: int) -> None:
    session.execute(
        select(ApprovalRequest.id)
        .where(ApprovalRequest.requester_id == employee_id)
        .order_by(ApprovalRequest.id)
        .with_for_update()
    )


def cancel_open_requests(
    session: Session,
    ctx: ActionContext,
    employee_id: int,
    *,
    decision: Decision,
    clock: Clock,
) -> list[str]:
    """``decision`` is the one that allowed the offboarding. Returns the ticket numbers closed.
    The caller holds the locks named above."""
    actor = system_context(ctx)
    closed: list[str] = []
    waiting = session.scalars(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.requester_id == employee_id,
            ApprovalRequest.status == ApprovalStatus.PENDING.value,
        )
        .order_by(ApprovalRequest.id)
        .execution_options(populate_existing=True)
    ).all()
    for approval in waiting:
        approvals.close_for_leaver(session, actor, approval, _LEFT, clock=clock)
        ticket = session.get_one(Ticket, approval.ticket_id)
        audit.succeed(
            session,
            clock,
            actor,
            ActionType.EXPIRE_APPROVAL,
            decision,
            audit.AuditTarget("approval", approval.id, ticket.id),
            details={"approval_number": approval.number, "reason": _LEFT},
        )
        closed.append(ticket.number)
    queued = session.scalars(
        select(CatalogRequest.id)
        .where(
            CatalogRequest.employee_id == employee_id,
            CatalogRequest.status == CatalogRequestStatus.QUEUED.value,
        )
        .order_by(CatalogRequest.id)
    ).all()
    for request_id in queued:
        number = _cancel_queued(session, actor, request_id, decision=decision, clock=clock)
        if number is not None:
            closed.append(number)
    return closed


def _cancel_queued(
    session: Session,
    ctx: ActionContext,
    request_id: int,
    *,
    decision: Decision,
    clock: Clock,
) -> str | None:
    """None when IT delivered or cancelled it while this waited for its ticket."""
    request = session.get_one(CatalogRequest, request_id)
    ticket = session.scalars(
        select(Ticket)
        .where(Ticket.id == request.ticket_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    session.refresh(request)
    if request.status != CatalogRequestStatus.QUEUED.value:
        return None
    transitions.change_status(
        session,
        ctx,
        ticket,
        TicketStatus.CANCELLED,
        clock=clock,
        note=_LEFT,
        announce=False,
    )
    catalog_state.move(session, request, CatalogRequestStatus.CANCELLED, clock)
    audit.succeed(
        session,
        clock,
        ctx,
        ActionType.CANCEL_CATALOG_REQUEST,
        decision,
        audit.AuditTarget("catalog_request", request.id, ticket.id),
        details={"ticket_number": ticket.number, "reason": _LEFT},
    )
    return ticket.number
