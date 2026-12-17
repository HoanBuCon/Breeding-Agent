"""The requester's own tickets (FR-TKT-05 for employees) and reopening one (FR-TKT-08)."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.schemas import MyTicketOut, ReopenedTicketOut, ReopenRequest, TicketSummaryOut
from helpdesk.models.enums import TicketStatus
from helpdesk.services import ticket_lifecycle, ticket_portal

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.get("", operation_id="tickets_list_mine", response_model=list[TicketSummaryOut])
def list_my_tickets(
    request: Request,
    core: Core,
    user: LoggedIn,
    status: Annotated[TicketStatus | None, Query()] = None,
):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        return ticket_portal.my_tickets(session, ctx, status=status)


@router.get("/{number}", operation_id="tickets_get_mine", response_model=MyTicketOut)
def get_my_ticket(number: str, request: Request, core: Core, user: LoggedIn):
    """Someone else's ticket is reported as not found."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        return ticket_portal.my_ticket_detail(session, ctx, number)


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
