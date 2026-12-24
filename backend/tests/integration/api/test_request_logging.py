"""NFR-OBS-01: a log line can be tied to its request and its conversation."""

import json
import logging
from collections.abc import Iterator

import pytest
from api_support import build_harness
from sqlalchemy import select

from agent67.llm.fake import text_reply
from agent67.llm.provider import LLMError
from helpdesk.core.logging import JsonFormatter
from helpdesk.models.conversations import Conversation

pytestmark = pytest.mark.db


class _Lines(logging.Handler):
    """Formats when the record is written, as the real handler does: the ids are read then."""

    def __init__(self) -> None:
        super().__init__()
        self.setFormatter(JsonFormatter())
        self.entries: list[dict[str, object]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.entries.append(json.loads(self.format(record)))

    def of(self, message: str) -> list[dict[str, object]]:
        return [entry for entry in self.entries if str(entry["message"]).startswith(message)]


@pytest.fixture
def lines() -> Iterator[_Lines]:
    handler = _Lines()
    loggers = [logging.getLogger("helpdesk"), logging.getLogger("agent67")]
    levels = [logger.level for logger in loggers]
    for logger in loggers:
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    yield handler
    for logger, level in zip(loggers, levels, strict=True):
        logger.setLevel(level)
        logger.removeHandler(handler)


def test_a_line_written_during_a_turn_carries_both_ids(rc, world, owner_session, lines):
    def reply(messages, tools):
        logging.getLogger("helpdesk.test").info("inside the model call")
        return text_reply("Chào bạn.")

    browser = build_harness(rc, [reply]).browser()
    public_id = browser.post("/conversations").json()["public_id"]

    response = browser.post(f"/conversations/{public_id}/messages", {"text": "chào"})

    assert response.status_code == 200, response.text
    conversation_id = owner_session.scalars(
        select(Conversation.id).where(Conversation.public_id == public_id)
    ).one()
    (inside,) = lines.of("inside the model call")
    assert inside["request_id"] == response.headers["x-request-id"]
    assert inside["conversation_id"] == str(conversation_id)
    assert lines.of("request")[-1]["conversation_id"] is None


def test_a_turn_the_model_fails_leaves_a_line_without_the_error_text(rc, world, lines):
    browser = build_harness(rc, [LLMError("refused: chào", retryable=False)]).browser()
    public_id = browser.post("/conversations").json()["public_id"]

    response = browser.post(f"/conversations/{public_id}/messages", {"text": "chào"})

    (line,) = lines.of("turn given up")
    assert line["error"] == "LLMError"
    assert line["request_id"] == response.headers["x-request-id"]
    assert line["conversation_id"] is not None
    assert "refused" not in json.dumps(lines.entries)


def test_every_request_is_logged_by_route_without_its_path_or_query(api, lines):
    response = api.browser().get("/phone/secret-token?q=private")
    api.browser().get("/no-such-page/secret-token")

    known, unknown = lines.of("request")
    assert (known["method"], known["route"], known["status"]) == (
        "GET",
        "/phone/{token}",
        response.status_code,
    )
    assert known["request_id"] == response.headers["x-request-id"]
    assert unknown["status"] == 404
    assert "secret-token" not in json.dumps(lines.entries)
    assert "private" not in json.dumps(lines.entries)


def test_an_unexpected_error_is_logged_with_the_id_the_browser_gets(api, lines):
    def explode(token: str) -> None:
        raise RuntimeError("boom")

    api.app.add_api_route("/api/boom/{token}", explode)

    response = api.browser().get("/boom/secret-token")

    assert response.status_code == 500
    (error,) = lines.of("unhandled RuntimeError")
    assert error["message"] == "unhandled RuntimeError on GET /api/boom/{token}"
    assert error["request_id"] == response.headers["x-request-id"]
    assert lines.of("request")[-1]["status"] == 500
