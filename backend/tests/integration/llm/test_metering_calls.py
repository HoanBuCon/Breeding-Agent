from datetime import UTC, datetime, timedelta

import pytest
from company_rows import add_conversation, build_world, run_context
from sqlalchemy import select

from helpdesk.agent.llm.fake import FAKE_MODEL, FakeProvider, text_reply
from helpdesk.agent.llm.metering import LLMBudgetError, MeteredProvider
from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import ChatMessage, LLMError, Usage
from helpdesk.core.clock import FrozenClock
from helpdesk.models.conversations import LlmCall
from helpdesk.models.enums import LlmPurpose
from helpdesk.services.conversation import trace

PRICES = PriceTable.from_dict(
    {FAKE_MODEL: {"input_hit": 0, "input_miss": 1.0, "output": 2.0, "effective_date": "2026-12-01"}}
)
USAGE = Usage(prompt_tokens=1000, completion_tokens=500, cache_miss_tokens=1000)
EXPECTED_COST = (1000 * 1.0 + 500 * 2.0) / 1_000_000
HELLO = [ChatMessage("user", "xin chào")]


@pytest.fixture
def conversation(owner_session):
    build_world(owner_session)
    return add_conversation(owner_session)


def metered(inner, rc, *, budget=1.0, prices=PRICES, model=FAKE_MODEL):
    return MeteredProvider(
        inner,
        session_factory=rc.session_factory,
        clock=rc.clock,
        prices=prices,
        model=model,
        thinking=False,
        daily_budget_usd=budget,
    )


@pytest.fixture
def rc(settings, app_engine, frozen_clock, seeded_rng):
    return run_context(settings, app_engine, frozen_clock, seeded_rng)


def stored_calls(owner_session) -> list[LlmCall]:
    owner_session.expire_all()
    return list(owner_session.scalars(select(LlmCall).order_by(LlmCall.id)))


def test_a_successful_call_is_recorded_with_its_tags_and_cost(conversation, rc, owner_session):
    inner = FakeProvider([text_reply("chào bạn", usage=USAGE)])
    provider = metered(inner, rc).bind(
        purpose=LlmPurpose.AGENT, conversation_id=conversation.id, graph_node="agent"
    )

    result = provider.complete(HELLO)

    (row,) = stored_calls(owner_session)
    assert result.message.content == "chào bạn"
    assert (row.purpose, row.graph_node, row.conversation_id) == ("agent", "agent", conversation.id)
    assert (row.prompt_tokens, row.completion_tokens, row.model) == (1000, 500, FAKE_MODEL)
    assert row.cost_usd == pytest.approx(EXPECTED_COST)
    assert row.error is None


def test_a_failed_call_is_recorded_and_the_error_still_surfaces(conversation, rc, owner_session):
    inner = FakeProvider([LLMError("HTTP 503", retryable=True, status_code=503)])
    provider = metered(inner, rc).bind(
        purpose=LlmPurpose.AGENT, conversation_id=conversation.id, graph_node="agent"
    )

    with pytest.raises(LLMError) as raised:
        provider.complete(HELLO)

    (row,) = stored_calls(owner_session)
    assert raised.value.retryable is True
    assert row.error == "LLMError status=503 retryable=True"
    assert row.cost_usd is None


def test_a_budget_already_spent_refuses_before_calling_the_model(conversation, rc, owner_session):
    inner = FakeProvider([text_reply("a", usage=USAGE), text_reply("b", usage=USAGE)])
    provider = metered(inner, rc, budget=EXPECTED_COST).bind(
        purpose=LlmPurpose.AGENT, conversation_id=conversation.id, graph_node="agent"
    )
    provider.complete(HELLO)

    with pytest.raises(LLMBudgetError) as raised:
        provider.complete(HELLO)

    assert raised.value.reason == "daily_budget"
    assert raised.value.retryable is False
    assert len(inner.calls) == 1
    assert len(stored_calls(owner_session)) == 1


def test_a_budget_of_zero_allows_no_call(conversation, rc):
    inner = FakeProvider([text_reply("a")])
    provider = metered(inner, rc, budget=0).bind(
        purpose=LlmPurpose.AGENT, conversation_id=conversation.id, graph_node="agent"
    )

    with pytest.raises(LLMBudgetError):
        provider.complete(HELLO)

    assert inner.calls == []


def test_a_model_without_a_price_is_refused_not_treated_as_free(conversation, rc):
    inner = FakeProvider([text_reply("a")])
    provider = metered(inner, rc, prices=PriceTable()).bind(
        purpose=LlmPurpose.AGENT, conversation_id=conversation.id, graph_node="agent"
    )

    with pytest.raises(LLMBudgetError) as raised:
        provider.complete(HELLO)

    assert raised.value.reason == "unpriced_model"
    assert inner.calls == []


def test_the_budget_day_is_the_vietnamese_day(conversation, owner_session, rc):
    midnight_vn = datetime(2026, 1, 4, 17, 0, tzinfo=UTC)  # 00:00 on 2026-01-05 in UTC+7

    def spend(at: datetime, cost: float) -> None:
        trace.record_llm_call(
            owner_session,
            FrozenClock(at),
            conversation_id=conversation.id,
            purpose=LlmPurpose.AGENT,
            graph_node="agent",
            model=FAKE_MODEL,
            thinking=False,
            cost_usd=cost,
            latency_ms=1,
        )

    spend(midnight_vn - timedelta(minutes=1), 5.0)
    spend(midnight_vn, 0.25)
    spend(midnight_vn + timedelta(hours=23), 0.5)
    owner_session.commit()

    with rc.session_factory() as session:
        assert trace.llm_cost_today_usd(session, rc.clock) == pytest.approx(0.75)
