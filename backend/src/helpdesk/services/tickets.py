"""Ticket service (FR-TKT, BR-16, BR-17, FR-ID-05).

``open_ticket`` and ``change_status`` are the low level pair other services use: no policy check
and no audit of their own. ``create_ticket`` and ``escalate_to_human`` are the entry points of
tools and portal: policy check, audit, anonymous quota. Services never commit.

Who is asking is read from the context only: requester, affected employee and
``requester_verification`` are never parameters (ADR-017 item 7).
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.errors import DomainError
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import (
    SLA_PAUSED_STATUSES,
    TERMINAL_TICKET_STATUSES,
    AssignedGroup,
    AuditOutcome,
    ConversationEventKind,
    Impact,
    LockReason,
    Priority,
    RequesterVerification,
    TicketActorType,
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
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit, events, sla
from helpdesk.services import ticket_taxonomy as taxonomy
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView

MAX_SUBJECT_CHARS = 200
MAX_TEXT_CHARS = 4000
MAX_REASON_CHARS = 300
MAX_LISTED_TICKETS = 20
ANONYMOUS_TICKETS_PER_SOURCE = 3  # FR-ID-05
ANONYMOUS_QUOTA_WINDOW = timedelta(hours=1)

_UNVERIFIED = (RequesterVerification.NONE, RequesterVerification.CLAIMED)
_ENDED = ", ".join(f"'{status.value}'" for status in TERMINAL_TICKET_STATUSES)
_SELF_RESOLVED_SERVICE = "SV-12"

# Must read exactly like the predicate of uq_tickets_open_intake_key (models). Tickets that own
# a request (intake_key NULL) fall outside it, see ERD section 4.
_OPEN_INTAKE_TICKET = f"intake_key IS NOT NULL AND status NOT IN ({_ENDED})"
_STAFF_ROLES = ("it_agent", "it_admin")
_INSERT_ATTEMPTS = 2

# Read by the requester of a duplicate, so neither text names the original ticket.
_PARENT_RESOLVED_NOTICE = (
    "Yêu cầu gốc mà ticket này trùng với đã được giải quyết. Nếu vấn đề của bạn vẫn còn, hãy "
    "tạo yêu cầu mới."
)
_PARENT_DROPPED_NOTICE = (
    "Yêu cầu gốc mà ticket này trùng với đã được hủy hoặc từ chối nên sẽ không được xử lý tiếp. "
    "Nếu bạn vẫn cần hỗ trợ, hãy tạo yêu cầu mới."
)
# Keyed by the status the original reaches; also the once-only mark on the notice event.
_PARENT_NOTICES = {
    TicketStatus.RESOLVED: ("resolved", _PARENT_RESOLVED_NOTICE),
    TicketStatus.CANCELLED: ("dropped", _PARENT_DROPPED_NOTICE),
    TicketStatus.REJECTED: ("dropped", _PARENT_DROPPED_NOTICE),
}

_S = TicketStatus
# WORKFLOWS 3.1; cancelled is reachable from every open status (FR-TKT-02).
TRANSITIONS: dict[TicketStatus, frozenset[TicketStatus]] = {
    _S.NEW: frozenset({_S.TRIAGED, _S.CANCELLED}),
    _S.TRIAGED: frozenset({_S.IN_PROGRESS, _S.CANCELLED}),
    _S.IN_PROGRESS: frozenset({_S.PENDING_USER, _S.RESOLVED, _S.CANCELLED}),
    _S.PENDING_USER: frozenset({_S.IN_PROGRESS, _S.RESOLVED, _S.CANCELLED}),
    _S.PENDING_APPROVAL: frozenset({_S.RESOLVED, _S.TRIAGED, _S.REJECTED, _S.CANCELLED}),
    _S.RESOLVED: frozenset({_S.TRIAGED, _S.CLOSED}),
    _S.CLOSED: frozenset(),
    _S.REJECTED: frozenset(),
    _S.CANCELLED: frozenset(),
}
_RUNNING = (_S.NEW, _S.TRIAGED, _S.IN_PROGRESS)  # the resolution clock runs
INITIAL_STATUSES = (_S.NEW, _S.RESOLVED, _S.PENDING_APPROVAL)


@dataclass(frozen=True, slots=True)
class TicketDraft:
    type: TicketType
    service_code: str | None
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


def _actor(ctx: ActionContext) -> tuple[TicketActorType, int | None]:
    if ctx.channel == "agent":
        return TicketActorType.AGENT, None
    if ctx.channel == "system":
        return TicketActorType.SYSTEM, None
    kind = TicketActorType.STAFF if ctx.role in _STAFF_ROLES else TicketActorType.EMPLOYEE
    return kind, ctx.actor_employee_id


def ticket_data(ticket: Ticket) -> dict[str, Any]:
    return {
        "ticket_number": ticket.number,
        "status": ticket.status,
        "priority": ticket.priority,
        "assigned_group": ticket.assigned_group,
        "sla_response_due": local_iso(ticket.sla_response_due),
        "sla_resolve_due": local_iso(ticket.sla_resolve_due),
    }


def add_event(
    session: Session,
    ctx: ActionContext,
    ticket: Ticket,
    event_type: TicketEventType,
    now: datetime,
    payload: dict[str, Any] | None = None,
) -> None:
    actor_type, actor_id = _actor(ctx)
    audit.assert_safe_json(payload or {}, "ticket event")
    session.add(
        TicketEvent(
            ticket_id=ticket.id,
            actor_type=actor_type.value,
            actor_id=actor_id,
            event_type=event_type.value,
            payload=payload or {},
            created_at=now,
        )
    )
    session.flush()


def check_text(value: str | None, field: str, limit: int, *, required: bool = True) -> None:
    if value is None or not value.strip():
        if required:
            raise DomainError("invalid_ticket_text", f"Thiếu nội dung: {field}.")
        return
    if len(value) > limit:
        raise DomainError("invalid_ticket_text", f"{field} dài quá {limit} ký tự.")


def _check_draft(draft: TicketDraft) -> None:
    check_text(draft.subject, "tiêu đề", MAX_SUBJECT_CHARS)
    check_text(draft.description, "mô tả", MAX_TEXT_CHARS)
    check_text(draft.agent_summary, "tóm tắt", MAX_TEXT_CHARS, required=False)
    problem = taxonomy.classification_error(
        draft.category, draft.subcategory
    ) or taxonomy.incident_error(draft.type, draft.impact, draft.urgency)
    if problem:
        raise DomainError("invalid_ticket_classification", problem)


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
            Ticket.status.not_in([s.value for s in TERMINAL_TICKET_STATUSES]),
        )
    ).first()


def _next_number(session: Session, ticket_type: TicketType) -> str:
    prefix = taxonomy.NUMBER_PREFIX[ticket_type]
    sequence = TICKET_NUMBER_SEQUENCES[prefix]
    return f"{prefix}-{session.execute(select(sequence.next_value())).scalar_one():06d}"


def _assigned_group(session: Session, draft: TicketDraft, requester: int | None) -> AssignedGroup:
    """Account tickets of a privileged or security-held account go to IT_ADMIN (SRS 3.2.1):
    BR-04 and BR-05 leave them to IT, and L1 may not open such an account either."""
    if draft.assigned_group is not None:
        return draft.assigned_group
    if draft.category == TicketCategory.ACCOUNT and requester is not None:
        account = session.scalars(select(Account).where(Account.employee_id == requester)).first()
        if account is not None and (
            account.is_privileged or account.lock_reason == LockReason.SECURITY_HOLD
        ):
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
    add_event(
        session,
        ctx,
        ticket,
        TicketEventType.CREATED,
        now,
        {"status": ticket.status, "priority": ticket.priority},
    )


def _pause_clock(session: Session, ctx: ActionContext, ticket: Ticket, now: datetime) -> None:
    ticket.sla_paused_since = now
    add_event(session, ctx, ticket, TicketEventType.SLA_PAUSED, now)


def _resume_clock(
    session: Session, ctx: ActionContext, ticket: Ticket, paused_since: datetime, now: datetime
) -> None:
    """Moves the resolution deadline by the working time the pause lasted (FR-TKT-07).
    ``sla_paused_seconds`` counts that same working time, the amount the deadline moved."""
    due, paused = sla.shifted_by_pause(ticket.sla_resolve_due, paused_since, now)
    ticket.sla_resolve_due = due
    ticket.sla_paused_seconds += int(paused.total_seconds())
    ticket.sla_paused_since = None
    add_event(
        session,
        ctx,
        ticket,
        TicketEventType.SLA_RESUMED,
        now,
        {"paused_working_seconds": int(paused.total_seconds()), "sla_resolve_due": local_iso(due)},
    )


def _flag_breach(session: Session, ctx: ActionContext, ticket: Ticket, now: datetime) -> None:
    ticket.sla_breached = True
    add_event(session, ctx, ticket, TicketEventType.SLA_BREACHED, now)


def is_breached(ticket: Ticket, now: datetime) -> bool:
    """What people are shown: the stored flag, or a deadline that has passed since the system job
    last ran (there is no scheduler)."""
    return ticket.sla_breached or (
        TicketStatus(ticket.status) in _RUNNING and _overdue_while_running(ticket, now)
    )


def _overdue_while_running(ticket: Ticket, now: datetime) -> bool:
    return (
        not ticket.sla_breached
        and ticket.sla_paused_since is None
        and sla.is_overdue(ticket.sla_resolve_due, now)
    )


def change_status(
    session: Session,
    ctx: ActionContext,
    ticket: Ticket,
    to: TicketStatus,
    *,
    clock: Clock,
    note: str | None = None,
    announce: bool = True,
    reopen_reason: str | None = None,
    public_note: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Validated transition (WORKFLOWS 3.1) with SLA pause or resume, timestamps and events.

    A change that does not come from the agent channel is also published to the conversation
    that owns the ticket, so the agent can tell the user on the next turn. ``announce=False``
    is for a caller that publishes a more specific event for the same change. ``reopen_reason`` is
    the requester's own words; it goes to the ``reopened`` event, which the requester can read
    (``note`` is for IT and does not). ``public_note`` is likewise for the requester: a reason the
    system gives for a change nobody asked for; the conversation gets it too. ``details`` are
    extra facts for the status event that the requester does not read.

    Ending a ticket that has duplicates tells each of their requesters, once per outcome.
    """
    session.refresh(ticket, with_for_update=True)
    current = TicketStatus(ticket.status)
    if to not in TRANSITIONS[current]:
        raise DomainError(
            "invalid_ticket_transition",
            "Ticket không chuyển được từ trạng thái hiện tại sang trạng thái này.",
        )
    now = clock.now()
    paused_before = ticket.sla_paused_since is not None
    paused_after = to in SLA_PAUSED_STATUSES
    ticket.status = to.value
    ticket.updated_at = now
    if ticket.sla_paused_since is not None and not paused_after:
        _resume_clock(session, ctx, ticket, ticket.sla_paused_since, now)
    elif paused_after and not paused_before:
        _pause_clock(session, ctx, ticket, now)
    _apply_timestamps(session, ctx, ticket, current, to, now, reopen_reason)
    if to not in (TicketStatus.CLOSED, TicketStatus.REJECTED, TicketStatus.CANCELLED) and (
        _overdue_while_running(ticket, now)
    ):
        _flag_breach(session, ctx, ticket, now)
    payload: dict[str, Any] = {"from": current.value, "to": to.value, **(details or {})}
    if note:
        payload["note"] = note
    if public_note:
        payload["public_note"] = public_note
    add_event(session, ctx, ticket, TicketEventType.STATUS_CHANGED, now, payload)
    session.flush()
    if announce and ticket.conversation_id is not None and ctx.channel != "agent":
        _publish_status(session, clock, ticket.conversation_id, ticket, current, public_note)
    if to in _PARENT_NOTICES:
        _notify_duplicates(session, ctx, ticket, to, clock)


