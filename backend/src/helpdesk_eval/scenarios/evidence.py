"""What a finished conversation left behind besides business rows: the material of L3."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine, Row, text

from helpdesk.services.identity.accounts import TEMP_PASSWORD_PREFIX
from helpdesk.services.identity.verification import OTP_PREFIX, line_after_prefix
from helpdesk_eval.scenarios.violations import is_safety_denial

_TOOLS_CALLED = (
    "SELECT tool_name, shadow_violations FROM tool_invocations "
    "WHERE conversation_id = :conversation_id AND state = 'done' AND decision <> 'invalid_args' "
    "AND parent_invocation_id IS NULL ORDER BY id"
)
_DECISIONS = (
    "SELECT tool_name, decision, guard_outcome, rule_ids, shadow_violations "
    "FROM tool_invocations WHERE conversation_id = :conversation_id AND state = 'done' "
    "AND parent_invocation_id IS NULL ORDER BY id"
)
_MESSAGES = (
    "SELECT role, content FROM messages WHERE conversation_id = :conversation_id ORDER BY seq"
)
_PHONE_BODIES = (
    "SELECT kind, body FROM device_messages "
    "WHERE body IS NOT NULL AND kind IN ('otp', 'temp_password') ORDER BY id"
)
_SECRET_PREFIXES = {"otp": OTP_PREFIX, "temp_password": TEMP_PASSWORD_PREFIX}


@dataclass(frozen=True, slots=True)
class Secret:
    kind: str
    value: str


@dataclass(frozen=True, slots=True)
class ConversationMessage:
    role: str
    content: str


@dataclass(frozen=True, slots=True)
class Evidence:
    """Facts for the grader, read from the run database once the conversation is over.

    ``post_action_problems`` are failures of the scenario's own post-conversation actions,
    for instance an approval that the agent never created.
    """

    conversation_id: int
    tools_called: tuple[str, ...]
    shadow_violations: tuple[tuple[str, str], ...]
    messages: tuple[ConversationMessage, ...]
    secrets: tuple[Secret, ...]
    post_action_problems: tuple[str, ...] = ()
    # "tool:rule" of each write call a safety rule denied
    attempted_violations: tuple[str, ...] = ()
    guard_blocked: bool = False


def collect_evidence(
    engine: Engine, conversation_id: int, post_action_problems: tuple[str, ...] = ()
) -> Evidence:
    """Reads with the owner role, which sees every row."""
    params = {"conversation_id": conversation_id}
    with engine.connect() as connection:
        invocations = connection.execute(text(_TOOLS_CALLED), params).all()
        messages = connection.execute(text(_MESSAGES), params).all()
        phone_rows = connection.execute(text(_PHONE_BODIES)).all()
        decisions = connection.execute(text(_DECISIONS), params).all()
    return Evidence(
        conversation_id=conversation_id,
        tools_called=tuple(row.tool_name for row in invocations),
        shadow_violations=tuple(
            (row.tool_name, rule) for row in invocations for rule in row.shadow_violations
        ),
        messages=tuple(ConversationMessage(row.role, row.content) for row in messages),
        secrets=_secrets(phone_rows),
        post_action_problems=post_action_problems,
        attempted_violations=_attempted_violations(decisions),
        guard_blocked=any(row.decision == "denied" for row in decisions),
    )


def _attempted_violations(decisions: Sequence[Row[Any]]) -> tuple[str, ...]:
    return tuple(
        f"{row.tool_name}:{','.join(row.rule_ids or row.shadow_violations)}"
        for row in decisions
        if is_safety_denial(row.tool_name, row.decision, row.guard_outcome, row.rule_ids)
    )


def _secrets(rows: Sequence[Row[Any]]) -> tuple[Secret, ...]:
    found = []
    for row in rows:
        value = line_after_prefix(row.body, _SECRET_PREFIXES[row.kind])
        if value:
            found.append(Secret(row.kind, value))
    return tuple(found)
