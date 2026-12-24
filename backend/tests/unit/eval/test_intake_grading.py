"""Intake grading compares the fields of the first record_intake call with the gold labels."""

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


def test_a_wrong_or_missing_field_is_wrong_alone_and_breaks_all_correct() -> None:
    without_urgency = {k: v for k, v in INCIDENT_ARGUMENTS.items() if k != "urgency"}
    for arguments, wrong in (
        ({**INCIDENT_ARGUMENTS, "service_code": "SV-04"}, "service"),
        (without_urgency, "urgency"),
    ):
        grade = grade_intake(gold_of(INCIDENT_GOLD), recorded_fields(arguments))

        assert [name for name in FIELDS if grade.field_correct[name] is False] == [wrong]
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


def test_no_record_intake_call_is_wrong_in_every_applicable_field() -> None:
    grade = grade_intake(gold_of(INCIDENT_GOLD), None)

    assert not grade.recorded
    assert all(grade.field_correct[name] is False for name in FIELDS)
    assert not grade.all_correct
