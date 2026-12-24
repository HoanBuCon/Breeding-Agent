"""An empty LLM_API_KEY: the agent still starts, and a turn ends like an unreachable LLM."""

import logging
from dataclasses import replace

import openai
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from agent67.bootstrap import open_configured_agent
from agent67.checkpoint import setup_checkpoint_tables
from agent67.models.history import LlmCall
from agent67.runtime import APOLOGY
from helpdesk.assembly import wire
from helpdesk.models.itsm import Ticket

pytestmark = pytest.mark.db


def test_without_a_key_a_turn_is_handed_to_a_technician_without_a_call(
    rc, settings, conversation, owner_session, monkeypatch, caplog
):
    def no_client(**_: object) -> None:
        raise AssertionError("an API client must not be built without a key")

    monkeypatch.setattr(openai, "OpenAI", no_client)
    keyless = rc.settings.model_copy(
        update={
            "llm_api_key": SecretStr("  "),
            "llm_model": settings.llm_model,  # a priced model, so the budget check passes
            "llm_daily_budget_usd": 100.0,
        }
    )
    rc = replace(rc, settings=keyless)

    setup_checkpoint_tables(settings, settings.db_name)
    wiring = wire(rc)
    with caplog.at_level(logging.WARNING), open_configured_agent(rc, wiring.core) as agent:
        runtime = wiring.chat(agent)
        first = runtime.send_message(conversation.id, "máy in không in được")
        runtime.send_message(conversation.id, "vẫn chưa được")

    assert first.reply is not None
    assert first.reply.startswith(APOLOGY)
    owner_session.expire_all()
    assert len(list(owner_session.scalars(select(Ticket)))) == 1
    # One failed attempt per turn: a retryable error would leave three rows and wait in between.
    assert len(list(owner_session.scalars(select(LlmCall)))) == 2
    assert caplog.text.count("LLM_API_KEY is empty") == 1
