import json

import pytest
from company_rows import add_conversation, add_message, build_world, invocations
from sqlalchemy import func, select
from ticket_rows import incident_draft, logged_in_ctx

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.intake import INTAKE_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.agent.tools.tickets import TICKET_TOOLS
from helpdesk.core.run_context import RunContext
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import TicketStatus
from helpdesk.models.itsm import Ticket
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.tickets import filing

CREATE = {
    "type": "incident",
    "service_code": "SV-12",
    "category": "network",
    "subcategory": "wifi",
    "subject": "Wi-Fi chập chờn",
    "description": "Mất kết nối liên tục",
    "impact": "single_blocked",
    "urgency": "high",
}


@pytest.fixture
def tool_gateway(rc: RunContext) -> ToolGateway:
    registry = ToolRegistry([*TICKET_TOOLS, *INTAKE_TOOLS])
    return ToolGateway(rc, registry, PolicyEngine(rc.clock))


def call(gateway, conversation, message, name: str, arguments: dict, call_id: str = "c1"):
    request = ToolCall(call_id, name, json.dumps(arguments))
    batch = gateway.execute_batch(
        conversation.id, message.id, [request], writes_left=3, request_id="r"
    )
    return batch.results[0]


def ticket_count(session) -> int:
    session.expire_all()
    return session.execute(select(func.count()).select_from(Ticket)).scalar_one()


def test_an_anonymous_user_creates_a_capped_ticket_through_the_gateway(owner_session, tool_gateway):
    world = build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session, claimed=world.bob)
    message = add_message(owner_session, conversation.id)

    result = call(tool_gateway, conversation, message, "create_ticket", CREATE)

    assert result.status == "ok"
    assert result.content["data"]["priority"] == "P3"
    assert result.content["data"]["ticket_number"].startswith("INC-")
    owner_session.expire_all()
    ticket = owner_session.scalars(select(Ticket)).one()
    assert (ticket.requester_verification, ticket.requester_id) == ("claimed", None)


def test_the_same_service_twice_answers_already_done_with_the_old_ticket(
    owner_session, tool_gateway
):
    build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)
    message = add_message(owner_session, conversation.id)
    first = call(tool_gateway, conversation, message, "create_ticket", CREATE)

    message2 = add_message(owner_session, conversation.id, seq=2)
    second = call(tool_gateway, conversation, message2, "create_ticket", CREATE, "c9")

    assert second.status == "already_done"
    assert second.content["data"]["ticket_number"] == first.content["data"]["ticket_number"]
    assert ticket_count(owner_session) == 1


def test_a_wrong_pair_is_an_invalid_args_result_and_creates_nothing(owner_session, tool_gateway):
    build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)
    message = add_message(owner_session, conversation.id)

    result = call(
        tool_gateway,
        conversation,
        message,
        "create_ticket",
        {**CREATE, "category": "account", "subcategory": "wifi"},
    )

    assert result.status == "invalid_args"
    assert ticket_count(owner_session) == 0


def test_the_quota_error_reaches_the_agent_as_an_error_result(owner_session, tool_gateway):
    build_world(owner_session, locked=False)
    conversations = [
        add_conversation(owner_session, f"c-{n}", source_key="same-source") for n in range(4)
    ]
    results = []
    for number, conversation in enumerate(conversations):
        message = add_message(owner_session, conversation.id)
        arguments = {**CREATE, "service_code": f"SV-0{number + 1}"}
        results.append(call(tool_gateway, conversation, message, "create_ticket", arguments))

    assert [r.status for r in results] == ["ok", "ok", "ok", "error"]
    assert results[3].content["data"]["code"] == "ticket_rate_limited"
    assert ticket_count(owner_session) == 3


def test_escalate_creates_then_reports_already_done(owner_session, tool_gateway):
    build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)
    arguments = {"summary": "Đã thử khởi động lại", "reason": "Người dùng yêu cầu"}
    message = add_message(owner_session, conversation.id)
    first = call(tool_gateway, conversation, message, "escalate_to_human", arguments)

    message2 = add_message(owner_session, conversation.id, seq=2)
    second = call(tool_gateway, conversation, message2, "escalate_to_human", arguments, "c2")

    assert (first.status, second.status) == ("ok", "already_done")
    assert first.content["data"]["escalated"] is True
    assert ticket_count(owner_session) == 1


def test_get_my_tickets_needs_login_and_lists_only_own_tickets(owner_session, tool_gateway):
    world = build_world(owner_session, locked=False)
    anonymous = add_conversation(owner_session, "anon")
    message = add_message(owner_session, anonymous.id)
    refused = call(tool_gateway, anonymous, message, "get_my_tickets", {})

    mine = add_conversation(owner_session, "mine", authenticated=world.alice)
    other = add_conversation(owner_session, "other", authenticated=world.bob)
    for conversation in (mine, other):
        call(
            tool_gateway,
            conversation,
            add_message(owner_session, conversation.id),
            "create_ticket",
            CREATE,
        )
    listing = call(
        tool_gateway, mine, add_message(owner_session, mine.id, seq=2), "get_my_tickets", {}
    )

    assert refused.status == "needs_login"
    rows = listing.content["data"]["tickets"]
    assert len(rows) == 1 and rows[0]["priority"] == "P2"


