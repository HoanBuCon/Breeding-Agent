import json

import pytest
from access_rows import approvals_of, build_access_world, memberships_of
from company_rows import add_conversation, add_message
from sqlalchemy import select

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.access import ACCESS_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.core.run_context import RunContext
from helpdesk.models.conversations import ToolInvocation
from helpdesk.policy.engine import PolicyEngine

WHY = "Cần xem hợp đồng để chuẩn bị báo giá."


@pytest.fixture
def tool_gateway(rc: RunContext) -> ToolGateway:
    return ToolGateway(rc, ToolRegistry(ACCESS_TOOLS), PolicyEngine(rc.clock))


@pytest.fixture
def logged_in(owner_session):
    aw = build_access_world(owner_session)
    conversation = add_conversation(owner_session, authenticated=aw.alice)
    return aw, conversation


def call(gateway, conversation, owner_session, name, arguments, *, seq=1, call_id="c1"):
    message = add_message(owner_session, conversation.id, seq=seq)
    request = ToolCall(call_id, name, json.dumps(arguments))
    batch = gateway.execute_batch(
        conversation.id, message.id, [request], writes_left=3, request_id="r"
    )
    return batch.results[0]


def ask(gateway, conversation, owner_session, code, *, seq=1, why=WHY):
    return call(
        gateway,
        conversation,
        owner_session,
        "request_access",
        {"resource_code": code, "justification": why},
        seq=seq,
        call_id=f"c{seq}",
    )


def keys_of(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from keys_of(item)
    elif isinstance(value, list):
        for item in value:
            yield from keys_of(item)


def test_search_through_the_gateway_for_a_logged_in_user(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in

    result = call(
        tool_gateway, conversation, owner_session, "search_resources", {"query": "hop dong"}
    )

    assert result.status == "ok"
    assert [r["code"] for r in result.content["data"]["resources"]] == ["KD-HOPDONG"]


def test_a_normal_resource_of_my_department_is_granted(logged_in, owner_session, tool_gateway):
    aw, conversation = logged_in

    result = ask(tool_gateway, conversation, owner_session, "KT-CHUNGTU")

    assert result.status == "ok"
    assert result.content["data"]["result"] == "granted"
    assert result.content["policy"]["rule_ids"] == ["BR-07", "BR-13"]
    assert len(memberships_of(owner_session, aw.alice)) == 1


def test_a_sensitive_resource_answers_with_the_approver_and_numbers(
    logged_in, owner_session, tool_gateway
):
    aw, conversation = logged_in

    result = ask(tool_gateway, conversation, owner_session, "KD-HOPDONG")

    assert result.status == "needs_approval"
    data = result.content["data"]
    assert data["result"] == "pending_approval"
    assert data["approver_name"] == aw.owner.full_name
    assert data["approval_number"].startswith("APR-") and data["ticket_number"].startswith("REQ-")
    assert result.content["policy"]["hint"]
    assert memberships_of(owner_session, aw.alice) == []


def test_no_internal_id_is_returned_to_the_model(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in

    result = ask(tool_gateway, conversation, owner_session, "KD-HOPDONG")

    forbidden = {key for key in keys_of(result.content) if key == "id" or key.endswith("_id")}
    assert forbidden == set()


def test_asking_again_while_pending_does_not_duplicate(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in
    first = ask(tool_gateway, conversation, owner_session, "KD-HOPDONG", seq=1)

    second = ask(tool_gateway, conversation, owner_session, "KD-HOPDONG", seq=2)

    assert second.content["data"]["result"] == "already_pending"
    assert second.content["data"]["approval_number"] == first.content["data"]["approval_number"]
    assert len(approvals_of(owner_session)) == 1


def test_asking_again_after_a_rejection_makes_a_new_request(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in
    first = ask(tool_gateway, conversation, owner_session, "KD-HOPDONG", seq=1)
    (approval,) = approvals_of(owner_session)
    approval.status = "rejected"
    owner_session.commit()

    second = ask(tool_gateway, conversation, owner_session, "KD-HOPDONG", seq=2)

    assert second.status == "needs_approval"
    assert second.content["data"]["approval_number"] != first.content["data"]["approval_number"]
    natural_keys = owner_session.scalars(select(ToolInvocation.natural_key)).all()
    assert set(natural_keys) == {None}


def test_a_replayed_call_id_returns_the_stored_answer_without_new_rows(
    logged_in, owner_session, tool_gateway
):
    _, conversation = logged_in
    message = add_message(owner_session, conversation.id, seq=1)
    request = ToolCall(
        "c1", "request_access", json.dumps({"resource_code": "KD-HOPDONG", "justification": WHY})
    )
    first = tool_gateway.execute_batch(
        conversation.id, message.id, [request], writes_left=3, request_id="r"
    ).results[0]

    again = tool_gateway.execute_batch(
        conversation.id, message.id, [request], writes_left=3, request_id="r"
    ).results[0]

    assert again.content == first.content
    assert len(approvals_of(owner_session)) == 1


def test_an_otp_verified_user_without_a_login_is_sent_to_log_in(owner_session, tool_gateway):
    aw = build_access_world(owner_session)
    conversation = add_conversation(owner_session, "c-otp", verified=aw.alice)

    result = ask(tool_gateway, conversation, owner_session, "KT-CHUNGTU")

    assert result.status == "needs_login"
    assert approvals_of(owner_session) == []
    assert memberships_of(owner_session, aw.alice) == []


def test_an_anonymous_user_cannot_search(owner_session, tool_gateway):
    build_access_world(owner_session)
    conversation = add_conversation(owner_session, "c-anon")

    result = call(
        tool_gateway, conversation, owner_session, "search_resources", {"query": "hop dong"}
    )

    assert result.status == "needs_login"


@pytest.mark.parametrize("extra", ["employee_code", "beneficiary", "requester"])
def test_the_model_cannot_name_who_the_access_is_for(logged_in, owner_session, tool_gateway, extra):
    aw, conversation = logged_in

    result = call(
        tool_gateway,
        conversation,
        owner_session,
        "request_access",
        {"resource_code": "CHUNG", "justification": WHY, extra: aw.bob.code},
    )

    assert result.status == "invalid_args"
    assert memberships_of(owner_session, aw.bob) == []


def test_a_blank_justification_is_invalid_args(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in

    result = ask(tool_gateway, conversation, owner_session, "CHUNG", why="")

    assert result.status == "invalid_args"


def test_a_whitespace_justification_is_a_friendly_error(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in

    result = ask(tool_gateway, conversation, owner_session, "CHUNG", why="   ")

    assert result.status == "error"
    assert result.content["data"]["code"] == "invalid_justification"


def test_list_my_access_after_a_grant(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in
    ask(tool_gateway, conversation, owner_session, "KT-CHUNGTU", seq=1)

    result = call(
        tool_gateway, conversation, owner_session, "list_my_access", {}, seq=2, call_id="c2"
    )

    assert [r["code"] for r in result.content["data"]["access"]] == ["KT-CHUNGTU"]
