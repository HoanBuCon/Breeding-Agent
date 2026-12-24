"""The message history and the model calls (ERD 2.6). Callers own the transaction.

Writers of messages run under Core's conversation lock (ADR-017 item 4), which is what keeps
``seq`` gap-free; the UNIQUE (conversation_id, seq) constraint turns a violation into an error.
"""

from collections.abc import Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agent67.models.enums import LlmPurpose
from agent67.models.history import LlmCall, Message
from helpdesk.contract.agent_client import (
    ConversationRecord,
    LlmSpend,
    TracedLlmCall,
    TracedMessage,
)
from helpdesk.contract.enums import MessageRole
from helpdesk.core.clock import VIETNAM_TIME, Clock

_SHOWN_ROLES = (MessageRole.USER.value, MessageRole.ASSISTANT.value)


def add_message(
    session: Session,
    clock: Clock,
    conversation_id: int,
    *,
    role: MessageRole | str,
    content: str,
    tool_calls: list[dict[str, Any]] | None = None,
    tool_call_id: str | None = None,
) -> Message:
    next_seq = session.execute(
        select(func.coalesce(func.max(Message.seq), 0) + 1).where(
            Message.conversation_id == conversation_id
        )
    ).scalar_one()
    message = Message(
        conversation_id=conversation_id,
        seq=next_seq,
        role=MessageRole(role).value,
        content=content,
        tool_calls=tool_calls,
        tool_call_id=tool_call_id,
        created_at=clock.now(),
    )
    session.add(message)
    session.flush()
    return message


def has_event_copy(session: Session, conversation_id: int, reference: str) -> bool:
    """Whether the copy of an outbox event, marked by ``reference``, is already stored."""
    return (
        session.execute(
            select(Message.id)
            .where(
                Message.conversation_id == conversation_id,
                Message.role == MessageRole.SYSTEM_EVENT.value,
                Message.tool_call_id == reference,
            )
            .limit(1)
        ).first()
        is not None
    )


def has_tool_message_after(
    session: Session, conversation_id: int, assistant_message_id: int, tool_call_id: str
) -> bool:
    """Whether the answer to one tool call of an assistant message is already stored. The model
    reuses ids such as ``call_1`` across turns, so the assistant message anchors the search; it
    lets a re-run node avoid writing the same row twice."""
    return (
        session.execute(
            select(Message.id)
            .where(
                Message.conversation_id == conversation_id,
                Message.role == MessageRole.TOOL.value,
                Message.tool_call_id == tool_call_id,
                Message.id > assistant_message_id,
            )
            .limit(1)
        ).first()
        is not None
    )


def shown_messages(
    session: Session, conversation_id: int, *, limit: int, before_seq: int | None = None
) -> tuple[list[Message], bool]:
    """A page of what the person said and the assistant answered: the newest ``limit`` messages
    whose ``seq`` is below ``before_seq`` (all of them without it), in ascending order, and
    whether older ones are left. Tool calls and results stay in the trace; user messages were
    already stripped of secrets when they were stored. An assistant message without text (a turn
    that only called tools) is not shown and does not count towards the page."""
    query = select(Message).where(
        Message.conversation_id == conversation_id,
        Message.role.in_(_SHOWN_ROLES),
        Message.content.op("~")(r"\S"),  # some character that is not whitespace
    )
    if before_seq is not None:
        query = query.where(Message.seq < before_seq)
    newest_first = list(session.scalars(query.order_by(Message.seq.desc()).limit(limit + 1)))
    return newest_first[:limit][::-1], len(newest_first) > limit


def record_llm_call(
    session: Session,
    clock: Clock,
    *,
    conversation_id: int | None,
    purpose: LlmPurpose,
    graph_node: str | None,
    model: str,
    thinking: bool,
    prompt_tokens: int = 0,
    cache_hit_tokens: int = 0,
    cache_miss_tokens: int = 0,
    completion_tokens: int = 0,
    cost_usd: float | None,
    latency_ms: int,
    finish_reason: str | None = None,
    error: str | None = None,
) -> LlmCall:
    """One ``llm_calls`` row. ``error`` is an error class and status, never a message body."""
    row = LlmCall(
        conversation_id=conversation_id,
        purpose=purpose.value,
        graph_node=graph_node,
        model=model,
        thinking=thinking,
        prompt_tokens=prompt_tokens,
        cache_hit_tokens=cache_hit_tokens,
        cache_miss_tokens=cache_miss_tokens,
        completion_tokens=completion_tokens,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
        finish_reason=finish_reason,
        error=error,
        created_at=clock.now(),
    )
    session.add(row)
    session.flush()
    return row


def conversation_input_tokens(session: Session, conversation_id: int) -> int:
    """Input tokens of every model call made for the conversation, lookups included."""
    total = session.execute(
        select(func.coalesce(func.sum(LlmCall.prompt_tokens), 0)).where(
            LlmCall.conversation_id == conversation_id
        )
    ).scalar_one()
    return int(total)


def llm_cost_today_usd(session: Session, clock: Clock) -> float:
    """Spend of the current day in Vietnam time (UTC+7), where DeepSeek's price periods and the
    operator's day are. Calls without a cost count as 0 here: the metering layer refuses to call
    a model without a price, so such rows are failed calls with no tokens."""
    local_now = clock.now().astimezone(VIETNAM_TIME)
    day_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    total = session.execute(
        select(func.coalesce(func.sum(LlmCall.cost_usd), 0.0)).where(
            LlmCall.created_at >= day_start, LlmCall.created_at < day_start + timedelta(days=1)
        )
    ).scalar_one()
    return float(total)


def record_of(session: Session, conversation_id: int) -> ConversationRecord:
    messages = session.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.seq)
    )
    calls = session.scalars(
        select(LlmCall).where(LlmCall.conversation_id == conversation_id).order_by(LlmCall.id)
    )
    return ConversationRecord(
        tuple(
            TracedMessage(m.id, m.seq, m.role, m.content, m.tool_calls, m.created_at)
            for m in messages
        ),
        tuple(
            TracedLlmCall(
                id=c.id,
                purpose=c.purpose,
                model=c.model,
                prompt_tokens=c.prompt_tokens,
                cache_hit_tokens=c.cache_hit_tokens,
                completion_tokens=c.completion_tokens,
                cost_usd=c.cost_usd,
                latency_ms=c.latency_ms,
                finish_reason=c.finish_reason,
                error=c.error,
                created_at=c.created_at,
            )
            for c in calls
        ),
    )


def spend_of(session: Session, conversation_ids: Sequence[int]) -> dict[int, LlmSpend]:
    """Conversations without a call are left out."""
    rows = session.execute(
        select(
            LlmCall.conversation_id,
            func.coalesce(func.sum(LlmCall.cost_usd), 0.0),
            func.count().filter(LlmCall.cost_usd.is_(None)),
        )
        .where(LlmCall.conversation_id.in_(conversation_ids))
        .group_by(LlmCall.conversation_id)
    )
    return {
        conversation_id: LlmSpend(float(cost), unpriced)
        for conversation_id, cost, unpriced in rows
        if conversation_id is not None
    }