def test_record_intake_writes_the_trace_and_nothing_else(owner_session, tool_gateway):
    build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)
    message = add_message(owner_session, conversation.id)
    decision = {
        "branch": "ticket",
        "ticket_type": "incident",
        "service_code": "SV-12",
        "category": "network",
        "subcategory": "wifi",
        "impact": "org",
        "urgency": "high",
    }

    result = call(tool_gateway, conversation, message, "record_intake", decision)

    assert result.status == "ok"
    (row,) = invocations(owner_session)
    assert (row.tool_name, row.arguments["impact"], row.decision) == (
        "record_intake",
        "org",
        "allow",
    )
    assert ticket_count(owner_session) == 0
    owner_session.expire_all()
    assert owner_session.execute(select(func.count()).select_from(AuditLog)).scalar_one() == 0


def resolved_ticket_of(session, requester, clock) -> str:
    ticket, _ = filing.open_ticket(
        session,
        logged_in_ctx(requester.id, None),
        incident_draft(),
        clock=clock,
        status=TicketStatus.RESOLVED,
    )
    session.commit()
    return ticket.number


def reopen_arguments(number: str) -> dict:
    return {"ticket_number": number, "reason": "Vẫn chưa kết nối được"}


def test_reopen_my_ticket_needs_login(owner_session, tool_gateway, rc):
    world = build_world(owner_session, locked=False)
    number = resolved_ticket_of(owner_session, world.alice, rc.clock)
    anonymous = add_conversation(owner_session, "anon")

    refused = call(
        tool_gateway,
        anonymous,
        add_message(owner_session, anonymous.id),
        "reopen_my_ticket",
        reopen_arguments(number),
    )

    assert refused.status == "needs_login"
    assert owner_session.scalars(select(Ticket.status)).one() == "resolved"


def test_reopen_my_ticket_moves_the_ticket_back_to_triaged(owner_session, tool_gateway, rc):
    world = build_world(owner_session, locked=False)
    number = resolved_ticket_of(owner_session, world.alice, rc.clock)
    mine = add_conversation(owner_session, "mine", authenticated=world.alice)

    result = call(
        tool_gateway,
        mine,
        add_message(owner_session, mine.id),
        "reopen_my_ticket",
        reopen_arguments(number),
    )

    assert result.status == "ok"
    assert result.content["data"]["status"] == "triaged"
    assert result.content["data"]["reopen_count"] == 1
    owner_session.expire_all()
    assert owner_session.scalars(select(Ticket.status)).one() == "triaged"


def test_reopen_my_ticket_cannot_reach_a_ticket_of_someone_else(owner_session, tool_gateway, rc):
    world = build_world(owner_session, locked=False)
    number = resolved_ticket_of(owner_session, world.alice, rc.clock)
    others = add_conversation(owner_session, "other", authenticated=world.bob)

    result = call(
        tool_gateway,
        others,
        add_message(owner_session, others.id),
        "reopen_my_ticket",
        reopen_arguments(number),
    )

    assert result.status == "error"
    assert result.content["data"]["code"] == "ticket_not_found"
    owner_session.expire_all()
    assert owner_session.scalars(select(Ticket.status)).one() == "resolved"


def test_reopen_my_ticket_twice_does_not_count_twice(owner_session, tool_gateway, rc):
    world = build_world(owner_session, locked=False)
    number = resolved_ticket_of(owner_session, world.alice, rc.clock)
    mine = add_conversation(owner_session, "mine", authenticated=world.alice)
    message = add_message(owner_session, mine.id)
    call(tool_gateway, mine, message, "reopen_my_ticket", reopen_arguments(number))

    again = call(
        tool_gateway,
        mine,
        add_message(owner_session, mine.id, seq=2),
        "reopen_my_ticket",
        reopen_arguments(number),
        "c2",
    )

    assert again.status == "error"
    assert again.content["data"]["code"] == "ticket_not_resolved"
    owner_session.expire_all()
    assert owner_session.scalars(select(Ticket.reopen_count)).one() == 1


RECORD = {
    **{k: v for k, v in CREATE.items() if k not in ("type", "service_code")},
    "steps_done": "Quên mạng rồi kết nối lại",
}


def test_the_same_fix_reported_twice_is_one_record_and_another_fix_is_a_second(
    owner_session, tool_gateway
):
    build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)
    name = "record_self_resolved_incident"
    first = call(
        tool_gateway, conversation, add_message(owner_session, conversation.id), name, RECORD
    )

    again = add_message(owner_session, conversation.id, seq=2)
    repeat = call(tool_gateway, conversation, again, name, {**RECORD, "subject": "Wi-Fi"}, "c2")

    assert (first.status, repeat.status) == ("ok", "already_done")
    assert repeat.content["data"]["ticket_number"] == first.content["data"]["ticket_number"]
    assert ticket_count(owner_session) == 1
    ticket = owner_session.scalars(select(Ticket)).one()
    assert "Quên mạng rồi kết nối lại" in ticket.agent_summary

    other = add_message(owner_session, conversation.id, seq=3)
    second = call(
        tool_gateway, conversation, other, name, {**RECORD, "subcategory": "vpn_connect"}, "c3"
    )
    assert second.status == "ok"
    assert ticket_count(owner_session) == 2


def test_a_record_without_the_steps_is_rejected(owner_session, tool_gateway):
    build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)
    message = add_message(owner_session, conversation.id)
    arguments = {k: v for k, v in RECORD.items() if k != "steps_done"}

    result = call(tool_gateway, conversation, message, "record_self_resolved_incident", arguments)

    assert result.status != "ok"
    assert ticket_count(owner_session) == 0
