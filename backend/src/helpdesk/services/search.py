"""One search over what the caller may open: tickets, their own conversations, the approvals they
decide, the people they manage. Each part keeps the scope of the page it leads to."""

from typing import Any

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from helpdesk.models.conversations import Conversation, RequesterMessage
from helpdesk.models.enums import STAFF_ROLES
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Employee
from helpdesk.policy.context import ActionContext
from helpdesk.services.conversation import conversations
from helpdesk.services.people import employee_lifecycle
from helpdesk.services.text_search import excerpt, matches

HITS_PER_KIND = 5


def _tickets(session: Session, ctx: ActionContext, me: int, text: str) -> list[dict[str, Any]]:
    """Every ticket for IT staff, in any status; for anyone else only what they asked for."""
    query = select(Ticket).where(matches(text, Ticket.number, Ticket.subject))
    if ctx.role not in STAFF_ROLES:
        query = query.where(Ticket.requester_id == me)
    rows = session.scalars(
        query.order_by(Ticket.created_at.desc(), Ticket.id.desc()).limit(HITS_PER_KIND)
    )
    return [{"number": row.number, "subject": row.subject, "status": row.status} for row in rows]


def _conversations(session: Session, me: int, text: str) -> list[dict[str, Any]]:
    """By name or by what the person wrote; the answers are kept by Agent 67, not here."""
    said = matches(text, RequesterMessage.content)
    rows = list(
        session.scalars(
            select(Conversation)
            .where(
                Conversation.authenticated_employee_id == me,
                or_(
                    matches(text, Conversation.title),
                    exists().where(RequesterMessage.conversation_id == Conversation.id, said),
                ),
            )
            .order_by(Conversation.started_at.desc(), Conversation.id.desc())
            .limit(HITS_PER_KIND)
        )
    )
    ids = [row.id for row in rows]
    previews = conversations.previews(session, ids)
    found = conversations.first_messages(session, ids, said)
    return [
        {
            "public_id": row.public_id,
            "title": row.title,
            "preview": previews.get(row.id, ""),
            "excerpt": excerpt(found[row.id], text) if row.id in found else None,
            "started_at": row.started_at,
        }
        for row in rows
    ]


def _approvals(session: Session, me: int, text: str) -> list[dict[str, Any]]:
    """Requests the caller decides or has decided."""
    rows = session.execute(
        select(ApprovalRequest, Ticket.subject, Employee.full_name)
        .join(Ticket, Ticket.id == ApprovalRequest.ticket_id)
        .join(Employee, Employee.id == ApprovalRequest.requester_id)
        .where(
            ApprovalRequest.approver_id == me,
            matches(
                text, ApprovalRequest.number, Ticket.number, Ticket.subject, Employee.full_name
            ),
        )
        .order_by(ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
        .limit(HITS_PER_KIND)
    )
    return [
        {
            "approval_number": approval.number,
            "ticket_subject": subject,
            "requester_name": requester,
            "status": approval.status,
        }
        for approval, subject, requester in rows
    ]


def search(session: Session, ctx: ActionContext, text: str) -> dict[str, list[dict[str, Any]]]:
    """At most ``HITS_PER_KIND`` of each kind, newest first; people by code."""
    me = ctx.actor_employee_id
    if me is None or not text.strip():
        return {"tickets": [], "conversations": [], "approvals": [], "people": []}
    people: list[dict[str, Any]] = []
    if employee_lifecycle.can_manage_people(session, ctx):
        people, _ = employee_lifecycle.list_people(session, ctx, text=text, limit=HITS_PER_KIND)
    return {
        "tickets": _tickets(session, ctx, me, text),
        "conversations": _conversations(session, me, text),
        "approvals": _approvals(session, me, text),
        "people": people,
    }
