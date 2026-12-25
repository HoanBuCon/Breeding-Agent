import json

import pytest
from access_rows import approvals_of, build_access_world, memberships_of
from batch_support import run_batch
from company_rows import add_conversation, add_message
from sqlalchemy import select

from helpdesk.contract.tools import ToolCall
from helpdesk.core.run_context import RunContext
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.access import ACCESS_TOOLS
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.models.conversations import ToolInvocation
from helpdesk.models.itsm import Ticket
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
    batch = run_batch(
        gateway, conversation.id, message.id, [request], writes_left=3, request_id="r"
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


def test_a_normal_resource_of_my_department_is_granted(logged_in, owner_session, tool_gateway):
    aw, conversation = logged_in

    result = ask(tool_gateway, conversation, owner_session, "KT-CHUNGTU")

    assert result.status == "ok"
    assert result.content["data"]["result"] == "granted"
    assert result.content["policy"]["rule_ids"] == ["BR-07", "BR-13"]
    assert len(memberships_of(owner_session, aw.alice)) == 1

    listed = call(
        tool_gateway, conversation, owner_session, "list_my_access", {}, seq=2, call_id="c2"
    )
    assert [r["code"] for r in listed.content["data"]["access"]] == ["KT-CHUNGTU"]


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

    assert not [key for key in data if key == "id" or key.endswith("_id")]


def test_the_approver_reads_the_summary_of_the_agent(logged_in, owner_session, tool_gateway):
    _, conversation = logged_in
    summary = "Người dùng tự khai đã được trưởng phòng đồng ý miệng."

    call(
        tool_gateway,
        conversation,
        owner_session,
        "request_access",
        {"resource_code": "KD-HOPDONG", "justification": WHY, "summary": summary},
    )

    (approval,) = approvals_of(owner_session)
    ticket = owner_session.get_one(Ticket, approval.ticket_id)
    assert ticket.agent_summary == summary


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


def test_an_otp_verified_user_without_a_login_is_sent_to_log_in(owner_session, tool_gateway):
    aw = build_access_world(owner_session)
    conversation = add_conversation(owner_session, "c-otp", verified=aw.alice)

    result = ask(tool_gateway, conversation, owner_session, "KT-CHUNGTU")

    assert result.status == "needs_login"
    assert approvals_of(owner_session) == []
    assert memberships_of(owner_session, aw.alice) == []

    anonymous = add_conversation(owner_session, "c-anon")
    found = call(tool_gateway, anonymous, owner_session, "search_resources", {"query": "hop dong"})
    assert found.status == "needs_login"


def test_the_model_cannot_name_who_the_access_is_for(logged_in, owner_session, tool_gateway):
    aw, conversation = logged_in

    result = call(
        tool_gateway,
        conversation,
        owner_session,
        "request_access",
        {"resource_code": "CHUNG", "justification": WHY, "beneficiary": aw.bob.code},
    )

    assert result.status == "invalid_args"
    assert memberships_of(owner_session, aw.bob) == []