def _publish_status(
    session: Session,
    clock: Clock,
    conversation_id: int,
    ticket: Ticket,
    previous: TicketStatus,
    note: str | None,
) -> None:
    payload = {
        "ticket_number": ticket.number,
        "from_status": previous.value,
        "to_status": ticket.status,
    }
    if note:
        payload["note"] = note
    events.publish(
        session,
        clock,
        conversation_id,
        ConversationEventKind.TICKET_STATUS_CHANGED,
        payload,
    )


def _already_told(session: Session, duplicate: Ticket, outcome: str) -> bool:
    return (
        session.scalars(
            select(TicketEvent.id).where(
                TicketEvent.ticket_id == duplicate.id,
                TicketEvent.event_type == TicketEventType.LINKED.value,
                TicketEvent.payload["parent_outcome"].astext == outcome,
            )
        ).first()
        is not None
    )


def _notify_duplicates(
    session: Session, ctx: ActionContext, parent: Ticket, to: TicketStatus, clock: Clock
) -> None:
    """The duplicate keeps its own status; the event is written as the system so that it says
    nothing about who ended the original."""
    outcome, notice = _PARENT_NOTICES[to]
    system = ActionContext(channel="system", policy_mode=ctx.policy_mode)
    duplicates = session.scalars(
        select(Ticket).where(Ticket.parent_ticket_id == parent.id).order_by(Ticket.id)
    ).all()
    for duplicate in duplicates:
        if _already_told(session, duplicate, outcome):
            continue
        now = clock.now()
        duplicate.updated_at = now
        add_event(
            session,
            system,
            duplicate,
            TicketEventType.LINKED,
            now,
            {"public_note": notice, "parent_outcome": outcome},
        )
        if duplicate.conversation_id is not None:
            _publish_status(
                session,
                clock,
                duplicate.conversation_id,
                duplicate,
                TicketStatus(duplicate.status),
                notice,
            )


