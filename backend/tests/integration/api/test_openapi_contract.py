"""What the OpenAPI document promises to the web client, checked against what is sent (HO-013)."""

import pytest
from api_support import file_access_request, parse_stream, read_stream
from pydantic import TypeAdapter

from helpdesk.api.schemas.events import StreamEvent


def _resolve(schema: dict, node: dict) -> dict:
    if "$ref" in node:
        return _resolve(schema, schema["components"]["schemas"][node["$ref"].split("/")[-1]])
    for key in ("anyOf", "oneOf"):
        if key in node:
            parts = [_resolve(schema, p) for p in node[key] if p.get("type") != "null"]
            return parts[0] if len(parts) == 1 else node
    if "items" in node and node.get("type") == "array":
        return _resolve(schema, node["items"])
    return node


ENUM_FIELDS = [
    ("TicketSummaryOut", "type"),
    ("TicketSummaryOut", "category"),
    ("TicketSummaryOut", "priority"),
    ("TicketSummaryOut", "status"),
    ("TicketSummaryOut", "assigned_group"),
    ("ConversationOut", "status"),
    ("ConversationListItem", "status"),
    ("TurnOut", "ui_action"),
    ("UserOut", "role"),
    ("DemoAccountOut", "role"),
    ("PhoneMessageOut", "kind"),
    ("TicketEventOut", "event_type"),
    ("TicketEventOut", "actor_type"),
    ("ApprovalDetailOut", "action_type"),
    ("ApprovalDetailOut", "status"),
    ("ApprovalSummaryOut", "action_type"),
    ("ApprovalSummaryOut", "status"),
    ("ApprovalSummaryOut", "requester_verification"),
    ("MyTicketOut", "requester_verification"),
    ("DeskTicketOut", "requester_verification"),
    ("DeskTicketOut", "channel"),
    ("DeskTicketOut", "impact"),
    ("DeskTicketOut", "urgency"),
    ("DecisionOut", "approval_status"),
    ("DecisionOut", "ticket_status"),
    ("TicketActionOut", "status"),
    ("TicketActionOut", "priority"),
]


@pytest.mark.parametrize(("model", "field"), ENUM_FIELDS)
def test_closed_sets_are_enums_in_the_schema(api, model, field):
    schema = api.app.openapi()
    prop = schema["components"]["schemas"][model]["properties"][field]

    resolved = _resolve(schema, prop)

    assert "enum" in resolved or "const" in resolved, f"{model}.{field} is {resolved}"


def test_free_payloads_are_described(api):
    schema = api.app.openapi()["components"]["schemas"]

    assert schema["TicketEventOut"]["properties"]["payload"].get("description")
    assert schema["ApprovalSummaryOut"]["properties"]["details"].get("description")


EVENT_MODELS = (
    "ProgressEvent",
    "UiActionEvent",
    "ReplyEvent",
    "ApprovalDecidedEvent",
    "TicketStatusChangedEvent",
)


def test_stream_events_are_components_and_the_stream_response_names_them(api):
    schema = api.app.openapi()
    components = schema["components"]["schemas"]
    stream = schema["paths"]["/api/conversations/{public_id}/events"]["get"]["responses"]["200"]

    for name in EVENT_MODELS:
        assert name in components, name
        assert components[name]["properties"]["type"].get("const") or components[name][
            "properties"
        ]["type"].get("enum")
    event_schema = stream["content"]["text/event-stream"]["schema"]
    refs = {item["$ref"].split("/")[-1] for item in event_schema["oneOf"]}
    assert refs == set(EVENT_MODELS)
    assert event_schema["discriminator"]["propertyName"] == "type"


def test_events_really_sent_match_the_published_models(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "Đồng ý."}
    )

    sent = parse_stream(read_stream(api.browser_of(world.alice), filed.public_id))

    assert sent
    adapter = TypeAdapter(StreamEvent)
    for name, data in sent:
        assert adapter.validate_python(data).type == name


@pytest.mark.parametrize(
    "event",
    [
        {"type": "progress", "step": "tool_call", "tool": "consult_documents", "label": "x"},
        {"type": "ui_action", "action": "otp_input", "label": "Cần nhập mã"},
        {"type": "reply", "reply": "Chào", "ui_action": None},
        {"type": "reply", "reply": "Chào"},
        {"type": "reply", "reply": None, "ui_action": "otp_input"},
        {
            "type": "ticket_status_changed",
            "ticket_number": "INC-000001",
            "from_status": "new",
            "to_status": "triaged",
        },
        {
            "type": "approval_decided",
            "approval_number": "APR-000001",
            "outcome": "executed",
            "ticket_number": "INC-000001",
            "resource_code": "KD-HOPDONG",
            "resource_name": "Hợp đồng",
            "note": "Đã cấp",
        },
        {
            "type": "approval_decided",
            "approval_number": "APR-000002",
            "outcome": "rejected",
            "reason": "Hết hạn",
            "ticket_number": "INC-000002",
            "item_code": "SW-1",
            "item_name": "Phần mềm",
        },
    ],
)
def test_every_event_shape_the_code_emits_is_accepted_by_the_models(event):
    assert TypeAdapter(StreamEvent).validate_python(event).type == event["type"]


def test_the_pointer_is_documented_for_the_client(api):
    schema = api.app.openapi()["components"]["schemas"]["ConversationOut"]
    field = schema["properties"]["first_unreported_event_id"]

    assert "after_id" in field["description"]
    assert "before" in field["description"]
