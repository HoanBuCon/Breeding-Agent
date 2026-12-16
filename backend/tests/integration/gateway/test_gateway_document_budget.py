"""The per-turn quota of document lookups and the LLM input the tool reports."""

from dataclasses import replace

import pytest
from company_rows import add_conversation, add_message, build_world
from gw_dummies import Runs, dummy
from sqlalchemy.orm import Session

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.registry import ToolOutcome, ToolRegistry
from helpdesk.core.run_context import RunContext
from helpdesk.policy.engine import PolicyEngine

LOOKUP = "lookup"
TOKENS_PER_LOOKUP = 700


@pytest.fixture
def setup(owner_session: Session, rc: RunContext):
    runs = Runs()
    lookup = replace(
        dummy(
            LOOKUP,
            runs,
            behaviour=lambda env, args: ToolOutcome("ok", prompt_tokens=TOKENS_PER_LOOKUP),
        ),
        retrieves_documents=True,
    )
    gateway = ToolGateway(rc, ToolRegistry([lookup, dummy("read", runs)]), PolicyEngine(rc.clock))
    build_world(owner_session)
    conv = add_conversation(owner_session)
    return gateway, conv, add_message(owner_session, conv.id), runs


def run(setup, calls, doc_calls_left):
    gateway, conv, msg, _ = setup
    return gateway.execute_batch(
        conv.id, msg.id, calls, writes_left=3, request_id="r", doc_calls_left=doc_calls_left
    )


def lookups(count: int) -> list[ToolCall]:
    return [ToolCall(f"d{i}", LOOKUP, "{}") for i in range(count)]


def test_lookups_beyond_the_remaining_quota_are_skipped(setup):
    batch = run(setup, lookups(3), doc_calls_left=2)

    assert [r.status for r in batch.results] == ["ok", "ok", "skipped"]
    assert batch.results[2].content["data"] == {"reason": "budget"}
    assert batch.doc_calls_used == 2
    assert setup[3].calls == 2


def test_an_empty_quota_skips_every_lookup_but_not_other_tools(setup):
    calls = [*lookups(1), ToolCall("r", "read", "{}")]

    batch = run(setup, calls, doc_calls_left=0)

    assert [r.status for r in batch.results] == ["skipped", "ok"]
    assert batch.doc_calls_used == 0


def test_tokens_spent_inside_the_tool_are_summed(setup):
    batch = run(setup, lookups(2), doc_calls_left=2)

    assert [r.prompt_tokens for r in batch.results] == [TOKENS_PER_LOOKUP] * 2
    assert batch.prompt_tokens == 2 * TOKENS_PER_LOOKUP
