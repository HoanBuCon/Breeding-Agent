"""Reading the append-only ``audit_log`` for the IT portal (FR-AUD-03, UR-E1).

Only ``it_admin`` may read it (SRS 2.2). Nothing here writes: reading the log is not a change of
data, so it leaves no audit row of its own. Rows come back with public codes (ticket number,
conversation public id, employee code), never with the internal ids the table keeps; the page of
rows is resolved with a fixed number of statements whatever its size.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import VIETNAM_TIME
from helpdesk.core.errors import ForbiddenError
from helpdesk.models.access import Resource
from helpdesk.models.audit import AuditLog
from helpdesk.models.catalog import CatalogItem, CatalogRequest
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import AuditOutcome, Channel, EmployeeRole
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Employee
from helpdesk.policy.context import ActionContext
from helpdesk.services.paging import MAX_PAGE_SIZE, SortOrder

MAX_EXPORT_ROWS = 10_000
ActorType = Literal["agent", "employee", "system"]

_LIKE_ESCAPE = "\\"
# Keys of ``details`` that hold a row id of this database; the entry already names its objects
# by public code, and an internal id means nothing to the reader.
_INTERNAL_ID_SUFFIX = "_id"


@dataclass(frozen=True)
class AuditFilter:
    """Every field narrows the result; ``None`` leaves it open. A code or number that matches no
    row (an unknown ticket, say) gives an empty result, not an error."""

    date_from: datetime | None = None
    date_to: datetime | None = None
    actor_type: ActorType | None = None
    actor_code: str | None = None
    channel: Channel | None = None
    action_prefix: str | None = None
    outcome: AuditOutcome | None = None
    rule_id: str | None = None
    ticket_number: str | None = None
    conversation_public_id: str | None = None


def _require_admin(ctx: ActionContext) -> None:
    if ctx.actor_employee_id is None or ctx.role != EmployeeRole.IT_ADMIN.value:
        raise ForbiddenError("admin_only", "Chỉ quản trị IT mới xem được nhật ký kiểm toán.")


def _aware(moment: datetime) -> datetime:
    """A time without a zone is read as Vietnam time, as every screen of the portal shows it."""
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=VIETNAM_TIME)


def _escape_like(text: str) -> str:
    return (
        text.replace(_LIKE_ESCAPE, _LIKE_ESCAPE * 2)
        .replace("%", _LIKE_ESCAPE + "%")
        .replace("_", _LIKE_ESCAPE + "_")
    )


def _id_by_code(session: Session, model: Any, column: Any, value: str) -> int | None:
    return session.execute(select(model.id).where(column == value)).scalar_one_or_none()


def _conditions(session: Session, flt: AuditFilter) -> list[ColumnElement[bool]] | None:
    """The WHERE of ``flt``, or None when a code in it names nothing and no row can match."""
    conditions: list[ColumnElement[bool]] = []
    if flt.date_from is not None:
        conditions.append(AuditLog.ts >= _aware(flt.date_from))
    if flt.date_to is not None:
        conditions.append(AuditLog.ts < _aware(flt.date_to))
    if flt.actor_type is not None:
        conditions.append(AuditLog.actor_type == flt.actor_type)
    if flt.channel is not None:
        conditions.append(AuditLog.channel == flt.channel.value)
    if flt.action_prefix:
        pattern = f"{_escape_like(flt.action_prefix)}%"
        conditions.append(AuditLog.action.ilike(pattern, escape=_LIKE_ESCAPE))
    if flt.outcome is not None:
        conditions.append(AuditLog.outcome == flt.outcome.value)
    if flt.rule_id:
        conditions.append(AuditLog.rule_ids.contains([flt.rule_id]))
    for value, model, column, field in (
        (flt.actor_code, Employee, Employee.code, AuditLog.actor_id),
        (flt.ticket_number, Ticket, Ticket.number, AuditLog.ticket_id),
        (
            flt.conversation_public_id,
            Conversation,
            Conversation.public_id,
            AuditLog.conversation_id,
        ),
    ):
        if value:
            found = _id_by_code(session, model, column, value)
            if found is None:
                return None
            conditions.append(field == found)
    return conditions


def _query(conditions: list[ColumnElement[bool]], order: SortOrder) -> Select[Any]:
    # The id breaks ties between rows written in the same instant, so pages never overlap.
    ordering = (
        (AuditLog.ts.asc(), AuditLog.id.asc())
        if order == SortOrder.ASC
        else (AuditLog.ts.desc(), AuditLog.id.desc())
    )
    return select(AuditLog).where(*conditions).order_by(*ordering)


def _lookup(session: Session, key: Any, value: Any, ids: Iterable[int | None]) -> dict[int, Any]:
    wanted = {i for i in ids if i is not None}
    if not wanted:
        return {}
    rows = session.execute(select(key, value).where(key.in_(wanted)))
    return {row[0]: row[1] for row in rows}


def _public_details(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _public_details(item)
            for key, item in value.items()
            if not key.endswith(_INTERNAL_ID_SUFFIX)
        }
    if isinstance(value, list):
        return [_public_details(item) for item in value]
    return value


class _Names:
    """Public codes of everything a page of entries points at, one statement per kind."""

    def __init__(self, session: Session, rows: list[AuditLog]) -> None:
        def targets(kind: str) -> list[int | None]:
            return [row.target_id for row in rows if row.target_type == kind]

        employee_ids = [row.actor_id for row in rows] + targets("employee") + targets("account")
        wanted = {i for i in employee_ids if i is not None}
        self.employees: dict[int, tuple[str, str]] = {}
        if wanted:
            found = session.execute(
                select(Employee.id, Employee.code, Employee.full_name).where(
                    Employee.id.in_(wanted)
                )
            )
            self.employees = {key: (code, name) for key, code, name in found}
        catalog_tickets = _lookup(
            session, CatalogRequest.id, CatalogRequest.ticket_id, targets("catalog_request")
        )
        ticket_ids = (
            [row.ticket_id for row in rows] + targets("ticket") + list(catalog_tickets.values())
        )
        self.tickets = _lookup(session, Ticket.id, Ticket.number, ticket_ids)
        self.conversations = _lookup(
            session,
            Conversation.id,
            Conversation.public_id,
            [row.conversation_id for row in rows] + targets("conversation"),
        )
        self.catalog_tickets = catalog_tickets
        self.by_kind: dict[str, dict[int, str]] = {
            "approval": _lookup(
                session, ApprovalRequest.id, ApprovalRequest.number, targets("approval")
            ),
            "resource": _lookup(session, Resource.id, Resource.code, targets("resource")),
            "catalog_item": _lookup(
                session, CatalogItem.id, CatalogItem.code, targets("catalog_item")
            ),
        }

    def target_ref(self, row: AuditLog) -> str | None:
        if row.target_id is None:
            return None
        match row.target_type:
            case "employee" | "account":
                known = self.employees.get(row.target_id)
                return known[0] if known else None
            case "ticket":
                return self.tickets.get(row.target_id)
            case "conversation":
                return self.conversations.get(row.target_id)
            case "catalog_request":
                ticket_id = self.catalog_tickets.get(row.target_id)
                return self.tickets.get(ticket_id) if ticket_id is not None else None
            case kind:
                return self.by_kind.get(kind, {}).get(row.target_id)


def _entry(row: AuditLog, names: _Names) -> dict[str, Any]:
    actor = names.employees.get(row.actor_id) if row.actor_id is not None else None
    return {
        "id": row.id,
        "ts": row.ts,
        "actor_type": row.actor_type,
        "actor_code": actor[0] if actor else None,
        "actor_name": actor[1] if actor else None,
        "channel": row.channel,
        "action": row.action,
        "target_type": row.target_type,
        "target_ref": names.target_ref(row),
        "outcome": row.outcome,
        "rule_ids": list(row.rule_ids),
        "policy_mode": row.policy_mode,
        "ticket_number": names.tickets.get(row.ticket_id) if row.ticket_id is not None else None,
        "conversation_public_id": (
            names.conversations.get(row.conversation_id)
            if row.conversation_id is not None
            else None
        ),
        "details": _public_details(row.details),
    }


def _entries(session: Session, rows: list[AuditLog]) -> list[dict[str, Any]]:
    names = _Names(session, rows)
    return [_entry(row, names) for row in rows]


def list_entries(
    session: Session,
    ctx: ActionContext,
    flt: AuditFilter,
    *,
    order: SortOrder = SortOrder.DESC,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """One page of the log, newest first unless ``order`` says otherwise, and how many entries
    match ``flt`` in all."""
    _require_admin(ctx)
    conditions = _conditions(session, flt)
    if conditions is None:
        return [], 0
    total = session.execute(select(func.count()).select_from(AuditLog).where(*conditions))
    rows = session.scalars(
        _query(conditions, order).limit(min(limit, MAX_PAGE_SIZE)).offset(offset)
    ).all()
    return _entries(session, list(rows)), total.scalar_one()


def export_entries(
    session: Session,
    ctx: ActionContext,
    flt: AuditFilter,
    *,
    order: SortOrder = SortOrder.DESC,
) -> tuple[list[dict[str, Any]], bool]:
    """Up to ``MAX_EXPORT_ROWS`` entries that match ``flt`` and whether more were left out."""
    _require_admin(ctx)
    conditions = _conditions(session, flt)
    if conditions is None:
        return [], False
    rows = list(session.scalars(_query(conditions, order).limit(MAX_EXPORT_ROWS + 1)))
    return _entries(session, rows[:MAX_EXPORT_ROWS]), len(rows) > MAX_EXPORT_ROWS
