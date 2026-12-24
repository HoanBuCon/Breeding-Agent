"""Approvals waiting for the logged-in approver (FR-APR-02, FR-APR-03).

The decision goes through ``approvals.decide``: it checks that the caller is the assigned approver
(BR-08), runs the approved action on the system channel and tells the requester's conversation
through the outbox.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.errors import denial_response, error_response
from helpdesk.api.external_changes import carry_out_change, record_change
from helpdesk.api.params import DEFAULT_PAGE_SIZE, Limit, Offset
from helpdesk.api.schemas.approvals import (
    ApprovalDetailOut,
    ApprovalList,
    ApprovalSummaryOut,
    DecisionOut,
    DecisionRequest,
    DepartmentRequestList,
    DepartmentRequestOut,
)
from helpdesk.core.errors import NotFoundError
from helpdesk.models.enums import ApprovalStatus
from helpdesk.services.integration.identity_operations import IdentityOperations
from helpdesk.services.requests import approval_views, approvals

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _with_details[Model: BaseModel](model: type[Model], data: dict[str, Any]) -> Model:
    """What the service reports beyond the fixed fields describes the request type (resource,
    catalogue item); it goes into ``details`` so a new type needs no change here."""
    fixed = {key: value for key, value in data.items() if key in model.model_fields}
    details = {key: value for key, value in data.items() if key not in model.model_fields}
    return model.model_validate({**fixed, "details": details})


@router.get("", operation_id="approvals_list", response_model=ApprovalList)
def list_pending(
    request: Request,
    core: Core,
    user: LoggedIn,
    status: Annotated[list[ApprovalStatus] | None, Query()] = None,
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
):
    """Requests waiting for me, oldest first, with the count for the navigation badge.

    With ``status`` the list holds my requests in those statuses instead (the history of what I
    decided), newest first; only the assigned approver sees a request in either case. ``total`` is
    the number of requests that match, before ``limit`` and ``offset``."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = approval_views.list_pending_for(
            session, ctx, statuses=tuple(status or ()), limit=limit, offset=offset
        )
        return ApprovalList(
            items=[_with_details(ApprovalSummaryOut, row) for row in rows],
            total=total,
            pending_count=approval_views.count_pending_for(session, ctx),
        )


# Before ``/{number}``, which would take "department" for a number.
@router.get(
    "/department", operation_id="approvals_department", response_model=DepartmentRequestList
)
def list_department(
    request: Request,
    core: Core,
    user: LoggedIn,
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
):
    """Access requests of people in the department I head that another person decides (SV-04),
    newest first, for information. Empty for someone who heads no department."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = approval_views.list_department_requests(
            session, ctx, limit=limit, offset=offset
        )
        return DepartmentRequestList(
            items=[DepartmentRequestOut.model_validate(row) for row in rows], total=total
        )


@router.get("/{number}", operation_id="approvals_get", response_model=ApprovalDetailOut)
def get_approval(number: str, request: Request, core: Core, user: LoggedIn):
    """``requester_messages`` are the requester's own words; the justification and
    ``ticket_summary`` are written by the agent and unchecked (FR-AGT-12)."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        return _with_details(
            ApprovalDetailOut, approval_views.approval_detail(session, ctx, number)
        )


@router.post("/{number}/decision", operation_id="approvals_decide", response_model=DecisionOut)
def decide(number: str, body: DecisionRequest, request: Request, core: Core, user: LoggedIn):
    """Approve or reject, with an optional note. Someone who is not the approver gets 404.

    With accounts in an external system an approved access is carried out after the decision is
    committed; the answer then says ``approved`` when the system has not confirmed it yet."""
    external = IdentityOperations.of(core.rc, core.policy)
    observation = (
        external.observe_approval(number, user.employee_id) if external and body.approve else None
    )
    recorded = None
    with transaction(core) as session:
        approval_id = approvals.approval_id_by_number(session, number)
        if approval_id is None:
            raise NotFoundError("approval_not_found", "Không tìm thấy yêu cầu phê duyệt.")
        ctx = portal_context(session, core, request, user)
        try:
            approval_views.approval_detail(session, ctx, number)
            is_approver = True
        except NotFoundError:
            is_approver = False
        result = approvals.decide(
            session,
            ctx,
            approval_id,
            approve=body.approve,
            note=body.note,
            policy=core.policy,
            clock=core.rc.clock,
            external=external.refresher(observation) if external else None,
        )
        if external and result.pending:
            recorded = record_change(
                session, external, result.pending, observation, approval_id=approval_id
            )
        if not is_approver:
            # decide() still ran so the attempt is audited, but whatever it answered (pending,
            # already decided, expired) must not tell a stranger that the number exists.
            return error_response(404, "approval_not_found", "Không tìm thấy yêu cầu phê duyệt.")
        if not result.ok:
            return denial_response(result.decision)
    if external and recorded:
        status, outcome = carry_out_change(external, recorded)
        with transaction(core) as session:
            data = approvals.decision_data(session, approval_id)
        manual = outcome["ticket_number"] if status == "manual" else None
        return DecisionOut.model_validate({**data, "manual_ticket_number": manual})
    return DecisionOut.model_validate(result.data)
