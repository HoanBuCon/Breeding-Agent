"""Access to resources (SV-03, SV-04, FR-ACCESS).

``request_access`` follows the pattern of ``identity/accounts.py``. The requester is read from the
context, never from an argument. BR-07 routes the request: grant at once and file a ticket that is
already ``resolved`` (SV-03), or ask the chosen approver (SV-04, ``requests/approvals.py``).

Every approval has its own ticket, so one conversation can ask for several resources. The ticket
uniqueness per (conversation, service) therefore does not cover access requests; a repeated
request is recognised by the state instead: already a member, or a live request with the same
``action_hash``.
"""

from dataclasses import replace
from typing import Any, Final

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError, InvalidInputError, NotFoundError
from helpdesk.core.text_normalize import normalize, tokenize
from helpdesk.models.access import Group, GroupMembership, Resource
from helpdesk.models.enums import (
    USABLE_ACCOUNT_STATUSES,
    ApprovalActionType,
    ExternalOperationKind,
    ExternalOperationState,
    GrantedVia,
    GroupKind,
    TicketCategory,
    TicketStatus,
    TicketType,
)
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account, Department
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.context import require_local_identity
from helpdesk.services.fuzzy_match import matching_rows
from helpdesk.services.requests import approvals
from helpdesk.services.result import PendingChange, RefreshCopy, ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets.filing import MAX_SUBJECT_CHARS, TicketDraft, open_own_ticket
from helpdesk.services.tickets.taxonomy import ServiceCode

MAX_SEARCH_RESULTS = 10
MAX_QUERY_CHARS = 100
MAX_LISTED_ACCESS = 50
SELF_SERVICE_SERVICE: Final[ServiceCode] = "SV-03"
APPROVAL_SERVICE: Final[ServiceCode] = "SV-04"
REVOKE_SERVICE: Final[ServiceCode] = "SV-05"
# Everyone holds it, like the department group; the schema has no flag for that (seed COMMON_GROUP).
COMPANY_WIDE_GROUP_CODE = "GRP-RES-CHUNG"


def _resource_data(resource: Resource, department_name: str | None) -> dict[str, Any]:
    return {
        "code": resource.code,
        "name": resource.name,
        "type": resource.type,
        "sensitivity": resource.sensitivity,
        "department": department_name,
    }


def search_resources(session: Session, query: str) -> list[dict[str, Any]]:
    """Resources whose code or name matches ``query`` (``fuzzy_match.matching_rows``); codes that
    equal the query come first."""
    query = query[:MAX_QUERY_CHARS]
    if not tokenize(query):
        raise InvalidInputError("invalid_query", "Cần nhập tên hoặc mã tài nguyên để tìm.")
    rows = session.execute(
        select(Resource, Department.name)
        .outerjoin(Department, Department.id == Resource.department_id)
        .order_by(Resource.code)
    ).all()
    hits = matching_rows(query, [(row, f"{row.Resource.code} {row.Resource.name}") for row in rows])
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


def list_group_codes(session: Session) -> list[str]:
    """Every group this system knows, the ones an external account system must hold."""
    return list(session.scalars(select(Group.code).order_by(Group.code)))


def _is_default_group(group: Group) -> bool:
    return group.kind == GroupKind.DEPARTMENT_DEFAULT.value or group.code == COMPANY_WIDE_GROUP_CODE


def list_my_memberships(session: Session, ctx: ActionContext) -> list[dict[str, Any]]:
    """Every group the logged-in employee is in, with the resource it opens when it opens one
    (FR-ACCESS-03). ``removable`` is False for the groups everyone of the department or the
    company holds."""
    employee_id = ctx.authenticated_employee_id
    if employee_id is None:
        return []
    rows = session.execute(
        select(GroupMembership, Group, Resource)
        .join(Group, Group.id == GroupMembership.group_id)
        .join(Account, Account.id == GroupMembership.account_id)
        .outerjoin(Resource, Resource.access_group_id == Group.id)
        .where(Account.employee_id == employee_id)
        .order_by(Group.code, Resource.code)
    ).all()
    leaving = _removals_pending(session, employee_id)
    return [
        {
            "group_code": group.code,
            "group_name": group.name,
            "resource_code": resource.code if resource else None,
            "resource_name": resource.name if resource else None,
            "resource_type": resource.type if resource else None,
            "sensitivity": resource.sensitivity if resource else None,
            "granted_via": membership.granted_via,
            "granted_at": membership.granted_at,
            "expires_at": membership.expires_at,
            "removable": resource is not None and not _is_default_group(group),
            "removal_pending": resource is not None and resource.code in leaving,
        }
        for membership, group, resource in rows
    ]


