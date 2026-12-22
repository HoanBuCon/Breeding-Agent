import json

import pytest

from helpdesk.agent.tool_arguments import parse_arguments
from helpdesk.agent.tools.intake import INTAKE_TOOLS, RECORD_INTAKE
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.agent.tools.tickets import (
    CREATE_TICKET,
    ESCALATE_TO_HUMAN,
    GET_MY_TICKETS,
    REOPEN_MY_TICKET,
    TICKET_TOOLS,
)
from helpdesk.services import ticket_taxonomy as taxonomy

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


def test_all_tools_pass_the_registry_checks() -> None:
    registry = ToolRegistry([*TICKET_TOOLS, *INTAKE_TOOLS])

    assert registry.names() == (
        "create_ticket",
        "escalate_to_human",
        "get_my_tickets",
        "reopen_my_ticket",
        "record_self_resolved_incident",
        "record_intake",
    )


def test_access_and_identity_levels_follow_the_tool_table() -> None:
    levels = {
        spec.name: (spec.access, spec.required_identity) for spec in (*TICKET_TOOLS, *INTAKE_TOOLS)
    }

    assert levels == {
        "create_ticket": ("write", "anon"),
        "escalate_to_human": ("write", "anon"),
        "get_my_tickets": ("read", "login"),
        "reopen_my_ticket": ("write", "login"),
        "record_self_resolved_incident": ("write", "anon"),
        "record_intake": ("meta", "anon"),
    }
    assert all(spec.natural_key is None for spec in (CREATE_TICKET, ESCALATE_TO_HUMAN))


def test_schema_offers_closed_sets_as_enums() -> None:
    schema = ToolRegistry([CREATE_TICKET]).schemas()[0].parameters

    properties = schema["properties"]
    all_subcategories = {s for subs in taxonomy.SUBCATEGORIES.values() for s in subs}
    assert set(properties["subcategory"]["enum"]) == all_subcategories
    assert "SV-12" in properties["service_code"]["enum"]
    assert set(schema["required"]) >= {"type", "service_code", "category", "subcategory"}
    defs = schema["$defs"]
    assert set(defs["Impact"]["enum"]) == {"org", "single_blocked", "single_degraded"}
    assert set(defs["Urgency"]["enum"]) == {"high", "medium", "low"}


def test_descriptions_explain_impact_urgency_and_unverified_identity() -> None:
    schema = ToolRegistry([CREATE_TICKET]).schemas()[0]

    text = json.dumps(schema.parameters, ensure_ascii=False) + schema.description
    assert "single_blocked" in text and "không làm việc được" in text
    assert "người dùng tự khai là" in schema.description


def test_a_valid_create_call_parses() -> None:
    parsed, errors = parse_arguments(CREATE_TICKET, json.dumps(VALID_CREATE))

    assert errors == []
    assert parsed is not None


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"category": "account", "subcategory": "wifi"}, "wifi"),
        ({"impact": None}, "impact"),
        ({"urgency": None}, "urgency"),
        ({"subcategory": "not_in_list"}, "subcategory"),
        ({"service_code": "SV-99"}, "service_code"),
        ({"subject": "x" * 201}, "subject"),
        ({"description": "  "}, "description"),
        ({"employee_code": "NV0001"}, "employee_code"),
    ],
)
def test_bad_create_calls_get_meaningful_errors(change: dict, expected: str) -> None:
    errors = errors_of(CREATE_TICKET, {**VALID_CREATE, **change})

    assert expected in json.dumps(errors)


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


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"branch": "nonsense"}, "branch"),
        ({"service_code": None}, "service_code"),
        ({"ticket_type": None}, "ticket_type"),
        ({"category": None, "subcategory": None}, "ticket_type, category"),
        ({"subcategory": None}, "subcategory"),
        ({"subcategory": "password"}, "password"),
        ({"impact": None}, "impact"),
        ({"urgency": None}, "urgency"),
    ],
)
@pytest.mark.parametrize("branch", ["guide", "ticket"])
def test_an_incomplete_or_wrong_intake_decision_is_refused(
    branch: str, change: dict, expected: str
) -> None:
    complete = {
        "branch": branch,
        "ticket_type": "incident",
        "service_code": "SV-12",
        "category": "network",
        "subcategory": "wifi",
        "impact": "single_degraded",
        "urgency": "low",
    }

    errors = errors_of(RECORD_INTAKE, {**complete, **change})

    assert expected in json.dumps(errors, ensure_ascii=False)


@pytest.mark.parametrize("branch", ["answer", "account_flow"])
def test_an_intake_decision_always_names_the_service(branch: str) -> None:
    assert "service_code" in json.dumps(errors_of(RECORD_INTAKE, {"branch": branch}))


@pytest.mark.parametrize(
    "arguments",
    [
        {"reason": "Vẫn lỗi"},
        {"ticket_number": "INC-000001"},
        {"ticket_number": "INC-000001", "reason": "  "},
        {"ticket_number": "INC-000001", "reason": "x" * 301},
        {"ticket_number": "INC-000001", "reason": "Vẫn lỗi", "employee_id": 7},
    ],
    ids=["no_number", "no_reason", "blank_reason", "long_reason", "extra_field"],
)
def test_reopen_my_ticket_rejects_incomplete_or_extra_arguments(arguments: dict) -> None:
    assert errors_of(REOPEN_MY_TICKET, arguments)


def test_reopen_my_ticket_accepts_a_number_and_a_reason() -> None:
    parsed, errors = parse_arguments(
        REOPEN_MY_TICKET, json.dumps({"ticket_number": "INC-000001", "reason": "Vẫn lỗi"})
    )

    assert errors == [] and parsed is not None
