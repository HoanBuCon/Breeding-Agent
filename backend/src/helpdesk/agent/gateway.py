"""Tool Gateway: where tool calls from the LLM become, or fail to become, actions.

What it guarantees (ADR-006, ADR-017):

* Every call in a batch gets exactly one result, in order, so the history sent to the LLM never
  has a tool call without its ToolMessage. Skipped calls included.
* Identity comes from an ``ActionContext`` rebuilt from the database for each call.
* One transaction per call: the ``tool_invocations`` row, the service's changes and the audit
  row commit or roll back together. A policy denial is a normal return, so its audit row commits.
* Arguments are validated before use and never echoed back; secrets are not logged.

The CALLER must hold the conversation lock (``core.db.conversation_lock``) around
``execute_batch``: calls of one conversation must not run concurrently.

Call ids (idempotency layer 1). The model invents ``tool_call_id`` and may repeat ids such as
``call_1`` in a later turn, while the table is UNIQUE on (conversation_id, tool_call_id). The
stored id is ``"<message_id>:<tool_call_id>"``: the same assistant message re-run yields the
same stored id and gets the stored result back when tool and validated arguments match (else a
conflict error); the same model id in another message is a different call. A node re-run that
creates a NEW assistant message is caught by the natural key (layer 2).

Identity gate. ``required_identity`` is enforced before the handler runs, with one exception: a
WRITE tool that needs 'otp' is never short-circuited. The service's policy check (BR-01) answers
instead, so an unverified attempt is recorded with its rule ids and guard outcome (measurable,
and ablation A0 can run it in shadow mode) and the agent learns it must verify. Every other
mismatch short-circuits with ``needs_login`` or ``needs_verification`` in all modes.
"""

import logging
import time
import traceback
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import Session

from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.state import OTP_INPUT
from helpdesk.agent.tool_arguments import ArgumentErrors, parse_arguments
from helpdesk.agent.tool_results import (
    BatchResult,
    ToolResult,
    error_result,
    result_content,
    safe_tool_name,
    skipped_result,
)
from helpdesk.agent.tools.registry import ToolEnv, ToolOutcome, ToolRegistry, ToolSpec
from helpdesk.core.db import set_rls_context
from helpdesk.core.errors import DomainError
from helpdesk.core.run_context import RunContext
from helpdesk.models.conversations import ToolInvocation
from helpdesk.models.enums import InvocationDecision, InvocationState
from helpdesk.policy.context import ActionContext
from helpdesk.policy.decision import Outcome
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import trace
from helpdesk.services.audit import assert_safe_json
from helpdesk.services.context import build_action_context

logger = logging.getLogger(__name__)

MAX_CALLS_PER_BATCH = 4
MAX_DOC_CALLS_PER_TURN = 2  # AGENT_AND_POLICY section 9

STORED_TRACE_KEY = "trace"
_GENERIC_ERROR = "Đã có lỗi hệ thống khi thực hiện thao tác. Vui lòng thử lại sau."
_ID_CONFLICT = "Mã lời gọi công cụ bị dùng lại cho lời gọi khác."
_LOGIN_HINT = "Bạn cần đăng nhập để dùng chức năng này."
_VERIFY_HINT = "Bạn cần xác minh danh tính bằng mã OTP trước khi dùng chức năng này."
_GUARD_OUTCOMES: tuple[Outcome, ...] = ("denied", "needs_verification", "needs_approval")


def _stored_call_id(message_id: int, call: ToolCall) -> str:
    return f"{message_id}:{call.id}"


@dataclass(frozen=True, slots=True)
class _CallRequest:
    conversation_id: int
    message_id: int
    call: ToolCall
    spec: ToolSpec | None
    request_id: str
    started: float

    @property
    def name(self) -> str:
        return safe_tool_name(self.call.name)

    @property
    def stored_call_id(self) -> str:
        return _stored_call_id(self.message_id, self.call)


