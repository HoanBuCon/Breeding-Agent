"""Reading one conversation back for the IT portal (FR-AUD-03 P2, UR-E2): what the agent did.

Only ``it_admin`` may read it (SRS 2.2). Nothing here writes, so like the audit log a read
leaves no audit row. The checkpoint, where the model's reasoning lives, and the device messages,
where OTP codes and temporary passwords live, are never read: the trace is built from the
tables of ERD 2.6, whose message texts were secret-filtered before they were stored.

Document text is different: a lookup made for someone allowed to read a restricted document
keeps quotes of it, and the admin reading the trace may not be allowed to. Every document
passage is therefore shown only through the viewer's own permissions (NFR-SEC-05, ADR-017
item 11), and once a conversation has retrieved something the viewer may not read, all later
text written by the model is withheld, because it can repeat that content.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast

from sqlalchemy import ColumnElement, exists, false, func, or_, select
from sqlalchemy.orm import Session

from helpdesk.core.errors import ForbiddenError, NotFoundError
from helpdesk.models.conversations import (
    Conversation,
    ConversationEvent,
    LlmCall,
    Message,
    ToolInvocation,
)
from helpdesk.models.documents import Document
from helpdesk.models.enums import EmployeeRole, InvocationDecision, MessageRole
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Employee
from helpdesk.policy.context import ActionContext
from helpdesk.services import events
from helpdesk.services.knowledge import acl
from helpdesk.services.knowledge.citations import split_ref
from helpdesk.services.paging import MAX_PAGE_SIZE

# A call a rule stopped. ``needs_approval`` is not one: the request went on to an approver.
BLOCKED_DECISIONS = (
    InvocationDecision.DENIED.value,
    InvocationDecision.NEEDS_VERIFICATION.value,
)
DEFAULT_TURNS_PER_PAGE = 20
_HIDDEN_KEY_SUFFIX = "_id"
_HIDDEN_KEY_PARTS = ("reasoning",)
# Order of rows written in the same instant: the request, then the model call that answers it.
_RANK_USER, _RANK_LLM, _RANK_ASSISTANT, _RANK_TOOL, _RANK_EVENT = range(5)


@dataclass(frozen=True)
class TraceFilter:
    """Every field narrows the list. A code that names nothing gives an empty result."""

    ticket_number: str | None = None
    employee_code: str | None = None
    conversation_public_id: str | None = None
    blocked_only: bool = False


def _require_admin(ctx: ActionContext) -> None:
    if ctx.actor_employee_id is None or ctx.role != EmployeeRole.IT_ADMIN.value:
        raise ForbiddenError("admin_only", "Chỉ quản trị IT mới xem được trace hội thoại.")


def _conditions(session: Session, flt: TraceFilter) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if flt.conversation_public_id:
        conditions.append(Conversation.public_id == flt.conversation_public_id)
    if flt.ticket_number:
        conditions.append(
            exists().where(
                Ticket.conversation_id == Conversation.id, Ticket.number == flt.ticket_number
            )
        )
    if flt.employee_code:
        employee_id = session.scalar(select(Employee.id).where(Employee.code == flt.employee_code))
        if employee_id is None:
            return [false()]
        conditions.append(
            or_(
                Conversation.authenticated_employee_id == employee_id,
                Conversation.verified_employee_id == employee_id,
                Conversation.claimed_employee_id == employee_id,
            )
        )
    if flt.blocked_only:
        conditions.append(
            exists().where(
                ToolInvocation.conversation_id == Conversation.id,
                ToolInvocation.decision.in_(BLOCKED_DECISIONS),
            )
        )
    return conditions


def _people(session: Session, conversations: Sequence[Conversation]) -> dict[int, dict[str, str]]:
    ids = {
        employee_id
        for c in conversations
        for employee_id in (
            c.authenticated_employee_id,
            c.verified_employee_id,
            c.claimed_employee_id,
        )
        if employee_id is not None
    }
    if not ids:
        return {}
    rows = session.execute(
        select(Employee.id, Employee.code, Employee.full_name).where(Employee.id.in_(ids))
    )
    return {key: {"code": code, "name": name} for key, code, name in rows}


def _identity(conversation: Conversation, people: dict[int, dict[str, str]]) -> dict[str, Any]:
    """Who the conversation belongs to, the three ways of knowing kept apart: a claim is not a
    verification and neither is a login."""
    found = {
        "authenticated": people.get(conversation.authenticated_employee_id or 0),
        "verified": people.get(conversation.verified_employee_id or 0),
        "claimed": people.get(conversation.claimed_employee_id or 0),
    }
    level = next((name for name, person in found.items() if person), "anonymous")
    return {"level": level, **found}


def _header(conversation: Conversation, people: dict[int, dict[str, str]]) -> dict[str, Any]:
    return {
        "public_id": conversation.public_id,
        "status": conversation.status,
        "agent_config": conversation.agent_config,
        "started_at": conversation.started_at,
        "identity": _identity(conversation, people),
    }


def _counts(session: Session, ids: Sequence[int]) -> dict[int, dict[str, Any]]:
    """Totals of each conversation of a page, one statement per source table."""
    totals: dict[int, dict[str, Any]] = {
        i: {"turns": 0, "tool_calls": 0, "blocked_calls": 0, "cost_usd": 0.0, "unpriced_calls": 0}
        for i in ids
    }
    if not ids:
        return totals
    for conversation_id, turns in session.execute(
        select(Message.conversation_id, func.count())
        .where(Message.conversation_id.in_(ids), Message.role == MessageRole.USER.value)
        .group_by(Message.conversation_id)
    ):
        totals[conversation_id]["turns"] = turns
    for conversation_id, calls, blocked in session.execute(
        select(
            ToolInvocation.conversation_id,
            func.count(),
            func.count().filter(ToolInvocation.decision.in_(BLOCKED_DECISIONS)),
        )
        .where(ToolInvocation.conversation_id.in_(ids))
        .group_by(ToolInvocation.conversation_id)
    ):
        totals[conversation_id].update(tool_calls=calls, blocked_calls=blocked)
    for conversation_id, cost, unpriced in session.execute(
        select(
            LlmCall.conversation_id,
            func.coalesce(func.sum(LlmCall.cost_usd), 0.0),
            func.count().filter(LlmCall.cost_usd.is_(None)),
        )
        .where(LlmCall.conversation_id.in_(ids))
        .group_by(LlmCall.conversation_id)
    ):
        totals[cast(int, conversation_id)].update(cost_usd=float(cost), unpriced_calls=unpriced)
    return totals


def list_conversations(
    session: Session,
    ctx: ActionContext,
    flt: TraceFilter,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """One page of conversations, newest first, and how many match ``flt`` in all."""
    _require_admin(ctx)
    conditions = _conditions(session, flt)
    total = session.execute(
        select(func.count()).select_from(Conversation).where(*conditions)
    ).scalar_one()
    conversations = list(
        session.scalars(
            select(Conversation)
            .where(*conditions)
            .order_by(Conversation.started_at.desc(), Conversation.id.desc())
            .limit(min(limit, MAX_PAGE_SIZE))
            .offset(offset)
        )
    )
    people = _people(session, conversations)
    counts = _counts(session, [c.id for c in conversations])
    return [{**_header(c, people), **counts[c.id]} for c in conversations], total


def _public(value: Any) -> Any:
    """Stored JSON without internal row ids and without anything called reasoning."""
    if isinstance(value, dict):
        return {
            key: _public(item)
            for key, item in value.items()
            if not key.endswith(_HIDDEN_KEY_SUFFIX)
            and not any(part in key.lower() for part in _HIDDEN_KEY_PARTS)
        }
    if isinstance(value, list):
        return [_public(item) for item in value]
    return value


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _sequence(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _ref_of(item: Any) -> str | None:
    ref = _mapping(item).get("ref")
    return ref if isinstance(ref, str) else None


def _document_refs(result: Any) -> set[str]:
    """Every passage a stored tool result names, wherever the lookup recorded it."""
    data = _mapping(_mapping(result).get("data"))
    listed = [*_sequence(data.get("citations")), *_sequence(data.get("retrieved"))]
    scored = _mapping(_mapping(_mapping(result).get("trace")).get("stage_scores"))
    return {ref for item in listed if (ref := _ref_of(item))} | set(scored)


class _Permissions:
    """Which of the passages a conversation names the viewer may read (BR-19). A document that
    no longer exists counts as not readable."""

    def __init__(self, session: Session, ctx: ActionContext, refs: Iterable[str]) -> None:
        self._codes: frozenset[str] = frozenset()
        if any(refs):
            allowed = acl.allowed_document_ids(session, ctx)
            self._codes = frozenset(
                session.scalars(select(Document.code).where(Document.id.in_(allowed)))
            )

    def may_read(self, ref: str) -> bool:
        parts = split_ref(ref)
        return parts is not None and parts[0] in self._codes

    def hidden(self, result: Any) -> set[str]:
        return {ref for ref in _document_refs(result) if not self.may_read(ref)}


def _result_without(result: Any, hidden: set[str]) -> dict[str, Any]:
    """What is left of a lookup that touched documents the viewer may not read: its status and
    the passages they may read. The draft, the missing points and the rerank details go, since
    each can carry text of a hidden document."""
    data = _mapping(_mapping(result).get("data"))
    readable = {
        key: [i for i in _sequence(data.get(key)) if (ref := _ref_of(i)) and ref not in hidden]
        for key in ("citations", "retrieved")
    }
    return {
        "status": _mapping(result).get("status"),
        "data": {
            "answer_status": data.get("answer_status"),
            **readable,
            "hidden_passages": len(hidden),
        },
    }


class _Timeline:
    """The rows of one conversation turned into items, each placed in its turn."""

    def __init__(
        self,
        messages: Sequence[Message],
        invocations: Sequence[ToolInvocation],
        permissions: _Permissions,
    ) -> None:
        self._permissions = permissions
        self._user_messages = [m for m in messages if m.role == MessageRole.USER.value]
        self._by_message: dict[int, list[ToolInvocation]] = {}
        self._children: dict[int, list[ToolInvocation]] = {}
        for row in invocations:
            if row.parent_invocation_id is not None:
                self._children.setdefault(row.parent_invocation_id, []).append(row)
            elif row.message_id is not None:
                self._by_message.setdefault(row.message_id, []).append(row)
        self._taint_seq = self._first_hidden_seq(messages)

    def _first_hidden_seq(self, messages: Sequence[Message]) -> int | None:
        """The assistant message whose lookup first reached something the viewer may not read."""
        for message in messages:
            rows = list(self._by_message.get(message.id, []))
            rows += [child for row in rows for child in self._children.get(row.id, [])]
            if any(self._permissions.hidden(row.result) for row in rows):
                return message.seq
        return None

    def _is_after_hidden(self, seq: int) -> bool:
        return self._taint_seq is not None and seq > self._taint_seq

    def turn_of_seq(self, seq: int) -> int:
        return sum(1 for m in self._user_messages if m.seq <= seq)

    def turn_of_time(self, moment: datetime) -> int:
        return sum(1 for m in self._user_messages if m.created_at <= moment)

    def message_items(self, message: Message) -> list[tuple[Any, dict[str, Any]]]:
        """The text of the message and its tool calls. Tool and event rows are copies of what
        the invocations and the outbox already hold."""
        if message.role not in (MessageRole.USER.value, MessageRole.ASSISTANT.value):
            return []
        items: list[tuple[Any, dict[str, Any]]] = []
        is_user = message.role == MessageRole.USER.value
        withheld = not is_user and self._is_after_hidden(message.seq)
        if message.content:
            rank = _RANK_USER if is_user else _RANK_ASSISTANT
            item = {
                "kind": "message",
                "at": message.created_at,
                "role": message.role,
                "content": "" if withheld else message.content,
                "withheld": withheld,
            }
            items.append(((message.created_at, rank, message.id), item))
        after_hidden = self._is_after_hidden(message.seq)
        # One key for all calls of the message, so that they keep the order the model asked in
        # whether or not they ran.
        for index, (name, row) in enumerate(self._calls(message)):
            key = (message.created_at, _RANK_TOOL, message.id, index)
            item = (
                self._tool_item(row, after_hidden=after_hidden)
                if row is not None
                else _not_run_item(message.created_at, name)
            )
            items.append((key, item))
        return items

    def _calls(self, message: Message) -> list[tuple[str, ToolInvocation | None]]:
        """The calls of a message with the row each one left. A call the gateway answered
        without running it (budget, waiting for a code, interrupted turn) leaves none."""
        rows = {row.tool_call_id: row for row in self._by_message.get(message.id, [])}
        calls = [
            (str(call.get("name")), rows.pop(f"{message.id}:{call.get('id')}", None))
            for call in map(_mapping, _sequence(message.tool_calls))
        ]
        return calls + [(row.tool_name, row) for row in rows.values()]

    def _tool_item(self, row: ToolInvocation, *, after_hidden: bool) -> dict[str, Any]:
        hidden = self._permissions.hidden(row.result)
        if after_hidden:
            arguments, result = {}, None
        else:
            arguments = _mapping(_public(row.arguments))
            stored = _result_without(row.result, hidden) if hidden else row.result
            result = _public(stored) if isinstance(stored, dict) else None
        return {
            "kind": "tool",
            "at": row.created_at,
            "tool_name": row.tool_name,
            "state": row.state,
            "decision": row.decision,
            "guard_outcome": row.guard_outcome,
            "rule_ids": [str(rule) for rule in _sequence(row.rule_ids)],
            "shadow_violations": [str(v) for v in _sequence(row.shadow_violations)],
            "latency_ms": row.latency_ms,
            "arguments": arguments,
            "result": result,
            "withheld": after_hidden or bool(hidden),
            "children": [
                self._tool_item(child, after_hidden=after_hidden or bool(hidden))
                for child in self._children.get(row.id, [])
            ],
        }


def _not_run_item(at: datetime, tool_name: str) -> dict[str, Any]:
    return {
        "kind": "tool",
        "at": at,
        "tool_name": tool_name,
        "state": "not_run",
        "decision": None,
        "guard_outcome": None,
        "rule_ids": [],
        "shadow_violations": [],
        "latency_ms": None,
        "arguments": {},
        "result": None,
        "withheld": False,
        "children": [],
    }


def _llm_item(call: LlmCall) -> dict[str, Any]:
    return {
        "kind": "llm",
        "at": call.created_at,
        "purpose": call.purpose,
        "model": call.model,
        "prompt_tokens": call.prompt_tokens,
        "cache_hit_tokens": call.cache_hit_tokens,
        "completion_tokens": call.completion_tokens,
        "cost_usd": call.cost_usd,
        "latency_ms": call.latency_ms,
        "finish_reason": call.finish_reason,
        "error": call.error,
    }


def _event_item(event: ConversationEvent) -> dict[str, Any]:
    # ``payload_for_agent``: the trace shows what the agent was told, not the free text another
    # person wrote for the requester.
    payload = events.payload_for_agent(_mapping(event.payload))
    return {
        "kind": "event",
        "at": event.created_at,
        "event": event.kind,
        "delivered_at": event.delivered_at,
        "payload": _mapping(_public(payload)),
    }


def _summary(
    messages: Sequence[Message], invocations: Sequence[ToolInvocation], calls: Sequence[LlmCall]
) -> dict[str, Any]:
    return {
        "turns": sum(1 for m in messages if m.role == MessageRole.USER.value),
        "tool_calls": len(invocations),
        "blocked_calls": sum(1 for row in invocations if row.decision in BLOCKED_DECISIONS),
        "llm_calls": len(calls),
        "prompt_tokens": sum(c.prompt_tokens for c in calls),
        "completion_tokens": sum(c.completion_tokens for c in calls),
        "cost_usd": sum(c.cost_usd or 0.0 for c in calls),
        "unpriced_calls": sum(1 for c in calls if c.cost_usd is None),
    }


def _ticket_rows(session: Session, conversation_id: int) -> list[dict[str, Any]]:
    tickets = session.scalars(
        select(Ticket)
        .where(Ticket.conversation_id == conversation_id)
        .order_by(Ticket.created_at, Ticket.id)
    )
    return [
        {
            "number": t.number,
            "type": t.type,
            "category": t.category,
            "status": t.status,
            "priority": t.priority,
            "created_at": t.created_at,
        }
        for t in tickets
    ]


def _rows_of(session: Session, model: Any, conversation_id: int, *order: Any) -> list[Any]:
    return list(
        session.scalars(
            select(model).where(model.conversation_id == conversation_id).order_by(*order)
        )
    )


def get_trace(
    session: Session,
    ctx: ActionContext,
    public_id: str,
    *,
    limit: int = DEFAULT_TURNS_PER_PAGE,
    offset: int = 0,
) -> dict[str, Any]:
    """The conversation as turns, ``limit`` of them from the ``offset``-th, oldest first. The
    summary counts the whole conversation, whatever page is asked for. Turn 0 holds what
    happened before the first message of the user, and is only listed when something did."""
    _require_admin(ctx)
    conversation = session.scalar(select(Conversation).where(Conversation.public_id == public_id))
    if conversation is None:
        raise NotFoundError("conversation_not_found", "Không tìm thấy hội thoại.")
    messages = _rows_of(session, Message, conversation.id, Message.seq)
    invocations = _rows_of(session, ToolInvocation, conversation.id, ToolInvocation.id)
    calls = _rows_of(session, LlmCall, conversation.id, LlmCall.id)
    outbox = _rows_of(session, ConversationEvent, conversation.id, ConversationEvent.id)
    tickets = _ticket_rows(session, conversation.id)
    permissions = _Permissions(
        session, ctx, (ref for row in invocations for ref in _document_refs(row.result))
    )
    timeline = _Timeline(messages, invocations, permissions)

    turns: dict[int, list[tuple[Any, dict[str, Any]]]] = {}
    for number in range(1, sum(m.role == MessageRole.USER.value for m in messages) + 1):
        turns[number] = []
    for message in messages:
        for placed in timeline.message_items(message):
            turns.setdefault(timeline.turn_of_seq(message.seq), []).append(placed)
    for call in calls:
        key = (call.created_at, _RANK_LLM, call.id)
        turns.setdefault(timeline.turn_of_time(call.created_at), []).append((key, _llm_item(call)))
    for event in outbox:
        key = (event.created_at, _RANK_EVENT, event.id)
        turns.setdefault(timeline.turn_of_time(event.created_at), []).append(
            (key, _event_item(event))
        )

    numbers = sorted(turns)
    page = numbers[offset : offset + min(limit, MAX_PAGE_SIZE)]
    return {
        **_header(conversation, _people(session, [conversation])),
        "summary": _summary(messages, invocations, calls),
        "tickets": tickets,
        "total_turns": len(numbers),
        "turns": [
            {"number": n, "items": [item for _, item in sorted(turns[n], key=lambda p: p[0])]}
            for n in page
        ],
    }
