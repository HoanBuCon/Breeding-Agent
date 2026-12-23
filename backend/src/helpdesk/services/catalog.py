"""Catalogue of software and devices (SV-06..08, FR-CAT, BR-10).

One service for every kind of item: what differs between items is data (``catalog_items``), not
code. ``request_item`` follows the pattern of ``services/access.py``. BR-10 routes the request:
queue it for L1 at once (SV-06) or ask the approver (SV-07, ``services/approvals.py``). An item
that is banned is refused; one that is not in the catalogue is refused with a hint, and the agent
files an inquiry for IT with ``create_ticket`` (SV-08).

Every catalogue request has its own ticket (``tickets.open_own_ticket``, never deduplicated), so
one conversation can hold several open requests of the same service. Repeats of one item are
stopped by the employee quota lock and the queued-request lookup.

``services/catalog_state.py`` owns the status of a request; this module drives it for the cases
that start from a person (request, cancel, complete). The approval side drives it through
``services/approval_actions``.
"""

import logging
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError
from helpdesk.models.catalog import CatalogItem, CatalogRequest
from helpdesk.models.enums import (
    STAFF_ROLES,
    ApprovalActionType,
    AuditOutcome,
    CatalogKind,
    CatalogRequestStatus,
    Priority,
    TicketCategory,
    TicketEventType,
    TicketStatus,
    TicketType,
)
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import approvals, audit, catalog_state, tickets
from helpdesk.services.fuzzy_match import matching_rows
from helpdesk.services.knowledge.normalize import normalize, tokenize
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.ticket_taxonomy import ServiceCode
from helpdesk.services.tickets import TicketDraft

MAX_SEARCH_RESULTS = 10
MAX_QUERY_CHARS = 100
QUEUED_SERVICE: Final[ServiceCode] = "SV-06"
APPROVAL_SERVICE: Final[ServiceCode] = "SV-07"
QUEUED_ITEM_PRIORITY = Priority.P4  # SRS 3.2.1: items allowed without approval are low priority

_CANCELLABLE = (CatalogRequestStatus.PENDING_APPROVAL, CatalogRequestStatus.QUEUED)
_NOT_RESTORED_NOTE = "Yêu cầu danh mục đi kèm không được khôi phục khi mở lại ticket: {reason}"

logger = logging.getLogger(__name__)


def _item_data(item: CatalogItem) -> dict[str, Any]:
    return {
        "code": item.code,
        "name": item.name,
        "kind": item.kind,
        "category": item.kind,
        "subcategory": item.subcategory,
        "vendor": item.vendor,
        "policy": item.policy,
        "policy_note": item.policy_note,
    }


def search_catalog(
    session: Session, query: str, kind: CatalogKind | None = None
) -> list[dict[str, Any]]:
    """Items whose code, name, vendor or other names match ``query`` (FR-CAT-01); codes that
    equal the query come first. Raises DomainError for a blank query."""
    query = query[:MAX_QUERY_CHARS]
    if not tokenize(query):
        raise DomainError("invalid_query", "Cần nhập tên hoặc mã món để tìm.")
    statement = select(CatalogItem).order_by(CatalogItem.code)
    if kind is not None:
        statement = statement.where(CatalogItem.kind == kind.value)
    items = session.scalars(statement).all()
    hits = matching_rows(
        query,
        [(item, f"{item.code} {item.name} {item.vendor} {item.aliases}") for item in items],
    )
    wanted_code = normalize(query).strip()
    hits.sort(key=lambda item: normalize(item.code) != wanted_code)
    return [_item_data(item) for item in hits[:MAX_SEARCH_RESULTS]]


def _record(
    session: Session,
    clock: Clock,
    ctx: ActionContext,
    action_type: ActionType,
    outcome: AuditOutcome,
    decision: Decision,
    *,
    details: dict[str, Any],
    ticket_id: int | None = None,
    item: CatalogItem | None = None,
) -> None:
    audit.record(
        session,
        clock,
        ctx,
        action=action_type.value,
        target_type="catalog_item",
        target_id=item.id if item is not None else None,
        outcome=outcome,
        decision=decision,
        details=details,
        ticket_id=ticket_id,
    )


