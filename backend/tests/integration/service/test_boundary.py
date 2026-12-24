"""What a person gets through the chat service is the same whether Agent 67 runs inside Core's
process or behind the internal API (FR-SVC-10). Both forms run over two databases."""

import json
import logging
import uuid
from dataclasses import asdict

import pytest
from company_rows import add_conversation, build_world
from identity_rows import add_device, phone_otp, phone_temp_password
from knowledge_corpus import write_doc
from service_support import SERVICE_KEY, answered_from, document_ingest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from agent67.core_http import HttpCoreClient
from agent67.llm.fake import text_reply, tool_call_reply
from helpdesk.assembly import wire
from helpdesk.contract.agent_client import DocumentScope
from helpdesk.models.conversations import ToolInvocation
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account
from helpdesk.wire import client

FORMS = ["in_process", "http"]
ANSWER = "Vào cổng tự phục vụ để đặt lại [KB-001#1]."
INCIDENT = {
    "type": "incident",
    "service_code": "SV-12",
    "category": "network",
    "subcategory": "wifi",
    "subject": "Wi-Fi chập chờn",
    "description": "Mất kết nối liên tục ở tầng 3.",
    "impact": "single_blocked",
    "urgency": "high",
}
LOGGED_IN = DocumentScope(logged_in=True, department_code="KT", role="employee")


def cited(history) -> list[str]:
    return [passage.ref for message in history.messages for passage in message.citations]


@pytest.mark.parametrize("form", FORMS)
def test_a_turn_writes_once_reads_the_documents_and_keeps_its_history(
    form, open_form, two_databases, core_session, tmp_path
):
    world = build_world(core_session, locked=False)
    conversation = add_conversation(core_session, uuid.uuid4().hex, authenticated=world.alice)
    boundary = open_form(
        form,
        [
            tool_call_reply(("create_ticket", INCIDENT), id_prefix="t"),
            tool_call_reply(
                ("consult_documents", {"question": "Quên mật khẩu?", "purpose": "policy"}),
                id_prefix="d",
            ),
            text_reply(ANSWER),
        ],
        doc_qa=lambda agent_rc: answered_from(agent_rc, ANSWER, "KB-001#1"),
    )
    write_doc(tmp_path, "KB-001", "# Mật khẩu\n\n## Quên mật khẩu\n\nVào cổng tự phục vụ.\n")
    document_ingest(two_databases, tmp_path, clock=boundary.rc.clock)
    events: list[dict] = []

    result = boundary.chat.send_message(
        conversation.id, "Wi-Fi chập chờn, mà quên mật khẩu thì sao?", on_event=events.append
    )

    assert result.reply == ANSWER
    assert events == list(result.events) != []
    assert core_session.scalar(select(func.count()).select_from(Ticket)) == 1
    written = select(ToolInvocation).order_by(ToolInvocation.id)
    ticket, lookup, searched = core_session.scalars(written)
    assert [ticket.tool_name, lookup.tool_name] == ["create_ticket", "consult_documents"]
    assert (searched.parent_invocation_id, searched.arguments["query"]) == (
        lookup.id,
        "Quên mật khẩu?",
    )
    assert searched.result["data"]["retrieved"] == [{"ref": "KB-001#1"}]
    agent = boundary.agent
    assert cited(agent.history(conversation.id, LOGGED_IN, limit=20)) == ["KB-001#1"]
    # The document is internal: the database of Agent 67 hides it from an anonymous reader.
    assert cited(agent.history(conversation.id, DocumentScope(), limit=20)) == []
    assert agent.readable_documents(DocumentScope()) == frozenset()
    assert agent.readable_documents(LOGGED_IN) == {"KB-001"}
    record = agent.record_of(conversation.id)
    assert record.messages[0].role == "user"
    assert len(record.llm_calls) >= 3
    assert agent.spend_of([conversation.id]).keys() == {conversation.id}