def revoke_own_access(
    session: Session,
    ctx: ActionContext,
    resource_code: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
    external: RefreshCopy | None = None,
) -> ServiceResult:
    """SV-05: the logged-in employee leaves the access group of one resource, with a ticket that
    is already ``resolved``. With an ``external`` account system the removal is returned as a
    change still to be made, and ``record_revoke`` writes it down. Raises NotFoundError for an
    unknown resource and DomainError when they do not hold it (a second click included) or it is
    a default group."""
    if external is None:
        require_local_identity(session)
    code = resource_code.strip().upper()
    requester = ctx.authenticated_employee_id
    if requester is not None:
        lock_employee_quota(session, requester)
    if external is not None:
        external(session)
    action = Action(type=ActionType.REVOKE_ACCESS, resource_code=code, target_employee_id=requester)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow" or requester is None:
        return audit.deny(
            session,
            clock,
            ctx,
            action.type,
            decision,
            audit.AuditTarget("resource", None),
            details={"resource_code": code},
        )
    resource = session.scalars(select(Resource).where(Resource.code == code)).first()
    if resource is None:
        raise NotFoundError("resource_not_found", "Không tìm thấy tài nguyên.")
    held = session.execute(
        select(GroupMembership.account_id, Group)
        .join(Group, Group.id == GroupMembership.group_id)
        .join(Account, Account.id == GroupMembership.account_id)
        .where(Account.employee_id == requester, Group.id == resource.access_group_id)
        .with_for_update(of=GroupMembership)
    ).first()
    if held is None:
        raise DomainError("access_not_held", "Bạn hiện không có quyền này (có thể đã được gỡ).")
    account_id, group = held
    if _is_default_group(group):
        raise DomainError(
            "default_access_not_removable",
            "Đây là quyền mặc định của phòng hoặc toàn công ty nên không tự gỡ được.",
        )
    account = session.get_one(Account, account_id)
    if external is not None:
        return ServiceResult(
            decision,
            pending=PendingChange(
                ExternalOperationKind.REVOKE_ACCESS,
                requester,
                account.id,
                ctx,
                decision,
                target_code=resource.code,
            ),
        )
    return record_revoke(session, ctx, clock, decision, resource, account)


def record_revoke(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    resource: Resource,
    account: Account,
) -> ServiceResult:
    """Write down an allowed removal: the membership, the ticket and the audit row. The membership
    may already be gone from the copy of an external system."""
    session.execute(
        delete(GroupMembership).where(
            GroupMembership.group_id == resource.access_group_id,
            GroupMembership.account_id == account.id,
        )
    )
    ticket = open_own_ticket(
        session,
        ctx,
        TicketDraft(
            type=TicketType.ACCESS_REQUEST,
            service_code=REVOKE_SERVICE,
            category=TicketCategory.ACCESS,
            subcategory=resource.type,
            subject=f"Gỡ quyền truy cập {resource.name}"[:MAX_SUBJECT_CHARS],
            description=f"Người dùng tự gỡ quyền truy cập tài nguyên {resource.code} trên cổng.",
        ),
        clock=clock,
        status=TicketStatus.RESOLVED,
    )
    audit.succeed(
        session,
        clock,
        ctx,
        ActionType.REVOKE_ACCESS,
        decision,
        audit.AuditTarget("resource", resource.id, ticket.id),
        details={"resource_code": resource.code, "ticket_number": ticket.number},
    )
    return ServiceResult(decision, {"resource_code": resource.code, "ticket_number": ticket.number})


def _removals_pending(session: Session, employee_id: int) -> set[str]:
    """Codes of the resources an external system, or an IT admin there, still has to take away
    from them."""
    dropped = select(Ticket.number).where(
        Ticket.status.in_([TicketStatus.CANCELLED.value, TicketStatus.REJECTED.value])
    )
    return set(
        session.scalars(
            select(ExternalOperation.target_code).where(
                ExternalOperation.employee_id == employee_id,
                ExternalOperation.kind == ExternalOperationKind.REVOKE_ACCESS.value,
                or_(
                    ExternalOperation.state == ExternalOperationState.PENDING.value,
                    and_(
                        ExternalOperation.state == ExternalOperationState.MANUAL.value,
                        ExternalOperation.params["ticket_number"].astext.not_in(dropped),
                    ),
                ),
            )
        )
    )


