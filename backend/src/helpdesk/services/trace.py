"""Conversation trace: messages and tool invocations (ERD 2.6).

Callers hold the conversation lock (ADR-017 item 4), which is what keeps ``seq`` gap-free; the
UNIQUE (conversation_id, seq) constraint turns a violation of that rule into a loud error.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.models.conversations import Message, ToolInvocation
from helpdesk.models.enums import InvocationDecision, InvocationState, MessageRole
from helpdesk.policy.decision import Outcome
from helpdesk.services.audit import assert_safe_json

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
    """Turn a ``started`` row into ``done``. Decision and guard outcome are mandatory here
    because the table allows them to be NULL only while the row is ``started``."""
    if invocation.state != InvocationState.STARTED.value:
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
    return session.execute(
        select(ToolInvocation).where(
            ToolInvocation.natural_key == natural_key,
            ToolInvocation.state == InvocationState.DONE.value,
        )
    ).scalar_one_or_none()
