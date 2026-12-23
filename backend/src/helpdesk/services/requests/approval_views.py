"""What an approver reads about their own requests (FR-APR-02): the list, the count, the detail;
and what a department head is told of the requests of their people that go to someone else."""

from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session, aliased

from helpdesk.core.clock import local_iso
from helpdesk.core.errors import NotFoundError
from helpdesk.models.enums import ApprovalActionType, ApprovalStatus
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Department, Employee
from helpdesk.policy.context import ActionContext
from helpdesk.services.conversation import trace
from helpdesk.services.paging import MAX_PAGE_SIZE
from helpdesk.services.requests.actions import describe_approvals


def _approver_view(
    approval: ApprovalRequest,
    ticket: Ticket,
    requester: Employee,
    described: dict[str, Any],
) -> dict[str, Any]:
    return {
        "approval_number": approval.number,
        "ticket_number": ticket.number,
        "requester_code": requester.code,
        "requester_name": requester.full_name,
        "requester_verification": ticket.requester_verification,
        "action_type": approval.action_type,
        "status": approval.status,
        "ticket_subject": ticket.subject,
        **described,
        "justification": approval.justification,
        "created_at": local_iso(approval.created_at),
        "expires_at": local_iso(approval.expires_at),
    }


def _pending_for_approver(approver_id: int) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    return (
        ApprovalRequest.approver_id == approver_id,
        ApprovalRequest.status == ApprovalStatus.PENDING.value,
    )


def count_pending_for(session: Session, ctx: ActionContext) -> int:
    """Number of requests waiting for the logged-in approver, for the navigation badge."""
    approver_id = ctx.actor_employee_id
    if approver_id is None:
        return 0
    return session.execute(
        select(func.count()).select_from(ApprovalRequest).where(*_pending_for_approver(approver_id))
    ).scalar_one()


def list_pending_for(
    session: Session,
    ctx: ActionContext,
    *,
    statuses: tuple[ApprovalStatus, ...] = (),
    limit: int = MAX_PAGE_SIZE,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Requests of the logged-in approver (portal) (FR-APR-02): the ones waiting, oldest first.

    With ``statuses`` the list holds requests in those statuses instead, newest first, unless
    only ``pending`` was asked for. They are the approver's own requests only, so a decided
    request stays visible to the person who decided it and to nobody else. The second value is
    how many requests match, before ``limit`` and ``offset``.

    The justification was written down by the agent; ``requester_verification`` is what the server
    recorded on the ticket, so the approver can tell a verified requester from a claimed one.
    """
    approver_id = ctx.actor_employee_id
    if approver_id is None:
        return [], 0
    wanted = statuses or (ApprovalStatus.PENDING,)
    only_pending = set(wanted) == {ApprovalStatus.PENDING}
    conditions = (
        ApprovalRequest.approver_id == approver_id,
        ApprovalRequest.status.in_([status.value for status in wanted]),
    )
    total = session.execute(
        select(func.count()).select_from(ApprovalRequest).where(*conditions)
    ).scalar_one()
    rows = session.execute(
        select(ApprovalRequest, Ticket, Employee)
        .join(Ticket, Ticket.id == ApprovalRequest.ticket_id)
        .join(Employee, Employee.id == ApprovalRequest.requester_id)
        .where(*conditions)
        .order_by(
            *(
                (ApprovalRequest.created_at, ApprovalRequest.id)
                if only_pending
                else (ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
            )
        )
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    ).all()
    described = describe_approvals(session, [approval for approval, _, _ in rows])
    views = [
        _approver_view(approval, ticket, requester, described[approval.id])
        for approval, ticket, requester in rows
    ]
    return views, total


def approval_detail(session: Session, ctx: ActionContext, number: str) -> dict[str, Any]:
    """One request of the logged-in approver in any status; for anyone else it does not exist.

    ``requester_messages`` are the requester's own words (FR-APR-02); ``justification`` and
    ``ticket_summary`` were written by the agent and are not checked (FR-AGT-12), so the caller
    must label them.
    """
    row = session.execute(
        select(ApprovalRequest, Ticket, Employee)
        .join(Ticket, Ticket.id == ApprovalRequest.ticket_id)
        .join(Employee, Employee.id == ApprovalRequest.requester_id)
        .where(ApprovalRequest.number == number)
    ).first()
    if row is None or ctx.actor_employee_id != row[0].approver_id:
        raise NotFoundError("approval_not_found", "Không tìm thấy yêu cầu phê duyệt.")
    approval, ticket, requester = row
    return {
        **_approver_view(
            approval, ticket, requester, describe_approvals(session, [approval])[approval.id]
        ),
        "action_type": approval.action_type,
        "status": approval.status,
        "decision_note": approval.decision_note,
        "decided_at": approval.decided_at,
        "ticket_subject": ticket.subject,
        "ticket_description": ticket.description,
        "ticket_summary": ticket.agent_summary,
        "requester_messages": trace.requester_messages(session, ticket, until=approval.created_at),
    }


def _of_my_department(head_id: int) -> tuple[ColumnElement[bool], ...]:
    """Access requests of people in a department ``head_id`` heads, decided by someone else."""
    in_department = (
        select(Employee.id)
        .join(Department, Department.id == Employee.department_id)
        .where(Department.head_employee_id == head_id)
    )
    return (
        ApprovalRequest.action_type == ApprovalActionType.GRANT_ACCESS.value,
        ApprovalRequest.requester_id.in_(in_department),
        ApprovalRequest.requester_id != head_id,
        ApprovalRequest.approver_id != head_id,
    )


def count_department_pending(session: Session, ctx: ActionContext) -> int | None:
    """How many of the requests of ``list_department_requests`` still wait; None for someone who
    heads no department."""
    head_id = ctx.actor_employee_id
    heads = select(Department.id).where(Department.head_employee_id == head_id).limit(1)
    if head_id is None or session.scalars(heads).first() is None:
        return None
    return session.execute(
        select(func.count())
        .select_from(ApprovalRequest)
        .where(*_of_my_department(head_id), ApprovalRequest.status == ApprovalStatus.PENDING.value)
    ).scalar_one()


def list_department_requests(
    session: Session, ctx: ActionContext, *, limit: int = MAX_PAGE_SIZE, offset: int = 0
) -> tuple[list[dict[str, Any]], int]:
    """SV-04: the head of the requester's department is informed of an access request that another
    person decides. Any status, newest first, with the total before ``limit`` and ``offset``.

    For information only: who asks for what, who decides and where it stands. The reason and the
    conversation stay between the requester and the approver.
    """
    head_id = ctx.actor_employee_id
    if head_id is None:
        return [], 0
    conditions = _of_my_department(head_id)
    total = session.execute(
        select(func.count()).select_from(ApprovalRequest).where(*conditions)
    ).scalar_one()
    approver = aliased(Employee)
    rows = session.execute(
        select(ApprovalRequest, Employee, approver.full_name)
        .join(Employee, Employee.id == ApprovalRequest.requester_id)
        .join(approver, approver.id == ApprovalRequest.approver_id)
        .where(*conditions)
        .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    ).all()
    described = describe_approvals(session, [approval for approval, _, _ in rows])
    return [
        {
            "approval_number": approval.number,
            "requester_code": requester.code,
            "requester_name": requester.full_name,
            "resource_name": described[approval.id]["resource_name"],
            "approver_name": approver_name,
            "status": approval.status,
            "created_at": approval.created_at,
        }
        for approval, requester, approver_name in rows
    ], total