@pytest.mark.parametrize("form", FORMS)
def test_a_password_is_reset_without_any_secret_reaching_agent_67(
    form, open_form, two_databases, core_session, caplog
):
    world = build_world(core_session, locked=True)
    device = add_device(core_session, world.alice)
    conversation = add_conversation(core_session, uuid.uuid4().hex)
    core_session.commit()
    done_reply = "Đã đặt lại mật khẩu, xem điện thoại của bạn."
    boundary = open_form(
        form,
        [
            tool_call_reply(("start_identity_verification", {"employee_code": "NV0001"})),
            tool_call_reply(("reset_password", {}), id_prefix="r"),
            text_reply(done_reply),
        ],
    )
    caplog.set_level(logging.DEBUG)

    asked = boundary.chat.send_message(conversation.id, "Tôi là NV0001, quên mật khẩu")

    assert (asked.reply, asked.ui_action) == (None, "otp_input")
    assert boundary.chat.pending_ui_action(conversation.id) == "otp_input"
    code = phone_otp(core_session, device.id)
    wrong = boundary.chat.submit_otp(conversation.id, "000000" if code != "000000" else "111111")
    assert wrong.ui_action == "otp_input"

    done = boundary.chat.submit_otp(conversation.id, code)

    assert (done.reply, done.ui_action) == (done_reply, None)
    core_session.expire_all()
    status = select(Account.status).where(Account.employee_id == world.alice.id)
    assert core_session.scalar(status) == "active"
    password = phone_temp_password(core_session, device.id)
    assert occurrences(two_databases, done_reply) > 0  # the scan can see what is there
    for secret in (code, password, SERVICE_KEY):
        assert occurrences(two_databases, secret) == 0
        assert secret not in caplog.text


@pytest.mark.parametrize("form", FORMS)
def test_asking_for_a_technician_is_recorded_in_the_history(form, open_form, core_session):
    world = build_world(core_session, locked=False)
    conversation = add_conversation(core_session, uuid.uuid4().hex, authenticated=world.alice)
    boundary = open_form(form, [])

    handoff = boundary.chat.request_human(conversation.id)

    assert handoff.ticket_number is not None
    history = boundary.agent.history(conversation.id, LOGGED_IN, limit=5)
    assert [m.content for m in history.messages] == [handoff.text]


def occurrences(databases, needle: str) -> int:
    """Rows and checkpoint blobs of the database of Agent 67 that hold ``needle``."""
    tables = text(
        "SELECT table_schema, table_name FROM information_schema.tables "
        "WHERE table_schema IN ('public', 'lg') AND table_type = 'BASE TABLE'"
    )
    found = 0
    with Session(databases.agent_owner) as session:
        for schema_name, table in session.execute(tables).all():
            rows = text(
                f'SELECT count(*) FROM "{schema_name}"."{table}" AS t '  # noqa: S608 - catalog names
                "WHERE position(:needle IN to_jsonb(t)::text) > 0"
            )
            found += session.execute(rows, {"needle": needle}).scalar_one()
        blobs = text(
            "SELECT (SELECT count(*) FROM lg.checkpoint_blobs "
            "WHERE position(convert_to(:needle, 'UTF8') IN blob) > 0) "
            "+ (SELECT count(*) FROM lg.checkpoint_writes "
            "WHERE position(convert_to(:needle, 'UTF8') IN blob) > 0)"
        )
        return found + session.execute(blobs, {"needle": needle}).scalar_one()


def test_the_tool_list_is_the_same_byte_for_byte_over_http(open_form):
    boundary = open_form("http", [])
    assert boundary.core_http is not None
    remote = HttpCoreClient(client.ServiceClient(boundary.core_http)).catalogue()
    local = wire(boundary.rc).core.catalogue()

    def encoded(tools) -> str:
        return json.dumps([asdict(tool) for tool in tools], ensure_ascii=False)

    assert encoded(remote) == encoded(local)
