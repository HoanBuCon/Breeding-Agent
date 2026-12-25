"""The requester answers on their own ticket, wherever IT works on it: on the portal (FR-INT-08),
where the words go to the ticket only and never to the conversation the agent reads (FR-INT-09),
or through the agent, which passes on what they typed in the chat (FR-TKT-10). Never commits.
"""

import unicodedata
from datetime import timedelta

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError, InvalidInputError, NotFoundError, RateLimitedError
from helpdesk.models.conversations import RequesterMessage
from helpdesk.models.enums import TERMINAL_TICKET_STATUSES, TicketEventType, TicketStatus
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.desk import ticket_views
from helpdesk.services.identity import secret_filter
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import filing, history, transitions

MAX_REPLY_CHARS = 1000
# Every reply is pushed to the external desk, so one person cannot flood it.
REPLIES_PER_EMPLOYEE = 20
REPLY_QUOTA_WINDOW = timedelta(hours=1)


def can_reply(status: str) -> bool:
    return TicketStatus(status) not in TERMINAL_TICKET_STATUSES


def _enforce_reply_quota(session: Session, whose: ColumnElement[bool], clock: Clock) -> None:
    """``whose`` picks the tickets that share the allowance; only requesters reply on them."""
    sent = session.execute(
        select(func.count())
        .select_from(TicketEvent)
        .join(Ticket, Ticket.id == TicketEvent.ticket_id)
        .where(
            TicketEvent.event_type == TicketEventType.REQUESTER_REPLY.value,
            whose,
            TicketEvent.created_at > clock.now() - REPLY_QUOTA_WINDOW,
        )
    ).scalar_one()
    if sent >= REPLIES_PER_EMPLOYEE:
        raise RateLimitedError(
            "reply_rate_limited",
            "Bạn đã gửi quá nhiều lời nhắn trong một giờ. Vui lòng thử lại sau.",
        )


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
    if ctx.actor_employee_id is not None:
        # Before the row lock (the lock order of core.db), and held until the reply is counted.
        lock_employee_quota(session, ctx.actor_employee_id)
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
    words = _checked_words(ticket, text)
    _enforce_reply_quota(session, Ticket.requester_id == ctx.actor_employee_id, clock)
    return _record_reply(session, ctx, ticket, words, decision, clock=clock, secret=secret)


def _checked_words(ticket: Ticket, text: str) -> str:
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
    return words


def _record_reply(
    session: Session,
    ctx: ActionContext,
    ticket: Ticket,
    words: str,
    decision: Decision,
    *,
    clock: Clock,
    secret: str,
    summary: str | None = None,
) -> ServiceResult:
    action_type = ActionType.REPLY_TO_TICKET
    redaction = secret_filter.redact_secrets(
        session,
        ticket.conversation_id,
        words,
        clock=clock,
        secret=secret,
        employee_id=ctx.actor_employee_id,
    )
    now = clock.now()
    payload = {"text": redaction.text} | ({"summary": summary} if summary else {})
    history.add_event(session, ctx, ticket, TicketEventType.REQUESTER_REPLY, now, payload)
    ticket.updated_at = now
    if ticket.status == TicketStatus.PENDING_USER.value:
        transitions.change_status(session, ctx, ticket, TicketStatus.IN_PROGRESS, clock=clock)
    session.flush()
    details = {"ticket_number": ticket.number, "redacted": redaction.redacted}
    audit.succeed(
        session, clock, ctx, action_type, decision, audit.on_ticket(ticket), details=details
    )
    return ServiceResult(decision=decision, data=history.ticket_data(ticket))


def _plain(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _typed_in_conversation(session: Session, conversation_id: int, words: str) -> bool:
    """Whether the person typed exactly these words, apart from case and spacing."""
    typed = session.scalars(
        select(RequesterMessage.content).where(RequesterMessage.conversation_id == conversation_id)
    )
    wanted = _plain(words)
    return any(wanted in _plain(message) for message in typed)


def _already_on_ticket(session: Session, ticket: Ticket, words: str) -> bool:
    return (
        session.scalars(
            select(TicketEvent.id).where(
                TicketEvent.ticket_id == ticket.id,
                TicketEvent.event_type == TicketEventType.REQUESTER_REPLY.value,
                TicketEvent.payload["text"].astext == words,
            )
        ).first()
        is not None
    )


def pass_on_to_ticket(
    session: Session,
    ctx: ActionContext,
    number: str,
    quote: str,
    summary: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
    secret: str,
) -> ServiceResult:
    """The agent puts what the person typed in this conversation on their open ticket (FR-TKT-10).

    IT reads it as the requester's own words, so ``quote`` must be found in what they typed; the
    model cannot add or reword anything. ``summary`` is the model's reading of where the ticket
    stands now. It is kept with this event, for IT only: the description stays as filed, and the
    summary an approver decides on (``Ticket.agent_summary``) must not change under them. A ticket
    of another conversation gets no summary, since the model has not read what is on it. A ticket
    that is neither of this conversation nor of the logged-in person is reported as not found.
    """
    employee_id = ctx.authenticated_employee_id
    if employee_id is not None:
        lock_employee_quota(session, employee_id)
    ticket = ticket_views.ticket_by_number(session, number, lock=True)
    if ticket is None or ctx.conversation_id is None:
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    action = Action(type=ActionType.REPLY_TO_TICKET, ticket_id=ticket.id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    words = _checked_words(ticket, quote)
    filing.check_text(summary, "tóm tắt", filing.MAX_TEXT_CHARS)
    if not _typed_in_conversation(session, ctx.conversation_id, words):
        raise InvalidInputError(
            "not_the_users_words",
            "Đoạn này không có nguyên văn trong tin nhắn của người dùng nên chưa ghi. Chép đúng "
            "từng chữ một đoạn liền nhau họ đã gõ, không sửa lỗi gõ, không tóm tắt.",
        )
    if _already_on_ticket(session, ticket, words):
        return ServiceResult(decision, {**history.ticket_data(ticket), "already_added": True})
    # Without a login the conversation is the person; its tickets belong to nobody else.
    whose = (
        Ticket.requester_id == employee_id
        if employee_id is not None
        else Ticket.conversation_id == ctx.conversation_id
    )
    _enforce_reply_quota(session, whose, clock)
    result = _record_reply(
        session,
        ctx,
        ticket,
        words,
        decision,
        clock=clock,
        secret=secret,
        summary=summary if ticket.conversation_id == ctx.conversation_id else None,
    )
    return ServiceResult(decision, {**result.data, "already_added": False})
