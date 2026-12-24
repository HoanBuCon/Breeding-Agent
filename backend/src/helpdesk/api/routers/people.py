"""Joiner, mover and leaver (SV-09..11). Any logged-in person may knock: BR-11 in the service
decides who may act, so a refused attempt is audited."""

from collections.abc import Callable
from functools import partial

from fastapi import APIRouter, Request

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.external_changes import carry_out_change, record_change
from helpdesk.api.params import DEFAULT_PAGE_SIZE, EmployeeCodePath, Limit, Offset, PersonSearch
from helpdesk.api.schemas.people import (
    DepartmentOut,
    JmlOut,
    OffboardedOut,
    OnboardedOut,
    OnboardRequest,
    PeoplePage,
    PersonOut,
    TransferredOut,
    TransferRequest,
)
from helpdesk.services.integration.identity_operations import IdentityOperations
from helpdesk.services.people import employee_lifecycle
from helpdesk.services.result import ServiceResult

router = APIRouter(prefix="/people", tags=["people"])


@router.get("", operation_id="people_list", response_model=PeoplePage)
def list_people(
    request: Request,
    core: Core,
    user: LoggedIn,
    q: PersonSearch = None,
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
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


def _change(
    core: Core,
    request: Request,
    user: LoggedIn,
    employee_code: str,
    out: type[JmlOut],
    act: Callable[..., ServiceResult],
):
    """Run one JML operation, here or on the external account system that holds the accounts."""
    external = IdentityOperations.of(core.rc, core.policy)
    observation = external.observe_employee(employee_code) if external else None
    recorded = None
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = act(
            session,
            ctx,
            employee_code,
            policy=core.policy,
            clock=core.rc.clock,
            external=external.refresher(observation) if external else None,
        )
        if not result.ok:
            return denial_response(result.decision)
        if external and result.pending:
            recorded = record_change(session, external, result.pending, observation)
    if not external or not recorded:
        return out.model_validate(result.data)
    status, data = carry_out_change(external, recorded)
    return out.model_validate({**data, "status": status, "employee_code": employee_code})


@router.post("/{employee_code}/onboard", operation_id="people_onboard", response_model=OnboardedOut)
def onboard(
    employee_code: EmployeeCodePath,
    request: Request,
    core: Core,
    user: LoggedIn,
    body: OnboardRequest | None = None,
):
    act = partial(
        employee_lifecycle.onboard,
        rng=core.rc.rng,
        phone_number=body.phone_number if body else None,
        demo_phone_secret=core.secret if core.rc.settings.demo_mode else None,
    )
    return _change(core, request, user, employee_code, OnboardedOut, act)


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
    act = partial(employee_lifecycle.transfer, department_code=body.department_code)
    return _change(core, request, user, employee_code, TransferredOut, act)


@router.post(
    "/{employee_code}/offboard", operation_id="people_offboard", response_model=OffboardedOut
)
def offboard(employee_code: EmployeeCodePath, request: Request, core: Core, user: LoggedIn):
    return _change(core, request, user, employee_code, OffboardedOut, employee_lifecycle.offboard)