def _usable_account(session: Session, employee_id: int) -> Account:
    account = session.execute(
        select(Account).where(Account.employee_id == employee_id)
    ).scalar_one_or_none()
    if account is None or account.status not in USABLE_ACCOUNT_STATUSES:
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


def _ticket_draft(resource: Resource, justification: str, service_code: ServiceCode) -> TicketDraft:
    return TicketDraft(
        type=TicketType.ACCESS_REQUEST,
        service_code=service_code,
        category=TicketCategory.ACCESS,
        subcategory=resource.type,
        subject=f"Xin quyền truy cập {resource.name}"[:MAX_SUBJECT_CHARS],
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
    audit.succeed(
        session,
        clock,
        ctx,
        ActionType.REQUEST_ACCESS,
        unchanged,
        audit.AuditTarget("resource", resource.id),
        details={"resource_code": resource.code},
    )
    return ServiceResult(
        unchanged,
        {
            "result": "already_has_access",
            "resource_code": resource.code,
            "resource_name": resource.name,
        },
    )


def record_grant(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    resource: Resource,
    account: Account,
    justification: str,
) -> ServiceResult:
    """Grant a resource that needs no approval: the membership, the ticket and the audit row."""
    ticket = open_own_ticket(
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
    audit.succeed(
        session,
        clock,
        ctx,
        ActionType.REQUEST_ACCESS,
        decision,
        audit.AuditTarget("resource", resource.id, ticket.id),
        details={"resource_code": resource.code, "ticket_number": ticket.number},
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
    agent_summary: str | None,
) -> ServiceResult:
    draft = _ticket_draft(resource, justification, APPROVAL_SERVICE)
    pending = approvals.create_request(
        session,
        ctx,
        ticket_draft=replace(draft, agent_summary=agent_summary),
        action_type=ApprovalActionType.GRANT_ACCESS,
        params={"beneficiary_account_id": account.id, "resource_code": resource.code},
        justification=justification,
        decision=decision,
        clock=clock,
    )
    audit.succeed(
        session,
        clock,
        ctx,
        ActionType.REQUEST_ACCESS,
        decision,
        audit.AuditTarget("resource", resource.id, pending.ticket.id),
        details={
            "resource_code": resource.code,
            "approval_number": pending.approval.number,
            "ticket_number": pending.ticket.number,
            "already_pending": not pending.created,
        },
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
    agent_summary: str | None = None,
    external: RefreshCopy | None = None,
) -> ServiceResult:
    """SV-03 / SV-04 for the effective employee of the context. With an ``external`` account
    system a grant that needs no approval is returned as a change still to be made. The
    ``agent_summary`` goes on the ticket an approver reads.

    ``data["result"]`` is ``granted``, ``already_has_access``, ``pending_approval`` or
    ``already_pending``. Raises DomainError for a blank or oversized justification and for an
    account that was never provisioned.
    """
    reason = approvals.clean_justification(justification)
    code = resource_code.strip().upper()
    requester = ctx.effective_employee_id
    if requester is not None:
        lock_employee_quota(session, requester)
    if external is not None:
        external(session)
    action = Action(type=ActionType.REQUEST_ACCESS, resource_code=code)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome not in ("allow", "needs_approval") or requester is None:
        return audit.deny(
            session,
            clock,
            ctx,
            action.type,
            decision,
            audit.AuditTarget("resource", None),
            details={"resource_code": code},
        )
    resource = session.execute(select(Resource).where(Resource.code == code)).scalar_one_or_none()
    if resource is None:
        raise DomainError("resource_not_found", "Không tìm thấy tài nguyên bạn yêu cầu.")
    account = _usable_account(session, requester)
    if resource.code in _removals_pending(session, requester):
        # "Already granted" would be untrue in a moment.
        raise DomainError(
            "access_removal_pending",
            "Quyền này đang được gỡ và hệ thống tài khoản chưa xác nhận. Hãy yêu cầu lại sau.",
        )
    if _is_member(session, account, resource):
        return _already_a_member(session, ctx, clock, decision, resource)
    if decision.outcome == "allow":
        if external is None:
            return record_grant(session, ctx, clock, decision, resource, account, reason)
        return ServiceResult(
            decision,
            pending=PendingChange(
                ExternalOperationKind.GRANT_ACCESS,
                requester,
                account.id,
                ctx,
                decision,
                target_code=resource.code,
                params={"justification": reason},
            ),
        )
    return _ask_approver(session, ctx, clock, decision, resource, account, reason, agent_summary)
