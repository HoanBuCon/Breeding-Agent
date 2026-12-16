import json

import pytest
from access_rows import approvals_of
from catalog_rows import build_catalog_world, catalog_requests_of
from company_rows import add_conversation, add_message
from ticket_rows import all_tickets

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.catalog import CATALOG_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.agent.tools.tickets import TICKET_TOOLS
from helpdesk.agent.toolset import build_registry
from helpdesk.core.run_context import RunContext
from helpdesk.policy.engine import PolicyEngine

WHY = "Cần để làm việc với khách hàng."


@pytest.fixture
def tool_gateway(rc: RunContext) -> ToolGateway:
    registry = ToolRegistry([*CATALOG_TOOLS, *TICKET_TOOLS])
    return ToolGateway(rc, registry, PolicyEngine(rc.clock))


@pytest.fixture
def logged_in(owner_session):
    world = build_catalog_world(owner_session)
    return world, add_conversation(owner_session, authenticated=world.alice)


def call(gateway, conversation, owner_session, name, arguments, *, seq=1):
    message = add_message(owner_session, conversation.id, seq=seq)
    request = ToolCall(f"c{seq}", name, json.dumps(arguments))
    batch = gateway.execute_batch(
        conversation.id, message.id, [request], writes_left=3, request_id="r"
    )
    return batch.results[0]


def ask(gateway, conversation, owner_session, code, *, seq=1):
    return call(
        gateway,
        conversation,
        owner_session,
        "request_catalog_item",
        {"item_code": code, "justification": WHY},
        seq=seq,
    )


def test_the_default_toolset_has_both_catalog_tools():
    assert {"search_catalog", "request_catalog_item"} <= set(build_registry().names())


def test_search_finds_an_item_by_another_name(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in

    result = call(
        tool_gateway, conversation, owner_session, "search_catalog", {"query": "tai nghe"}
    )

    assert result.status == "ok"
    assert result.content["data"]["items"][0]["code"] == "HW-HEADSET"


def test_an_anonymous_user_cannot_search_or_request(owner_session, tool_gateway):
    build_catalog_world(owner_session)
    conversation = add_conversation(owner_session, "c-anon")

    found = call(tool_gateway, conversation, owner_session, "search_catalog", {"query": "zoom"})
    asked = ask(tool_gateway, conversation, owner_session, "SW-FREE", seq=2)

    assert (found.status, asked.status) == ("needs_login", "needs_login")
    assert catalog_requests_of(owner_session) == []


def test_an_allowed_item_is_queued(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in

    result = ask(tool_gateway, conversation, owner_session, "SW-FREE")

    assert result.status == "ok"
    assert result.content["data"]["result"] == "queued"
    assert result.content["policy"]["rule_ids"] == ["BR-10", "BR-13"]


def test_an_item_needing_approval_answers_with_the_approver(logged_in, owner_session, tool_gateway):
    world, conversation = logged_in

    result = ask(tool_gateway, conversation, owner_session, "SW-PAID")

    assert result.status == "needs_approval"
    data = result.content["data"]
    assert data["approver_name"] == world.bob.full_name
    assert data["approval_number"].startswith("APR-")
    forbidden = {key for key in data if key == "id" or key.endswith("_id")}
    assert forbidden == set()


def test_a_banned_item_is_denied_with_a_hint(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in

    result = ask(tool_gateway, conversation, owner_session, "SW-BANNED")

    assert result.status == "denied"
    assert result.content["policy"]["rule_ids"] == ["BR-10"]
    assert "Ghi chú của SW-BANNED." in result.content["policy"]["hint"]
    assert catalog_requests_of(owner_session) == []


def test_an_item_not_in_the_catalog_leads_to_an_inquiry_for_the_it_admin(
    logged_in, owner_session, tool_gateway
):
    _, conversation = logged_in
    denied = ask(tool_gateway, conversation, owner_session, "SW-NOPE")

    created = call(
        tool_gateway,
        conversation,
        owner_session,
        "create_ticket",
        {
            "type": "inquiry",
            "service_code": "SV-08",
            "category": "software",
            "subcategory": "install_request",
            "subject": "Đề nghị bổ sung phần mềm",
            "description": "Cần phần mềm chưa có trong danh mục.",
        },
        seq=2,
    )

    assert (denied.status, denied.content["policy"]["rule_ids"]) == ("denied", ["BR-10"])
    assert "danh mục" in denied.content["policy"]["hint"]
    assert created.status == "ok"
    (ticket,) = all_tickets(owner_session)
    assert (ticket.type, ticket.service_code, ticket.assigned_group) == (
        "inquiry",
        "SV-08",
        "IT_ADMIN",
    )
    assert ticket.number.startswith("INQ-")


def test_asking_again_does_not_duplicate(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in
    ask(tool_gateway, conversation, owner_session, "SW-PAID", seq=1)

    again = ask(tool_gateway, conversation, owner_session, "SW-PAID", seq=2)

    assert again.content["data"]["result"] == "already_pending"
    assert len(approvals_of(owner_session)) == 1


@pytest.mark.parametrize("extra", ["employee_code", "beneficiary", "requester"])
def test_the_model_cannot_name_who_the_item_is_for(logged_in, owner_session, tool_gateway, extra):
    world, conversation = logged_in

    result = call(
        tool_gateway,
        conversation,
        owner_session,
        "request_catalog_item",
        {"item_code": "SW-FREE", "justification": WHY, extra: world.bob.code},
    )

    assert result.status == "invalid_args"
    assert catalog_requests_of(owner_session) == []
