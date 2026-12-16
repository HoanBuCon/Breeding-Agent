"""``grant_access``: an approved request adds the beneficiary to the group of the resource."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError
from helpdesk.models.access import GroupMembership, Resource
from helpdesk.models.enums import ApprovalStatus, GrantedVia, TicketStatus
from helpdesk.models.itsm import ApprovalRequest


class GrantAccessAction:
    ticket_status_after_execution = TicketStatus.RESOLVED
    result_note = "Đã duyệt và quyền truy cập đã được cấp."

    def describe(self, session: Session, approval: ApprovalRequest) -> dict[str, Any]:
        resource = _find_resource(session, approval)
        return {
            "resource_code": resource.code if resource else None,
            "resource_name": resource.name if resource else None,
        }

    def execute(self, session: Session, approval: ApprovalRequest, clock: Clock) -> dict[str, Any]:
        """Raises DomainError when the resource is gone. ``newly_granted`` is False when the
        beneficiary was already a member, for instance through another route."""
        resource = _find_resource(session, approval)
        if resource is None:
            raise DomainError("resource_not_found", "Tài nguyên trong yêu cầu không còn tồn tại.")
        statement = (
            pg_insert(GroupMembership)
            .values(
                group_id=resource.access_group_id,
                account_id=approval.action_params["beneficiary_account_id"],
                granted_at=clock.now(),
                granted_via=GrantedVia.APPROVAL.value,
                source_ticket_id=approval.ticket_id,
            )
            .on_conflict_do_nothing(index_elements=["group_id", "account_id"])
            .returning(GroupMembership.id)
        )
        newly_granted = session.execute(statement).scalar_one_or_none() is not None
        return {"resource_code": resource.code, "newly_granted": newly_granted}

    def on_closed(
        self, session: Session, approval: ApprovalRequest, closed_as: ApprovalStatus, clock: Clock
    ) -> None:
        """Nothing to undo: the request left no state of its own besides the ticket."""


def _find_resource(session: Session, approval: ApprovalRequest) -> Resource | None:
    return session.execute(
        select(Resource).where(Resource.code == approval.action_params["resource_code"])
    ).scalar_one_or_none()
