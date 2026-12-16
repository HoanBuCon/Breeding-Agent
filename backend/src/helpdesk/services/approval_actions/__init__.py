"""What an approved request does, per action type (ERD 2.4 ``action_type``).

``services/approvals.py`` runs the life of a request without knowing what it is for; this table
says what each type does at the points where they differ. Adding a type means adding an
``ApprovalActionType`` value, a module here and a line in ``ACTIONS``.
"""

from collections.abc import Mapping
from typing import Any, Protocol

from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.models.enums import ApprovalActionType, ApprovalStatus, TicketStatus
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.services.approval_actions.fulfil_catalog_item import FulfilCatalogItemAction
from helpdesk.services.approval_actions.grant_access import GrantAccessAction


class ApprovalAction(Protocol):
    ticket_status_after_execution: TicketStatus
    # Told to the requester with the outcome: "executed" ends the approval, not always the work
    result_note: str

    def describe(self, session: Session, approval: ApprovalRequest) -> dict[str, Any]:
        """What the request is about, for the approver list and the message to the requester."""
        ...

    def execute(self, session: Session, approval: ApprovalRequest, clock: Clock) -> dict[str, Any]:
        """Carry the action out after the rules passed; the details go to the audit row."""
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
