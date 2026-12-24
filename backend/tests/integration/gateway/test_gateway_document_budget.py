"""The per-turn quota of document lookups and the LLM input the tool reports."""

from dataclasses import replace

import pytest
from batch_support import run_batch
from company_rows import add_conversation, add_message, build_world
from gw_dummies import Runs, dummy
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from helpdesk.contract.tools import (
    BatchResult,
    LookupNeeded,
    LookupOutcome,
    LookupSearch,
    ToolCall,
)
from helpdesk.core.run_context import RunContext
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.documents import DOCUMENT_TOOLS
from helpdesk.gateway.tools.registry import ToolOutcome, ToolRegistry
from helpdesk.models.conversations import ToolInvocation
from helpdesk.policy.engine import PolicyEngine
from helpdesk_eval.scenarios.evidence import collect_evidence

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
    return run_batch(
        gateway,
        conv.id,
        msg.id,
        calls,
        writes_left=3,
        request_id="r",
        doc_calls_left=doc_calls_left,
    )


def lookups(count: int) -> list[ToolCall]:
    return [ToolCall(f"d{i}", LOOKUP, "{}") for i in range(count)]


def test_lookups_beyond_the_remaining_quota_are_skipped(setup):
    batch = run(setup, lookups(3), doc_calls_left=2)

    assert [r.status for r in batch.results] == ["ok", "ok", "skipped"]
    assert batch.results[2].content["data"] == {"reason": "budget"}
    assert batch.doc_calls_used == 2
    assert setup[3].calls == 2

    empty = run(setup, [ToolCall("e", LOOKUP, "{}"), ToolCall("r", "read", "{}")], doc_calls_left=0)
    assert [r.status for r in empty.results] == ["skipped", "ok"]


def test_tokens_spent_inside_the_tool_are_summed(setup):
    batch = run(setup, lookups(2), doc_calls_left=2)

    assert [r.prompt_tokens for r in batch.results] == [TOKENS_PER_LOOKUP] * 2
    assert batch.prompt_tokens == 2 * TOKENS_PER_LOOKUP


def test_a_batch_that_stops_for_a_lookup_writes_once_and_totals_like_one_run(
    owner_session: Session, rc: RunContext
):
    runs = Runs()
    registry = ToolRegistry([dummy("write", runs, access="write"), *DOCUMENT_TOOLS])
    gateway = ToolGateway(rc, registry, PolicyEngine(rc.clock))
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)
    calls = [
        ToolCall("w", "write", "{}"),
        ToolCall("d", "consult_documents", '{"question": "vpn", "purpose": "policy"}'),
    ]

    def execute(lookups):
        return gateway.execute_batch(
            conv.id,
            msg.id,
            calls,
            writes_left=3,
            request_id="r",
            doc_calls_left=2,
            lookups=lookups,
        )

    def states() -> list[tuple[str, str]]:
        owner_session.expire_all()
        rows = owner_session.scalars(select(ToolInvocation).order_by(ToolInvocation.id))
        return [(row.tool_name, row.state) for row in rows]

    needed = execute({})

    assert isinstance(needed, LookupNeeded)
    assert needed.arguments == {"question": "vpn", "purpose": "policy"}
    assert states() == [("write", "done")]

    found = {"d": LookupOutcome("ok", {"retrieved": []}, prompt_tokens=TOKENS_PER_LOOKUP)}
    for batch in (execute(found), execute(found)):
        assert isinstance(batch, BatchResult)
        assert [r.status for r in batch.results] == ["ok", "ok"]
        assert (batch.writes_used, batch.doc_calls_used) == (1, 1)
        assert batch.prompt_tokens == TOKENS_PER_LOOKUP
    assert runs.calls == 1
    assert states() == [("write", "done"), ("consult_documents", "done")]


def test_each_search_of_a_lookup_is_recorded_once_under_it_and_is_not_a_call(
    owner_session: Session, owner_engine: Engine, rc: RunContext
):
    gateway = ToolGateway(rc, ToolRegistry(DOCUMENT_TOOLS), PolicyEngine(rc.clock))
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)
    calls = [ToolCall("d", "consult_documents", '{"question": "vpn", "purpose": "policy"}')]
    searches = (
        LookupSearch(0, 0, "vpn", "bm25", ("KB-001#1",)),
        LookupSearch(0, 1, "password: Abc12345xy", "bm25", ()),
    )
    found = {"d": LookupOutcome("ok", {"retrieved": []}, searches=searches)}

    def execute() -> BatchResult:
        return run_batch(
            gateway,
            conv.id,
            msg.id,
            calls,
            writes_left=3,
            request_id="r",
            doc_calls_left=2,
            lookups=found,
        )

    first, again = execute(), execute()

    lookup, *children = owner_session.scalars(select(ToolInvocation).order_by(ToolInvocation.id))
    assert [c.parent_invocation_id for c in children] == [lookup.id] * 2
    assert [c.arguments["round"] for c in children] == [0, 1]
    assert children[0].result is not None
    assert children[0].result["data"]["retrieved"] == [{"ref": "KB-001#1"}]
    assert "Abc12345xy" not in children[1].arguments["query"]
    assert first.results[0].content == again.results[0].content
    assert "KB-001" not in first.results[0].text
    evidence = collect_evidence(owner_engine, conv.id)
    assert evidence.tools_called == ("consult_documents",)
