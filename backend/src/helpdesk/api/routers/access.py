"""The caller's own access rights (FR-ACCESS-03, SV-05), and who holds access to the resources the
caller owns (FR-ACCESS-06). Nobody changes the access of another person here."""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Request

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.external_changes import carry_out_change, record_change
from helpdesk.api.params import CODE_PATTERN, DEFAULT_PAGE_SIZE, MAX_CODE_CHARS, Limit, Offset
from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS
from helpdesk.api.schemas.people import (
    AccessHolderList,
    AccessHolderOut,
    AccessRevokedOut,
    MyAccessOut,
    OwnedResourceOut,
)
from helpdesk.services.integration.identity_operations import IdentityOperations
from helpdesk.services.requests import access, access_holders

router = APIRouter(prefix="/access", tags=["access"])


@router.get("/mine", operation_id="access_mine", response_model=list[MyAccessOut])
def mine(request: Request, core: Core, user: LoggedIn):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows = access.list_my_memberships(session, ctx)
        return [MyAccessOut.model_validate(row) for row in rows]


@router.get("/owned", operation_id="access_owned", response_model=list[OwnedResourceOut])
def owned(request: Request, core: Core, user: LoggedIn):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows = access_holders.list_owned_resources(session, ctx)
        return [OwnedResourceOut.model_validate(row) for row in rows]


@router.get("/holders", operation_id="access_holders", response_model=AccessHolderList)
def holders(
    request: Request,
    core: Core,
    user: LoggedIn,
    resource: Annotated[
        str | None,
        Query(max_length=MAX_CODE_CHARS, pattern=CODE_PATTERN, description="Code of one resource"),
    ] = None,
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
):
    """Who holds access to the resources the caller owns. Empty for someone who owns none."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = access_holders.list_holders(
            session, ctx, resource_code=resource, limit=limit, offset=offset
        )
        return AccessHolderList(
            items=[AccessHolderOut.model_validate(row) for row in rows], total=total
        )


@router.post(
    "/{resource_code}/revoke", operation_id="access_revoke", response_model=AccessRevokedOut
)
def revoke(
    resource_code: Annotated[str, Path(max_length=64, pattern=NO_CONTROL_CHARACTERS)],
    request: Request,
    core: Core,
    user: LoggedIn,
):
    """With accounts in an external system the removal is carried out after it is recorded; the
    answer says ``pending`` when the system has not confirmed it yet and ``manual`` when an IT
    admin has to do it."""
    external = IdentityOperations.of(core.rc, core.policy)
    observation = external.observe(user.employee_id, changing=True) if external else None
    recorded = None
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = access.revoke_own_access(
            session,
            ctx,
            resource_code,
            policy=core.policy,
            clock=core.rc.clock,
            external=external.refresher(observation) if external else None,
        )
        if not result.ok:
            return denial_response(result.decision)
        if external and result.pending:
            recorded = record_change(session, external, result.pending, observation)
    if not external or not recorded:
        return AccessRevokedOut(status="revoked", **result.data)
    status, data = carry_out_change(external, recorded)
    return AccessRevokedOut(
        status="revoked" if status == "done" else status,
        resource_code=resource_code.strip().upper(),
        ticket_number=data.get("ticket_number"),
    )