def _ticket_draft(
    item: CatalogItem, justification: str, service_code: ServiceCode, priority: Priority | None
) -> TicketDraft:
    return TicketDraft(
        type=TicketType.SERVICE_REQUEST,
        service_code=service_code,
        category=TicketCategory(item.kind),
        subcategory=item.subcategory,
        subject=f"Yêu cầu {item.name}"[: tickets.MAX_SUBJECT_CHARS],
        description=(
            f"Yêu cầu món {item.code} trong danh mục. Lý do người yêu cầu nêu: {justification}"
        ),
        priority=priority,
    )


def _new_request(
    session: Session,
    clock: Clock,
    employee_id: int,
    item: CatalogItem,
    justification: str,
    ticket: Ticket,
    status: CatalogRequestStatus,
) -> CatalogRequest:
    now = clock.now()
    request = CatalogRequest(
        employee_id=employee_id,
        item_id=item.id,
        justification=justification,
        status=status.value,
        ticket_id=ticket.id,
        created_at=now,
        updated_at=now,
    )
    session.add(request)
    session.flush()
    return request


def _result_data(result: str, item: CatalogItem, ticket: Ticket) -> dict[str, Any]:
    return {
        "result": result,
        "item_code": item.code,
        "item_name": item.name,
        "ticket_number": ticket.number,
    }


def _queued_request(session: Session, employee_id: int, item: CatalogItem) -> CatalogRequest | None:
    return session.scalars(
        select(CatalogRequest).where(
            CatalogRequest.employee_id == employee_id,
            CatalogRequest.item_id == item.id,
            CatalogRequest.status == CatalogRequestStatus.QUEUED.value,
        )
    ).first()


def _already_queued(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    item: CatalogItem,
    request: CatalogRequest,
) -> ServiceResult:
    ticket = session.get_one(Ticket, request.ticket_id)
    unchanged = Decision(outcome="allow", rule_ids=decision.rule_ids, reason="already_queued")
    _record(
        session,
        clock,
        ctx,
        ActionType.REQUEST_CATALOG_ITEM,
        AuditOutcome.SUCCESS,
        unchanged,
        details={"item_code": item.code, "ticket_number": ticket.number},
        ticket_id=ticket.id,
        item=item,
    )
    return ServiceResult(unchanged, _result_data("already_queued", item, ticket))


def _queue_now(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    item: CatalogItem,
    employee_id: int,
    justification: str,
) -> ServiceResult:
    ticket = tickets.open_own_ticket(
        session,
        ctx,
        _ticket_draft(item, justification, QUEUED_SERVICE, QUEUED_ITEM_PRIORITY),
        clock=clock,
    )
    tickets.change_status(
        session, approvals.system_context(ctx), ticket, TicketStatus.TRIAGED, clock=clock
    )
    _new_request(
        session, clock, employee_id, item, justification, ticket, CatalogRequestStatus.QUEUED
    )
    _record(
        session,
        clock,
        ctx,
        ActionType.REQUEST_CATALOG_ITEM,
        AuditOutcome.SUCCESS,
        decision,
        details={"item_code": item.code, "ticket_number": ticket.number},
        ticket_id=ticket.id,
        item=item,
    )
    return ServiceResult(decision, _result_data("queued", item, ticket))


def _ask_approver(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    item: CatalogItem,
    employee_id: int,
    justification: str,
) -> ServiceResult:
    pending = approvals.create_request(
        session,
        ctx,
        ticket_draft=_ticket_draft(item, justification, APPROVAL_SERVICE, None),
        action_type=ApprovalActionType.FULFIL_CATALOG_ITEM,
        params={"beneficiary_employee_id": employee_id, "item_code": item.code},
        justification=justification,
        decision=decision,
        clock=clock,
    )
    if pending.created:
        request = _new_request(
            session,
            clock,
            employee_id,
            item,
            justification,
            pending.ticket,
            CatalogRequestStatus.PENDING_APPROVAL,
        )
        pending.approval.catalog_request_id = request.id
        session.flush()
    _record(
        session,
        clock,
        ctx,
        ActionType.REQUEST_CATALOG_ITEM,
        AuditOutcome.SUCCESS,
        decision,
        details={
            "item_code": item.code,
            "approval_number": pending.approval.number,
            "ticket_number": pending.ticket.number,
            "already_pending": not pending.created,
        },
        ticket_id=pending.ticket.id,
        item=item,
    )
    data = _result_data(
        "pending_approval" if pending.created else "already_pending", item, pending.ticket
    )
    data["approval_number"] = pending.approval.number
    data["approver_name"] = pending.approver_name
    return ServiceResult(decision, data)


