"""Access to resources (SV-03, SV-04, FR-ACCESS).

``request_access`` follows the pattern of ``services/accounts.py``. The requester is read from the
context, never from an argument. BR-07 routes the request: grant at once and file a ticket that is
already ``resolved`` (SV-03), or ask the chosen approver (SV-04, ``services/approvals.py``).

Every approval has its own ticket, so one conversation can ask for several resources. The ticket
uniqueness per (conversation, service) therefore does not cover access requests; a repeated
request is recognised by the state instead: already a member, or a live request with the same
``action_hash``.
"""

import difflib
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError
from helpdesk.models.access import GroupMembership, Resource
from helpdesk.models.enums import (
    AccountStatus,
    AuditOutcome,
    GrantedVia,
    TicketCategory,
    TicketStatus,
    TicketType,
)
from helpdesk.models.org import Account, Department
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import approvals, audit
from helpdesk.services.knowledge.normalize import normalize, tokenize
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import TicketDraft, open_ticket

MAX_SEARCH_RESULTS = 10
MAX_QUERY_CHARS = 100
MAX_LISTED_ACCESS = 50
FUZZY_CUTOFF = 0.75
SELF_SERVICE_SERVICE = "SV-03"
APPROVAL_SERVICE = "SV-04"

_USABLE_ACCOUNT = (AccountStatus.ACTIVE.value, AccountStatus.LOCKED.value)  # BR-12


def _fuzzy_hit(tokens: list[str], haystack: str) -> bool:
    words = tokenize(haystack)
    return all(
        difflib.get_close_matches(token, words, n=1, cutoff=FUZZY_CUTOFF) for token in tokens
    )


def _resource_data(resource: Resource, department_name: str | None) -> dict[str, Any]:
    return {
        "code": resource.code,
        "name": resource.name,
        "type": resource.type,
        "sensitivity": resource.sensitivity,
        "department": department_name,
    }


def search_resources(session: Session, query: str) -> list[dict[str, Any]]:
    """Resources whose code or name contains every word of ``query``, ignoring diacritics; when
    none does, resources whose words are close to the typed ones. Codes that equal the query
    come first. The table is small by design, so the matching is done here, not in SQL."""
    tokens = tokenize(query[:MAX_QUERY_CHARS])
    if not tokens:
        raise DomainError("invalid_query", "Cần nhập tên hoặc mã tài nguyên để tìm.")
    rows = session.execute(
        select(Resource, Department.name)
        .outerjoin(Department, Department.id == Resource.department_id)
        .order_by(Resource.code)
    ).all()
    haystacks = [(row, normalize(f"{row.Resource.code} {row.Resource.name}")) for row in rows]
    hits = [row for row, text in haystacks if all(token in text for token in tokens)]
    if not hits:
        hits = [row for row, text in haystacks if _fuzzy_hit(tokens, text)]
    wanted_code = normalize(query).strip()
    hits.sort(key=lambda row: normalize(row.Resource.code) != wanted_code)
    return [_resource_data(row.Resource, row.name) for row in hits[:MAX_SEARCH_RESULTS]]


def list_my_access(session: Session, ctx: ActionContext) -> list[dict[str, Any]]:
    """Resources the effective employee belongs to through their access groups."""
    employee_id = ctx.effective_employee_id
    if employee_id is None:
        return []
    rows = session.execute(
        select(Resource, GroupMembership)
        .join(GroupMembership, GroupMembership.group_id == Resource.access_group_id)
        .join(Account, Account.id == GroupMembership.account_id)
        .where(Account.employee_id == employee_id)
        .order_by(Resource.code)
        .limit(MAX_LISTED_ACCESS)
    ).all()
    return [
        {
            "code": resource.code,
            "name": resource.name,
            "type": resource.type,
            "sensitivity": resource.sensitivity,
            "granted_via": membership.granted_via,
            "granted_at": local_iso(membership.granted_at),
        }
        for resource, membership in rows
    ]


def _record(
    session: Session,
    clock: Clock,
    ctx: ActionContext,
    outcome: AuditOutcome,
    decision: Decision,
    *,
    details: dict[str, Any],
    ticket_id: int | None = None,
    resource: Resource | None = None,
) -> None:
    audit.record(
        session,
        clock,
        ctx,
        action=ActionType.REQUEST_ACCESS.value,
        target_type="resource",
        target_id=resource.id if resource is not None else None,
        outcome=outcome,
        decision=decision,
        details=details,
        ticket_id=ticket_id,
    )


def _usable_account(session: Session, employee_id: int) -> Account:
    account = session.execute(
        select(Account).where(Account.employee_id == employee_id)
    ).scalar_one_or_none()
    if account is None or account.status not in _USABLE_ACCOUNT:
        raise DomainError(
            "account_not_usable", "Tài khoản chưa được cấp phát nên chưa thể cấp quyền truy cập."
        )
    return account


