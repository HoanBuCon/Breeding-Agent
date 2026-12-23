"""The ticket sync with an external system, for IT admins (FR-PLT-06). Every endpoint needs the
``it_admin`` role; the services check it again."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from helpdesk.api.deps import Admin, Core, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.params import DEFAULT_PAGE_SIZE, Limit, Offset
from helpdesk.api.schemas.sync import (
    SyncConflictOut,
    SyncConflictPage,
    SyncOverviewOut,
    SyncRetryOut,
    SyncTicketOut,
    SyncTicketPage,
)
from helpdesk.core.config import TicketDesk
from helpdesk.models.enums import SyncState
from helpdesk.services.integration import status

router = APIRouter(prefix="/desk/sync", tags=["sync"])


def _enabled(core: Core) -> bool:
    return core.rc.settings.ticket_desk is not TicketDesk.CORE


@router.get("", operation_id="sync_overview", response_model=SyncOverviewOut)
def overview(request: Request, core: Core, user: Admin):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        found = status.overview(session, ctx, enabled=_enabled(core))
        return SyncOverviewOut(
            ticket_desk=core.rc.settings.ticket_desk,
            enabled=_enabled(core),
            last_run_started_at=found.last_run_started_at,
            last_run_finished_at=found.last_run_finished_at,
            last_error=found.last_error,
            pending=found.counts[SyncState.PENDING],
            synced=found.counts[SyncState.SYNCED],
            failed=found.counts[SyncState.FAILED],
            conflict=found.counts[SyncState.CONFLICT],
            skipped=found.counts[SyncState.SKIPPED],
            recorded_conflicts=found.recorded_conflicts,
        )


@router.get("/conflicts", operation_id="sync_conflicts", response_model=SyncConflictPage)
def conflicts(
    request: Request,
    core: Core,
    user: Admin,
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
):
    """Newest first; empty while no external system is selected."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = status.list_conflicts(
            session, ctx, enabled=_enabled(core), limit=limit, offset=offset
        )
        return SyncConflictPage(
            items=[SyncConflictOut.model_validate(row) for row in rows], total=total
        )


@router.get("/tickets", operation_id="sync_tickets", response_model=SyncTicketPage)
def tickets(
    request: Request,
    core: Core,
    user: Admin,
    state: Annotated[SyncState | None, Query()] = None,
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
):
    """Newest ticket first; empty while no external system is selected."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = status.list_tickets(
            session,
            ctx,
            enabled=_enabled(core),
            state=state,
            limit=limit,
            offset=offset,
        )
        return SyncTicketPage(
            items=[SyncTicketOut.model_validate(row) for row in rows], total=total
        )


@router.post("/tickets/{number}/retry", operation_id="sync_retry", response_model=SyncRetryOut)
def retry(number: str, request: Request, core: Core, user: Admin):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = status.retry_ticket(
            session,
            ctx,
            number,
            enabled=_enabled(core),
            policy=core.policy,
            clock=core.rc.clock,
        )
        if not result.ok:
            return denial_response(result.decision)
        return SyncRetryOut.model_validate(result.data)


@router.post("/retry", operation_id="sync_retry_failed", response_model=SyncRetryOut)
def retry_failed(request: Request, core: Core, user: Admin):
    """Every failed ticket; conflicts are retried one by one."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = status.retry_failed(
            session, ctx, enabled=_enabled(core), policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return SyncRetryOut.model_validate(result.data)
