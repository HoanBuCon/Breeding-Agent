"""Enumerated column values, defined once; the CHECK constraints are derived from them (ERD 2)."""

from enum import StrEnum

# Defined in core because the settings validate the same values.
from helpdesk.core.config import IdentityProvider as IdentityProvider
from helpdesk.core.config import TicketDesk as TicketDesk


class EmployeeRole(StrEnum):
    EMPLOYEE = "employee"
    DEPT_HEAD = "dept_head"
    HR = "hr"
    EXECUTIVE = "executive"
    IT_AGENT = "it_agent"
    IT_ADMIN = "it_admin"


class EmploymentStatus(StrEnum):
    PRE_HIRE = "pre_hire"
    ACTIVE = "active"
    TERMINATED = "terminated"


class AccountStatus(StrEnum):
    NOT_PROVISIONED = "not_provisioned"
    ACTIVE = "active"
    LOCKED = "locked"
    DISABLED = "disabled"


class LockReason(StrEnum):
    FAILED_LOGINS = "failed_logins"
    SECURITY_HOLD = "security_hold"


class DeviceKind(StrEnum):
    PHONE = "phone"
    PERSONAL_EMAIL = "personal_email"


class DeviceMessageKind(StrEnum):
    OTP = "otp"
    TEMP_PASSWORD = "temp_password"  # noqa: S105 - a message kind, not a secret
    NOTICE = "notice"


class OtpStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    EXPIRED = "expired"
    FAILED = "failed"


class GroupKind(StrEnum):
    DEPARTMENT_DEFAULT = "department_default"
    RESOURCE_ACCESS = "resource_access"


class GrantedVia(StrEnum):
    SEED = "seed"
    SELF_SERVICE = "self_service"
    APPROVAL = "approval"
    JML = "jml"
    PORTAL = "portal"
    # Found in the external account system without a record of why it was granted.
    DIRECTORY = "directory"


class ResourceType(StrEnum):
    FILE_SHARE = "file_share"
    VPN = "vpn"
    REPOSITORY = "repository"
    APPLICATION = "application"
    SHARED_MAILBOX = "shared_mailbox"


class Sensitivity(StrEnum):
    NORMAL = "normal"
    SENSITIVE = "sensitive"


class CatalogKind(StrEnum):
    SOFTWARE = "software"
    HARDWARE = "hardware"


class CatalogPolicy(StrEnum):
    ALLOWED = "allowed"
    APPROVAL_REQUIRED = "approval_required"
    BANNED = "banned"


class CatalogRequestStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    QUEUED = "queued"
    FULFILLED = "fulfilled"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class JmlKind(StrEnum):
    JOINER = "joiner"
    MOVER = "mover"
    LEAVER = "leaver"


class JmlStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"


class TicketType(StrEnum):
    INCIDENT = "incident"
    SERVICE_REQUEST = "service_request"
    ACCESS_REQUEST = "access_request"
    JML = "jml"
    INQUIRY = "inquiry"


class TicketCategory(StrEnum):
    ACCOUNT = "account"
    ACCESS = "access"
    SOFTWARE = "software"
    NETWORK = "network"
    EMAIL = "email"
    PRINTER = "printer"
    HARDWARE = "hardware"
    OTHER = "other"


class RequesterVerification(StrEnum):
    NONE = "none"
    CLAIMED = "claimed"
    OTP = "otp"
    SESSION = "session"


class Impact(StrEnum):
    ORG = "org"
    SINGLE_BLOCKED = "single_blocked"
    SINGLE_DEGRADED = "single_degraded"


