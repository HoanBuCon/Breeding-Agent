"""The requester's own tickets (FR-TKT-05 for employees)."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.schemas import MyTicketOut, TicketSummaryOut
from helpdesk.models.enums import TicketStatus
from helpdesk.services import ticket_portal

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
