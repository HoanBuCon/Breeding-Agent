"""The caller's own access rights (FR-ACCESS-03, SV-05). No endpoint names another person."""

from typing import Annotated

from fastapi import APIRouter, Path, Request

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.errors import denial_response
from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS
from helpdesk.api.schemas.people import AccessRevokedOut, MyAccessOut, RevokeStatus
from helpdesk.models.enums import ExternalOperationState
from helpdesk.services.integration.identity_operations import IdentityOperations
from helpdesk.services.requests import access

router = APIRouter(prefix="/access", tags=["access"])

_REVOKE_STATUS: dict[ExternalOperationState, RevokeStatus] = {
    ExternalOperationState.DONE: "revoked",
    ExternalOperationState.PENDING: "pending",
    ExternalOperationState.FAILED: "failed",
}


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
    """With accounts in an external system the removal is carried out after it is recorded; the
    answer says ``pending`` when the system has not confirmed it yet."""
    external = IdentityOperations.of(core.rc, core.policy)
    observation = external.observe(user.employee_id) if external else None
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
            operation, is_new = external.record(session, result.pending, observation)
            recorded = operation.id, operation.attempts, is_new
    if not external or not recorded:
        return AccessRevokedOut(status="revoked", **result.data)
    operation_id, attempt, is_new = recorded
    if is_new:
        external.carry_out(operation_id, attempt)
    state, ticket_number = external.outcome(operation_id)
    return AccessRevokedOut(
        status=_REVOKE_STATUS[state],
        resource_code=resource_code.strip().upper(),
        ticket_number=ticket_number,
    )
