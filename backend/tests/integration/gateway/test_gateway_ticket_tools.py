import json

import pytest
from batch_support import run_batch
from company_rows import add_conversation, add_message, build_world, invocations
from sqlalchemy import func, select
from ticket_rows import incident_draft, logged_in_ctx

from helpdesk.contract.tools import ToolCall
from helpdesk.core.run_context import RunContext
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.intake import INTAKE_TOOLS
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.gateway.tools.tickets import TICKET_TOOLS
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import TicketEventType, TicketStatus
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.models.org import Employee
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.conversation import trace
from helpdesk.services.desk import ticket_reply, ticket_views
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
    batch = run_batch(
        gateway, conversation.id, message.id, [request], writes_left=3, request_id="r"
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
    assert "KHÔNG được ghi" in second.content["data"]["note"]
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
    assert "note" not in first.content["data"]
    assert "KHÔNG được ghi" in second.content["data"]["note"]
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


def replies(session) -> list[str]:
    session.expire_all()
    rows = session.scalars(
        select(TicketEvent).where(TicketEvent.event_type == "requester_reply").order_by("id")
    )
    return [row.payload["text"] for row in rows]


@pytest.fixture
def chat(owner_session, tool_gateway, rc):
    """An anonymous conversation with an open ticket, and a way to call ``add_to_ticket``."""
    build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)
    trace.add_requester_message(
        owner_session, rc.clock, conversation.id, "à  Máy ở phòng 302\nnhe, goi so le 114"
    )
    message = add_message(owner_session, conversation.id)
    number = call(tool_gateway, conversation, message, "create_ticket", CREATE).content["data"][
        "ticket_number"
    ]
    calls = iter(range(2, 100))

    def add(quote: str, *, by=conversation):
        turn = next(calls)
        return call(
            tool_gateway,
            by,
            add_message(owner_session, by.id, seq=turn),
            "add_to_ticket",
            {"ticket_number": number, "quote": quote, "summary": f"Hiện trạng: {quote}"},
            f"c{turn}",
        )

    return add


def test_only_words_the_person_typed_reach_the_ticket_and_only_once(owner_session, chat):
    added = chat("máy ở phòng 302 nhe")
    repeated = chat("máy ở phòng 302 nhe")
    reworded = chat("Máy ở phòng 302, người dùng rất gấp")

    assert (added.status, repeated.status) == ("ok", "already_done")
    assert reworded.content["data"]["code"] == "not_the_users_words"
    assert replies(owner_session) == ["máy ở phòng 302 nhe"]


def test_the_new_summary_is_for_it_and_leaves_what_was_filed_alone(owner_session, chat):
    ticket = owner_session.scalars(select(Ticket)).one()
    filed = (ticket.description, ticket.agent_summary)

    chat("phòng 302")

    owner_session.expire_all()
    assert (ticket.description, ticket.agent_summary) == filed
    kind = (TicketEventType.REQUESTER_REPLY,)
    for_it = ticket_views.events_of(owner_session, ticket, kind)
    for_requester = ticket_views.events_of(owner_session, ticket, kind, for_requester=True)
    assert for_it[0]["payload"] == {"text": "phòng 302", "summary": "Hiện trạng: phòng 302"}
    assert for_requester[0]["payload"] == {"text": "phòng 302"}


def test_a_ticket_of_another_conversation_gets_the_words_without_a_summary(owner_session, chat, rc):
    ticket = owner_session.scalars(select(Ticket)).one()
    person = owner_session.scalars(select(Employee)).first()
    ticket.requester_id = person.id
    other = add_conversation(owner_session, "other", authenticated=person)
    trace.add_requester_message(owner_session, rc.clock, other.id, "phòng 302")
    owner_session.commit()

    assert chat("phòng 302", by=other).status == "ok"
    payload = owner_session.scalars(
        select(TicketEvent.payload).where(
            TicketEvent.event_type == TicketEventType.REQUESTER_REPLY.value
        )
    ).one()
    assert payload == {"text": "phòng 302"}


def test_another_conversation_reaches_neither_the_ticket_nor_lends_its_words(
    owner_session, chat, rc
):
    other = add_conversation(owner_session, "other")
    trace.add_requester_message(owner_session, rc.clock, other.id, "xin chào")
    owner_session.commit()

    result = chat("xin chào", by=other)
    borrowed = chat("xin chào")

    assert borrowed.content["data"]["code"] == "not_the_users_words"
    assert result.content["data"]["code"] == "ticket_not_found"
    assert replies(owner_session) == []


def test_an_answer_in_the_chat_sends_a_waiting_ticket_back_to_it(owner_session, chat):
    ticket = owner_session.scalars(select(Ticket)).one()
    ticket.status = TicketStatus.PENDING_USER.value
    ticket.sla_paused_since = ticket.created_at
    owner_session.commit()

    assert chat("goi so le 114").content["data"]["status"] == "in_progress"

    owner_session.expire_all()
    ticket.status = TicketStatus.CANCELLED.value
    owner_session.commit()
    assert chat("phòng 302").content["data"]["code"] == "ticket_not_open"


def test_an_anonymous_chat_shares_the_hourly_limit_of_replies(owner_session, chat, monkeypatch):
    monkeypatch.setattr(ticket_reply, "REPLIES_PER_EMPLOYEE", 1)

    assert chat("phòng 302").status == "ok"
    assert chat("goi so le 114").content["data"]["code"] == "reply_rate_limited"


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

    again = call(
        tool_gateway,
        mine,
        add_message(owner_session, mine.id, seq=2),
        "reopen_my_ticket",
        reopen_arguments(number),
        "c2",
    )
    assert again.content["data"]["code"] == "ticket_not_resolved"
    owner_session.expire_all()
    assert owner_session.scalars(select(Ticket.reopen_count)).one() == 1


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

    anonymous = add_conversation(owner_session, "anon")
    refused = call(
        tool_gateway,
        anonymous,
        add_message(owner_session, anonymous.id),
        "reopen_my_ticket",
        reopen_arguments(number),
    )
    assert refused.status == "needs_login"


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
