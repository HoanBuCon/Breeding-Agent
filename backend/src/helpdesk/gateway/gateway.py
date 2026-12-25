"""Tool Gateway: where tool calls from the LLM become, or fail to become, actions.

What it guarantees (ADR-006, ADR-017):

* Every call in a batch gets exactly one result, in order, so the history sent to the LLM never
  has a tool call without its ToolMessage. Skipped calls included.
* Identity comes from an ``ActionContext`` rebuilt from the database for each call.
* One transaction per call: the ``tool_invocations`` row, the service's changes and the audit
  row commit or roll back together. A policy denial is a normal return, so its audit row commits.
* Arguments are validated before use and never echoed back; secrets are not logged.

Document lookups run in Agent 67, which holds the documents. A lookup that passed every check and
has no outcome yet leaves no row: the batch stops with ``LookupNeeded`` and is sent again with the
outcome, where the calls before it return their stored results (layer 1).

Accounts kept in an external system (``RunContext.directory``): a tool that names whose account it
depends on (``ToolSpec.account_of``) is preceded by a read over there, outside any transaction.
When the rules allow a change, the call is committed as ``waiting`` together with the pending
operation, and the change is carried out after that commit (``services/integration``).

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
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import Session

from helpdesk.contract.limits import MAX_DOC_CALLS_PER_TURN
from helpdesk.contract.results import skipped_result
from helpdesk.contract.tools import (
    OTP_INPUT,
    BatchResult,
    LookupNeeded,
    LookupOutcome,
    Lookups,
    LookupSearch,
    ToolCall,
    ToolResult,
)
from helpdesk.core.db import database_text
from helpdesk.core.directory import DirectoryError
from helpdesk.core.errors import DomainError
from helpdesk.core.logging import error_facts
from helpdesk.core.run_context import RunContext
from helpdesk.core.tool_content import result_content, safe_tool_name
from helpdesk.gateway.tool_arguments import ArgumentErrors, parse_arguments
from helpdesk.gateway.tools.registry import ToolEnv, ToolOutcome, ToolRegistry, ToolSpec
from helpdesk.models.conversations import ToolInvocation
from helpdesk.models.enums import ExternalOperationState, InvocationDecision, InvocationState
from helpdesk.policy.context import ActionContext
from helpdesk.policy.decision import Outcome
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.audit import assert_safe_json
from helpdesk.services.context import build_action_context
from helpdesk.services.conversation import trace
from helpdesk.services.identity.secret_filter import redact_secrets
from helpdesk.services.integration.identity_operations import (
    PENDING_RESULT,
    IdentityOperations,
    Observation,
    manual_result,
    unreadable_message,
)
from helpdesk.services.result import PendingChange

logger = logging.getLogger(__name__)

MAX_CALLS_PER_BATCH = 4

STORED_TRACE_KEY = "trace"
_GENERIC_ERROR = "Đã có lỗi hệ thống khi thực hiện thao tác. Vui lòng thử lại sau."
_ID_CONFLICT = "Mã lời gọi công cụ bị dùng lại cho lời gọi khác."
_LOGIN_HINT = "Bạn cần đăng nhập để dùng chức năng này."
_VERIFY_HINT = "Bạn cần xác minh danh tính bằng mã OTP trước khi dùng chức năng này."
_GUARD_OUTCOMES: tuple[Outcome, ...] = ("denied", "needs_verification", "needs_approval")
# A write answered with one of these changed nothing, so it costs no write allowance: the model
# still has to be able to correct its arguments or open a ticket (FR-AGT-09).
_REFUSED_STATUSES = frozenset({"denied", "invalid_args"})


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
    lookup: LookupOutcome | None = None

    @property
    def name(self) -> str:
        return safe_tool_name(self.call.name)

    @property
    def stored_call_id(self) -> str:
        return _stored_call_id(self.message_id, self.call)


class _LookupNotRunError(Exception):
    """Every check passed and Agent 67 has yet to run the lookup: nothing may be stored."""

    def __init__(self, needed: LookupNeeded) -> None:
        super().__init__(needed.call_id)
        self.needed = needed


class _LookupFailedError(Exception):
    """The lookup failed in Agent 67, which logged why."""


@dataclass(slots=True)
class _External:
    """What one call has to do with the external account system."""

    # What was read before the transaction, or why it could not be read
    observed: Observation | DirectoryError | None = None
    # ``(operation id, attempt)`` recorded in the transaction, to carry out after its commit
    recorded: tuple[int, int] | None = None


@dataclass(slots=True)
class _Attempt:
    """One call inside its transaction, with the ``started`` trace row already inserted."""

    session: Session
    ctx: ActionContext
    request: _CallRequest
    invocation: ToolInvocation
    external: _External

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
        existing.state != InvocationState.STARTED.value
        and existing.tool_name == request.name
        and (existing.decision == InvocationDecision.INVALID_ARGS.value) == invalid
        and (invalid or existing.arguments == args_json)
    )


def _replay(
    existing: ToolInvocation, request: _CallRequest, args_json: dict[str, Any] | None
) -> ToolResult:
    if not _is_same_call(existing, request, args_json):
        logger.warning("tool call id conflict", extra={"tool": request.name})
        return _error_result(request.call.id, request.name, "tool_call_conflict", _ID_CONFLICT)
    return _result_from_row(existing, request.call)


def _result_from_row(row: ToolInvocation, call: ToolCall) -> ToolResult:
    stored = dict(row.result or {})
    ui_action = stored.pop("ui_action", None)
    stored.pop(STORED_TRACE_KEY, None)
    return ToolResult(call.id, safe_tool_name(call.name), stored, ui_action)


def _error_result(call_id: str, tool_name: str, code: str, message: str) -> ToolResult:
    return ToolResult(
        call_id, tool_name, result_content("error", {"code": code, "message": message})
    )


def recorded_result(
    session: Session, conversation_id: int, message_id: int, call: ToolCall
) -> ToolResult | None:
    """The result of a call that already ran for this assistant message, or None."""
    row = trace.find_invocation(session, conversation_id, _stored_call_id(message_id, call))
    if row is None or row.state == InvocationState.STARTED.value:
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
    waiting = trace.find_waiting_by_natural_key(attempt.session, natural_key)
    if waiting is not None:
        # Still not done: the same answer as the call that asked first, never "already done".
        return attempt.finish(
            waiting.result or {},
            InvocationDecision(waiting.decision),
            guard=_guard_outcome(waiting.guard_outcome),
        )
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


def _finish_lookup(attempt: _Attempt, args: Any) -> ToolResult:
    lookup = attempt.request.lookup
    if lookup is None:
        needed = LookupNeeded(attempt.request.call.id, args.model_dump(mode="json"))
        raise _LookupNotRunError(needed)
    if lookup.status is None:
        raise _LookupFailedError
    assert_safe_json(lookup.data, "tool data")
    assert_safe_json(lookup.trace, "tool trace")
    return attempt.finish(
        result_content(lookup.status, lookup.data),
        InvocationDecision.ALLOW,
        prompt_tokens=lookup.prompt_tokens,
        trace_data=lookup.trace,
    )


def _finish_manual(attempt: _Attempt, change: PendingChange, ticket_number: str) -> ToolResult:
    """No natural key: asking again reports the same ticket, never an earlier success."""
    decision = change.decision
    content = manual_result(ticket_number)
    return attempt.finish(
        {**content, "policy": {"rule_ids": list(decision.rule_ids), "hint": ""}},
        InvocationDecision(decision.outcome),
        guard=decision.guard_outcome,
        rule_ids=decision.rule_ids,
        shadow_violations=decision.shadow_violations,
    )


def _finish_pending(
    attempt: _Attempt, change: PendingChange, natural_key: str | None, *, is_new: bool
) -> ToolResult:
    """The call waits with its operation. A repeat of an operation that is already pending only
    reports it: the key and the wait belong to the call that recorded it."""
    decision = change.decision
    result = attempt.finish(
        {**PENDING_RESULT, "policy": {"rule_ids": list(decision.rule_ids), "hint": ""}},
        InvocationDecision(decision.outcome),
        guard=decision.guard_outcome,
        rule_ids=decision.rule_ids,
        shadow_violations=decision.shadow_violations,
        natural_key=natural_key if is_new else None,
    )
    if is_new:
        trace.hold_invocation(attempt.session, attempt.invocation)
    return result


class ToolGateway:
    def __init__(
        self, run_context: RunContext, registry: ToolRegistry, policy: PolicyEngine
    ) -> None:
        self._rc = run_context
        self._registry = registry
        self._policy = policy
        self._operations = IdentityOperations.of(run_context, policy)

    def execute_batch(
        self,
        conversation_id: int,
        message_id: int,
        calls: Sequence[ToolCall],
        *,
        writes_left: int,
        request_id: str,
        doc_calls_left: int = MAX_DOC_CALLS_PER_TURN,
        lookups: Lookups | None = None,
    ) -> BatchResult | LookupNeeded:
        """Run the calls of one assistant message in order; the caller holds the conversation
        lock. Raises only when the database itself is unavailable."""
        results: list[ToolResult] = []
        writes_used = 0
        doc_calls_used = 0
        ui_action: str | None = None
        lookups = lookups or {}
        # A lookup sent back with the batch may already be stored, and a replayed result carries
        # no tokens: they are counted from the outcome, once.
        lookup_tokens: dict[str, int] = {}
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
            lookup = lookups.get(call.id) if is_document_lookup else None
            elapsed_in_lookup = lookup.latency_ms / 1000 if lookup else 0
            request = _CallRequest(
                conversation_id,
                message_id,
                call,
                spec,
                request_id,
                time.perf_counter() - elapsed_in_lookup,
                lookup,
            )
            result = self._execute_call(request)
            if isinstance(result, LookupNeeded):
                return result
            if lookup is not None and call.id not in lookup_tokens:
                lookup_tokens[call.id] = lookup.prompt_tokens
                result = replace(result, prompt_tokens=lookup.prompt_tokens)
            results.append(result)
            writes_used += is_write and result.status not in _REFUSED_STATUSES
            doc_calls_used += is_document_lookup
            ui_action = ui_action or result.ui_action
        return BatchResult(
            tuple(results),
            writes_used,
            ui_action,
            doc_calls_used,
            sum(r.prompt_tokens for r in results),
        )

    def _execute_call(self, request: _CallRequest) -> ToolResult | LookupNeeded:
        try:
            external = _External(observed=self._observe(request))
            with self._rc.session_factory() as session:
                result = self._run_in_transaction(session, request, external)
                session.commit()
        except _LookupNotRunError as pending:
            return pending.needed  # leaving the session block rolled the ``started`` row back
        except Exception as exc:
            logger.error("tool call failed", extra={"tool": request.name, **error_facts(exc)})
            return self._record_unexpected_error(request)
        if external.recorded is None:
            return result
        return self._carry_out(request, external.recorded, result)

    def _observe(self, request: _CallRequest) -> Observation | DirectoryError | None:
        """The account this call depends on, as the external system has it now. None when there
        is nothing to read: no external system, or a call that will not reach the rules."""
        spec = request.spec
        if self._operations is None or spec is None or spec.account_of is None:
            return None
        args, _ = parse_arguments(spec, request.call.arguments)
        if args is None:
            return None
        with self._rc.session_factory() as session:
            try:
                ctx = self._open_context(session, request)
            except DomainError:
                return None  # reported by the transaction
            if trace.find_invocation(session, request.conversation_id, request.stored_call_id):
                return None
            key = spec.natural_key(ctx, args) if spec.natural_key else None
            if key and (
                trace.find_waiting_by_natural_key(session, key)
                or trace.find_done_by_natural_key(session, key)
            ):
                return None
        try:
            return self._operations.observe(spec.account_of(ctx), changing=spec.access != "read")
        except DirectoryError as exc:
            logger.warning("account system not readable", extra={"tool": request.name})
            return exc

    def _carry_out(
        self, request: _CallRequest, recorded: tuple[int, int], waiting: ToolResult
    ) -> ToolResult:
        """Do the recorded change now; the answer says it is still pending unless it is over."""
        assert self._operations is not None  # noqa: S101 - nothing is recorded without it
        try:
            self._operations.carry_out(*recorded)
            with self._rc.session_factory() as session:
                finished = recorded_result(
                    session, request.conversation_id, request.message_id, request.call
                )
        except Exception as exc:
            # The operation is committed and the worker takes it up, so "pending" stays true.
            logger.error(
                "external operation failed", extra={"tool": request.name, **error_facts(exc)}
            )
            return waiting
        return finished or waiting

    def _open_context(self, session: Session, request: _CallRequest) -> ActionContext:
        return build_action_context(
            session,
            request.conversation_id,
            channel="agent",
            policy_mode=self._rc.settings.policy_mode,
            request_id=request.request_id,
        )

    def _run_in_transaction(
        self, session: Session, request: _CallRequest, external: _External
    ) -> ToolResult:
        try:
            ctx = self._open_context(session, request)
        except DomainError as exc:
            # No conversation, so no trace row to attach.
            return _error_result(request.call.id, request.name, exc.code, exc.message)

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
        attempt = _Attempt(session, ctx, request, invocation, external)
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
        if spec.handler is None:
            result = _finish_lookup(attempt, args)
            self._record_searches(attempt)
            return result
        observed = attempt.external.observed
        if isinstance(observed, DirectoryError):
            # FR-IDP-01: never decide on the copy.
            message = unreadable_message(observed, reading=spec.access == "read")
            return attempt.finish(
                result_content("error", {"code": observed.code, "message": message}),
                InvocationDecision.ERROR,
            )
        refresh = self._operations.refresher(observed) if self._operations else None
        env = ToolEnv(
            attempt.session,
            attempt.ctx,
            self._policy,
            self._rc.clock,
            self._rc.rng,
            self._rc.settings,
            external=refresh,
        )
        recorded = None
        try:
            # The savepoint keeps the trace row when the service fails half-way.
            with attempt.session.begin_nested():
                outcome = spec.handler(env, args)
                if outcome.pending is not None:
                    assert self._operations is not None  # noqa: S101 - only with ``external``
                    recorded = self._operations.record(
                        attempt.session,
                        outcome.pending,
                        observed,
                        tool_invocation_id=attempt.invocation.id,
                    )
        except DomainError as exc:
            return attempt.finish(
                result_content("error", {"code": exc.code, "message": exc.message}),
                InvocationDecision.ERROR,
            )
        if recorded is None or outcome.pending is None:
            return _finish_with_outcome(attempt, spec, outcome, natural_key)
        operation, is_new = recorded
        if operation.state == ExternalOperationState.MANUAL.value:
            return _finish_manual(attempt, outcome.pending, operation.params["ticket_number"])
        result = _finish_pending(attempt, outcome.pending, natural_key, is_new=is_new)
        if is_new:
            attempt.external.recorded = operation.id, operation.attempts
        return result

    def _record_searches(self, attempt: _Attempt) -> None:
        """One row under the lookup for each query it sent to retrieval (FR-AUD-02). The model
        wrote the query, so it is filtered like its other free text."""
        lookup = attempt.request.lookup
        searches: Sequence[LookupSearch] = lookup.searches if lookup else ()
        for position, search in enumerate(searches, start=1):
            query = redact_secrets(
                attempt.session,
                attempt.request.conversation_id,
                database_text(search.query),
                clock=self._rc.clock,
                secret=self._rc.settings.app_secret_key.get_secret_value(),
                only_password_like=True,
            ).text
            trace.add_search_record(
                attempt.session,
                self._rc.clock,
                attempt.invocation,
                position,
                arguments={"query": query, "idea": search.idea, "round": search.round},
                result=result_content(
                    "ok",
                    {
                        "retrieval_mode": search.retrieval_mode,
                        "retrieved": [{"ref": ref} for ref in search.refs],
                    },
                ),
            )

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
            logger.error("could not record tool error", extra=error_facts(exc))
        return _error_result(request.call.id, request.name, "internal_error", _GENERIC_ERROR)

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
