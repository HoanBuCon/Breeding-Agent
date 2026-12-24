"""What only the two-service form can do wrong: a caller without the service key, a token of a
turn that is over, an Agent 67 that dies or answers nonsense, a second turn while one runs, and
data that does not belong together (SERVICE_SPLIT section 5)."""

import threading
import uuid

import httpx
import pytest
from company_rows import add_conversation, build_world
from service_support import http_client
from sqlalchemy import func, select, update

from agent67.llm.fake import text_reply, tool_call_reply
from agent67.models.data_mark import DataMark
from helpdesk.chat.agent_http import HttpAgentClient
from helpdesk.contract.agent_client import DocumentScope, Turn
from helpdesk.contract.errors import ServiceUnavailableError, TurnRejectedError
from helpdesk.core.db import LockTimeoutError
from helpdesk.models.conversations import RequesterMessage
from helpdesk.models.itsm import Ticket
from helpdesk.wire import client, protocol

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


@pytest.fixture
def conversation(core_session):
    world = build_world(core_session, locked=False)
    return add_conversation(core_session, uuid.uuid4().hex, authenticated=world.alice)


def paths_of(app) -> list[tuple[str, str]]:
    """Every operation of an internal application, with something for its path parameters."""
    return [
        (method.upper(), path.replace("{conversation_id}", "1"))
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    ]


@pytest.mark.parametrize("key", [None, "wrong-key-wrong-key-wrong-key-12"])
def test_both_sides_refuse_every_call_without_the_service_key(key, open_form):
    boundary = open_form("http", [])
    assert boundary.core_http is not None
    assert boundary.agent_http is not None
    core_internal = next(
        route.app for route in boundary.core_http.app.routes if route.path == protocol.MOUNT_PATH
    )
    sides = [
        (boundary.core_http.app, protocol.MOUNT_PATH, paths_of(core_internal)),
        (boundary.agent_http.app, "", paths_of(boundary.agent_http.app)),
    ]
    health = protocol.PREFIX + protocol.AgentPath.HEALTH

    for app, mount, operations in sides:
        stranger = http_client(app, key)
        for method, path in operations:
            answer = stranger.request(method, mount + path, json={})
            if path == health:
                assert (answer.status_code, answer.json()) == (200, {"status": "ok"})
            else:
                assert (answer.status_code, answer.json()) == (401, {"detail": "unauthorized"})


def test_the_token_of_a_turn_that_is_over_is_refused(open_form, conversation):
    boundary = open_form("http", [text_reply("Chào bạn.")])
    turns: list[Turn] = []
    send = boundary.agent.send_message

    def remember(turn, text, **options):
        turns.append(turn)
        return send(turn, text, **options)

    boundary.chat.agent.send_message = remember
    boundary.chat.send_message(conversation.id, "xin chào")
    assert boundary.core_http is not None
    core = client.ServiceClient(boundary.core_http)

    for token in (turns[0].token, turns[0].token[:-2] + "xx"):
        with pytest.raises(TurnRejectedError):
            core.tell(protocol.CorePath.ACKNOWLEDGE, protocol.Acknowledge(token, []))


def test_a_turn_that_dies_after_writing_is_finished_by_the_next_message_without_writing_again(
    open_form, conversation, core_session
):
    def crash(_messages, _tools):
        raise RuntimeError("the service goes down")

    boundary = open_form(
        "http",
        [tool_call_reply(("create_ticket", INCIDENT)), crash, text_reply("Mình đã ghi nhận.")],
    )

    with pytest.raises(ServiceUnavailableError):
        boundary.chat.send_message(conversation.id, "Wi-Fi chập chờn")
    result = boundary.chat.send_message(conversation.id, "bạn còn đó không?")

    assert result.reply == "Mình đã ghi nhận."
    assert core_session.scalar(select(func.count()).select_from(Ticket)) == 1


def test_a_second_turn_of_a_conversation_is_refused_while_one_runs(
    open_form, conversation, monkeypatch
):
    monkeypatch.setattr(protocol, "HEARTBEAT_SECONDS", 0.02)
    running, release = threading.Event(), threading.Event()

    def slow(_messages, _tools):
        running.set()
        assert release.wait(10)
        return text_reply("Xong.")

    boundary = open_form("http", [slow])
    replies: list[str | None] = []
    first = threading.Thread(
        target=lambda: replies.append(boundary.chat.send_message(conversation.id, "một").reply)
    )
    first.start()
    try:
        assert running.wait(10)
        other = Turn("unused", conversation.id, conversation.public_id, DocumentScope())
        with pytest.raises(LockTimeoutError) as refused:
            boundary.agent.send_message(other, "hai", code_is_live=False, on_event=print)
        with pytest.raises(LockTimeoutError):
            boundary.agent.awaits_code(conversation.public_id)
    finally:
        release.set()
        first.join(10)

    assert refused.value.code == "conversation_busy"
    assert replies == ["Xong."]
    assert boundary.model.remaining == 0


def _refused_connection(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


def _server_error(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(500, text="secret trace")


def _other_shape(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"unexpected": True})


def _cut_off(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=b'{"type":"heartbeat"}\n')


@pytest.mark.parametrize("broken", [_refused_connection, _server_error, _other_shape, _cut_off])
def test_an_agent_that_cannot_be_understood_is_reported_as_unavailable(broken):
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(protocol.AgentPath.HANDSHAKE):
            return httpx.Response(200, json={"data_code": "same"})
        return broken(request)

    http = httpx.Client(transport=httpx.MockTransport(answer), base_url="http://agent67")
    agent = HttpAgentClient(client.ServiceClient(http), lambda: "same")
    turn = Turn("token", 1, "thread", DocumentScope())

    with pytest.raises(ServiceUnavailableError):
        agent.send_message(turn, "xin chào", code_is_live=False, on_event=print)


def test_trying_again_while_the_agent_is_down_keeps_the_message_once(
    open_form, conversation, core_session
):
    boundary = open_form("http", [])
    http = httpx.Client(
        transport=httpx.MockTransport(_refused_connection), base_url="http://agent67"
    )
    boundary.chat.agent = HttpAgentClient(client.ServiceClient(http), lambda: "same")

    for _ in range(3):
        with pytest.raises(ServiceUnavailableError):
            boundary.chat.send_message(conversation.id, "xin chào")

    assert core_session.scalar(select(func.count()).select_from(RequesterMessage)) == 1


def test_an_answer_with_unusual_line_breaks_arrives_whole(open_form, conversation):
    answer = "Bước một\u2028Bước hai\x85Bước ba"
    boundary = open_form("http", [text_reply(answer)])

    assert boundary.chat.send_message(conversation.id, "xin chào").reply == answer


def test_an_agent_with_the_data_of_another_database_is_not_used(
    open_form, conversation, two_databases
):
    boundary = open_form("http", [])
    with two_databases.agent_owner.begin() as connection:
        built = connection.scalar(select(DataMark.code))
        connection.execute(update(DataMark).values(code="another-database"))
    try:
        with pytest.raises(ServiceUnavailableError):
            boundary.chat.send_message(conversation.id, "xin chào")
    finally:
        with two_databases.agent_owner.begin() as connection:
            connection.execute(update(DataMark).values(code=built))

    assert boundary.model.calls == []
