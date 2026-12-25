"""Filing tickets (FR-TKT, BR-16, BR-17, FR-ID-05).

``open_ticket`` and ``open_own_ticket`` are what other services use: no policy check and no audit
of their own. ``create_ticket`` and ``escalate_to_human`` are the entry points of
tools and portal: policy check, audit, anonymous quota. Services never commit.

Who is asking is read from the context only: requester, affected employee and
``requester_verification`` are never parameters (ADR-017 item 7).
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any, Final

from sqlalchemy import ColumnElement, and_, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_text_key
from helpdesk.core.errors import DomainError, InvalidInputError, RateLimitedError
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import (
    SLA_PAUSED_STATUSES,
    TERMINAL_TICKET_STATUSES,
    AssignedGroup,
    Impact,
    LockReason,
    Priority,
    RequesterVerification,
    TicketCategory,
    TicketEventType,
    TicketStatus,
    TicketType,
    Urgency,
)
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.models.org import Account
from helpdesk.models.schema import TICKET_NUMBER_SEQUENCES
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import history, sla, taxonomy
from helpdesk.services.tickets.taxonomy import ServiceCode

MAX_SUBJECT_CHARS = 200
MAX_TEXT_CHARS = 4000
MAX_REASON_CHARS = 300
MAX_LISTED_TICKETS = 20
ANONYMOUS_TICKETS_PER_SOURCE = 3  # FR-ID-05
ANONYMOUS_QUOTA_WINDOW = timedelta(hours=1)

_UNVERIFIED = (RequesterVerification.NONE, RequesterVerification.CLAIMED)
_ENDED = ", ".join(f"'{status.value}'" for status in TERMINAL_TICKET_STATUSES)
_SELF_RESOLVED_SERVICE: Final[ServiceCode] = "SV-12"

# Must read exactly like the predicate of uq_tickets_open_intake_key (models). Tickets that own
# a request (intake_key NULL) fall outside it, see ERD section 4.
_OPEN_INTAKE_TICKET = f"intake_key IS NOT NULL AND status NOT IN ({_ENDED})"
_INSERT_ATTEMPTS = 2
_NOT_ENDED = Ticket.status.not_in([s.value for s in TERMINAL_TICKET_STATUSES])
INITIAL_STATUSES = (TicketStatus.NEW, TicketStatus.RESOLVED, TicketStatus.PENDING_APPROVAL)


@dataclass(frozen=True, slots=True)
class TicketDraft:
    type: TicketType
    service_code: ServiceCode | None
    category: TicketCategory
    subcategory: str
    subject: str
    description: str
    impact: Impact | None = None
    urgency: Urgency | None = None
    agent_summary: str | None = None
    priority: Priority | None = None  # only server code sets it (system security alerts)
    assigned_group: AssignedGroup | None = None  # only server code sets it


def requester_verification(ctx: ActionContext) -> RequesterVerification:
    if ctx.authenticated_employee_id is not None:
        return RequesterVerification.SESSION
    if ctx.verified_employee_id is not None:
        return RequesterVerification.OTP
    if ctx.claimed_employee_id is not None:
        return RequesterVerification.CLAIMED
    return RequesterVerification.NONE


def check_text(value: str | None, field: str, limit: int, *, required: bool = True) -> None:
    if value is None or not value.strip():
        if required:
            raise InvalidInputError("invalid_ticket_text", f"Thiếu nội dung: {field}.")
        return
    if len(value) > limit:
        raise InvalidInputError("invalid_ticket_text", f"{field} dài quá {limit} ký tự.")


def _check_draft(draft: TicketDraft) -> None:
    check_text(draft.subject, "tiêu đề", MAX_SUBJECT_CHARS)
    check_text(draft.description, "mô tả", MAX_TEXT_CHARS)
    check_text(draft.agent_summary, "tóm tắt", MAX_TEXT_CHARS, required=False)
    problem = taxonomy.classification_error(
        draft.category, draft.subcategory
    ) or taxonomy.incident_error(draft.type, draft.impact, draft.urgency)
    if problem:
        raise InvalidInputError("invalid_ticket_classification", problem)


def _can_dedupe(ctx: ActionContext, service_code: str | None, status: TicketStatus) -> bool:
    return (
        ctx.channel == "agent"
        and ctx.conversation_id is not None
        and service_code is not None
        and status not in TERMINAL_TICKET_STATUSES
    )


def _find_open_ticket(session: Session, ctx: ActionContext, service_code: str) -> Ticket | None:
    return session.scalars(
        select(Ticket).where(
            Ticket.conversation_id == ctx.conversation_id,
            Ticket.intake_key == service_code,
            _NOT_ENDED,
        )
    ).first()


def _next_number(session: Session, ticket_type: TicketType) -> str:
    prefix = taxonomy.NUMBER_PREFIX[ticket_type]
    sequence = TICKET_NUMBER_SEQUENCES[prefix]
    return f"{prefix}-{session.execute(select(sequence.next_value())).scalar_one():06d}"


def _has_protected_account(session: Session, requester: int | None) -> bool:
    """BR-04 and BR-05 leave these accounts to IT, and L1 may not open them either."""
    if requester is None:
        return False
    account = session.scalars(select(Account).where(Account.employee_id == requester)).first()
    return account is not None and (
        account.is_privileged or account.lock_reason == LockReason.SECURITY_HOLD
    )


def _assigned_group(session: Session, draft: TicketDraft, requester: int | None) -> AssignedGroup:
    """Account tickets of a protected account go to IT_ADMIN (SRS 3.2.1)."""
    if draft.assigned_group is not None:
        return draft.assigned_group
    if draft.category == TicketCategory.ACCOUNT and _has_protected_account(session, requester):
        return AssignedGroup.IT_ADMIN
    return taxonomy.default_group(draft.category, draft.subcategory, draft.service_code)


def _row_values(
    session: Session,
    ctx: ActionContext,
    draft: TicketDraft,
    status: TicketStatus,
    now: datetime,
    intake_key: str | None,
) -> dict[str, Any]:
    verification = requester_verification(ctx)
    urgency = taxonomy.normalized_urgency(draft.category, draft.subcategory, draft.urgency)
    priority = draft.priority or taxonomy.computed_priority(
        draft.type, draft.impact, urgency, verification
    )
    response_due, resolve_due = sla.initial_deadlines(now, priority)
    requester = ctx.effective_employee_id
    return {
        "number": _next_number(session, draft.type),
        "type": draft.type.value,
        "service_code": draft.service_code,
        "intake_key": intake_key,
        "category": draft.category.value,
        "subcategory": draft.subcategory,
        "requester_id": requester,
        "requester_verification": verification.value,
        "affected_employee_id": requester,
        "subject": draft.subject.strip(),
        "description": draft.description.strip(),
        "agent_summary": draft.agent_summary,
        "impact": draft.impact.value if draft.impact else None,
        "urgency": urgency.value if urgency else None,
        "priority": priority.value,
        "status": status.value,
        "assigned_group": _assigned_group(session, draft, requester).value,
        "channel": ctx.channel,
        "conversation_id": ctx.conversation_id,
        "sla_response_due": response_due,
        "sla_resolve_due": resolve_due,
        "sla_paused_since": now if status in SLA_PAUSED_STATUSES else None,
        "created_at": now,
        "updated_at": now,
        "resolved_at": now if status == TicketStatus.RESOLVED else None,
    }


def _insert_ticket(
    session: Session,
    ctx: ActionContext,
    draft: TicketDraft,
    status: TicketStatus,
    now: datetime,
    *,
    intake_key: str | None,
) -> Ticket | None:
    statement = pg_insert(Ticket).values(
        **_row_values(session, ctx, draft, status, now, intake_key)
    )
    if intake_key is not None:
        statement = statement.on_conflict_do_nothing(
            index_elements=["conversation_id", "intake_key"], index_where=text(_OPEN_INTAKE_TICKET)
        )
    ticket_id = session.execute(statement.returning(Ticket.id)).scalar_one_or_none()
    return session.get(Ticket, ticket_id) if ticket_id is not None else None


def open_ticket(
    session: Session,
    ctx: ActionContext,
    draft: TicketDraft,
    *,
    clock: Clock,
    status: TicketStatus = TicketStatus.NEW,
) -> tuple[Ticket, bool]:
    """Insert a ticket. The bool is False when the open ticket of (conversation, service) was
    returned instead; that holds under races too, because the unique index decides.

    Only ``new``, ``resolved`` (self-service, kept for the record) and ``pending_approval``
    (the SLA clock starts paused) are valid first statuses.
    """
    _check_new_ticket(draft, status)
    intake_key = draft.service_code if _can_dedupe(ctx, draft.service_code, status) else None
    now = clock.now()
    for _ in range(_INSERT_ATTEMPTS):
        if intake_key is not None:
            existing = _find_open_ticket(session, ctx, intake_key)
            if existing is not None:
                return existing, False
        ticket = _insert_ticket(session, ctx, draft, status, now, intake_key=intake_key)
        if ticket is not None:
            _record_created(session, ctx, ticket, now)
            return ticket, True
    raise DomainError("ticket_conflict", "Không tạo được ticket do xung đột, vui lòng thử lại.")


def open_own_ticket(
    session: Session,
    ctx: ActionContext,
    draft: TicketDraft,
    *,
    clock: Clock,
    status: TicketStatus = TicketStatus.NEW,
) -> Ticket:
    """Insert a ticket for a request that owns it (a catalogue request, an approval). It is never
    deduplicated: one conversation can hold several such requests of the same service, and the
    callers already stop repeats by other means (the quota lock, the queued-request lookup,
    ``action_hash``)."""
    _check_new_ticket(draft, status)
    now = clock.now()
    values = _row_values(session, ctx, draft, status, now, None)
    ticket_id = session.execute(
        pg_insert(Ticket).values(**values).returning(Ticket.id)
    ).scalar_one()
    ticket = session.get_one(Ticket, ticket_id)
    _record_created(session, ctx, ticket, now)
    return ticket


def _check_new_ticket(draft: TicketDraft, status: TicketStatus) -> None:
    if status not in INITIAL_STATUSES:
        raise DomainError("invalid_ticket_status", "Trạng thái ban đầu của ticket không hợp lệ.")
    _check_draft(draft)


def _record_created(session: Session, ctx: ActionContext, ticket: Ticket, now: datetime) -> None:
    history.add_event(
        session,
        ctx,
        ticket,
        TicketEventType.CREATED,
        now,
        {"status": ticket.status, "priority": ticket.priority},
    )


def _is_self_resolved_record() -> ColumnElement[bool]:
    """An SV-12 ticket that was born ``resolved``; one handed to IT under SV-12 starts ``new``."""
    born_resolved = (
        select(TicketEvent.id)
        .where(
            TicketEvent.ticket_id == Ticket.id,
            TicketEvent.event_type == TicketEventType.CREATED.value,
            TicketEvent.payload["status"].astext == TicketStatus.RESOLVED.value,
        )
        .exists()
    )
    # IS TRUE: a ticket without a service code is not such a record.
    return and_(Ticket.service_code == _SELF_RESOLVED_SERVICE, born_resolved).is_(True)


def _enforce_anonymous_quota(
    session: Session, ctx: ActionContext, clock: Clock, *, self_resolved: bool = False
) -> None:
    """FR-ID-05: at most 3 tickets per source and hour for people who proved nothing. Records of
    incidents they fixed themselves (FR-TKT-06) have their own allowance of the same size, so they
    do not use up the one for tickets IT has to handle.
    The count is serialised per source, otherwise parallel requests would all see 2."""
    if (
        ctx.channel == "system"
        or not ctx.source_key
        or requester_verification(ctx) not in _UNVERIFIED
    ):
        return
    lock_text_key(session, f"ticket-quota:{ctx.source_key}")
    created = session.execute(
        select(func.count())
        .select_from(Ticket)
        .join(Conversation, Conversation.id == Ticket.conversation_id)
        .where(
            Conversation.source_key == ctx.source_key,
            Ticket.requester_verification.in_([v.value for v in _UNVERIFIED]),
            Ticket.created_at > clock.now() - ANONYMOUS_QUOTA_WINDOW,
            _is_self_resolved_record() if self_resolved else ~_is_self_resolved_record(),
        )
    ).scalar_one()
    if created >= ANONYMOUS_TICKETS_PER_SOURCE:
        raise RateLimitedError(
            "ticket_rate_limited",
            "Bạn đã gửi quá nhiều yêu cầu trong một giờ. Vui lòng thử lại sau hoặc "
            "đăng nhập để tiếp tục.",
        )


def create_ticket(
    session: Session, ctx: ActionContext, draft: TicketDraft, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    return _file_ticket(session, ctx, draft, policy=policy, clock=clock, status=TicketStatus.NEW)


def record_self_resolved_incident(
    session: Session, ctx: ActionContext, draft: TicketDraft, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """FR-TKT-06: keep a record of an incident the user fixed themselves. The ticket is an SV-12
    incident that starts ``resolved``, under the same rule, quota and audit as ``create_ticket``.

    Raises DomainError when IT already holds an SV-12 ticket of this conversation: that one must
    not be shadowed by a record saying the problem is gone.
    """
    draft = replace(draft, type=TicketType.INCIDENT, service_code=_SELF_RESOLVED_SERVICE)
    return _file_ticket(
        session, ctx, draft, policy=policy, clock=clock, status=TicketStatus.RESOLVED
    )


def _refuse_if_it_holds_the_incident(session: Session, ctx: ActionContext) -> None:
    if ctx.conversation_id is None:
        return
    held = session.scalars(
        select(Ticket.number)
        .where(
            Ticket.conversation_id == ctx.conversation_id,
            Ticket.service_code == _SELF_RESOLVED_SERVICE,
            _NOT_ENDED,
        )
        .order_by(Ticket.id.desc())
        .limit(1)
    ).first()
    if held is not None:
        raise DomainError(
            "ticket_already_with_it",
            f"IT đang giữ ticket {held} cho sự cố trong hội thoại này nên không ghi nhận là đã "
            "tự khắc phục. Hãy báo số ticket này cho người dùng.",
        )


def _file_ticket(
    session: Session,
    ctx: ActionContext,
    draft: TicketDraft,
    *,
    policy: PolicyEngine,
    clock: Clock,
    status: TicketStatus,
) -> ServiceResult:
    action = Action(type=ActionType.CREATE_TICKET)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return audit.deny(session, clock, ctx, action.type, decision, audit.on_ticket(None))
    _check_draft(draft)
    if status == TicketStatus.RESOLVED:
        _refuse_if_it_holds_the_incident(session, ctx)
    already_open = (
        _can_dedupe(ctx, draft.service_code, status)
        and draft.service_code is not None
        and _find_open_ticket(session, ctx, draft.service_code) is not None
    )
    if not already_open:
        _enforce_anonymous_quota(session, ctx, clock, self_resolved=status == TicketStatus.RESOLVED)
    ticket, created = open_ticket(session, ctx, draft, clock=clock, status=status)
    audit.succeed(
        session,
        clock,
        ctx,
        action.type,
        decision,
        audit.on_ticket(ticket),
        details={"ticket_number": ticket.number, "created": created},
    )
    return ServiceResult(decision, {**history.ticket_data(ticket), "already_existed": not created})


def _latest_open_ticket(session: Session, ctx: ActionContext) -> Ticket | None:
    if ctx.conversation_id is None:
        return None
    return session.scalars(
        select(Ticket)
        .where(
            Ticket.conversation_id == ctx.conversation_id,
            _NOT_ENDED,
        )
        .order_by(Ticket.id.desc())
        .limit(1)
        .with_for_update()
    ).first()


def _handoff_draft(session: Session, ctx: ActionContext, summary: str) -> TicketDraft:
    """A handoff has no category, so the topic may be the account itself: for a protected
    account it goes straight to the only group that may act on it (SRS 3.2.1)."""
    protected = _has_protected_account(session, ctx.effective_employee_id)
    return TicketDraft(
        type=TicketType.INQUIRY,
        service_code=None,
        category=TicketCategory.OTHER,
        subcategory="other",
        subject="Người dùng đề nghị gặp kỹ thuật viên",
        description=summary,
        agent_summary=summary,
        assigned_group=AssignedGroup.IT_ADMIN if protected else None,
    )


def _mark_escalated(
    session: Session,
    ctx: ActionContext,
    ticket: Ticket,
    summary: str,
    reason: str,
    now: datetime,
) -> None:
    ticket.escalated = True
    ticket.updated_at = now
    history.add_event(
        session, ctx, ticket, TicketEventType.ESCALATED, now, {"reason": reason, "summary": summary}
    )


def escalate_to_human(
    session: Session,
    ctx: ActionContext,
    *,
    summary: str,
    reason: str,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """Hand the conversation to a technician (FR-CHAT-03).

    With an open ticket in the conversation (the latest one) that ticket is flagged and keeps
    its status and queue; otherwise a new inquiry ticket is opened already flagged. A second
    call changes nothing. The quota is skipped on the system channel: a handoff caused by a
    failure must still work.
    """
    check_text(summary, "tóm tắt", MAX_TEXT_CHARS)
    check_text(reason, "lý do", MAX_REASON_CHARS)
    action = Action(type=ActionType.ESCALATE)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return audit.deny(session, clock, ctx, action.type, decision, audit.on_ticket(None))
    if ctx.conversation_id is not None:
        lock_text_key(session, f"escalate:{ctx.conversation_id}")
    now = clock.now()
    ticket = _latest_open_ticket(session, ctx)
    created = ticket is None
    already_escalated = ticket is not None and ticket.escalated
    if ticket is None:
        _enforce_anonymous_quota(session, ctx, clock)
        ticket, _ = open_ticket(session, ctx, _handoff_draft(session, ctx, summary), clock=clock)
    if not already_escalated:
        _mark_escalated(session, ctx, ticket, summary, reason, now)
    audit.succeed(
        session,
        clock,
        ctx,
        action.type,
        decision,
        audit.on_ticket(ticket),
        details={
            "ticket_number": ticket.number,
            "created": created,
            "already_escalated": already_escalated,
        },
    )
    data = {
        **history.ticket_data(ticket),
        "escalated": True,
        "already_escalated": already_escalated,
    }
    return ServiceResult(decision, data)


def list_my_tickets(
    session: Session,
    ctx: ActionContext,
    *,
    status: TicketStatus | None = None,
    limit: int = MAX_LISTED_TICKETS,
) -> list[dict[str, Any]]:
    """Newest first; only tickets whose requester is the effective employee of the context."""
    requester = ctx.effective_employee_id
    if requester is None:
        return []
    query = select(Ticket).where(Ticket.requester_id == requester)
    if status is not None:
        query = query.where(Ticket.status == status.value)
    rows = session.scalars(
        query.order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(
            min(limit, MAX_LISTED_TICKETS)
        )
    )
    return [{**history.ticket_data(row), "type": row.type, "subject": row.subject} for row in rows]
