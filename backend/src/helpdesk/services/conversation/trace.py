"""Conversation trace: messages and tool invocations (ERD 2.6).

Callers hold the conversation lock (ADR-017 item 4), which is what keeps ``seq`` gap-free; the
UNIQUE (conversation_id, seq) constraint turns a violation of that rule into a loud error.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import VIETNAM_TIME, Clock
from helpdesk.models.conversations import LlmCall, Message, ToolInvocation
from helpdesk.models.enums import InvocationDecision, InvocationState, LlmPurpose, MessageRole
from helpdesk.models.itsm import Ticket
from helpdesk.policy.decision import Outcome
from helpdesk.services.audit import assert_safe_json

MAX_REQUESTER_MESSAGES = 20
_GUARD_OUTCOMES = ("allow", "denied", "needs_verification", "needs_approval")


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


def requester_messages(session: Session, ticket: Ticket, *, until: datetime) -> list[str]:
    """What the person typed that led to ``ticket``, oldest first, at most the latest
    ``MAX_REQUESTER_MESSAGES``. Secrets were already removed when the messages were stored.

    Only messages up to ``until``, and only those after the previous ticket of the conversation,
    so a reader does not learn about unrelated requests. Tickets opened by the same message
    share it.
    """
    if ticket.conversation_id is None:
        return []
    typed = (
        Message.conversation_id == ticket.conversation_id,
        Message.role == MessageRole.USER.value,
        Message.created_at <= until,
    )
    last_typed = session.execute(select(func.max(Message.created_at)).where(*typed)).scalar_one()
    if last_typed is None:
        return []
    previous_ticket = session.execute(
        select(func.max(Ticket.created_at)).where(
            Ticket.conversation_id == ticket.conversation_id,
            Ticket.id != ticket.id,
            Ticket.created_at < last_typed,
        )
    ).scalar_one()
    query = select(Message.content).where(*typed)
    if previous_ticket is not None:
        query = query.where(Message.created_at > previous_ticket)
    latest = session.scalars(query.order_by(Message.seq.desc()).limit(MAX_REQUESTER_MESSAGES)).all()
    return list(reversed(latest))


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


def start_invocation(
    session: Session,
    clock: Clock,
    *,
    conversation_id: int,
    message_id: int | None,
    tool_call_id: str,
    tool_name: str,
    arguments: dict[str, Any],
) -> ToolInvocation:
    """Insert the ``started`` row; the caller finishes it in the same transaction."""
    assert_safe_json(arguments, "arguments")
    row = ToolInvocation(
        conversation_id=conversation_id,
        message_id=message_id,
        tool_call_id=tool_call_id,
        state=InvocationState.STARTED.value,
        tool_name=tool_name,
        arguments=arguments,
        created_at=clock.now(),
    )
    session.add(row)
    session.flush()
    return row


def finish_invocation(
    session: Session,
    invocation: ToolInvocation,
    *,
    decision: InvocationDecision | str,
    guard_outcome: Outcome,
    result: dict[str, Any],
    rule_ids: Sequence[str] = (),
    shadow_violations: Sequence[str] = (),
    natural_key: str | None = None,
    latency_ms: int | None = None,
) -> ToolInvocation:
    """Turn a ``started`` or ``waiting`` row into ``done``. Decision and guard outcome are
    mandatory here because the table allows them to be NULL only while the row is ``started``."""
    if invocation.state == InvocationState.DONE.value:
        raise ValueError("invocation is already finished")
    if guard_outcome not in _GUARD_OUTCOMES:
        raise ValueError(f"unknown guard outcome {guard_outcome!r}")
    assert_safe_json(result, "result")
    invocation.decision = InvocationDecision(decision).value
    invocation.guard_outcome = guard_outcome
    invocation.rule_ids = list(rule_ids)
    invocation.shadow_violations = list(shadow_violations)
    invocation.result = result
    invocation.natural_key = natural_key
    invocation.latency_ms = latency_ms
    invocation.state = InvocationState.DONE.value
    session.flush()
    return invocation


def hold_invocation(session: Session, invocation: ToolInvocation) -> None:
    """Mark a finished row as waiting for an external system: its result says so, and
    ``finish_invocation`` replaces it when the change is over."""
    invocation.state = InvocationState.WAITING.value
    session.flush()


def find_invocation(
    session: Session, conversation_id: int, tool_call_id: str
) -> ToolInvocation | None:
    return session.execute(
        select(ToolInvocation).where(
            ToolInvocation.conversation_id == conversation_id,
            ToolInvocation.tool_call_id == tool_call_id,
        )
    ).scalar_one_or_none()


def find_done_by_natural_key(session: Session, natural_key: str) -> ToolInvocation | None:
    return _find_by_natural_key(session, natural_key, InvocationState.DONE)


def find_waiting_by_natural_key(session: Session, natural_key: str) -> ToolInvocation | None:
    """The call that holds this key while an external system has not made its change."""
    return _find_by_natural_key(session, natural_key, InvocationState.WAITING)


def _find_by_natural_key(
    session: Session, natural_key: str, state: InvocationState
) -> ToolInvocation | None:
    return session.execute(
        select(ToolInvocation).where(
            ToolInvocation.natural_key == natural_key,
            ToolInvocation.state == state.value,
        )
    ).scalar_one_or_none()
