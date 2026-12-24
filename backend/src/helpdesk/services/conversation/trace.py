"""What Core keeps of a conversation: what the person typed and each tool call (ERD 2.6)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.models.conversations import RequesterMessage, ToolInvocation
from helpdesk.models.enums import InvocationDecision, InvocationState
from helpdesk.models.itsm import Ticket
from helpdesk.policy.decision import Outcome
from helpdesk.services.audit import assert_safe_json

MAX_REQUESTER_MESSAGES = 20
SEARCH_RECORD_NAME = "doc_search"  # not a tool: nothing the model can call
_GUARD_OUTCOMES = ("allow", "denied", "needs_verification", "needs_approval")


def add_requester_message(
    session: Session, clock: Clock, conversation_id: int, content: str
) -> RequesterMessage:
    """``content`` must already be free of secrets."""
    message = RequesterMessage(
        conversation_id=conversation_id, content=content, created_at=clock.now()
    )
    session.add(message)
    session.flush()
    return message


def latest_requester_message(session: Session, conversation_id: int) -> RequesterMessage | None:
    return session.scalars(
        select(RequesterMessage)
        .where(RequesterMessage.conversation_id == conversation_id)
        .order_by(RequesterMessage.id.desc())
        .limit(1)
    ).first()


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
        RequesterMessage.conversation_id == ticket.conversation_id,
        RequesterMessage.created_at <= until,
    )
    last_typed = session.execute(
        select(func.max(RequesterMessage.created_at)).where(*typed)
    ).scalar_one()
    if last_typed is None:
        return []
    previous_ticket = session.execute(
        select(func.max(Ticket.created_at)).where(
            Ticket.conversation_id == ticket.conversation_id,
            Ticket.id != ticket.id,
            Ticket.created_at < last_typed,
        )
    ).scalar_one()
    query = select(RequesterMessage.content).where(*typed)
    if previous_ticket is not None:
        query = query.where(RequesterMessage.created_at > previous_ticket)
    latest = session.scalars(
        query.order_by(RequesterMessage.id.desc()).limit(MAX_REQUESTER_MESSAGES)
    ).all()
    return list(reversed(latest))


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


def add_search_record(
    session: Session,
    clock: Clock,
    parent: ToolInvocation,
    position: int,
    *,
    arguments: dict[str, Any],
    result: dict[str, Any],
) -> ToolInvocation:
    """One retrieval made inside the call ``parent``, in the parent's transaction. It is a record
    only: whoever counts calls leaves out the rows that have a parent."""
    row = start_invocation(
        session,
        clock,
        conversation_id=parent.conversation_id,
        message_id=None,
        # Ids of the model's calls start with the message number, so this cannot meet one.
        tool_call_id=f"search:{parent.id}:{position}",
        tool_name=SEARCH_RECORD_NAME,
        arguments=arguments,
    )
    row.parent_invocation_id = parent.id
    return finish_invocation(
        session, row, decision=InvocationDecision.ALLOW, guard_outcome="allow", result=result
    )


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
