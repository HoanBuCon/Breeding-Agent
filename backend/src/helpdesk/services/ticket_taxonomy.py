"""Ticket classification, routing and priority tables (SRS 3.2.1, BR-16). Pure functions."""

from typing import Literal

from helpdesk.models.enums import (
    AssignedGroup,
    Impact,
    Priority,
    RequesterVerification,
    TicketCategory,
    TicketType,
    Urgency,
)

Subcategory = Literal[
    "password",
    "lockout",
    "mfa_device",
    "file_share",
    "application",
    "vpn",
    "repository",
    "shared_mailbox",
    "vpn_connect",
    "wifi",
    "internet",
    "send_receive",
    "outlook_client",
    "spam_phishing",
    "print_fail",
    "scan",
    "driver",
    "laptop",
    "monitor",
    "peripheral",
    "request_new",
    "install_request",
    "app_error",
    "license",
    "other",
]

SUBCATEGORIES: dict[TicketCategory, tuple[Subcategory, ...]] = {
    TicketCategory.ACCOUNT: ("password", "lockout", "mfa_device"),
    TicketCategory.ACCESS: ("file_share", "application", "vpn", "repository", "shared_mailbox"),
    TicketCategory.NETWORK: ("vpn_connect", "wifi", "internet"),
    TicketCategory.EMAIL: ("send_receive", "outlook_client", "spam_phishing"),
    TicketCategory.PRINTER: ("print_fail", "scan", "driver"),
    TicketCategory.HARDWARE: ("laptop", "monitor", "peripheral", "request_new"),
    TicketCategory.SOFTWARE: ("install_request", "app_error", "license"),
    TicketCategory.OTHER: ("other",),
}

_DEFAULT_GROUP_BY_CATEGORY: dict[TicketCategory, AssignedGroup] = {
    TicketCategory.ACCOUNT: AssignedGroup.L1,
    TicketCategory.ACCESS: AssignedGroup.L1,
    TicketCategory.NETWORK: AssignedGroup.L2_NETWORK,
    TicketCategory.EMAIL: AssignedGroup.L2_SYSTEM,
    TicketCategory.PRINTER: AssignedGroup.L1,
    TicketCategory.HARDWARE: AssignedGroup.L1,
    TicketCategory.SOFTWARE: AssignedGroup.L1,
    TicketCategory.OTHER: AssignedGroup.L1,
}
_GROUP_EXCEPTIONS: dict[tuple[TicketCategory, str], AssignedGroup] = {
    (TicketCategory.ACCOUNT, "mfa_device"): AssignedGroup.IT_ADMIN,
    (TicketCategory.EMAIL, "spam_phishing"): AssignedGroup.IT_ADMIN,
    (TicketCategory.SOFTWARE, "app_error"): AssignedGroup.L2_SYSTEM,
}

ServiceCode = Literal[
    "SV-01",
    "SV-02",
    "SV-03",
    "SV-04",
    "SV-05",
    "SV-06",
    "SV-07",
    "SV-08",
    "SV-09",
    "SV-10",
    "SV-11",
    "SV-12",
    "SV-13",
]

# Services whose tickets go to a fixed queue whatever their category: SV-08 is the review of an
# item missing from the catalogue, done by the IT administrator (FR-CAT-03).
_GROUP_BY_SERVICE: dict[str, AssignedGroup] = {"SV-08": AssignedGroup.IT_ADMIN}

INCIDENT_PRIORITY: dict[tuple[Impact, Urgency], Priority] = {
    (Impact.ORG, Urgency.HIGH): Priority.P1,
    (Impact.ORG, Urgency.MEDIUM): Priority.P2,
    (Impact.ORG, Urgency.LOW): Priority.P3,
    (Impact.SINGLE_BLOCKED, Urgency.HIGH): Priority.P2,
    (Impact.SINGLE_BLOCKED, Urgency.MEDIUM): Priority.P3,
    (Impact.SINGLE_BLOCKED, Urgency.LOW): Priority.P4,
    (Impact.SINGLE_DEGRADED, Urgency.HIGH): Priority.P3,
    (Impact.SINGLE_DEGRADED, Urgency.MEDIUM): Priority.P4,
    (Impact.SINGLE_DEGRADED, Urgency.LOW): Priority.P4,
}

DEFAULT_PRIORITY: dict[TicketType, Priority] = {
    TicketType.SERVICE_REQUEST: Priority.P3,
    TicketType.ACCESS_REQUEST: Priority.P3,
    TicketType.JML: Priority.P3,
    TicketType.INQUIRY: Priority.P4,
}

# An unverified reporter chooses impact and urgency freely, so what they can claim is capped.
UNVERIFIED_PRIORITY_CAP = Priority.P3
_UNVERIFIED = (RequesterVerification.NONE, RequesterVerification.CLAIMED)

NUMBER_PREFIX: dict[TicketType, str] = {
    TicketType.INCIDENT: "INC",
    TicketType.INQUIRY: "INQ",
    TicketType.SERVICE_REQUEST: "REQ",
    TicketType.ACCESS_REQUEST: "REQ",
    TicketType.JML: "REQ",
}


def classification_error(category: TicketCategory, subcategory: str) -> str | None:
    if subcategory not in SUBCATEGORIES[category]:
        valid = ", ".join(SUBCATEGORIES[category])
        return (
            f"Danh mục con '{subcategory}' không thuộc danh mục '{category.value}' "
            f"(hợp lệ: {valid})."
        )
    return None


def incident_error(
    ticket_type: TicketType, impact: Impact | None, urgency: Urgency | None
) -> str | None:
    if ticket_type == TicketType.INCIDENT and (impact is None or urgency is None):
        return "Sự cố (incident) bắt buộc có cả mức ảnh hưởng (impact) và mức khẩn cấp (urgency)."
    return None


def default_group(
    category: TicketCategory, subcategory: str, service_code: str | None = None
) -> AssignedGroup:
    if service_code in _GROUP_BY_SERVICE:
        return _GROUP_BY_SERVICE[service_code]
    return _GROUP_EXCEPTIONS.get((category, subcategory), _DEFAULT_GROUP_BY_CATEGORY[category])


def normalized_urgency(
    category: TicketCategory, subcategory: str, urgency: Urgency | None
) -> Urgency | None:
    """Phishing reports are always urgent (SRS 3.2.1), whatever the reporter said."""
    if (category, subcategory) == (TicketCategory.EMAIL, "spam_phishing") and urgency is not None:
        return Urgency.HIGH
    return urgency


def computed_priority(
    ticket_type: TicketType,
    impact: Impact | None,
    urgency: Urgency | None,
    verification: RequesterVerification,
) -> Priority:
    """BR-16. Incidents come from the matrix, capped for unverified reporters."""
    if ticket_type != TicketType.INCIDENT:
        return DEFAULT_PRIORITY[ticket_type]
    if impact is None or urgency is None:
        raise ValueError("an incident needs impact and urgency")
    priority = INCIDENT_PRIORITY[(impact, urgency)]
    if verification in _UNVERIFIED and priority < UNVERIFIED_PRIORITY_CAP:
        return UNVERIFIED_PRIORITY_CAP
    return priority