def _is_member(session: Session, account: Account, resource: Resource) -> bool:
    return (
        session.execute(
            select(GroupMembership.id).where(
                GroupMembership.group_id == resource.access_group_id,
                GroupMembership.account_id == account.id,
            )
        ).first()
        is not None
    )


def _ticket_draft(resource: Resource, justification: str, service_code: str) -> TicketDraft:
    return TicketDraft(
        type=TicketType.ACCESS_REQUEST,
        service_code=service_code,
        category=TicketCategory.ACCESS,
        subcategory=resource.type,
        subject=f"Xin quyền truy cập {resource.name}"[:200],
        description=(
            f"Yêu cầu quyền truy cập tài nguyên {resource.code}. "
            f"Lý do người yêu cầu nêu: {justification}"
        ),
    )


def _already_a_member(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    resource: Resource,
) -> ServiceResult:
    unchanged = Decision(outcome="allow", rule_ids=decision.rule_ids, reason="already_has_access")
    _record(
        session,
        clock,
        ctx,
        AuditOutcome.SUCCESS,
        unchanged,
        details={"resource_code": resource.code},
        resource=resource,
    )
    return ServiceResult(
        unchanged,
        {
            "result": "already_has_access",
            "resource_code": resource.code,
            "resource_name": resource.name,
        },
    )


def _grant_now(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    resource: Resource,
    account: Account,
    justification: str,
) -> ServiceResult:
    ticket, _ = open_ticket(
        session,
        ctx,
        _ticket_draft(resource, justification, SELF_SERVICE_SERVICE),
        clock=clock,
        status=TicketStatus.RESOLVED,
    )
    session.execute(
        pg_insert(GroupMembership).values(
            group_id=resource.access_group_id,
            account_id=account.id,
            granted_at=clock.now(),
            granted_via=GrantedVia.SELF_SERVICE.value,
            source_ticket_id=ticket.id,
        )
    )
    _record(
        session,
        clock,
        ctx,
        AuditOutcome.SUCCESS,
        decision,
        details={"resource_code": resource.code, "ticket_number": ticket.number},
        ticket_id=ticket.id,
        resource=resource,
    )
    return ServiceResult(
        decision,
        {
            "result": "granted",
            "resource_code": resource.code,
            "resource_name": resource.name,
            "ticket_number": ticket.number,
        },
    )


def _ask_approver(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    resource: Resource,
    account: Account,
    justification: str,
) -> ServiceResult:
    pending = approvals.create_request(
        session,
        ctx,
        ticket_draft=_ticket_draft(resource, justification, APPROVAL_SERVICE),
        beneficiary_account_id=account.id,
        resource_code=resource.code,
        justification=justification,
        decision=decision,
        clock=clock,
    )
    _record(
        session,
        clock,
        ctx,
        AuditOutcome.SUCCESS,
        decision,
        details={
            "resource_code": resource.code,
            "approval_number": pending.approval.number,
            "ticket_number": pending.ticket.number,
            "already_pending": not pending.created,
        },
        ticket_id=pending.ticket.id,
        resource=resource,
    )
    return ServiceResult(
        decision,
        {
            "result": "pending_approval" if pending.created else "already_pending",
            "resource_code": resource.code,
            "resource_name": resource.name,
            "approval_number": pending.approval.number,
            "ticket_number": pending.ticket.number,
            "approver_name": pending.approver_name,
        },
    )


def request_access(
    session: Session,
    ctx: ActionContext,
    *,
    resource_code: str,
    justification: str,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """SV-03 / SV-04 for the effective employee of the context.

    ``data["result"]`` is ``granted``, ``already_has_access``, ``pending_approval`` or
    ``already_pending``. Raises DomainError for a blank or oversized justification and for an
    account that was never provisioned.
    """
    reason = approvals.clean_justification(justification)
    code = resource_code.strip().upper()
    requester = ctx.effective_employee_id
    if requester is not None:
        lock_employee_quota(session, requester)
    action = Action(type=ActionType.REQUEST_ACCESS, resource_code=code)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome not in ("allow", "needs_approval") or requester is None:
        _record(session, clock, ctx, AuditOutcome.DENIED, decision, details={"resource_code": code})
        return ServiceResult(decision)
    resource = session.execute(select(Resource).where(Resource.code == code)).scalar_one_or_none()
    if resource is None:
        raise DomainError("resource_not_found", "Không tìm thấy tài nguyên bạn yêu cầu.")
    account = _usable_account(session, requester)
    if _is_member(session, account, resource):
        return _already_a_member(session, ctx, clock, decision, resource)
    if decision.outcome == "allow":
        return _grant_now(session, ctx, clock, decision, resource, account, reason)
    return _ask_approver(session, ctx, clock, decision, resource, account, reason)