def request_item(
    session: Session,
    ctx: ActionContext,
    *,
    item_code: str,
    justification: str,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """SV-06 / SV-07 for the effective employee of the context.

    ``data["result"]`` is ``queued``, ``already_queued``, ``pending_approval`` or
    ``already_pending``. A refusal (banned item, device limit, item not in the catalogue) comes
    back as the decision. Raises DomainError for a blank or oversized justification and when the
    conversation already holds an open request of the same service.
    """
    reason = approvals.clean_justification(justification)
    code = item_code.strip().upper()
    employee_id = ctx.effective_employee_id
    if employee_id is not None:
        lock_employee_quota(session, employee_id)
    action = Action(type=ActionType.REQUEST_CATALOG_ITEM, item_code=code)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome not in ("allow", "needs_approval") or employee_id is None:
        _record(
            session,
            clock,
            ctx,
            action.type,
            AuditOutcome.DENIED,
            decision,
            details={"item_code": code},
        )
        return ServiceResult(decision)
    item = session.scalars(select(CatalogItem).where(CatalogItem.code == code)).first()
    if item is None:
        raise DomainError("item_not_found", "Không tìm thấy món bạn yêu cầu trong danh mục.")
    queued = _queued_request(session, employee_id, item)
    if queued is not None:
        return _already_queued(session, ctx, clock, decision, item, queued)
    if decision.outcome == "allow":
        return _queue_now(session, ctx, clock, decision, item, employee_id, reason)
    return _ask_approver(session, ctx, clock, decision, item, employee_id, reason)


def _deny_unchanged(
    session: Session, ctx: ActionContext, clock: Clock, action: Action, decision: Decision
) -> ServiceResult:
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="catalog_request",
        target_id=action.catalog_request_id,
        outcome=AuditOutcome.DENIED,
        decision=decision,
    )
    return ServiceResult(decision)


def _record_change(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    action: Action,
    decision: Decision,
    request: CatalogRequest,
) -> ServiceResult:
    ticket = session.get_one(Ticket, request.ticket_id)
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="catalog_request",
        target_id=request.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"ticket_number": ticket.number, "status": request.status},
        ticket_id=ticket.id,
    )
    return ServiceResult(
        decision,
        {
            "ticket_number": ticket.number,
            "request_status": request.status,
            "ticket_status": ticket.status,
        },
    )