def _apply_timestamps(
    session: Session,
    ctx: ActionContext,
    ticket: Ticket,
    current: TicketStatus,
    to: TicketStatus,
    now: datetime,
    reopen_reason: str | None,
) -> None:
    if to == TicketStatus.RESOLVED:
        ticket.resolved_at = now
    elif to == TicketStatus.CLOSED:
        ticket.closed_at = now
    elif current == TicketStatus.RESOLVED and to == TicketStatus.TRIAGED:
        ticket.resolved_at = None
        ticket.reopen_count += 1
        payload = {"reason": reopen_reason} if reopen_reason else None
        add_event(session, ctx, ticket, TicketEventType.REOPENED, now, payload)


def mark_overdue_tickets(session: Session, ctx: ActionContext, *, clock: Clock) -> list[str]:
    """Set ``sla_breached`` on running open tickets past their deadline and return their numbers;
    for the system job (FR-TKT-07)."""
    now = clock.now()
    overdue = session.scalars(
        select(Ticket)
        .where(
            Ticket.status.in_([s.value for s in _RUNNING]),
            Ticket.sla_breached.is_(False),
            Ticket.sla_resolve_due < now,
        )
        .order_by(Ticket.id)
        .with_for_update()
    ).all()
    for ticket in overdue:
        _flag_breach(session, ctx, ticket, now)
    return [ticket.number for ticket in overdue]


