from helpdesk.models.enums import (
    AssignedGroup,
    Impact,
    Priority,
    RequesterVerification,
    TicketCategory,
    TicketType,
    Urgency,
)
from helpdesk.services.tickets import taxonomy

HIGH, MEDIUM, LOW = Urgency.HIGH, Urgency.MEDIUM, Urgency.LOW
ORG, BLOCKED, DEGRADED = Impact.ORG, Impact.SINGLE_BLOCKED, Impact.SINGLE_DEGRADED
P1, P2, P3, P4 = Priority.P1, Priority.P2, Priority.P3, Priority.P4
TRUSTED = (RequesterVerification.OTP, RequesterVerification.SESSION)
UNTRUSTED = (RequesterVerification.NONE, RequesterVerification.CLAIMED)

MATRIX = [
    (ORG, HIGH, P1),
    (ORG, MEDIUM, P2),
    (ORG, LOW, P3),
    (BLOCKED, HIGH, P2),
    (BLOCKED, MEDIUM, P3),
    (BLOCKED, LOW, P4),
    (DEGRADED, HIGH, P3),
    (DEGRADED, MEDIUM, P4),
    (DEGRADED, LOW, P4),
]


def test_phishing_reports_are_always_urgent() -> None:
    assert taxonomy.normalized_urgency(TicketCategory.EMAIL, "spam_phishing", LOW) == HIGH
    assert taxonomy.normalized_urgency(TicketCategory.EMAIL, "spam_phishing", None) is None
    assert taxonomy.normalized_urgency(TicketCategory.EMAIL, "send_receive", LOW) == LOW


def test_incident_needs_impact_and_urgency() -> None:
    assert taxonomy.incident_error(TicketType.INCIDENT, ORG, None) is not None
    assert taxonomy.incident_error(TicketType.INCIDENT, None, HIGH) is not None
    assert taxonomy.incident_error(TicketType.INCIDENT, ORG, HIGH) is None
    assert taxonomy.incident_error(TicketType.INQUIRY, None, None) is None


def test_incident_priority_follows_the_matrix_and_is_capped_for_unverified_reporters() -> None:
    for impact, urgency, expected in MATRIX:
        for verification in (*TRUSTED, *UNTRUSTED):
            priority = taxonomy.computed_priority(
                TicketType.INCIDENT, impact, urgency, verification
            )
            assert priority == (expected if verification in TRUSTED else max(expected, P3))


def test_other_types_use_their_default_priority() -> None:
    for ticket_type, expected in (
        (TicketType.SERVICE_REQUEST, P3),
        (TicketType.ACCESS_REQUEST, P3),
        (TicketType.JML, P3),
        (TicketType.INQUIRY, P4),
    ):
        result = taxonomy.computed_priority(ticket_type, None, None, RequesterVerification.NONE)
        assert result == expected


def test_a_pair_outside_the_table_is_reported() -> None:
    error = taxonomy.classification_error(TicketCategory.ACCOUNT, "wifi")

    assert error is not None and "wifi" in error
    assert taxonomy.classification_error(TicketCategory.ACCOUNT, "password") is None


def test_default_queue_depends_on_the_classification_and_the_service() -> None:
    queue = taxonomy.default_group
    assert queue(TicketCategory.ACCOUNT, "lockout") == AssignedGroup.L1
    assert queue(TicketCategory.ACCOUNT, "mfa_device") == AssignedGroup.IT_ADMIN
    assert queue(TicketCategory.NETWORK, "wifi") == AssignedGroup.L2_NETWORK
    assert queue(TicketCategory.EMAIL, "send_receive") == AssignedGroup.L2_SYSTEM
    assert queue(TicketCategory.EMAIL, "spam_phishing") == AssignedGroup.IT_ADMIN
    software = TicketCategory.SOFTWARE
    assert queue(software, "install_request", "SV-06") == AssignedGroup.L1
    # Items missing from the catalog go to the IT administrators.
    assert queue(software, "install_request", "SV-08") == AssignedGroup.IT_ADMIN
