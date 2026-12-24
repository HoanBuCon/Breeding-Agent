"""``grant_access``: an approved request adds the beneficiary to the group of the resource."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError
from helpdesk.models.access import GroupMembership, Resource
from helpdesk.models.enums import ApprovalStatus, GrantedVia, Sensitivity, TicketStatus
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_07_access_routing import AccessRoutingRule
from helpdesk.policy.state import StateView

SENSITIVE_ACCESS_VALIDITY = timedelta(days=90)  # FR-ACCESS-05


class GrantAccessAction:
    ticket_status_after_execution = TicketStatus.RESOLVED
    result_note = "Đã duyệt và quyền truy cập đã được cấp."

    def describe_many(
        self, session: Session, approvals: Sequence[ApprovalRequest]
    ) -> dict[int, dict[str, Any]]:
        by_code = _resources_by_code(
            session, {approval.action_params["resource_code"] for approval in approvals}
        )
        return {
            approval.id: {
                "resource_code": resource.code if resource else None,
                "resource_name": resource.name if resource else None,
            }
            for approval in approvals
            for resource in (by_code.get(approval.action_params["resource_code"]),)
        }

    def external_target(self, approval: ApprovalRequest) -> tuple[int, str]:
        params = approval.action_params
        return params["beneficiary_account_id"], params["resource_code"]

    def execute(self, session: Session, approval: ApprovalRequest, clock: Clock) -> dict[str, Any]:
        """Raises DomainError when the resource is gone. ``newly_granted`` is False when the
        beneficiary was already a member, for instance through another route."""
        resource = _find_resource(session, approval)
        if resource is None:
            raise DomainError("resource_not_found", "Tài nguyên trong yêu cầu không còn tồn tại.")
        now = clock.now()
        statement = (
            pg_insert(GroupMembership)
            .values(
                group_id=resource.access_group_id,
                account_id=approval.action_params["beneficiary_account_id"],
                granted_at=now,
                expires_at=_expiry(resource, now),
                granted_via=GrantedVia.APPROVAL.value,
                source_ticket_id=approval.ticket_id,
            )
            .on_conflict_do_nothing(index_elements=["group_id", "account_id"])
            .returning(GroupMembership.id)
        )
        newly_granted = session.execute(statement).scalar_one_or_none() is not None
        return {"resource_code": resource.code, "newly_granted": newly_granted}

    def route(
        self,
        state: StateView,
        requester: ActionContext,
        approval: ApprovalRequest,
        clock: Clock,
    ) -> Decision | None:
        action = Action(
            type=ActionType.REQUEST_ACCESS, resource_code=approval.action_params["resource_code"]
        )
        return AccessRoutingRule().evaluate(RuleInput(action, requester, state, clock))

    def on_closed(
        self, session: Session, approval: ApprovalRequest, closed_as: ApprovalStatus, clock: Clock
    ) -> None:
        """Nothing to undo: the request left no state of its own besides the ticket."""


def _expiry(resource: Resource, granted_at: datetime) -> datetime | None:
    if resource.sensitivity != Sensitivity.SENSITIVE.value:
        return None
    return granted_at + SENSITIVE_ACCESS_VALIDITY


def _find_resource(session: Session, approval: ApprovalRequest) -> Resource | None:
    code = approval.action_params["resource_code"]
    return _resources_by_code(session, {code}).get(code)


def _resources_by_code(session: Session, codes: set[str]) -> dict[str, Resource]:
    rows = session.scalars(select(Resource).where(Resource.code.in_(codes)))
    return {row.code: row for row in rows}