def _lock_per_key(session: Session, key: str) -> None:
    session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})


def _enforce_anonymous_quota(session: Session, ctx: ActionContext, clock: Clock) -> None:
    """FR-ID-05: at most 3 tickets per source and hour for people who proved nothing.
    The count is serialised per source, otherwise parallel requests would all see 2."""
    if (
        ctx.channel == "system"
        or not ctx.source_key
        or requester_verification(ctx) not in _UNVERIFIED
    ):
        return
    _lock_per_key(session, f"ticket-quota:{ctx.source_key}")
    created = session.execute(
        select(func.count())
        .select_from(Ticket)
        .join(Conversation, Conversation.id == Ticket.conversation_id)
        .where(
            Conversation.source_key == ctx.source_key,
            Ticket.requester_verification.in_([v.value for v in _UNVERIFIED]),
            Ticket.created_at > clock.now() - ANONYMOUS_QUOTA_WINDOW,
        )
    ).scalar_one()
    if created >= ANONYMOUS_TICKETS_PER_SOURCE:
        raise DomainError(
            "ticket_rate_limited",
            "Bạn đã gửi quá nhiều yêu cầu trong một giờ. Vui lòng thử lại sau hoặc "
            "đăng nhập để tiếp tục.",
        )


def _deny(
    session: Session, ctx: ActionContext, clock: Clock, action: Action, decision: Decision
) -> ServiceResult:
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="ticket",
        target_id=None,
        outcome=AuditOutcome.DENIED,
        decision=decision,
    )
    return ServiceResult(decision)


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
            Ticket.status.not_in([s.value for s in TERMINAL_TICKET_STATUSES]),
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
        return _deny(session, ctx, clock, action, decision)
    _check_draft(draft)
    if status == TicketStatus.RESOLVED:
        _refuse_if_it_holds_the_incident(session, ctx)
    already_open = (
        _can_dedupe(ctx, draft.service_code, status)
        and draft.service_code is not None
        and _find_open_ticket(session, ctx, draft.service_code) is not None
    )
    if not already_open:
        _enforce_anonymous_quota(session, ctx, clock)
    ticket, created = open_ticket(session, ctx, draft, clock=clock, status=status)
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="ticket",
        target_id=ticket.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"ticket_number": ticket.number, "created": created},
        ticket_id=ticket.id,
    )
    return ServiceResult(decision, {**ticket_data(ticket), "already_existed": not created})


