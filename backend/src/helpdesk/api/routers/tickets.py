"""The requester's own tickets (FR-TKT-05 for employees), reopening one (FR-TKT-08) and
cancelling one (FR-TKT-02)."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.schemas import (
    MyTicketOut,
    ReopenedTicketOut,
    ReopenRequest,
    TicketActionOut,
    TicketPage,
    TicketSummaryOut,
)
from helpdesk.models.enums import TicketStatus
from helpdesk.services import ticket_lifecycle, ticket_portal
from helpdesk.services.paging import MAX_PAGE_OFFSET, MAX_PAGE_SIZE, SortOrder

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.get("", operation_id="tickets_list_mine", response_model=TicketPage)
def list_my_tickets(
    request: Request,
    core: Core,
    user: LoggedIn,
    status: Annotated[TicketStatus | None, Query()] = None,
    sort: Annotated[
        ticket_portal.MyTicketSort | None,
        Query(description="Sort key; without it the newest ticket comes first"),
    ] = None,
    order: Annotated[SortOrder, Query(description="Direction of ``sort``; ignored without it")] = (
        SortOrder.ASC
    ),
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
):
    """My tickets, newest first unless ``sort`` is given: one page with the total that matches
    ``status``."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = ticket_portal.my_tickets(
            session,
            ctx,
            clock=core.rc.clock,
            status=status,
            sort=sort,
            order=order,
            limit=limit,
            offset=offset,
        )
        return TicketPage(items=[TicketSummaryOut.model_validate(row) for row in rows], total=total)


@router.get("/{number}", operation_id="tickets_get_mine", response_model=MyTicketOut)
def get_my_ticket(number: str, request: Request, core: Core, user: LoggedIn):
    """Someone else's ticket is reported as not found."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        return ticket_portal.my_ticket_detail(session, ctx, number, clock=core.rc.clock)


@router.post(
    "/{number}/reopen", operation_id="tickets_reopen_mine", response_model=ReopenedTicketOut
)
def reopen_my_ticket(
    number: str, body: ReopenRequest, request: Request, core: Core, user: LoggedIn
):
    """Back to ``triaged``, only for the requester, only while ``resolved`` and before it closes
    itself. Someone else's ticket is reported as not found."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = ticket_lifecycle.reopen_ticket(
            session, ctx, number, body.reason, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return ReopenedTicketOut.model_validate(result.data)


@router.post("/{number}/cancel", operation_id="tickets_cancel_mine", response_model=TicketActionOut)
def cancel_my_ticket(number: str, request: Request, core: Core, user: LoggedIn):
    """Only for the requester, only while nobody in IT works on it; a pending approval and a
    waiting catalogue request end with the ticket. Someone else's ticket is reported as not
    found."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = ticket_lifecycle.cancel_ticket(
            session, ctx, number, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)
