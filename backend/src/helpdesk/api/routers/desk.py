"""The IT ticket desk (FR-TKT-05, FR-TKT-09). Every endpoint needs an IT role (NFR-SEC-03); the
services check it again."""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Request

from helpdesk.api.deps import Admin, Core, Staff, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.schemas import (
    NO_CONTROL_CHARACTERS,
    AddNoteRequest,
    AssignTicketRequest,
    ChangeGroupRequest,
    ChangeStatusRequest,
    DeskTicketOut,
    DeskTicketPage,
    DeskTicketSummaryOut,
    LinkDuplicateRequest,
    ReleasedHoldOut,
    ReleaseHoldRequest,
    SecurityHoldOut,
    SecurityHoldPage,
    StaffMemberOut,
    TicketActionOut,
    TriageRequest,
)
from helpdesk.models.enums import AssignedGroup, Priority, TicketStatus
from helpdesk.services import accounts, ticket_portal
from helpdesk.services.paging import MAX_PAGE_OFFSET, MAX_PAGE_SIZE, SortOrder

router = APIRouter(prefix="/desk", tags=["desk"])

MAX_SEARCH_CHARS = 100


@router.get("/tickets", operation_id="desk_queue", response_model=DeskTicketPage)
def queue(
    request: Request,
    core: Core,
    user: Staff,
    status: Annotated[list[TicketStatus] | None, Query()] = None,
    priority: Priority | None = None,
    group: AssignedGroup | None = None,
    q: Annotated[
        str | None,
        Query(
            max_length=MAX_SEARCH_CHARS,
            pattern=NO_CONTROL_CHARACTERS,
            description="Part of the ticket number or the subject",
        ),
    ] = None,
    mine: Annotated[bool, Query(description="Only tickets assigned to me")] = False,
    sort: Annotated[
        ticket_portal.DeskTicketSort | None,
        Query(description="Sort key; without it the queue keeps its urgency order"),
    ] = None,
    order: Annotated[SortOrder, Query(description="Direction of ``sort``; ignored without it")] = (
        SortOrder.ASC
    ),
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
):
    """The queue, most urgent first unless ``sort`` is given. Without ``status``: every ticket
    not closed, rejected or cancelled. ``q`` is plain text (case is ignored, ``%`` and ``_`` are
    ordinary characters)."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = ticket_portal.queue(
            session,
            ctx,
            clock=core.rc.clock,
            statuses=tuple(status or ()),
            priority=priority,
            group=group,
            text=q,
            mine=mine,
            sort=sort,
            order=order,
            limit=limit,
            offset=offset,
        )
        return DeskTicketPage(
            items=[DeskTicketSummaryOut.model_validate(row) for row in rows], total=total
        )


@router.get("/tickets/{number}", operation_id="desk_get", response_model=DeskTicketOut)
def get_ticket(number: str, request: Request, core: Core, user: Staff):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        return ticket_portal.ticket_detail(session, ctx, number, clock=core.rc.clock)


@router.post("/tickets/{number}/claim", operation_id="desk_claim", response_model=TicketActionOut)
def claim(number: str, request: Request, core: Core, user: Staff):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = ticket_portal.claim_ticket(
            session, ctx, number, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)


@router.get("/staff", operation_id="desk_staff", response_model=list[StaffMemberOut])
def staff(request: Request, core: Core, user: Staff):
    """IT staff a ticket can be given to, by name."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        return ticket_portal.list_staff(session, ctx)


@router.post("/tickets/{number}/assign", operation_id="desk_assign", response_model=TicketActionOut)
def assign(number: str, body: AssignTicketRequest, request: Request, core: Core, user: Staff):
    """Give a ticket to an IT colleague. Moving one a colleague holds is for ``it_admin``."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = ticket_portal.assign_ticket(
            session, ctx, number, body.employee_code, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)


@router.post(
    "/tickets/{number}/group", operation_id="desk_change_group", response_model=TicketActionOut
)
def change_group(number: str, body: ChangeGroupRequest, request: Request, core: Core, user: Staff):
    """Hand a ticket to another group; it has no assignee afterwards."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = ticket_portal.change_group(
            session, ctx, number, body.group, body.reason, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)


@router.post(
    "/tickets/{number}/duplicate",
    operation_id="desk_link_duplicate",
    response_model=TicketActionOut,
)
def link_duplicate(
    number: str, body: LinkDuplicateRequest, request: Request, core: Core, user: Staff
):
    """Close a ticket as a duplicate of another open one (FR-TKT-09)."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = ticket_portal.link_duplicate(
            session, ctx, number, body.parent_number, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)


@router.post("/tickets/{number}/triage", operation_id="desk_triage", response_model=TicketActionOut)
def triage(number: str, body: TriageRequest, request: Request, core: Core, user: Staff):
    """``new`` to ``triaged`` with the priority confirmed (null) or corrected (FR-TKT-09)."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = ticket_portal.triage_ticket(
            session,
            ctx,
            number,
            priority=body.priority,
            note=body.note,
            policy=core.policy,
            clock=core.rc.clock,
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)


@router.post(
    "/tickets/{number}/status", operation_id="desk_change_status", response_model=TicketActionOut
)
def change_status(
    number: str, body: ChangeStatusRequest, request: Request, core: Core, user: Staff
):
    """Move a ticket along its lifecycle, including resolving and closing it."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = ticket_portal.change_ticket_status(
            session,
            ctx,
            number,
            body.status,
            note=body.note,
            policy=core.policy,
            clock=core.rc.clock,
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)


@router.post(
    "/tickets/{number}/notes", operation_id="desk_add_note", response_model=TicketActionOut
)
def add_note(number: str, body: AddNoteRequest, request: Request, core: Core, user: Staff):
    """An internal note, which the requester does not see. Also where a manual identity check is
    written down (URD 3.6)."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = ticket_portal.add_ticket_note(
            session, ctx, number, body.text, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)


@router.get("/security-holds", operation_id="desk_security_holds", response_model=SecurityHoldPage)
def security_holds(
    request: Request,
    core: Core,
    user: Admin,
    q: Annotated[
        str | None,
        Query(
            max_length=MAX_SEARCH_CHARS,
            pattern=NO_CONTROL_CHARACTERS,
            description="Part of the employee code or the name",
        ),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
):
    """Accounts locked for security reasons, for ``it_admin`` (FR-ACC-03)."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = accounts.list_security_holds(session, ctx, text=q, limit=limit, offset=offset)
        return SecurityHoldPage(
            items=[SecurityHoldOut.model_validate(row) for row in rows], total=total
        )


@router.post(
    "/security-holds/{employee_code}/release",
    operation_id="desk_release_security_hold",
    response_model=ReleasedHoldOut,
)
def release_security_hold(
    employee_code: Annotated[str, Path(max_length=20, pattern=NO_CONTROL_CHARACTERS)],
    body: ReleaseHoldRequest,
    request: Request,
    core: Core,
    user: Staff,
):
    """Release a ``security_hold`` (FR-ACC-03). Open to any IT role at this door so that the
    attempt of an ``it_agent`` reaches the rule (BR-04) and is audited as denied."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = accounts.release_security_hold(
            session,
            ctx,
            employee_code,
            body.verification_note,
            reset_password=body.reset_password,
            policy=core.policy,
            clock=core.rc.clock,
            rng=core.rc.rng,
        )
        if not result.ok:
            return denial_response(result.decision)
        return ReleasedHoldOut.model_validate(result.data)