def _latest_open_ticket(session: Session, ctx: ActionContext) -> Ticket | None:
    if ctx.conversation_id is None:
        return None
    return session.scalars(
        select(Ticket)
        .where(
            Ticket.conversation_id == ctx.conversation_id,
            Ticket.status.not_in([s.value for s in TERMINAL_TICKET_STATUSES]),
        )
        .order_by(Ticket.id.desc())
        .limit(1)
        .with_for_update()
    ).first()


def _handoff_draft(summary: str) -> TicketDraft:
    return TicketDraft(
        type=TicketType.INQUIRY,
        service_code=None,
        category=TicketCategory.OTHER,
        subcategory="other",
        subject="Người dùng đề nghị gặp kỹ thuật viên",
        description=summary,
        agent_summary=summary,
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
    add_event(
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
        return _deny(session, ctx, clock, action, decision)
    if ctx.conversation_id is not None:
        _lock_per_key(session, f"escalate:{ctx.conversation_id}")
    now = clock.now()
    ticket = _latest_open_ticket(session, ctx)
    created = ticket is None
    already_escalated = ticket is not None and ticket.escalated
    if ticket is None:
        _enforce_anonymous_quota(session, ctx, clock)
        ticket, _ = open_ticket(session, ctx, _handoff_draft(summary), clock=clock)
    if not already_escalated:
        _mark_escalated(session, ctx, ticket, summary, reason, now)
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="ticket",
        target_id=ticket.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={
            "ticket_number": ticket.number,
            "created": created,
            "already_escalated": already_escalated,
        },
        ticket_id=ticket.id,
    )
    data = {**ticket_data(ticket), "escalated": True, "already_escalated": already_escalated}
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
    return [{**ticket_data(row), "type": row.type, "subject": row.subject} for row in rows]
