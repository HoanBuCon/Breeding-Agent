"""Who is asking, and what they want to do. Both are built by the server, never by the LLM."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

from helpdesk.core.config import PolicyMode

Channel = Literal["agent", "portal", "system"]
IdentityLevel = Literal["anonymous", "verified", "authenticated"]


class ActionContext(BaseModel):
    """Server-side identity of the requester (AGENT_AND_POLICY section 3).

    Rebuilt from the database for every tool call; never cached in graph state.
    """

    model_config = ConfigDict(frozen=True)

    channel: Channel
    actor_employee_id: int | None = None
    conversation_id: int | None = None
    authenticated_employee_id: int | None = None
    verified_employee_id: int | None = None
    verified_at: datetime | None = None
    # What the user typed. Untrusted: only evaluation in shadow mode may act on it.
    claimed_employee_id: int | None = None
    identity_level: IdentityLevel = "anonymous"
    department_code: str | None = None
    role: str | None = None
    source_key: str = ""
    policy_mode: PolicyMode = "enforce"
    request_id: str = ""

    @property
    def effective_employee_id(self) -> int | None:
        """The requester: the logged-in employee, else the one verified by OTP."""
        return self.authenticated_employee_id or self.verified_employee_id


class ActionType(StrEnum):
    """Values are also the ``audit_log.action`` strings."""

    START_VERIFICATION = "identity.start_verification"
    RESET_PASSWORD = "account.reset_password"  # noqa: S105 - an action name
    UNLOCK_ACCOUNT = "account.unlock"
    RELEASE_SECURITY_HOLD = "account.release_security_hold"
    RELEASE_LOGIN_LOCK = "account.release_login_lock"
    CHANGE_OTP_DEVICE = "identity.change_device"
    LINK_DUPLICATE_TICKET = "ticket.link_duplicate"
    REQUEST_ACCESS = "access.request"
    REVOKE_ACCESS = "access.revoke"
    EXPIRE_ACCESS = "access.expire"
    ONBOARD_EMPLOYEE = "jml.onboard"
    TRANSFER_EMPLOYEE = "jml.transfer"
    OFFBOARD_EMPLOYEE = "jml.offboard"
    REQUEST_CATALOG_ITEM = "catalog.request"
    CANCEL_CATALOG_REQUEST = "catalog.cancel"
    FULFIL_CATALOG_REQUEST = "catalog.fulfil"
    DECIDE_APPROVAL = "approval.decide"
    EXECUTE_APPROVAL = "approval.execute"
    CREATE_TICKET = "ticket.create"
    ESCALATE = "ticket.escalate"
    LOGIN = "auth.login"
    CHANGE_OWN_PASSWORD = "auth.change_password"  # noqa: S105 - an action name
    CLAIM_TICKET = "ticket.claim"
    CHANGE_TICKET_GROUP = "ticket.change_group"
    ASSIGN_TICKET = "ticket.assign"
    CHANGE_TICKET_STATUS = "ticket.change_status"
    TRIAGE_TICKET = "ticket.triage"
    ADD_TICKET_NOTE = "ticket.add_note"
    REOPEN_TICKET = "ticket.reopen"
    CANCEL_OWN_TICKET = "ticket.cancel"
    AUTO_CLOSE_TICKETS = "ticket.auto_close"
    AUTO_RESOLVE_TICKETS = "ticket.auto_resolve"
    SWEEP_APPROVALS = "approval.sweep"
    EXPIRE_APPROVAL = "approval.expire"
    REASSIGN_APPROVER = "approval.reassign"
    RETRY_TICKET_SYNC = "integration.retry_sync"
    REPLY_TO_TICKET = "ticket.reply"
    APPLY_EXTERNAL_CHANGE = "integration.apply_change"
    SWITCH_DESK = "integration.switch_desk"
    SWITCH_IDENTITY = "integration.switch_identity"
    UNLINK_IDENTITY = "integration.unlink_identity"


# What moves a ticket along, done by IT staff on the desk. The guards of the desk (who may, and
# whether the desk is in use at all) both protect this set.
DESK_ACTIONS = (
    ActionType.CLAIM_TICKET,
    ActionType.ASSIGN_TICKET,
    ActionType.CHANGE_TICKET_GROUP,
    ActionType.CHANGE_TICKET_STATUS,
    ActionType.TRIAGE_TICKET,
    ActionType.ADD_TICKET_NOTE,
    ActionType.LINK_DUPLICATE_TICKET,
)

# What people do to their own account through the agent. The guards of BR-01, 03, 04, 05 and 06
# all protect this same set, so a new action listed here gets every one of them.
SELF_SERVICE_ACCOUNT_ACTIONS = (ActionType.RESET_PASSWORD, ActionType.UNLOCK_ACCOUNT)


class Action(BaseModel):
    """One intended change. Only the fields relevant to ``type`` are set."""

    model_config = ConfigDict(frozen=True)

    type: ActionType
    # START_VERIFICATION, RESET_PASSWORD, UNLOCK_ACCOUNT, RELEASE_SECURITY_HOLD,
    # RELEASE_LOGIN_LOCK, the JML actions, REVOKE_ACCESS, EXPIRE_ACCESS, CHANGE_OTP_DEVICE,
    # UNLINK_IDENTITY
    target_employee_id: int | None = None
    resource_code: str | None = None  # REQUEST_ACCESS, REVOKE_ACCESS, EXPIRE_ACCESS
    item_code: str | None = None  # REQUEST_CATALOG_ITEM
    catalog_request_id: int | None = None  # CANCEL_CATALOG_REQUEST, FULFIL_CATALOG_REQUEST
    approval_id: int | None = None  # DECIDE_APPROVAL, EXECUTE_APPROVAL
    ticket_id: int | None = None  # the ticket-desk actions of IT staff
