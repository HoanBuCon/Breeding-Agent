"""What an approved request does, per action type (ERD 2.4 ``action_type``).

``requests/approvals.py`` runs the life of a request without knowing what it is for; this table
says what each type does at the points where they differ. Adding a type means adding an
``ApprovalActionType`` value, a module here and a line in ``ACTIONS``.
"""

from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.models.enums import ApprovalActionType, ApprovalStatus, TicketStatus
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.policy.context import ActionContext
from helpdesk.policy.decision import Decision
from helpdesk.policy.state import StateView
from helpdesk.services.requests.actions.fulfil_catalog_item import FulfilCatalogItemAction
from helpdesk.services.requests.actions.grant_access import GrantAccessAction


class ApprovalAction(Protocol):
    ticket_status_after_execution: TicketStatus
    # Told to the requester with the outcome: "executed" ends the approval, not always the work
    result_note: str

    def describe_many(
        self, session: Session, approvals: Sequence[ApprovalRequest]
    ) -> dict[int, dict[str, Any]]:
        """What each request is about, by approval id, for the approver list and the message to
        the requester. All ``approvals`` are of this type; it costs one query, not one per row."""
        ...

    def external_target(self, approval: ApprovalRequest) -> tuple[int, str] | None:
        """The account and the resource code, when carrying the action out changes the external
        account system; None when it stays in this database."""
        ...

    def execute(self, session: Session, approval: ApprovalRequest, clock: Clock) -> dict[str, Any]:
        """Carry the action out after the rules passed; the details go to the audit row."""
        ...

    def route(
        self,
        state: StateView,
        requester: ActionContext,
        approval: ApprovalRequest,
        clock: Clock,
    ) -> Decision | None:
        """What the routing rule of this type says today about the request; its ``approver_id``
        replaces an approver who left."""
        ...

    def on_closed(
        self, session: Session, approval: ApprovalRequest, closed_as: ApprovalStatus, clock: Clock
    ) -> None:
        """Keep the state the type owns in step when the request ended without executing:
        ``closed_as`` is rejected, expired or execution_failed."""
        ...


ACTIONS: Mapping[ApprovalActionType, ApprovalAction] = {
    ApprovalActionType.GRANT_ACCESS: GrantAccessAction(),
    ApprovalActionType.FULFIL_CATALOG_ITEM: FulfilCatalogItemAction(),
}


def action_for(approval: ApprovalRequest) -> ApprovalAction:
    return ACTIONS[ApprovalActionType(approval.action_type)]


def describe_approvals(
    session: Session, approvals: Sequence[ApprovalRequest]
) -> dict[int, dict[str, Any]]:
    """``describe_many`` over requests of any types: one query per type present, however many
    requests there are. One request is a list of one."""
    by_type: dict[ApprovalActionType, list[ApprovalRequest]] = {}
    for approval in approvals:
        by_type.setdefault(ApprovalActionType(approval.action_type), []).append(approval)
    described: dict[int, dict[str, Any]] = {}
    for action_type, group in by_type.items():
        described.update(ACTIONS[action_type].describe_many(session, group))
    return described
