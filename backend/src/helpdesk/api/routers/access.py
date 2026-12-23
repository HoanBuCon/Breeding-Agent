"""The caller's own access rights (FR-ACCESS-03, SV-05). No endpoint names another person."""

from typing import Annotated

from fastapi import APIRouter, Path, Request

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS
from helpdesk.api.schemas.people import AccessRevokedOut, MyAccessOut
from helpdesk.services.requests import access

router = APIRouter(prefix="/access", tags=["access"])


@router.get("/mine", operation_id="access_mine", response_model=list[MyAccessOut])
def mine(request: Request, core: Core, user: LoggedIn):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows = access.list_my_memberships(session, ctx)
        return [MyAccessOut.model_validate(row) for row in rows]


@router.post(
    "/{resource_code}/revoke", operation_id="access_revoke", response_model=AccessRevokedOut
)
def revoke(
    resource_code: Annotated[str, Path(max_length=64, pattern=NO_CONTROL_CHARACTERS)],
    request: Request,
    core: Core,
    user: LoggedIn,
):
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        result = access.revoke_own_access(
            session, ctx, resource_code, policy=core.policy, clock=core.rc.clock
        )
        if not result.ok:
            return denial_response(result.decision)
        return AccessRevokedOut.model_validate(result.data)
