"""The IT ticket desk (FR-TKT-05, FR-TKT-09). Every endpoint needs an IT role (NFR-SEC-03); the
services check it again."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from helpdesk.api.deps import Admin, Core, Staff, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.external_changes import carry_out_change, record_change
from helpdesk.api.params import (
    DEFAULT_PAGE_SIZE,
    MAX_SEARCH_CHARS,
    EmployeeCodePath,
    Limit,
    Offset,
    PersonSearch,
)
from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS
from helpdesk.api.schemas.desk import (
    AddNoteRequest,
    AssignTicketRequest,
    ChangeDeviceRequest,
    ChangeGroupRequest,
    ChangeStatusRequest,
    DeskTicketOut,
    DeskTicketPage,
    DeskTicketSummaryOut,
    LinkDuplicateRequest,
    LockedAccountOut,
    LockedAccountPage,
    StaffMemberOut,
    TriageRequest,
    UnlockedOut,
    UnlockRequest,
)
from helpdesk.api.schemas.tickets import TicketActionOut
from helpdesk.models.enums import AssignedGroup, Priority, TicketStatus
from helpdesk.services.desk import desk_actions, otp_device, ticket_queue
from helpdesk.services.identity import accounts
from helpdesk.services.integration.identity_operations import IdentityOperations
from helpdesk.services.paging import SortOrder

router = APIRouter(prefix="/desk", tags=["desk"])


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
        ticket_queue.DeskTicketSort | None,
        Query(description="Sort key; without it the queue keeps its urgency order"),
    ] = None,
    order: Annotated[SortOrder, Query(description="Direction of ``sort``; ignored without it")] = (
        SortOrder.ASC
    ),
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
):
    """The queue, most urgent first unless ``sort`` is given. Without ``status``: every ticket
    not closed, rejected or cancelled. ``q`` is plain text (case is ignored, ``%`` and ``_`` are
    ordinary characters)."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = ticket_queue.queue(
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
        return ticket_queue.ticket_detail(session, ctx, number, clock=core.rc.clock)


@router.post("/tickets/{number}/claim", operation_id="desk_claim", response_model=TicketActionOut)
def claim(number: str, request: Request, core: Core, user: Staff):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = desk_actions.claim_ticket(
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
        return ticket_queue.list_staff(session, ctx)


@router.post("/tickets/{number}/assign", operation_id="desk_assign", response_model=TicketActionOut)
def assign(number: str, body: AssignTicketRequest, request: Request, core: Core, user: Staff):
    """Give a ticket to an IT colleague. Moving one a colleague holds is for ``it_admin``."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = desk_actions.assign_ticket(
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
        result = desk_actions.change_group(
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
        result = desk_actions.link_duplicate(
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
        result = desk_actions.triage_ticket(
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
    """Move a ticket along its lifecycle, including resolving and closing it.

    Resolving the ticket of a change made by hand on the external account system is how the IT
    admin says it is made: it is read back there first, and written down only if it shows."""
    external = IdentityOperations.of(core.rc, core.policy)
    manual = None
    if external and body.status in (TicketStatus.RESOLVED, TicketStatus.CLOSED):
        manual = external.manual_of(number)
    found = external.inspect(manual) if external and manual else None
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = desk_actions.change_ticket_status(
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
        if external and manual and found:
            external.confirm_manual(session, manual, found, role=ctx.role)
        return TicketActionOut.model_validate(result.data)


@router.post(
    "/tickets/{number}/notes", operation_id="desk_add_note", response_model=TicketActionOut
)
def add_note(number: str, body: AddNoteRequest, request: Request, core: Core, user: Staff):
    """An internal note, which the requester does not see. Also where a manual identity check is
    written down (URD 3.6)."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = desk_actions.add_ticket_note(
            session, ctx, number, body.text, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)


@router.post(
    "/tickets/{number}/device", operation_id="desk_change_device", response_model=TicketActionOut
)
def change_device(
    number: str, body: ChangeDeviceRequest, request: Request, core: Core, user: Staff
):
    """Register another phone for the requester of an ``account/mfa_device`` ticket (BR-17).
    Open to any IT role at this door so that the attempt of an ``it_agent`` reaches the rule and
    is audited as denied."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = otp_device.change_otp_device(
            session,
            ctx,
            number,
            body.phone_number,
            body.verification_method,
            body.verification_note,
            policy=core.policy,
            clock=core.rc.clock,
            secret=core.secret,
            demo_phone_secret=core.secret if core.rc.settings.demo_mode else None,
        )
        if not result.ok:
            return denial_response(result.decision)
        return TicketActionOut.model_validate(result.data)


@router.get(
    "/locked-accounts", operation_id="desk_locked_accounts", response_model=LockedAccountPage
)
def locked_accounts(
    request: Request,
    core: Core,
    user: Admin,
    q: PersonSearch = None,
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
):
    """Accounts locked for security reasons or after wrong passwords, for ``it_admin``
    (FR-ACC-03, FR-AUTH-02)."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = accounts.list_locked_accounts(
            session, ctx, clock=core.rc.clock, text=q, limit=limit, offset=offset
        )
        return LockedAccountPage(
            items=[LockedAccountOut.model_validate(row) for row in rows], total=total
        )


@router.post(
    "/locked-accounts/{employee_code}/unlock",
    operation_id="desk_unlock_account",
    response_model=UnlockedOut,
)
def unlock_account(
    employee_code: EmployeeCodePath,
    body: UnlockRequest,
    request: Request,
    core: Core,
    user: Staff,
):
    """Open a locked account (FR-ACC-03, FR-AUTH-02). Open to any IT role at this door so that the
    attempt of an ``it_agent`` reaches the rule (BR-04) and is audited as denied."""
    external = IdentityOperations.of(core.rc, core.policy)
    observation = external.observe_unlock(employee_code) if external else None
    recorded = None
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = accounts.admin_unlock(
            session,
            ctx,
            employee_code,
            body.verification_note,
            reset_password=body.reset_password,
            policy=core.policy,
            clock=core.rc.clock,
            rng=core.rc.rng,
            external=external.refresher(observation) if external else None,
        )
        if not result.ok:
            return denial_response(result.decision)
        if external and result.pending:
            recorded = record_change(session, external, result.pending, observation)
    if not external or not recorded:
        return UnlockedOut.model_validate(result.data)
    status, data = carry_out_change(external, recorded)
    return UnlockedOut(
        status=status,
        employee_code=employee_code,
        account_status=data.get("account_status"),
        ticket_number=data.get("ticket_number"),
    )
