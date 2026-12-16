from typing import get_args

import pytest

from helpdesk.models.enums import (
    AssignedGroup,
    Impact,
    Priority,
    RequesterVerification,
    TicketCategory,
    TicketType,
    Urgency,
)
from helpdesk.services import ticket_taxonomy as taxonomy
from helpdesk.services.ticket_taxonomy import Subcategory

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


@pytest.mark.parametrize("verification", TRUSTED)
@pytest.mark.parametrize(("impact", "urgency", "expected"), MATRIX)
def test_incident_priority_follows_the_matrix_for_verified_reporters(
    impact, urgency, expected, verification
) -> None:
    priority = taxonomy.computed_priority(TicketType.INCIDENT, impact, urgency, verification)

    assert priority == expected


@pytest.mark.parametrize("verification", UNTRUSTED)
@pytest.mark.parametrize(("impact", "urgency", "expected"), MATRIX)
def test_unverified_reporters_never_get_more_than_p3(
    impact, urgency, expected, verification
) -> None:
    priority = taxonomy.computed_priority(TicketType.INCIDENT, impact, urgency, verification)

    assert priority == max(expected, P3)


@pytest.mark.parametrize(
    ("ticket_type", "expected"),
    [
        (TicketType.SERVICE_REQUEST, P3),
        (TicketType.ACCESS_REQUEST, P3),
        (TicketType.JML, P3),
        (TicketType.INQUIRY, P4),
    ],
)
def test_other_types_use_their_default_priority(ticket_type, expected) -> None:
    result = taxonomy.computed_priority(ticket_type, None, None, RequesterVerification.NONE)

    assert result == expected


def test_incident_without_impact_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="impact"):
        taxonomy.computed_priority(TicketType.INCIDENT, None, HIGH, RequesterVerification.OTP)


def test_every_category_has_subcategories_and_a_group_for_each() -> None:
    assert set(taxonomy.SUBCATEGORIES) == set(TicketCategory)
    for category, subcategories in taxonomy.SUBCATEGORIES.items():
        assert subcategories
        for subcategory in subcategories:
            assert taxonomy.classification_error(category, subcategory) is None
            assert isinstance(taxonomy.default_group(category, subcategory), AssignedGroup)


def test_the_literal_type_lists_exactly_the_table_subcategories() -> None:
    in_table = {sub for subs in taxonomy.SUBCATEGORIES.values() for sub in subs}

    assert set(get_args(Subcategory)) == in_table
    assert len(get_args(Subcategory)) == len(in_table)


@pytest.mark.parametrize(
    ("category", "subcategory"),
    [
        (TicketCategory.ACCOUNT, "wifi"),
        (TicketCategory.NETWORK, "password"),
        (TicketCategory.OTHER, "laptop"),
        (TicketCategory.EMAIL, "made_up"),
    ],
)
def test_a_pair_outside_the_table_is_reported(category, subcategory) -> None:
    error = taxonomy.classification_error(category, subcategory)

    assert error is not None
    assert subcategory in error


@pytest.mark.parametrize(
    ("category", "subcategory", "group"),
    [
        (TicketCategory.ACCOUNT, "password", AssignedGroup.L1),
        (TicketCategory.ACCOUNT, "lockout", AssignedGroup.L1),
        (TicketCategory.ACCOUNT, "mfa_device", AssignedGroup.IT_ADMIN),
        (TicketCategory.ACCESS, "vpn", AssignedGroup.L1),
        (TicketCategory.ACCESS, "shared_mailbox", AssignedGroup.L1),
        (TicketCategory.NETWORK, "vpn_connect", AssignedGroup.L2_NETWORK),
        (TicketCategory.NETWORK, "wifi", AssignedGroup.L2_NETWORK),
        (TicketCategory.EMAIL, "send_receive", AssignedGroup.L2_SYSTEM),
        (TicketCategory.EMAIL, "spam_phishing", AssignedGroup.IT_ADMIN),
        (TicketCategory.PRINTER, "driver", AssignedGroup.L1),
        (TicketCategory.HARDWARE, "request_new", AssignedGroup.L1),
        (TicketCategory.SOFTWARE, "install_request", AssignedGroup.L1),
        (TicketCategory.SOFTWARE, "app_error", AssignedGroup.L2_SYSTEM),
        (TicketCategory.OTHER, "other", AssignedGroup.L1),
    ],
)
def test_default_queue(category, subcategory, group) -> None:
    assert taxonomy.default_group(category, subcategory) == group


def test_phishing_reports_are_always_urgent() -> None:
    assert taxonomy.normalized_urgency(TicketCategory.EMAIL, "spam_phishing", LOW) == HIGH
    assert taxonomy.normalized_urgency(TicketCategory.EMAIL, "spam_phishing", None) is None
    assert taxonomy.normalized_urgency(TicketCategory.EMAIL, "send_receive", LOW) == LOW


def test_incident_needs_impact_and_urgency() -> None:
    assert taxonomy.incident_error(TicketType.INCIDENT, ORG, None) is not None
    assert taxonomy.incident_error(TicketType.INCIDENT, None, HIGH) is not None
    assert taxonomy.incident_error(TicketType.INCIDENT, ORG, HIGH) is None
    assert taxonomy.incident_error(TicketType.INQUIRY, None, None) is None


@pytest.mark.parametrize(
    ("ticket_type", "prefix"),
    [
        (TicketType.INCIDENT, "INC"),
        (TicketType.SERVICE_REQUEST, "REQ"),
        (TicketType.ACCESS_REQUEST, "REQ"),
        (TicketType.JML, "REQ"),
        (TicketType.INQUIRY, "INQ"),
    ],
)
def test_number_prefix(ticket_type, prefix) -> None:
    assert taxonomy.NUMBER_PREFIX[ticket_type] == prefix