def cancel_request(
    session: Session, ctx: ActionContext, request_id: int, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """The requester withdraws a request that is waiting for approval or queued; its ticket is
    cancelled with it. Raises DomainError for a request that is not theirs (reported as not
    found) or that has already been delivered or closed."""
    action = Action(type=ActionType.CANCEL_CATALOG_REQUEST, catalog_request_id=request_id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return _deny_unchanged(session, ctx, clock, action, decision)
    request = session.get(CatalogRequest, request_id)
    if request is None or request.employee_id != ctx.effective_employee_id:
        raise DomainError("catalog_request_not_found", "Không tìm thấy yêu cầu này của bạn.")
    if CatalogRequestStatus(request.status) not in _CANCELLABLE:
        raise DomainError(
            "catalog_request_not_cancellable", "Yêu cầu này đã xử lý xong nên không thể hủy."
        )
    if request.status == CatalogRequestStatus.PENDING_APPROVAL.value:
        _withdraw_approval(session, ctx, request, clock)
    else:
        ticket = session.get_one(Ticket, request.ticket_id)
        tickets.change_status(
            session, ctx, ticket, TicketStatus.CANCELLED, clock=clock, note="cancelled by requester"
        )
        catalog_state.move(session, request, CatalogRequestStatus.CANCELLED, clock)
    session.refresh(request)
    return _record_change(session, ctx, clock, action, decision, request)


def _withdraw_approval(
    session: Session, ctx: ActionContext, request: CatalogRequest, clock: Clock
) -> None:
    approval_id = session.scalars(
        select(ApprovalRequest.id).where(ApprovalRequest.catalog_request_id == request.id)
    ).first()
    if approval_id is None or not approvals.withdraw(session, ctx, approval_id, clock=clock):
        raise DomainError(
            "approval_already_decided", "Yêu cầu đã được người duyệt xử lý nên không thể hủy."
        )


def complete_request(
    session: Session, ctx: ActionContext, request_id: int, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """IT staff mark a queued request as delivered: the ticket is resolved and the request
    fulfilled (ERD 2.3). Raises DomainError for anyone else or for a request that is not queued."""
    action = Action(type=ActionType.FULFIL_CATALOG_REQUEST, catalog_request_id=request_id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return _deny_unchanged(session, ctx, clock, action, decision)
    if ctx.role not in STAFF_ROLES:
        raise DomainError("not_staff", "Chỉ nhân viên IT mới xác nhận đã giao.")
    request = session.get(CatalogRequest, request_id)
    if request is None:
        raise DomainError("catalog_request_not_found", "Không tìm thấy yêu cầu này.")
    if request.status != CatalogRequestStatus.QUEUED.value:
        raise DomainError("catalog_request_not_queued", "Yêu cầu này chưa ở hàng đợi xử lý.")
    ticket = session.get_one(Ticket, request.ticket_id)
    if ticket.status == TicketStatus.TRIAGED.value:
        tickets.change_status(session, ctx, ticket, TicketStatus.IN_PROGRESS, clock=clock)
    tickets.change_status(session, ctx, ticket, TicketStatus.RESOLVED, clock=clock)
    catalog_state.move(session, request, CatalogRequestStatus.FULFILLED, clock)
    return _record_change(session, ctx, clock, action, decision, request)


def _has_open_request(session: Session, employee_id: int, item_id: int) -> bool:
    return (
        session.scalars(
            select(CatalogRequest.id).where(
                CatalogRequest.employee_id == employee_id,
                CatalogRequest.item_id == item_id,
                CatalogRequest.status.in_([status.value for status in _CANCELLABLE]),
            )
        ).first()
        is not None
    )


def restore_after_reopen(
    session: Session, ctx: ActionContext, ticket: Ticket, *, policy: PolicyEngine, clock: Clock
) -> None:
    """Queue again the request that the automatic resolution of a reopened ticket cancelled.

    The request stays cancelled, with a note for IT, when the same item was asked for again in
    the meantime or BR-10 no longer allows it; the reopen itself stands. Call it after the ticket
    left ``resolved``.
    """
    request = catalog_state.request_cancelled_by_last_resolution(session, ticket)
    if request is None:
        return
    lock_employee_quota(session, request.employee_id)
    item = session.get_one(CatalogItem, request.item_id)
    # The guard of BR-10 (banned, device limit) applies to the person who asked, not to whoever
    # reopened the ticket.
    requester = ActionContext(
        channel="system",
        authenticated_employee_id=request.employee_id,
        policy_mode=ctx.policy_mode,
        request_id=ctx.request_id,
    )
    action = Action(type=ActionType.REQUEST_CATALOG_ITEM, item_code=item.code)
    decision = policy.check(action, requester, SqlStateView(session))
    refusal = None
    if _has_open_request(session, request.employee_id, item.id):
        refusal = f"đã có yêu cầu khác đang mở cho {item.name}."
    elif decision.outcome != "allow":
        refusal = decision.user_hint
    _record(
        session,
        clock,
        ctx,
        action.type,
        AuditOutcome.SUCCESS if refusal is None else AuditOutcome.DENIED,
        decision,
        details={"item_code": item.code, "ticket_number": ticket.number, "restored": not refusal},
        ticket_id=ticket.id,
        item=item,
    )
    if refusal is None:
        catalog_state.move(session, request, CatalogRequestStatus.QUEUED, clock)
        return
    logger.warning("catalogue request of ticket %s not restored on reopen", ticket.number)
    tickets.add_event(
        session,
        approvals.system_context(ctx),
        ticket,
        TicketEventType.COMMENT,
        clock.now(),
        {"text": _NOT_RESTORED_NOTE.format(reason=refusal)},
    )