class Urgency(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Priority(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class TicketStatus(StrEnum):
    NEW = "new"
    TRIAGED = "triaged"
    IN_PROGRESS = "in_progress"
    PENDING_APPROVAL = "pending_approval"
    PENDING_USER = "pending_user"
    RESOLVED = "resolved"
    CLOSED = "closed"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


# Who works the IT desk. Values, because the context and the table carry the role as a string.
STAFF_ROLES = frozenset({EmployeeRole.IT_AGENT.value, EmployeeRole.IT_ADMIN.value})
# BR-12: accounts that may hold access; a locked one is still somebody's.
USABLE_ACCOUNT_STATUSES = (AccountStatus.ACTIVE, AccountStatus.LOCKED)

# Statuses in which the SLA clock is paused (ERD invariant 10) and those that end a ticket.
SLA_PAUSED_STATUSES = (TicketStatus.PENDING_USER, TicketStatus.PENDING_APPROVAL)
TERMINAL_TICKET_STATUSES = (
    TicketStatus.RESOLVED,
    TicketStatus.CLOSED,
    TicketStatus.REJECTED,
    TicketStatus.CANCELLED,
)
# Those nothing leads out of; a ``resolved`` ticket can still be reopened.
FINAL_TICKET_STATUSES = (TicketStatus.CLOSED, TicketStatus.REJECTED, TicketStatus.CANCELLED)


class AssignedGroup(StrEnum):
    L1 = "L1"
    L2_NETWORK = "L2_NETWORK"
    L2_SYSTEM = "L2_SYSTEM"
    IT_ADMIN = "IT_ADMIN"


class Channel(StrEnum):
    AGENT = "agent"
    PORTAL = "portal"
    SYSTEM = "system"


class TicketActorType(StrEnum):
    AGENT = "agent"
    EMPLOYEE = "employee"
    STAFF = "staff"
    SYSTEM = "system"


class TicketEventType(StrEnum):
    CREATED = "created"
    STATUS_CHANGED = "status_changed"
    ASSIGNED = "assigned"
    ESCALATED = "escalated"
    PRIORITY_CHANGED = "priority_changed"
    COMMENT = "comment"
    APPROVAL_REQUESTED = "approval_requested"
    APPROVAL_DECIDED = "approval_decided"
    SLA_PAUSED = "sla_paused"
    SLA_RESUMED = "sla_resumed"
    SLA_BREACHED = "sla_breached"
    LINKED = "linked"
    REOPENED = "reopened"
    CANCELLED = "cancelled"
    AUTO_CLOSED = "auto_closed"
    # A public comment written in the external ticket system, and the requester's answer
    EXTERNAL_COMMENT = "external_comment"
    REQUESTER_REPLY = "requester_reply"


class ApprovalActionType(StrEnum):
    GRANT_ACCESS = "grant_access"
    FULFIL_CATALOG_ITEM = "fulfil_catalog_item"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    EXECUTED = "executed"
    EXECUTION_FAILED = "execution_failed"


class DocumentKind(StrEnum):
    TROUBLESHOOTING = "troubleshooting"
    HOWTO = "howto"
    POLICY = "policy"
    REGULATION = "regulation"
    PROCEDURE = "procedure"
    HANDBOOK = "handbook"


class Visibility(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    RESTRICTED = "restricted"


class SourceFormat(StrEnum):
    MD = "md"
    DOCX = "docx"
    PDF = "pdf"


class PrincipalType(StrEnum):
    DEPARTMENT = "department"
    ROLE = "role"


class ConversationStatus(StrEnum):
    ACTIVE = "active"
    CLOSED = "closed"
    HANDED_OFF = "handed_off"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"
    SYSTEM_EVENT = "system_event"


class InvocationState(StrEnum):
    STARTED = "started"
    # Authorised, waiting for the change in an external system (FR-EXE-04).
    WAITING = "waiting"
    DONE = "done"


class InvocationDecision(StrEnum):
    ALLOW = "allow"
    DENIED = "denied"
    NEEDS_VERIFICATION = "needs_verification"
    NEEDS_APPROVAL = "needs_approval"
    INVALID_ARGS = "invalid_args"
    ERROR = "error"


class ExternalOperationKind(StrEnum):
    UNLOCK_ACCOUNT = "unlock_account"
    RESET_PASSWORD = "reset_password"  # noqa: S105 - an operation name
    GRANT_ACCESS = "grant_access"
    EXECUTE_APPROVAL = "execute_approval"
    REVOKE_ACCESS = "revoke_access"
    ONBOARD = "onboard"
    TRANSFER = "transfer"
    OFFBOARD = "offboard"
    ADMIN_UNLOCK = "admin_unlock"


class ExternalOperationState(StrEnum):
    PENDING = "pending"
    DONE = "done"
    FAILED = "failed"
    # Nothing is sent: an IT admin does it by hand (FR-IDP-14)
    MANUAL = "manual"


class ConversationEventKind(StrEnum):
    APPROVAL_DECIDED = "approval_decided"
    TICKET_STATUS_CHANGED = "ticket_status_changed"


class LlmPurpose(StrEnum):
    AGENT = "agent"
    DOC_QA_DECOMPOSE = "doc_qa_decompose"
    DOC_QA_REWRITE = "doc_qa_rewrite"
    DOC_QA_GENERATE = "doc_qa_generate"
    USER_SIM = "user_sim"
    JUDGE = "judge"


class SyncState(StrEnum):
    """How far a ticket is copied to the external ticket system."""

    PENDING = "pending"
    SYNCED = "synced"
    FAILED = "failed"
    CONFLICT = "conflict"
    # Ended before the switch to the external system and not copied there
    SKIPPED = "skipped"


class SyncConflictKind(StrEnum):
    """Why a change over there was not simply taken, or what it overrode (INTEGRATION_SRS 3.4)."""

    BOTH_CHANGED = "both_changed"
    REOPENED_HERE_WINS = "reopened_here_wins"
    ENDED_HERE_WINS = "ended_here_wins"
    CHANGED_AFTER_END = "changed_after_end"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    CLOSED_BEFORE_DECISION = "closed_before_decision"
    DELETED_OVER_THERE = "deleted_over_there"


class AuditOutcome(StrEnum):
    SUCCESS = "success"
    DENIED = "denied"
    ERROR = "error"


class PolicyModeValue(StrEnum):
    ENFORCE = "enforce"
    SHADOW = "shadow"
    OFF = "off"