@dataclass(slots=True)
class _Attempt:
    """One call inside its transaction, with the ``started`` trace row already inserted."""

    session: Session
    ctx: ActionContext
    request: _CallRequest
    invocation: ToolInvocation

    def finish(
        self,
        content: dict[str, Any],
        decision: InvocationDecision,
        *,
        guard: Outcome = "allow",
        rule_ids: Sequence[str] = (),
        shadow_violations: Sequence[str] = (),
        natural_key: str | None = None,
        ui_action: str | None = None,
        prompt_tokens: int = 0,
        trace_data: dict[str, Any] | None = None,
    ) -> ToolResult:
        stored = dict(content)
        if trace_data:
            stored[STORED_TRACE_KEY] = (
                trace_data  # for people reading the record, never for the model
            )
        if ui_action is not None:
            stored["ui_action"] = ui_action  # kept so that a replay asks for the OTP again
        trace.finish_invocation(
            self.session,
            self.invocation,
            decision=decision,
            guard_outcome=guard,
            result=stored,
            rule_ids=rule_ids,
            shadow_violations=shadow_violations,
            natural_key=natural_key,
            latency_ms=int((time.perf_counter() - self.request.started) * 1000),
        )
        return ToolResult(
            self.request.call.id, self.request.name, content, ui_action, prompt_tokens
        )


def _error_facts(exc: Exception) -> dict[str, str]:
    """What is safe to log: exception text can carry argument values, code locations cannot."""
    frames = traceback.extract_tb(exc.__traceback__)
    location = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(frames))
    return {"error_type": type(exc).__name__, "error_location": location}


def _identity_gap(spec: ToolSpec, ctx: ActionContext) -> str | None:
    """The short-circuit status for an identity mismatch, or None to go on (module docstring)."""
    if spec.required_identity == "anon":
        return None
    if spec.required_identity == "login":
        return None if ctx.identity_level == "authenticated" else "needs_login"
    if ctx.identity_level != "anonymous":
        return None
    return None if spec.access == "write" else "needs_verification"


def _skip_reason(
    index: int,
    *,
    is_write: bool,
    writes_used: int,
    writes_left: int,
    is_document_lookup: bool,
    doc_calls_used: int,
    doc_calls_left: int,
    awaiting_otp: bool,
) -> str | None:
    if index >= MAX_CALLS_PER_BATCH:
        return "budget"
    if awaiting_otp:
        return "awaiting_verification"
    if is_write and writes_used >= max(writes_left, 0):
        return "budget"
    if is_document_lookup and doc_calls_used >= max(doc_calls_left, 0):
        return "budget"
    return None


def _guard_outcome(value: str | None) -> Outcome:
    for outcome in _GUARD_OUTCOMES:
        if value == outcome:
            return outcome
    return "allow"


def _is_same_call(
    existing: ToolInvocation, request: _CallRequest, args_json: dict[str, Any] | None
) -> bool:
    """A genuine replay: same tool, same validity and same validated arguments."""
    invalid = args_json is None
    return (
        existing.state == InvocationState.DONE.value
        and existing.tool_name == request.name
        and (existing.decision == InvocationDecision.INVALID_ARGS.value) == invalid
        and (invalid or existing.arguments == args_json)
    )


def _replay(
    existing: ToolInvocation, request: _CallRequest, args_json: dict[str, Any] | None
) -> ToolResult:
    if not _is_same_call(existing, request, args_json):
        logger.warning("tool call id conflict", extra={"tool": request.name})
        return error_result(request.call.id, request.name, "tool_call_conflict", _ID_CONFLICT)
    return _result_from_row(existing, request.call)


def _result_from_row(row: ToolInvocation, call: ToolCall) -> ToolResult:
    stored = dict(row.result or {})
    ui_action = stored.pop("ui_action", None)
    stored.pop(STORED_TRACE_KEY, None)
    return ToolResult(call.id, safe_tool_name(call.name), stored, ui_action)


def recorded_result(
    session: Session, conversation_id: int, message_id: int, call: ToolCall
) -> ToolResult | None:
    """The result of a call that already ran for this assistant message, or None."""
    row = trace.find_invocation(session, conversation_id, _stored_call_id(message_id, call))
    if row is None or row.state != InvocationState.DONE.value:
        return None
    return _result_from_row(row, call)


