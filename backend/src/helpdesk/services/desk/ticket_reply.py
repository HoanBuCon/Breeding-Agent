"""The requester answers on their own ticket (FR-INT-08), wherever IT works on it. The words go
to the ticket only, never to the conversation the agent reads (FR-INT-09). Never commits.
"""

from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError, InvalidInputError, NotFoundError
from helpdesk.models.enums import TERMINAL_TICKET_STATUSES, TicketEventType, TicketStatus
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.desk import ticket_views
from helpdesk.services.identity import secret_filter
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import history, transitions

MAX_REPLY_CHARS = 1000


def can_reply(status: str) -> bool:
    return TicketStatus(status) not in TERMINAL_TICKET_STATUSES


def reply_to_ticket(
    session: Session,
    ctx: ActionContext,
    number: str,
    text: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
    secret: str,
) -> ServiceResult:
    """Add the reply with secrets removed; a ticket waiting for the requester goes back to IT.
    Someone else's ticket is reported as not found."""
    ticket = ticket_views.ticket_by_number(session, number, lock=True)
    if (
        ticket is None
        or ctx.actor_employee_id is None
        or ticket.requester_id != ctx.actor_employee_id
    ):
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    action = Action(type=ActionType.REPLY_TO_TICKET, ticket_id=ticket.id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return audit.deny(session, clock, ctx, action.type, decision, audit.on_ticket(ticket))
    if not can_reply(ticket.status):
        raise DomainError(
            "ticket_not_open",
            "Ticket đã kết thúc xử lý nên không trả lời được. Ticket vừa giải quyết thì dùng mở "
            "lại.",
        )
    words = text.strip()
    if not words or len(words) > MAX_REPLY_CHARS:
        raise InvalidInputError(
            "invalid_reply", f"Lời nhắn phải có từ 1 đến {MAX_REPLY_CHARS} ký tự."
        )
    redaction = secret_filter.redact_secrets(
        session,
        ticket.conversation_id,
        words,
        clock=clock,
        secret=secret,
        employee_id=ctx.actor_employee_id,
    )
    now = clock.now()
    history.add_event(
        session, ctx, ticket, TicketEventType.REQUESTER_REPLY, now, {"text": redaction.text}
    )
    ticket.updated_at = now
    if ticket.status == TicketStatus.PENDING_USER.value:
        transitions.change_status(session, ctx, ticket, TicketStatus.IN_PROGRESS, clock=clock)
    session.flush()
    details = {"ticket_number": ticket.number, "redacted": redaction.redacted}
    audit.succeed(
        session, clock, ctx, action.type, decision, audit.on_ticket(ticket), details=details
    )
    return ServiceResult(decision=decision, data=history.ticket_data(ticket))
