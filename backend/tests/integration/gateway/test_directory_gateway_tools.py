import json

import pytest
from access_rows import build_access_world
from batch_support import run_batch
from company_rows import add_conversation, add_message

from helpdesk.contract.tools import ToolCall
from helpdesk.core.run_context import RunContext
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.directory import DIRECTORY_TOOLS
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.policy.engine import PolicyEngine


@pytest.fixture
def tool_gateway(rc: RunContext) -> ToolGateway:
    return ToolGateway(rc, ToolRegistry(DIRECTORY_TOOLS), PolicyEngine(rc.clock))


def call(gateway, conversation, owner_session, name, arguments, *, seq=1):
    message = add_message(owner_session, conversation.id, seq=seq)
    request = ToolCall("c1", name, json.dumps(arguments))
    batch = run_batch(
        gateway, conversation.id, message.id, [request], writes_left=1, request_id="r"
    )
    return batch.results[0]


def test_profile_and_lookup_of_the_logged_in_user_return_public_fields(owner_session, tool_gateway):
    aw = build_access_world(owner_session)
    conversation = add_conversation(owner_session, authenticated=aw.alice)

    profile = call(tool_gateway, conversation, owner_session, "get_my_profile", {})
    found = call(
        tool_gateway,
        conversation,
        owner_session,
        "lookup_directory",
        {"query": aw.owner.full_name},
        seq=2,
    )

    assert profile.content["data"]["full_name"] == aw.alice.full_name
    assert profile.content["data"]["manager_name"] == aw.bob.full_name
    (row,) = found.content["data"]["matches"]
    assert set(row) == {"full_name", "department", "title", "email"}


def test_an_otp_verified_user_without_a_login_cannot_read_the_directory(
    owner_session, tool_gateway
):
    aw = build_access_world(owner_session)
    conversation = add_conversation(owner_session, verified=aw.alice)

    result = call(
        tool_gateway, conversation, owner_session, "lookup_directory", {"query": "person"}
    )

    assert result.status == "needs_login"
