"""How the ticket sync goes, for IT admins, and asking for a retry (FR-PLT-06).

``enabled`` says whether an external ticket system is selected; without one nothing is due.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError, NotFoundError
from helpdesk.models.enums import SyncState
from helpdesk.models.integration import TicketSync, TicketSyncConflict
from helpdesk.models.itsm import Ticket
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.context import require_admin
from helpdesk.services.integration import records
from helpdesk.services.integration.cycle import JOB_NAME
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView

_ADMIN_ONLY = "Chỉ quản trị IT mới xem được tình trạng đồng bộ."
_RETRYABLE = (SyncState.FAILED.value, SyncState.CONFLICT.value, SyncState.PENDING.value)
_AUDIT_TARGET = "ticket_sync"


@dataclass(frozen=True)
class Overview:
    last_run_started_at: datetime | None
    last_run_finished_at: datetime | None
    last_error: str | None
    counts: dict[SyncState, int]
    recorded_conflicts: int


def overview(session: Session, ctx: ActionContext, *, enabled: bool) -> Overview:
    require_admin(ctx, _ADMIN_ONLY)
    counts = dict.fromkeys(SyncState, 0)
    if enabled:
        query = records.with_sync(select(records.EFFECTIVE_STATE, func.count(Ticket.id)))
        for state, total in session.execute(query.group_by(records.EFFECTIVE_STATE)):
            counts[SyncState(state)] = total
    job = records.job_state(session, JOB_NAME)
    return Overview(
        last_run_started_at=job.started_at if job else None,
        last_run_finished_at=job.finished_at if job else None,
        last_error=job.error if job else None,
        counts=counts,
        recorded_conflicts=session.scalar(select(func.count()).select_from(TicketSyncConflict)) or 0
        if enabled
        else 0,
    )


def list_conflicts(
    session: Session, ctx: ActionContext, *, enabled: bool, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    """Newest first: what was overridden or left alone (INTEGRATION_SRS 3.4)."""
    require_admin(ctx, _ADMIN_ONLY)
    if not enabled:
        return [], 0
    total = session.scalar(select(func.count()).select_from(TicketSyncConflict))
    rows = session.execute(
        select(
            Ticket.number.label("ticket_number"),
            Ticket.subject,
            TicketSyncConflict.kind,
            TicketSyncConflict.core_value,
            TicketSyncConflict.external_value,
            TicketSyncConflict.created_at,
        )
        .join(Ticket, Ticket.id == TicketSyncConflict.ticket_id)
        .order_by(TicketSyncConflict.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [dict(row) for row in rows.mappings()], total or 0


def list_tickets(
    session: Session,
    ctx: ActionContext,
    *,
    enabled: bool,
    state: SyncState | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    """Newest ticket first."""
    require_admin(ctx, _ADMIN_ONLY)
    if not enabled:
        return [], 0
    conditions = [] if state is None else [records.EFFECTIVE_STATE.in_([state.value])]
    total = session.scalar(records.with_sync(select(func.count(Ticket.id))).where(*conditions))
    query = records.with_sync(
        select(
            Ticket.number.label("ticket_number"),
            Ticket.subject,
            records.EFFECTIVE_STATE.label("state"),
            TicketSync.external_id,
            func.coalesce(TicketSync.attempts, 0).label("attempts"),
            TicketSync.next_attempt_at,
            func.coalesce(TicketSync.last_error, TicketSync.pull_error).label("last_error"),
            TicketSync.synced_at,
            func.coalesce(TicketSync.requester_attached, False).label("requester_attached"),
        )
    )
    rows = session.execute(
        query.where(*conditions).order_by(Ticket.id.desc()).limit(limit).offset(offset)
    )
    return [dict(row) for row in rows.mappings()], total or 0


def _require_enabled(enabled: bool) -> None:
    if not enabled:
        raise DomainError("sync_disabled", "Chưa bật đồng bộ với hệ thống ticket bên ngoài.")


def _start_over(session: Session, *ticket_ids: int) -> None:
    session.execute(
        update(TicketSync)
        .where(TicketSync.ticket_id.in_(ticket_ids))
        .values(
            state=SyncState.PENDING.value,
            attempts=0,
            next_attempt_at=None,
            last_error=None,
            checked_at=None,
            pull_error=None,
        )
    )


def retry_ticket(
    session: Session,
    ctx: ActionContext,
    number: str,
    *,
    enabled: bool,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """Try a failed, conflicting or waiting ticket again in the next cycle."""
    action = Action(type=ActionType.RETRY_TICKET_SYNC)
    decision = policy.check(action, ctx, SqlStateView(session))
    row = session.execute(
        select(Ticket.id, TicketSync.state, TicketSync.pull_error)
        .outerjoin(TicketSync, TicketSync.ticket_id == Ticket.id)
        .where(Ticket.number == number)
    ).first()
    ticket_id = row.id if row else None
    target = audit.AuditTarget(_AUDIT_TARGET, None, ticket_id)
    if decision.outcome != "allow":
        return audit.deny(session, clock, ctx, action.type, decision, target)
    _require_enabled(enabled)
    if row is None:
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    if row.state not in _RETRYABLE and row.pull_error is None:
        raise DomainError("nothing_to_retry", "Ticket này không có việc đồng bộ nào cần thử lại.")
    _start_over(session, row.id)
    audit.succeed(
        session, clock, ctx, action.type, decision, target, details={"ticket_number": number}
    )
    return ServiceResult(decision, {"retried": 1})


def retry_failed(
    session: Session, ctx: ActionContext, *, enabled: bool, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """Try every failed ticket again. Conflicts are left: each needs a look first."""
    action = Action(type=ActionType.RETRY_TICKET_SYNC)
    decision = policy.check(action, ctx, SqlStateView(session))
    target = audit.AuditTarget(_AUDIT_TARGET, None)
    if decision.outcome != "allow":
        return audit.deny(session, clock, ctx, action.type, decision, target)
    _require_enabled(enabled)
    failed = list(
        session.scalars(
            select(TicketSync.ticket_id)
            .where(
                or_(
                    TicketSync.state == SyncState.FAILED.value,
                    and_(
                        TicketSync.pull_error.is_not(None),
                        TicketSync.state.not_in(records.HELD_STATES),
                    ),
                )
            )
            .with_for_update()
        )
    )
    if failed:
        _start_over(session, *failed)
    audit.succeed(
        session, clock, ctx, action.type, decision, target, details={"tickets": len(failed)}
    )
    return ServiceResult(decision, {"retried": len(failed)})
