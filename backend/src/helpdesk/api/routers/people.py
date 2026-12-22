"""Joiner, mover and leaver (SV-09..11). Any logged-in person may knock: BR-11 in the service
decides who may act, so a refused attempt is audited."""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Request

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.schemas import NO_CONTROL_CHARACTERS
from helpdesk.api.schemas_people import (
    DepartmentOut,
    OffboardedOut,
    OnboardedOut,
    OnboardRequest,
    PeoplePage,
    PersonOut,
    TransferredOut,
    TransferRequest,
)
from helpdesk.services import employee_lifecycle
from helpdesk.services.paging import MAX_PAGE_OFFSET, MAX_PAGE_SIZE

router = APIRouter(prefix="/people", tags=["people"])

MAX_SEARCH_CHARS = 100
EmployeeCodePath = Annotated[str, Path(max_length=20, pattern=NO_CONTROL_CHARACTERS)]


@router.get("", operation_id="people_list", response_model=PeoplePage)
def list_people(
    request: Request,
    core: Core,
    user: LoggedIn,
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
    """The people the caller may act on: everyone for HR, their department for a head."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = employee_lifecycle.list_people(
            session, ctx, text=q, limit=limit, offset=offset
        )
        return PeoplePage(items=[PersonOut.model_validate(row) for row in rows], total=total)


@router.get("/departments", operation_id="people_departments", response_model=list[DepartmentOut])
def departments(request: Request, core: Core, user: LoggedIn):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        return employee_lifecycle.list_departments(session, ctx)


@router.post("/{employee_code}/onboard", operation_id="people_onboard", response_model=OnboardedOut)
def onboard(
    employee_code: EmployeeCodePath,
    request: Request,
    core: Core,
    user: LoggedIn,
    body: OnboardRequest | None = None,
):
    demo_secret = core.secret if core.rc.settings.demo_mode else None
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = employee_lifecycle.onboard(
            session,
            ctx,
            employee_code,
            policy=core.policy,
            clock=core.rc.clock,
            rng=core.rc.rng,
            phone_number=body.phone_number if body else None,
            demo_phone_secret=demo_secret,
        )
        if not result.ok:
            return denial_response(result.decision)
        return OnboardedOut.model_validate(result.data)


@router.post(
    "/{employee_code}/transfer", operation_id="people_transfer", response_model=TransferredOut
)
def transfer(
    employee_code: EmployeeCodePath,
    body: TransferRequest,
    request: Request,
    core: Core,
    user: LoggedIn,
):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = employee_lifecycle.transfer(
            session,
            ctx,
            employee_code,
            body.department_code,
            policy=core.policy,
            clock=core.rc.clock,
        )
        if not result.ok:
            return denial_response(result.decision)
        return TransferredOut.model_validate(result.data)


@router.post(
    "/{employee_code}/offboard", operation_id="people_offboard", response_model=OffboardedOut
)
def offboard(employee_code: EmployeeCodePath, request: Request, core: Core, user: LoggedIn):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = employee_lifecycle.offboard(
            session, ctx, employee_code, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return OffboardedOut.model_validate(result.data)
