"""Audit log writer. Every data-changing service writes one row in its own transaction.

An action the rules decided on ends in ``deny`` or ``succeed``. ``record`` is the layer below, for
the few rows that no single rule decision explains (a login attempt, a redaction, an OTP check).
"""

import math
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import AuditOutcome
from helpdesk.models.itsm import Ticket
from helpdesk.policy.context import ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.services.result import ServiceResult

_ACTOR_TYPES = {"agent": "agent", "portal": "employee", "system": "system"}
_SECRET_PARTS = ("password", "passwd", "secret", "token", "code_hash", "api_key", "apikey")
_SECRET_WORD = re.compile(r"(^|[^a-z0-9])otp([^a-z0-9]|$)|^otp|otp$")
_MAX_DEPTH = 20


@dataclass(frozen=True, slots=True)
class AuditTarget:
    """What an action was about. ``ticket_id`` also files the row under a ticket."""

    type: str
    id: int | None
    ticket_id: int | None = None


def on_ticket(ticket: Ticket | None) -> AuditTarget:
    ticket_id = ticket.id if ticket is not None else None
    return AuditTarget("ticket", ticket_id, ticket_id)


def assert_safe_json(value: Any, what: str = "details", *, _depth: int = 0) -> None:
    """Raise ValueError unless ``value`` is plain JSON that PostgreSQL accepts and holds no
    key that looks like a secret. A programmer error, so loud on purpose: a secret in an audit
    row or a tool result would end up in logs and LLM context."""
    if _depth > _MAX_DEPTH:
        raise ValueError(f"{what}: nesting is too deep")
    if value is None or isinstance(value, bool | int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{what}: non-finite number")
        return
    if isinstance(value, str):
        if "\x00" in value:
            raise ValueError(f"{what}: NUL character in a string")
        return
    if isinstance(value, list | tuple):
        for item in value:
            assert_safe_json(item, what, _depth=_depth + 1)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{what}: keys must be strings")
            lowered = key.lower()
            if any(part in lowered for part in _SECRET_PARTS) or _SECRET_WORD.search(lowered):
                raise ValueError(f"{what}: key {key!r} looks like a secret")
            assert_safe_json(item, what, _depth=_depth + 1)
        return
    raise ValueError(f"{what}: {type(value).__name__} is not JSON-safe")


def record(
    session: Session,
    clock: Clock,
    ctx: ActionContext,
    *,
    action: str,
    target_type: str,
    target_id: int | None,
    outcome: AuditOutcome | str,
    decision: Decision | None = None,
    details: dict[str, Any] | None = None,
    ticket_id: int | None = None,
) -> AuditLog:
    """Add one ``audit_log`` row to the caller's transaction (flushed, never committed)."""
    merged: dict[str, Any] = dict(details or {})
    if decision is not None:
        if decision.reason:
            merged.setdefault("reason", decision.reason)
        # Shadow mode lets violations through; the audit row is where they stay visible.
        if decision.shadow_violations:
            merged.setdefault("shadow_violations", list(decision.shadow_violations))
    assert_safe_json(merged)
    row = AuditLog(
        ts=clock.now(),
        actor_type=_ACTOR_TYPES[ctx.channel],
        actor_id=ctx.effective_employee_id,
        channel=ctx.channel,
        action=action,
        target_type=target_type,
        target_id=target_id,
        outcome=AuditOutcome(outcome).value,
        rule_ids=list(decision.rule_ids) if decision is not None else [],
        details=merged,
        conversation_id=ctx.conversation_id,
        ticket_id=ticket_id,
        policy_mode=ctx.policy_mode,
    )
    session.add(row)
    session.flush()
    return row


def deny(
    session: Session,
    clock: Clock,
    ctx: ActionContext,
    action: ActionType,
    decision: Decision,
    target: AuditTarget,
    *,
    details: dict[str, Any] | None = None,
) -> ServiceResult:
    """Audit a refusal of the rules and return it, so that the caller commits the row."""
    record(
        session,
        clock,
        ctx,
        action=action.value,
        target_type=target.type,
        target_id=target.id,
        outcome=AuditOutcome.DENIED,
        decision=decision,
        details=details,
        ticket_id=target.ticket_id,
    )
    return ServiceResult(decision)


def succeed(
    session: Session,
    clock: Clock,
    ctx: ActionContext,
    action: ActionType,
    decision: Decision,
    target: AuditTarget,
    *,
    details: dict[str, Any],
) -> None:
    """Audit an action that was carried out, in the transaction that carries it out."""
    record(
        session,
        clock,
        ctx,
        action=action.value,
        target_type=target.type,
        target_id=target.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details=details,
        ticket_id=target.ticket_id,
    )


def public_json(value: Any, *, hidden_parts: tuple[str, ...] = ()) -> Any:
    """Stored JSON for a reader of the portal: without row ids, which mean nothing outside this
    database, and without keys that contain one of ``hidden_parts``."""
    if isinstance(value, dict):
        return {
            key: public_json(item, hidden_parts=hidden_parts)
            for key, item in value.items()
            if not key.endswith("_id") and not any(part in key.lower() for part in hidden_parts)
        }
    if isinstance(value, list):
        return [public_json(item, hidden_parts=hidden_parts) for item in value]
    return value
