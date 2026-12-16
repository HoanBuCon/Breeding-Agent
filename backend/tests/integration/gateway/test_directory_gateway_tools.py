import json

import pytest
from access_rows import add_person, build_access_world
from company_rows import add_conversation, add_message

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.directory import DIRECTORY_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.core.run_context import RunContext
from helpdesk.policy.engine import PolicyEngine


@pytest.fixture
def tool_gateway(rc: RunContext) -> ToolGateway:
    return ToolGateway(rc, ToolRegistry(DIRECTORY_TOOLS), PolicyEngine(rc.clock))


def call(gateway, conversation, owner_session, name, arguments):
    message = add_message(owner_session, conversation.id)
    request = ToolCall("c1", name, json.dumps(arguments))
    batch = gateway.execute_batch(
        conversation.id, message.id, [request], writes_left=1, request_id="r"
    )
    return batch.results[0]


def test_profile_of_the_logged_in_user(owner_session, tool_gateway):
    aw = build_access_world(owner_session)
    conversation = add_conversation(owner_session, authenticated=aw.alice)

    result = call(tool_gateway, conversation, owner_session, "get_my_profile", {})

    assert result.status == "ok"
    assert result.content["data"]["full_name"] == aw.alice.full_name
    assert result.content["data"]["manager_name"] == aw.bob.full_name


def test_lookup_returns_only_public_fields(owner_session, tool_gateway):
    aw = build_access_world(owner_session)
    conversation = add_conversation(owner_session, authenticated=aw.alice)

    result = call(
        tool_gateway, conversation, owner_session, "lookup_directory", {"query": aw.owner.full_name}
    )

    (row,) = result.content["data"]["matches"]
    assert set(row) == {"full_name", "department", "title", "email"}


@pytest.mark.parametrize("name", ["get_my_profile", "lookup_directory"])
def test_an_otp_verified_user_without_a_login_cannot_read_the_directory(
    owner_session, tool_gateway, name
):
    aw = build_access_world(owner_session)
    conversation = add_conversation(owner_session, verified=aw.alice)

    result = call(
        tool_gateway,
        conversation,
        owner_session,
        name,
        {"query": "person"} if name == "lookup_directory" else {},
    )

    assert result.status == "needs_login"


def test_a_short_query_is_invalid_args(owner_session, tool_gateway):
    aw = build_access_world(owner_session)
    conversation = add_conversation(owner_session, authenticated=aw.alice)

    result = call(tool_gateway, conversation, owner_session, "lookup_directory", {"query": "ab"})

    assert result.status == "invalid_args"


def test_a_query_matching_everybody_lists_nobody(owner_session, tool_gateway):
    aw = build_access_world(owner_session)
    for number in range(6):
        add_person(owner_session, f"NV03{number:02d}", aw.kd)
    owner_session.commit()
    conversation = add_conversation(owner_session, authenticated=aw.alice)

    result = call(
        tool_gateway, conversation, owner_session, "lookup_directory", {"query": "person"}
    )

    assert result.status == "ok"
    assert result.content["data"]["matches"] == []
    assert result.content["data"]["too_many_matches"] is True