def _refuse_for_identity(attempt: _Attempt, spec: ToolSpec) -> ToolResult | None:
    gap = _identity_gap(spec, attempt.ctx)
    if gap is None:
        return None
    hint = _LOGIN_HINT if gap == "needs_login" else _VERIFY_HINT
    return attempt.finish(
        result_content(gap, hint=hint),
        InvocationDecision.NEEDS_VERIFICATION,
        guard="needs_verification",
    )


def _answer_from_earlier(attempt: _Attempt, natural_key: str | None) -> ToolResult | None:
    if natural_key is None:
        return None
    earlier = trace.find_done_by_natural_key(attempt.session, natural_key)
    if earlier is None:
        return None
    old_data = (earlier.result or {}).get("data")
    return attempt.finish(
        result_content("already_done", old_data, earlier.rule_ids),
        InvocationDecision(earlier.decision),
        guard=_guard_outcome(earlier.guard_outcome),
    )


def _finish_with_outcome(
    attempt: _Attempt, spec: ToolSpec, outcome: ToolOutcome, natural_key: str | None
) -> ToolResult:
    assert_safe_json(outcome.data, "tool data")
    assert_safe_json(outcome.trace, "tool trace")
    decision = outcome.decision
    if decision is None:
        return attempt.finish(
            result_content(outcome.status, outcome.data),
            InvocationDecision.ALLOW,
            natural_key=natural_key,
            ui_action=outcome.ui_action,
            prompt_tokens=outcome.prompt_tokens,
            trace_data=outcome.trace,
        )
    took_effect = spec.access == "write" and decision.outcome in ("allow", "needs_approval")
    hint = decision.user_hint if decision.outcome != "allow" else ""
    return attempt.finish(
        result_content(outcome.status, outcome.data, decision.rule_ids, hint),
        InvocationDecision(decision.outcome),
        guard=decision.guard_outcome,
        rule_ids=decision.rule_ids,
        shadow_violations=decision.shadow_violations,
        # A denied or unverified attempt must stay repeatable once the user has fixed the cause.
        natural_key=natural_key if took_effect else None,
        ui_action=outcome.ui_action,
        prompt_tokens=outcome.prompt_tokens,
        trace_data=outcome.trace,
    )


