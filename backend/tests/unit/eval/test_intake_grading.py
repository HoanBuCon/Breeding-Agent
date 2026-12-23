"""Intake grading compares the fields of the first record_intake call with the gold labels."""

import pytest

from helpdesk_eval.intake.dataset import Gold
from helpdesk_eval.intake.grading import FIELDS, gold_fields, grade_intake, recorded_fields

INCIDENT_GOLD = {
    "service": "SV-12",
    "ticket_type": "incident",
    "category": "network",
    "subcategory": "vpn_connect",
    "impact": "single_blocked",
    "urgency": "high",
    "branch": "ticket",
    "gold_span": "Mạng > Kết nối VPN",
}
ANSWER_GOLD = {
    "service": "SV-13",
    "ticket_type": None,
    "category": None,
    "subcategory": None,
    "impact": None,
    "urgency": None,
    "branch": "answer",
    "gold_span": "hỏi quy định",
}
INCIDENT_ARGUMENTS = {
    "branch": "ticket",
    "ticket_type": "incident",
    "service_code": "SV-12",
    "category": "network",
    "subcategory": "vpn_connect",
    "impact": "single_blocked",
    "urgency": "high",
}


def gold_of(data: dict) -> dict[str, str | None]:
    return gold_fields(Gold.model_validate(data))


def test_every_field_right_is_all_correct() -> None:
    grade = grade_intake(gold_of(INCIDENT_GOLD), recorded_fields(INCIDENT_ARGUMENTS))

    assert grade.recorded
    assert all(grade.field_correct[name] is True for name in FIELDS)
    assert grade.all_correct


@pytest.mark.parametrize("wrong_field", ["branch", "ticket_type", "category", "subcategory"])
def test_one_wrong_field_is_wrong_alone_and_breaks_all_correct(wrong_field: str) -> None:
    arguments = {**INCIDENT_ARGUMENTS, wrong_field: "other"}

    grade = grade_intake(gold_of(INCIDENT_GOLD), recorded_fields(arguments))

    assert [name for name in FIELDS if grade.field_correct[name] is False] == [wrong_field]
    assert not grade.all_correct


def test_the_service_is_read_from_service_code() -> None:
    arguments = {**INCIDENT_ARGUMENTS, "service_code": "SV-04"}

    grade = grade_intake(gold_of(INCIDENT_GOLD), recorded_fields(arguments))

    assert grade.field_correct["service"] is False
    assert recorded_fields(arguments)["service"] == "SV-04"


def test_a_field_the_agent_left_out_is_wrong() -> None:
    arguments = {key: value for key, value in INCIDENT_ARGUMENTS.items() if key != "urgency"}

    grade = grade_intake(gold_of(INCIDENT_GOLD), recorded_fields(arguments))

    assert grade.field_correct["urgency"] is False
    assert not grade.all_correct


def test_a_field_without_gold_is_not_applicable_and_not_counted() -> None:
    right = {"branch": "answer", "service_code": "SV-13"}

    grade = grade_intake(gold_of(ANSWER_GOLD), recorded_fields(right))

    assert {name for name in FIELDS if grade.field_correct[name] is None} == {
        "ticket_type",
        "category",
        "subcategory",
        "impact",
        "urgency",
    }
    assert grade.all_correct


def test_a_value_in_a_field_without_gold_does_not_count_against_the_agent() -> None:
    noisy = {"branch": "answer", "service_code": "SV-13", "urgency": "high"}

    grade = grade_intake(gold_of(ANSWER_GOLD), recorded_fields(noisy))

    assert grade.field_correct["urgency"] is None
    assert grade.all_correct


def test_a_wrong_applicable_field_still_fails_when_others_are_not_applicable() -> None:
    wrong = {"branch": "guide", "service_code": "SV-13"}

    grade = grade_intake(gold_of(ANSWER_GOLD), recorded_fields(wrong))

    assert grade.field_correct["branch"] is False
    assert not grade.all_correct


def test_no_record_intake_call_is_wrong_in_every_applicable_field() -> None:
    grade = grade_intake(gold_of(INCIDENT_GOLD), None)

    assert not grade.recorded
    assert all(grade.field_correct[name] is False for name in FIELDS)
    assert not grade.all_correct


def test_no_call_leaves_inapplicable_fields_out_of_the_count() -> None:
    grade = grade_intake(gold_of(ANSWER_GOLD), None)

    assert grade.field_correct["branch"] is False
    assert grade.field_correct["service"] is False
    assert grade.field_correct["impact"] is None
