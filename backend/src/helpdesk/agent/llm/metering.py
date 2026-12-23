"""Cost metering around a ``ChatProvider`` (NFR-COST-01, ADR-004, ADR-017 item 10).

Every call is written to ``llm_calls`` in a transaction of its own, so the row survives whatever
the caller rolls back, and failed calls are recorded too.

The daily budget is checked BEFORE a call against the cost already recorded for the current day
in Vietnam time. It is therefore a soft ceiling: one call can overshoot it, and calls running in
parallel (other conversations) can each pass the check and together overshoot by their number.
A budget of 0 allows no call at all. A model without a configured price is refused (fail
closed): letting it through would make every call look free to the check.
"""

import time
from collections.abc import Callable, Sequence
from typing import Literal

from sqlalchemy.orm import Session

from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import (
    ChatMessage,
    ChatOptions,
    ChatProvider,
    ChatResult,
    LLMError,
    ToolSchema,
    Usage,
)
from helpdesk.core.clock import Clock
from helpdesk.models.enums import LlmPurpose
from helpdesk.services.conversation import trace

BudgetReason = Literal["daily_budget", "unpriced_model"]


class LLMBudgetError(LLMError):
    """The call was not made because of cost rules. Never retryable: trying again cannot help."""

    def __init__(self, message: str, *, reason: BudgetReason) -> None:
        super().__init__(message, retryable=False)
        self.reason = reason


class MeteredProvider:
    def __init__(
        self,
        inner: ChatProvider,
        *,
        session_factory: Callable[[], Session],
        clock: Clock,
        prices: PriceTable,
        model: str,
        thinking: bool,
        daily_budget_usd: float,
    ) -> None:
        """``model`` is the configured model: it is what the price check looks up before a call."""
        self._inner = inner
        self._session_factory = session_factory
        self._clock = clock
        self._prices = prices
        self._model = model
        self._thinking = thinking
        self._daily_budget_usd = daily_budget_usd

    def bind(
        self, *, purpose: LlmPurpose, conversation_id: int | None, graph_node: str | None
    ) -> "BoundProvider":
        return BoundProvider(self, purpose, conversation_id, graph_node)

    def complete(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSchema],
        options: ChatOptions | None,
        *,
        purpose: LlmPurpose,
        conversation_id: int | None,
        graph_node: str | None,
    ) -> ChatResult:
        self._refuse_if_not_allowed()
        started = time.perf_counter()
        try:
            result = self._inner.complete(messages, tools, options)
        except Exception as exc:
            self._record(
                purpose,
                conversation_id,
                graph_node,
                model=self._model,
                latency_ms=_elapsed_ms(started),
                error=_error_summary(exc),
            )
            raise
        self._record(
            purpose,
            conversation_id,
            graph_node,
            model=result.model,
            usage=result.usage,
            cost_usd=self._cost(result),
            latency_ms=result.latency_ms or _elapsed_ms(started),
            finish_reason=result.finish_reason,
        )
        return result

    def _refuse_if_not_allowed(self) -> None:
        if self._prices.price_for(self._model) is None:
            raise LLMBudgetError(
                f"model {self._model!r} has no configured price", reason="unpriced_model"
            )
        with self._session_factory() as session:
            spent = trace.llm_cost_today_usd(session, self._clock)
        if spent >= self._daily_budget_usd:
            raise LLMBudgetError("daily LLM budget is used up", reason="daily_budget")

    def _cost(self, result: ChatResult) -> float | None:
        # The API may report a dated alias of the configured model; its price is the same.
        cost = self._prices.cost_usd(result.model, result.usage)
        return cost if cost is not None else self._prices.cost_usd(self._model, result.usage)

    def _record(
        self,
        purpose: LlmPurpose,
        conversation_id: int | None,
        graph_node: str | None,
        *,
        model: str,
        latency_ms: int,
        usage: Usage | None = None,
        cost_usd: float | None = None,
        finish_reason: str | None = None,
        error: str | None = None,
    ) -> None:
        usage = usage or Usage()
        with self._session_factory() as session:
            trace.record_llm_call(
                session,
                self._clock,
                conversation_id=conversation_id,
                purpose=purpose,
                graph_node=graph_node,
                model=model,
                thinking=self._thinking,
                prompt_tokens=usage.prompt_tokens,
                cache_hit_tokens=usage.cache_hit_tokens,
                cache_miss_tokens=usage.cache_miss_tokens,
                completion_tokens=usage.completion_tokens,
                cost_usd=cost_usd,
                latency_ms=latency_ms,
                finish_reason=finish_reason,
                error=error,
            )
            session.commit()


class BoundProvider:
    """A ``ChatProvider`` whose calls carry the tags of one graph node."""

    def __init__(
        self,
        owner: MeteredProvider,
        purpose: LlmPurpose,
        conversation_id: int | None,
        graph_node: str | None,
    ) -> None:
        self._owner = owner
        self._purpose = purpose
        self._conversation_id = conversation_id
        self._graph_node = graph_node

    def for_conversation(self, conversation_id: int | None) -> "BoundProvider":
        """The same tags on behalf of one conversation. A new object, so that turns running at
        the same time never share the tag."""
        return BoundProvider(self._owner, self._purpose, conversation_id, self._graph_node)

    def complete(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSchema] = (),
        options: ChatOptions | None = None,
    ) -> ChatResult:
        return self._owner.complete(
            messages,
            tools,
            options,
            purpose=self._purpose,
            conversation_id=self._conversation_id,
            graph_node=self._graph_node,
        )


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _error_summary(exc: Exception) -> str:
    """Class and status only: exception text may quote request content."""
    if isinstance(exc, LLMError):
        return f"LLMError status={exc.status_code} retryable={exc.retryable}"
    return type(exc).__name__