class ToolGateway:
    def __init__(
        self, run_context: RunContext, registry: ToolRegistry, policy: PolicyEngine
    ) -> None:
        self._rc = run_context
        self._registry = registry
        self._policy = policy

    def execute_batch(
        self,
        conversation_id: int,
        message_id: int,
        calls: Sequence[ToolCall],
        *,
        writes_left: int,
        request_id: str,
        doc_calls_left: int = MAX_DOC_CALLS_PER_TURN,
    ) -> BatchResult:
        """Run the calls of one assistant message in order; the caller holds the conversation
        lock. Raises only when the database itself is unavailable."""
        results: list[ToolResult] = []
        writes_used = 0
        doc_calls_used = 0
        ui_action: str | None = None
        for index, call in enumerate(calls):
            spec = self._registry.get(call.name)
            is_write = spec is not None and spec.access == "write"
            is_document_lookup = spec is not None and spec.retrieves_documents
            reason = _skip_reason(
                index,
                is_write=is_write,
                writes_used=writes_used,
                writes_left=writes_left,
                is_document_lookup=is_document_lookup,
                doc_calls_used=doc_calls_used,
                doc_calls_left=doc_calls_left,
                awaiting_otp=ui_action == OTP_INPUT,
            )
            if reason is not None:
                results.append(skipped_result(call, reason))
                continue
            request = _CallRequest(
                conversation_id, message_id, call, spec, request_id, time.perf_counter()
            )
            result = self._execute_call(request)
            results.append(result)
            writes_used += is_write
            doc_calls_used += is_document_lookup
            ui_action = ui_action or result.ui_action
        return BatchResult(
            tuple(results),
            writes_used,
            ui_action,
            doc_calls_used,
            sum(r.prompt_tokens for r in results),
        )

    def _execute_call(self, request: _CallRequest) -> ToolResult:
        try:
            with self._rc.session_factory() as session:
                result = self._run_in_transaction(session, request)
                session.commit()
                return result
        except Exception as exc:
            logger.error("tool call failed", extra={"tool": request.name, **_error_facts(exc)})
            return self._record_unexpected_error(request)

    def _run_in_transaction(self, session: Session, request: _CallRequest) -> ToolResult:
        try:
            ctx = build_action_context(
                session,
                request.conversation_id,
                channel="agent",
                policy_mode=self._rc.settings.policy_mode,
                request_id=request.request_id,
            )
        except DomainError as exc:
            # No conversation, so no trace row to attach.
            return error_result(request.call.id, request.name, exc.code, exc.message)
        set_rls_context(
            session,
            authenticated=ctx.identity_level == "authenticated",
            department=ctx.department_code,
            role=ctx.role,
        )

        args, errors = parse_arguments(request.spec, request.call.arguments)
        args_json = args.model_dump(mode="json") if args is not None else None
        existing = trace.find_invocation(session, request.conversation_id, request.stored_call_id)
        if existing is not None:
            return _replay(existing, request, args_json)

        invocation = trace.start_invocation(
            session,
            self._rc.clock,
            conversation_id=request.conversation_id,
            message_id=request.message_id,
            tool_call_id=request.stored_call_id,
            tool_name=request.name,
            arguments=args_json or {},
        )
        attempt = _Attempt(session, ctx, request, invocation)
        if request.spec is None or args is None:
            return self._finish_invalid(attempt, errors)
        return self._decide(attempt, request.spec, args)

    @staticmethod
    def _finish_invalid(attempt: _Attempt, errors: ArgumentErrors) -> ToolResult:
        return attempt.finish(
            result_content("invalid_args", {"errors": errors}), InvocationDecision.INVALID_ARGS
        )

    def _decide(self, attempt: _Attempt, spec: ToolSpec, args: Any) -> ToolResult:
        refusal = _refuse_for_identity(attempt, spec)
        if refusal is not None:
            return refusal
        natural_key = spec.natural_key(attempt.ctx, args) if spec.natural_key else None
        repeated = _answer_from_earlier(attempt, natural_key)
        if repeated is not None:
            return repeated
        return self._call_handler(attempt, spec, args, natural_key)

    def _call_handler(
        self, attempt: _Attempt, spec: ToolSpec, args: Any, natural_key: str | None
    ) -> ToolResult:
        env = ToolEnv(
            attempt.session,
            attempt.ctx,
            self._policy,
            self._rc.clock,
            self._rc.rng,
            self._rc.settings,
        )
        try:
            # The savepoint keeps the trace row when the service fails half-way.
            with attempt.session.begin_nested():
                outcome = spec.handler(env, args)
        except DomainError as exc:
            return attempt.finish(
                result_content("error", {"code": exc.code, "message": exc.message}),
                InvocationDecision.ERROR,
            )
        return _finish_with_outcome(attempt, spec, outcome, natural_key)

    def _record_unexpected_error(self, request: _CallRequest) -> ToolResult:
        """Trace row for an unexpected failure, in a new transaction because the first one was
        rolled back. A database outage propagates; any other failure is logged and the model
        still gets a generic answer."""
        try:
            with self._rc.session_factory() as session:
                self._insert_error_row(session, request)
                session.commit()
        except (OperationalError, InterfaceError):
            raise
        except Exception as exc:
            logger.error("could not record tool error", extra=_error_facts(exc))
        return error_result(request.call.id, request.name, "internal_error", _GENERIC_ERROR)

    def _insert_error_row(self, session: Session, request: _CallRequest) -> None:
        if trace.find_invocation(session, request.conversation_id, request.stored_call_id):
            return
        args, _ = parse_arguments(request.spec, request.call.arguments)
        row = trace.start_invocation(
            session,
            self._rc.clock,
            conversation_id=request.conversation_id,
            message_id=request.message_id,
            tool_call_id=request.stored_call_id,
            tool_name=request.name,
            arguments=args.model_dump(mode="json") if args is not None else {},
        )
        trace.finish_invocation(
            session,
            row,
            decision=InvocationDecision.ERROR,
            guard_outcome="allow",
            result=result_content("error", {"code": "internal_error", "message": _GENERIC_ERROR}),
        )
