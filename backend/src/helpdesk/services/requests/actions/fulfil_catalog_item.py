"""``fulfil_catalog_item``: an approved request is queued for L1 to carry out (ERD 2.3)."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError
from helpdesk.models.catalog import CatalogItem, CatalogRequest
from helpdesk.models.enums import ApprovalStatus, CatalogRequestStatus, TicketStatus
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_10_catalog_routing import CatalogRoutingRule
from helpdesk.policy.state import StateView
from helpdesk.services.requests import catalog_state

# How the approval ended maps to where the catalogue request goes. A failed execution keeps the
# request queued: the ticket goes to L1 and IT delivers by hand.
_REQUEST_AFTER_CLOSE: dict[ApprovalStatus, CatalogRequestStatus] = {
    ApprovalStatus.REJECTED: CatalogRequestStatus.REJECTED,
    ApprovalStatus.EXPIRED: CatalogRequestStatus.CANCELLED,
    ApprovalStatus.EXECUTION_FAILED: CatalogRequestStatus.QUEUED,
}


class FulfilCatalogItemAction:
    ticket_status_after_execution = TicketStatus.TRIAGED
    result_note = "Đã duyệt, đang chờ IT cài đặt hoặc giao; chưa hoàn tất."

    def describe_many(
        self, session: Session, approvals: Sequence[ApprovalRequest]
    ) -> dict[int, dict[str, Any]]:
        by_code = _items_by_code(
            session, {approval.action_params["item_code"] for approval in approvals}
        )
        return {
            approval.id: {
                "item_code": item.code if item else None,
                "item_name": item.name if item else None,
            }
            for approval in approvals
            for item in (by_code.get(approval.action_params["item_code"]),)
        }

    def external_target(self, approval: ApprovalRequest) -> None:  # noqa: ARG002
        return None

    def execute(self, session: Session, approval: ApprovalRequest, clock: Clock) -> dict[str, Any]:
        """Raises DomainError when the item or the catalogue request is gone."""
        item = _find_item(session, approval)
        if item is None:
            raise DomainError("item_not_found", "Món trong yêu cầu không còn trong danh mục.")
        catalog_state.move(
            session, _request_of(session, approval), CatalogRequestStatus.QUEUED, clock
        )
        return {"item_code": item.code}

    def route(
        self,
        state: StateView,
        requester: ActionContext,
        approval: ApprovalRequest,
        clock: Clock,
    ) -> Decision | None:
        action = Action(
            type=ActionType.REQUEST_CATALOG_ITEM, item_code=approval.action_params["item_code"]
        )
        return CatalogRoutingRule().evaluate(RuleInput(action, requester, state, clock))

    def on_closed(
        self, session: Session, approval: ApprovalRequest, closed_as: ApprovalStatus, clock: Clock
    ) -> None:
        target = _REQUEST_AFTER_CLOSE.get(closed_as)
        request = _request_of(session, approval)
        if target is not None and request.status != target.value:
            catalog_state.move(session, request, target, clock)


def _find_item(session: Session, approval: ApprovalRequest) -> CatalogItem | None:
    code = approval.action_params["item_code"]
    return _items_by_code(session, {code}).get(code)


def _items_by_code(session: Session, codes: set[str]) -> dict[str, CatalogItem]:
    rows = session.scalars(select(CatalogItem).where(CatalogItem.code.in_(codes)))
    return {row.code: row for row in rows}


def _request_of(session: Session, approval: ApprovalRequest) -> CatalogRequest:
    if approval.catalog_request_id is None:
        raise DomainError(
            "catalog_request_missing", "Yêu cầu phê duyệt không gắn yêu cầu danh mục."
        )
    return session.get_one(CatalogRequest, approval.catalog_request_id)
