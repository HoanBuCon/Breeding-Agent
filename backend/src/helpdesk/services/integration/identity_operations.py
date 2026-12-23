"""Changes of an external account system, in two steps (ADR-021, FR-EXE-01..07).

Every caller (tool gateway, approval API, worker) goes the same way:

1. ``observe`` reads the account over there, with no transaction open.
2. In the caller's transaction the service takes its usual locks, refreshes the copy here
   (``refresher``), asks the rules, and returns a ``PendingChange``; ``record`` stores it as a
   ``pending`` operation, which the caller commits.
3. ``carry_out`` sends the commands, reads the account again, and in a new transaction writes
   down the result.

No transaction and no row or advisory transaction lock is held during a call over there.

Who may act on a pending operation: the one who recorded it, until ``next_attempt_at``; after
that the worker, which moves it forward and counts ``attempts``. Every write of an operation
checks that count, so somebody who was overtaken changes nothing.

Before an operation is taken up again the rules are asked again, unless a command already went
out and either the change is visible over there (only writing it down is left) or it is a
password reset, which must be finished with a new password.

Functions that take a ``session`` run in the caller's transaction and never commit; the others
open and commit their own.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final, Self

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.directory import (
    DirectoryAccount,
    DirectoryAdapter,
    DirectoryError,
    DirectoryRejectedError,
    TemporaryDirectoryError,
)
from helpdesk.core.errors import DomainError, UnauthenticatedError
from helpdesk.core.rng import Rng
from helpdesk.core.run_context import RunContext
from helpdesk.models.access import Group, Resource
from helpdesk.models.conversations import ToolInvocation
from helpdesk.models.enums import (
    AccountStatus,
    ApprovalStatus,
    AssignedGroup,
    AuditOutcome,
    ConversationEventKind,
    ExternalOperationKind,
    ExternalOperationState,
    InvocationDecision,
)
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Account
from helpdesk.policy.context import ActionContext
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.context import (
    build_action_context,
    build_portal_context,
    system_context,
)
from helpdesk.services.conversation import events, trace
from helpdesk.services.integration.identity_copy import refresh_copy
from helpdesk.services.integration.identity_steps import (
    Step,
    group_of,
    refusal_of_account,
    step_of,
)
from helpdesk.services.requests import approvals
from helpdesk.services.result import PendingChange, RefreshCopy, result_content
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets.filing import MAX_SUBJECT_CHARS, TicketDraft, open_own_ticket

MAX_ATTEMPTS = 5  # FR-EXE-06
# Longer than all the calls of one attempt can take, each limited to CALL_TIMEOUT_SECONDS
LEASE = timedelta(seconds=60)
FIRST_RETRY_DELAY = timedelta(seconds=30)  # doubled after every further failure

_ADDING = (ExternalOperationKind.GRANT_ACCESS, ExternalOperationKind.EXECUTE_APPROVAL)

UNREACHABLE_MESSAGE = (
    "Không liên lạc được hệ thống tài khoản nên chưa thể thực hiện thao tác. Chưa có gì thay "
    "đổi, vui lòng thử lại sau."
)
_REFUSED_MESSAGE = (
    "Hệ thống tài khoản không cho đọc tài khoản này nên chưa thể thực hiện thao tác. Chưa có gì "
    "thay đổi, bộ phận IT cần hỗ trợ."
)
_UNREADABLE_MESSAGE = (
    "Không đọc được trạng thái tài khoản từ hệ thống tài khoản nên chưa trả lời được. Không suy "
    "đoán trạng thái, vui lòng thử lại sau."
)
PENDING_RESULT: Final = result_content(
    "error",
    {
        "code": "pending_external",
        "message": "Yêu cầu đã được ghi nhận nhưng CHƯA hoàn tất vì hệ thống tài khoản chưa xác "
        "nhận. Hệ thống sẽ tự làm tiếp và báo kết quả sau. Không được nói là đã xong.",
    },
)
_FAILED_MESSAGE = "Chưa thực hiện được yêu cầu. Bộ phận IT đã nhận ticket để xử lý."
_UNDELIVERED_NOTE = " Mật khẩu có thể đã bị đổi mà người dùng chưa nhận được mật khẩu mới."

logger = logging.getLogger(__name__)


def unreadable_message(error: DirectoryError, *, reading: bool) -> str:
    """What a tool says when the account could not be read; ``reading`` when it only looks."""
    if reading:
        return _UNREADABLE_MESSAGE
    if isinstance(error, DirectoryRejectedError):
        return _REFUSED_MESSAGE
    return UNREACHABLE_MESSAGE


class _Overtaken(Exception):
    """Somebody else has the operation now, or it is over."""


@dataclass(frozen=True)
class Observation:
    """What the external system said about one account a moment ago."""

    employee_id: int
    account_id: int
    state: DirectoryAccount
    read_at: datetime


class IdentityOperations:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        clock: Clock,
        rng: Rng,
        policy: PolicyEngine,
        directory: DirectoryAdapter,
    ) -> None:
        self._sessions = session_factory
        self._clock = clock
        self._rng = rng
        self._policy = policy
        self._directory = directory

    @classmethod
    def of(cls, rc: RunContext, policy: PolicyEngine) -> Self | None:
        """None when accounts are kept in this database: changes are then made in place."""
        if rc.directory is None:
            return None
        return cls(rc.session_factory, rc.clock, rc.rng, policy, rc.directory)

    def observe(self, employee_id: int | None) -> Observation | None:
        """Read the account of an employee over there; None when they have none to read. Raises
        ``DirectoryError``: the copy here is never used instead (FR-IDP-01)."""
        with self._sessions() as session:
            account = session.scalars(
                select(Account).where(Account.employee_id == employee_id)
            ).first()
            if account is None or account.status == AccountStatus.NOT_PROVISIONED.value:
                return None
            found = account.employee_id, account.id, account.username
        return self._read(*found)

    def _read(self, employee_id: int, account_id: int, username: str) -> Observation:
        read_at = self._clock.now()
        return Observation(employee_id, account_id, self._directory.read_account(username), read_at)

    def observe_approval(self, number: str, approver_id: int) -> Observation | None:
        """``observe`` for whoever would benefit, when ``approver_id`` can still decide the
        request and approving it would change the external system; else None, so that a stranger
        learns nothing from the answer."""
        with self._sessions() as session:
            approval = session.scalars(
                select(ApprovalRequest).where(
                    ApprovalRequest.number == number,
                    ApprovalRequest.approver_id == approver_id,
                    ApprovalRequest.status == ApprovalStatus.PENDING.value,
                )
            ).first()
            if approval is None:
                return None
            account_id = approval.action_params.get("beneficiary_account_id")
            employee_id = session.scalars(
                select(Account.employee_id).where(Account.id == account_id)
            ).first()
        return None if employee_id is None else self.observe(employee_id)

    def refresher(self, observation: Observation | None) -> RefreshCopy:
        """What a service calls under its locks, before the rules look at the account."""

        def refresh(session: Session) -> None:
            if observation is None:
                return
            refresh_copy(
                session,
                self._clock,
                observation.account_id,
                observation.state,
                read_at=observation.read_at,
                unrecorded_groups=_groups_pending(session, observation.account_id, *_ADDING),
                leaving_groups=_groups_pending(
                    session, observation.account_id, ExternalOperationKind.REVOKE_ACCESS
                ),
            )

        return refresh

    def record(
        self,
        session: Session,
        change: PendingChange,
        observation: Observation | None,
        *,
        tool_invocation_id: int | None = None,
        approval_id: int | None = None,
    ) -> tuple[ExternalOperation, bool]:
        """The pending operation for ``change`` and whether it is new: the same change that is
        still pending is returned instead of a second one (FR-EXE-04). The caller holds the locks
        under which the service decided."""
        if observation is None or observation.employee_id != change.employee_id:
            raise DomainError(
                "directory_state_stale", "Trạng thái tài khoản vừa thay đổi, vui lòng thử lại."
            )
        existing = session.scalars(
            select(ExternalOperation).where(
                ExternalOperation.kind == change.kind.value,
                ExternalOperation.employee_id == change.employee_id,
                ExternalOperation.target_code == change.target_code,
                ExternalOperation.state == ExternalOperationState.PENDING.value,
            )
        ).first()
        if existing is not None:
            return existing, False
        now = self._clock.now()
        operation = ExternalOperation(
            kind=change.kind.value,
            employee_id=change.employee_id,
            account_id=change.account_id,
            target_code=change.target_code,
            params=dict(change.params),
            context=change.context.model_dump(mode="json"),
            decision=change.decision.model_dump(mode="json"),
            state=ExternalOperationState.PENDING.value,
            attempts=1,
            next_attempt_at=now + LEASE,
            command_sent=False,
            tool_invocation_id=tool_invocation_id,
            approval_id=approval_id,
            created_at=now,
        )
        session.add(operation)
        session.flush()
        return operation, True

    def carry_out(self, operation_id: int, attempt: int, *, resumed: bool = False) -> None:
        """Make the change over there and write it down. A failure is stored with the operation,
        not raised; after a defect the lease brings the operation back. ``resumed`` is for anyone
        but the recorder: the rules are asked again and the requester's conversation is told how
        it ended."""
        operation = self._load(operation_id, attempt)
        if operation is None:
            return
        try:
            try:
                self._attempt(operation, resumed=resumed)
            except DirectoryRejectedError as error:
                self._give_up(operation, error.code, notify=resumed)
            except DomainError as error:
                self._postpone(operation, error.code, notify=resumed)
        except _Overtaken:
            logger.info("external operation taken over", extra={"operation": operation_id})
        except Exception:
            logger.exception("external operation failed", extra={"operation": operation_id})

    def outcome(self, operation_id: int) -> tuple[ExternalOperationState, str | None]:
        """Where an operation stands, and the ticket that records how it ended."""
        with self._sessions() as session:
            operation = session.get_one(ExternalOperation, operation_id)
        return ExternalOperationState(operation.state), operation.params.get("ticket_number")

    def resume_due(self, ensure_lock: Callable[[], None]) -> None:
        """Take up every pending operation whose holder is gone or whose retry time has come."""
        with self._sessions() as session:
            due = session.scalars(
                select(ExternalOperation.id)
                .where(
                    ExternalOperation.state == ExternalOperationState.PENDING.value,
                    ExternalOperation.next_attempt_at <= self._clock.now(),
                )
                .order_by(ExternalOperation.id)
            ).all()
        for operation_id in due:
            ensure_lock()
            try:
                self._resume(operation_id)
            except Exception:
                # The lease brings it back; the others must not wait for it.
                logger.exception("external operation failed", extra={"operation": operation_id})

    def _resume(self, operation_id: int) -> None:
        attempt = self._claim(operation_id)
        if attempt is None:
            return
        if attempt <= MAX_ATTEMPTS:
            self.carry_out(operation_id, attempt, resumed=True)
            return
        # The last allowed attempt never reported back.
        operation = self._load(operation_id, attempt)
        if operation is not None:
            self._give_up(operation, operation.last_error or "interrupted", notify=True)

    def _claim(self, operation_id: int) -> int | None:
        now = self._clock.now()
        with self._sessions() as session:
            attempt = session.execute(
                update(ExternalOperation)
                .where(
                    ExternalOperation.id == operation_id,
                    ExternalOperation.state == ExternalOperationState.PENDING.value,
                    ExternalOperation.next_attempt_at <= now,
                )
                .values(attempts=ExternalOperation.attempts + 1, next_attempt_at=now + LEASE)
                .returning(ExternalOperation.attempts)
            ).scalar_one_or_none()
            session.commit()
        return attempt

    def _load(self, operation_id: int, attempt: int) -> ExternalOperation | None:
        with self._sessions() as session:
            operation = session.get(ExternalOperation, operation_id)
        if operation is None or not _is_held(operation, attempt):
            return None
        return operation

    def _attempt(self, operation: ExternalOperation, *, resumed: bool) -> None:
        step = step_of(operation)
        with self._sessions() as session:
            username = session.get_one(Account, operation.account_id).username
            group = group_of(session, operation)
        if resumed and not self._still_wanted(operation, step, username, group):
            return
        self._mark_command_sent(operation)
        secret = step.send(self._directory, username, group, self._rng)
        if not step.confirmed(self._directory.read_account(username), group):
            raise TemporaryDirectoryError("Hệ thống tài khoản chưa ghi nhận thay đổi.")
        self._complete(operation, step, secret, notify=resumed)

    def _still_wanted(
        self, operation: ExternalOperation, step: Step, username: str, group: str | None
    ) -> bool:
        """Whether to go on with an operation that was left (FR-EXE-05). When not, it is closed
        here."""
        observation = self._read(operation.employee_id, operation.account_id, username)
        with self._sessions() as session:
            current = self._lock(session, operation)
            self.refresher(observation)(session)
            account = session.get_one(Account, current.account_id)
            wanted = current.command_sent and (
                step.must_finish or step.present(observation.state, account, group)
            )
            if not wanted:
                wanted = self._ask_again(session, current, step, account)
            session.commit()
        return wanted

    def _ask_again(
        self, session: Session, operation: ExternalOperation, step: Step, account: Account
    ) -> bool:
        ctx = _context_now(session, operation)
        state = SqlStateView(session, judging=ExternalOperationKind(operation.kind))
        action = step.action(operation)
        decision = self._policy.check(action, ctx, state)
        reason = decision.reason if decision.outcome != "allow" else None
        if reason is None and not operation.target_code:
            reason = refusal_of_account(account)
        if reason is None:
            return True
        self._refused(session, operation, step, ctx, decision, reason)
        return False

    def _refused(
        self,
        session: Session,
        operation: ExternalOperation,
        step: Step,
        ctx: ActionContext,
        decision: Decision,
        reason: str,
    ) -> None:
        """Close an operation the rules no longer allow."""
        self._audit_end(
            session, operation, step, ctx, AuditOutcome.DENIED, decision, {"reason": reason}
        )
        if operation.approval_id is not None:
            approval = session.get_one(ApprovalRequest, operation.approval_id)
            approvals.close_failed_execution(session, ctx, approval, reason, clock=self._clock)
        else:
            ticket = self._file_for_it(session, operation, step, reason)
            _keep_ticket_number(operation, ticket.number)
            self._report_failure(
                session, operation, ticket, InvocationDecision.DENIED, decision, notify=True
            )
        self._close(operation, ExternalOperationState.FAILED, reason)

    def _give_up(self, operation: ExternalOperation, reason: str, *, notify: bool) -> None:
        with self._sessions() as session:
            current = self._lock(session, operation)
            self._give_up_locked(session, current, reason, notify=notify)
            session.commit()

    def _give_up_locked(
        self, session: Session, operation: ExternalOperation, reason: str, *, notify: bool
    ) -> None:
        """FR-EXE-06: stop trying, hand over to an IT admin and tell the requester."""
        step = step_of(operation)
        ctx = ActionContext.model_validate(operation.context)
        decision = Decision.model_validate(operation.decision)
        ticket = self._file_for_it(session, operation, step, reason)
        _keep_ticket_number(operation, ticket.number)
        details = {
            "result": "external_failed",
            "reason": reason,
            "attempts": operation.attempts,
            "ticket_number": ticket.number,
        }
        self._audit_end(session, operation, step, ctx, AuditOutcome.ERROR, decision, details)
        if operation.approval_id is not None:
            approval = session.get_one(ApprovalRequest, operation.approval_id)
            approvals.close_failed_execution(session, ctx, approval, reason, clock=self._clock)
        else:
            self._report_failure(
                session, operation, ticket, InvocationDecision.ERROR, decision, notify=notify
            )
        self._close(operation, ExternalOperationState.FAILED, reason)

    def _postpone(self, operation: ExternalOperation, reason: str, *, notify: bool) -> None:
        with self._sessions() as session:
            current = self._lock(session, operation)
            if current.attempts >= MAX_ATTEMPTS:
                self._give_up_locked(session, current, reason, notify=notify)
            else:
                delay = FIRST_RETRY_DELAY * 2 ** (current.attempts - 1)
                current.next_attempt_at = self._clock.now() + delay
                current.last_error = reason
            session.commit()
        logger.warning(
            "external operation not done",
            extra={"operation": operation.id, "reason": reason},
        )

    def _mark_command_sent(self, operation: ExternalOperation) -> None:
        """Committed before the first command, so that a death after it is not mistaken for
        nothing having happened."""
        with self._sessions() as session:
            current = _lock_row(session, operation)
            current.command_sent = True
            session.commit()

    def _complete(
        self, operation: ExternalOperation, step: Step, secret: str | None, *, notify: bool
    ) -> None:
        ctx = ActionContext.model_validate(operation.context)
        decision = Decision.model_validate(operation.decision)
        with self._sessions() as session:
            current = self._lock(session, operation)
            result = step.complete(session, current, ctx, decision, secret, self._clock)
            _keep_ticket_number(current, result.data["ticket_number"])
            _settle_invocation(
                session,
                current,
                result_content("ok", result.data, decision.rule_ids),
                InvocationDecision.ALLOW,
                decision,
            )
            # An executed approval announces itself.
            if notify and current.approval_id is None:
                title = step.subject(session, current).title
                self._tell(session, current, result.data["ticket_number"], f"Đã hoàn tất: {title}.")
            self._close(current, ExternalOperationState.DONE, None)
            session.commit()

    def _lock(self, session: Session, operation: ExternalOperation) -> ExternalOperation:
        """The locks the services take, in their order, then the operation row."""
        if operation.approval_id is None:
            lock_employee_quota(session, operation.employee_id)
        else:
            approvals.lock_approval(session, operation.approval_id)
        session.execute(
            select(Account.id).where(Account.id == operation.account_id).with_for_update()
        )
        return _lock_row(session, operation)

    def _close(
        self, operation: ExternalOperation, state: ExternalOperationState, error: str | None
    ) -> None:
        operation.state = state.value
        operation.last_error = error
        operation.finished_at = self._clock.now()

    def _audit_end(
        self,
        session: Session,
        operation: ExternalOperation,
        step: Step,
        ctx: ActionContext,
        outcome: AuditOutcome,
        decision: Decision,
        details: dict[str, Any],
    ) -> None:
        approval_id = operation.approval_id
        audit.record(
            session,
            self._clock,
            ctx,
            action=step.action_type.value,
            target_type="employee" if approval_id is None else "approval",
            target_id=operation.employee_id if approval_id is None else approval_id,
            outcome=outcome,
            decision=decision,
            details=details,
        )

    def _file_for_it(
        self, session: Session, operation: ExternalOperation, step: Step, reason: str
    ) -> Ticket:
        ctx = ActionContext.model_validate(operation.context)
        if operation.approval_id is not None:
            # The approver authorised it, but the ticket is the requester's.
            approval = session.get_one(ApprovalRequest, operation.approval_id)
            ctx = ActionContext(
                channel="system",
                authenticated_employee_id=operation.employee_id,
                conversation_id=session.get_one(Ticket, approval.ticket_id).conversation_id,
                policy_mode=ctx.policy_mode,
                request_id=ctx.request_id,
            )
        subject = step.subject(session, operation)
        description = (
            f"Chưa thực hiện được trên hệ thống tài khoản (mã lý do: {reason}). Cần kiểm tra và "
            "xử lý tay."
        )
        if step.must_finish and operation.command_sent:
            description += _UNDELIVERED_NOTE
        draft = TicketDraft(
            type=subject.type,
            service_code=None,
            category=subject.category,
            subcategory=subject.subcategory,
            subject=f"Chưa thực hiện được: {subject.title}"[:MAX_SUBJECT_CHARS],
            description=description,
            assigned_group=AssignedGroup.IT_ADMIN,
        )
        return open_own_ticket(session, ctx, draft, clock=self._clock)

    def _report_failure(
        self,
        session: Session,
        operation: ExternalOperation,
        ticket: Ticket,
        invocation_decision: InvocationDecision,
        decision: Decision,
        *,
        notify: bool,
    ) -> None:
        content = result_content(
            "error",
            {"code": "external_failed", "message": _FAILED_MESSAGE, "ticket_number": ticket.number},
        )
        _settle_invocation(session, operation, content, invocation_decision, decision)
        if notify:
            self._tell(session, operation, ticket.number, _FAILED_MESSAGE)

    def _tell(
        self, session: Session, operation: ExternalOperation, ticket_number: str, note: str
    ) -> None:
        """Through the outbox. Equal statuses: the note is the news."""
        conversation_id = ActionContext.model_validate(operation.context).conversation_id
        if conversation_id is None:
            return
        status = session.scalars(select(Ticket.status).where(Ticket.number == ticket_number)).one()
        events.publish(
            session,
            self._clock,
            conversation_id,
            ConversationEventKind.TICKET_STATUS_CHANGED,
            {
                "ticket_number": ticket_number,
                "from_status": status,
                "to_status": status,
                "note": note,
            },
        )


def _keep_ticket_number(operation: ExternalOperation, ticket_number: str) -> None:
    operation.params = {**operation.params, "ticket_number": ticket_number}


def _is_held(operation: ExternalOperation, attempt: int) -> bool:
    return operation.state == ExternalOperationState.PENDING.value and operation.attempts == attempt


def _lock_row(session: Session, operation: ExternalOperation) -> ExternalOperation:
    current = session.scalars(
        select(ExternalOperation).where(ExternalOperation.id == operation.id).with_for_update()
    ).one()
    if not _is_held(current, operation.attempts):
        raise _Overtaken
    return current


def _groups_pending(session: Session, account_id: int, *kinds: ExternalOperationKind) -> list[str]:
    """Groups of the resources that pending operations of these kinds are about."""
    return list(
        session.scalars(
            select(Group.code)
            .join(Resource, Resource.access_group_id == Group.id)
            .join(ExternalOperation, ExternalOperation.target_code == Resource.code)
            .where(
                ExternalOperation.account_id == account_id,
                ExternalOperation.state == ExternalOperationState.PENDING.value,
                ExternalOperation.kind.in_(kinds),
            )
        )
    )


def _context_now(session: Session, operation: ExternalOperation) -> ActionContext:
    """Who is asking, as the database has it now. An approval is carried out by the system."""
    stored = ActionContext.model_validate(operation.context)
    if operation.approval_id is not None:
        return stored
    if stored.channel == "portal":
        return _portal_context_now(session, operation.employee_id, stored)
    if stored.conversation_id is None:
        return stored
    now = build_action_context(
        session,
        stored.conversation_id,
        channel=stored.channel,
        policy_mode=stored.policy_mode,
        request_id=stored.request_id,
        require_active=False,
    )
    # The conversation may since have proved to be somebody else's.
    others = {
        name: None
        for name in ("authenticated_employee_id", "verified_employee_id")
        if getattr(now, name) != operation.employee_id
    }
    return now.model_copy(update=others)


def _portal_context_now(session: Session, employee_id: int, stored: ActionContext) -> ActionContext:
    """Somebody who is no longer an active employee counts as nobody."""
    try:
        return build_portal_context(
            session, employee_id, policy_mode=stored.policy_mode, request_id=stored.request_id
        )
    except UnauthenticatedError:
        return system_context(stored)


def _settle_invocation(
    session: Session,
    operation: ExternalOperation,
    content: dict[str, Any],
    invocation_decision: InvocationDecision,
    decision: Decision,
) -> None:
    """Replace the "waiting" answer of the tool call by how it ended."""
    if operation.tool_invocation_id is None:
        return
    row = session.get_one(ToolInvocation, operation.tool_invocation_id)
    done = invocation_decision is InvocationDecision.ALLOW
    trace.finish_invocation(
        session,
        row,
        decision=invocation_decision,
        guard_outcome=decision.guard_outcome,
        result=content,
        rule_ids=decision.rule_ids,
        shadow_violations=decision.shadow_violations,
        # A change that did not happen must stay repeatable.
        natural_key=row.natural_key if done else None,
        latency_ms=row.latency_ms,
    )
