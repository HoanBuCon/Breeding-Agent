import json

import pytest

from helpdesk.gateway.tool_arguments import parse_arguments
from helpdesk.gateway.tools.intake import INTAKE_TOOLS, RECORD_INTAKE
from helpdesk.gateway.tools.tickets import (
    CREATE_TICKET,
    ESCALATE_TO_HUMAN,
    GET_MY_TICKETS,
    REOPEN_MY_TICKET,
    TICKET_TOOLS,
)

VALID_CREATE = {
    "type": "incident",
    "service_code": "SV-12",
    "category": "network",
    "subcategory": "wifi",
    "subject": "Wi-Fi chập chờn",
    "description": "Mất kết nối",
    "impact": "single_blocked",
    "urgency": "high",
}


def errors_of(spec, arguments: dict) -> list[dict[str, str]]:
    parsed, errors = parse_arguments(spec, json.dumps(arguments))
    assert parsed is None
    return errors


def test_access_and_identity_levels_follow_the_tool_table() -> None:
    levels = {
        spec.name: (spec.access, spec.required_identity) for spec in (*TICKET_TOOLS, *INTAKE_TOOLS)
    }

    assert levels == {
        "create_ticket": ("write", "anon"),
        "escalate_to_human": ("write", "anon"),
        "get_my_tickets": ("read", "login"),
        "add_to_ticket": ("write", "anon"),
        "reopen_my_ticket": ("write", "login"),
        "record_self_resolved_incident": ("write", "anon"),
        "record_intake": ("meta", "anon"),
    }
    assert all(spec.natural_key is None for spec in (CREATE_TICKET, ESCALATE_TO_HUMAN))


def test_a_service_request_does_not_need_impact_or_urgency() -> None:
    arguments = {k: v for k, v in VALID_CREATE.items() if k not in ("impact", "urgency")}
    arguments["type"] = "service_request"

    parsed, errors = parse_arguments(CREATE_TICKET, json.dumps(arguments))

    assert errors == [] and parsed is not None


def test_escalate_and_list_arguments() -> None:
    ok, _ = parse_arguments(ESCALATE_TO_HUMAN, '{"summary": "s", "reason": "r"}')
    assert ok is not None
    assert errors_of(ESCALATE_TO_HUMAN, {"summary": "s", "reason": "r" * 301})
    assert errors_of(GET_MY_TICKETS, {"status": "bogus"})
    listed, _ = parse_arguments(GET_MY_TICKETS, "{}")
    assert listed is not None


@pytest.mark.parametrize(
    "arguments",
    [
        {"branch": "answer", "service_code": "SV-13"},
        {"branch": "account_flow", "service_code": "SV-01"},
        {
            "branch": "guide",
            "ticket_type": "incident",
            "service_code": "SV-12",
            "category": "network",
            "subcategory": "wifi",
            "impact": "single_degraded",
            "urgency": "low",
        },
        {
            "branch": "ticket",
            "ticket_type": "incident",
            "service_code": "SV-12",
            "category": "network",
            "subcategory": "wifi",
            "impact": "org",
            "urgency": "high",
        },
        {
            "branch": "ticket",
            "ticket_type": "inquiry",
            "service_code": "SV-08",
            "category": "other",
            "subcategory": "other",
        },
    ],
)
def test_valid_intake_decisions(arguments: dict) -> None:
    parsed, errors = parse_arguments(RECORD_INTAKE, json.dumps(arguments))

    assert errors == [] and parsed is not None


def test_bad_create_calls_get_meaningful_errors() -> None:
    for change, expected in (
        ({"category": "account", "subcategory": "wifi"}, "wifi"),
        ({"impact": None}, "impact"),
        ({"urgency": None}, "urgency"),
        ({"service_code": "SV-99"}, "service_code"),
        ({"subject": "x" * 201}, "subject"),
        ({"description": "  "}, "description"),
        ({"employee_code": "NV0001"}, "employee_code"),
    ):
        errors = errors_of(CREATE_TICKET, {**VALID_CREATE, **change})
        assert expected in json.dumps(errors), change


def test_an_incomplete_or_wrong_intake_decision_is_refused() -> None:
    complete = {**VALID_CREATE, "ticket_type": "incident", "branch": "ticket"}
    for key in ("type", "subject", "description"):
        del complete[key]
    for branch in ("guide", "ticket"):
        for change, expected in (
            ({"service_code": None}, "service_code"),
            ({"ticket_type": None}, "ticket_type"),
            ({"category": None, "subcategory": None}, "ticket_type, category"),
            ({"subcategory": "password"}, "password"),
            ({"impact": None}, "impact"),
            ({"urgency": None}, "urgency"),
        ):
            errors = errors_of(RECORD_INTAKE, {**complete, "branch": branch, **change})
            assert expected in json.dumps(errors, ensure_ascii=False), (branch, change)
    for branch in ("answer", "account_flow"):
        assert "service_code" in json.dumps(errors_of(RECORD_INTAKE, {"branch": branch}))


def test_reopen_my_ticket_takes_a_number_and_a_reason_and_nothing_else() -> None:
    complete = {"ticket_number": "INC-000001", "reason": "Vẫn lỗi"}
    for arguments in (
        {"reason": "Vẫn lỗi"},
        {**complete, "reason": "  "},
        {**complete, "reason": "x" * 301},
        {**complete, "employee_id": 7},
    ):
        assert errors_of(REOPEN_MY_TICKET, arguments)
    parsed, errors = parse_arguments(REOPEN_MY_TICKET, json.dumps(complete))
    assert errors == [] and parsed is not None
