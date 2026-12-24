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
out and either the change is visible over there (only writing it down is left) or it sets a
password, which must be finished with a new one.

A change of a privileged account is never sent: the service accounts are refused there. It is
recorded as ``manual`` with a ticket for an IT admin, and is written down only once the read-only
account shows it was made (FR-IDP-14): when the admin resolves the ticket on the desk, or by the
worker for a ticket resolved in an external desk.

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

from helpdesk.contract.enums import EmployeeRole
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
from helpdesk.core.tool_content import result_content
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
    TicketEventType,
    TicketStatus,
)
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Account, Employee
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
    LIFECYCLE_KINDS,
    STEPS,
    Aim,
    Step,
    Subject,
    step_of,
    unfinished_operations,
)
from helpdesk.services.requests import approvals, departure
from helpdesk.services.result import PendingChange, RefreshCopy
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import history
from helpdesk.services.tickets.filing import MAX_SUBJECT_CHARS, TicketDraft, open_own_ticket

MAX_ATTEMPTS = 5  # FR-EXE-06
# Longer than all the calls of one attempt can take, each limited to CALL_TIMEOUT_SECONDS
LEASE = timedelta(seconds=60)
MANUAL_CHECK_INTERVAL = timedelta(minutes=5)
FIRST_RETRY_DELAY = timedelta(seconds=30)  # doubled after every further failure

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
_PERSONAL_PARAMS = ("phone_number", "phone_token_hash")
_UNDELIVERED_NOTE = " Mật khẩu có thể đã bị đổi mà người dùng chưa nhận được mật khẩu mới."

_BUSY_MESSAGE = (
    "Người này đang có một thao tác tài khoản khác chờ hệ thống tài khoản xác nhận. Vui lòng "
    "thử lại sau ít phút."
)
_MANUAL_NOTE = "Yêu cầu đã được duyệt. Bộ phận IT sẽ thực hiện bằng tay, chưa hoàn tất."
_ENDED_TICKETS = [
    TicketStatus.RESOLVED.value,
    TicketStatus.CLOSED.value,
    TicketStatus.CANCELLED.value,
    TicketStatus.REJECTED.value,
]

logger = logging.getLogger(__name__)


def manual_result(ticket_number: str) -> dict[str, Any]:
    """The tool result of a change left to an IT admin."""
    return result_content(
        "error",
        {
            "code": "manual_required",
            "message": "Đây là tài khoản đặc quyền nên hệ thống không tự thay đổi. Yêu cầu đã "
            "chuyển bộ phận IT làm tay và CHƯA hoàn tất. Không được nói là đã xong.",
            "ticket_number": ticket_number,
        },
    )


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
    # None: the external system holds the account as privileged, so it is neither copied nor sent
    state: DirectoryAccount | None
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

    def observe(self, employee_id: int | None, *, changing: bool = False) -> Observation | None:
        """Read the account of an employee over there; None when they have none to read. Raises
        ``DirectoryError``: the copy here is never used instead (FR-IDP-01). With ``changing``, a
        privileged account is not read either, since the change will be made by hand."""
        with self._sessions() as session:
            account = session.scalars(
                select(Account).where(Account.employee_id == employee_id)
            ).first()
            if account is None or account.status == AccountStatus.NOT_PROVISIONED.value:
                return None
            if changing and account.is_privileged:
                return None
            found = account.employee_id, account.id, account.username
        if not changing:
            return self._read(*found)
        try:
            return self._read(*found)
        except DirectoryRejectedError:
            # Privileged over there though not marked so here: the service account cannot see it.
            if found[2].casefold() not in self._directory.privileged_usernames():
                raise
            return Observation(found[0], found[1], None, self._clock.now())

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
        return None if employee_id is None else self.observe(employee_id, changing=True)

    def observe_unlock(self, employee_code: str) -> Observation | None:
        """``observe`` for an administrator's unlock of somebody named by code."""
        with self._sessions() as session:
            employee_id = session.scalars(
                select(Employee.id).where(Employee.code == employee_code)
            ).first()
        return None if employee_id is None else self.observe(employee_id, changing=True)

    def observe_employee(self, employee_code: str) -> Observation | None:
        """``observe`` for a move or a leaver."""
        return self.observe_unlock(employee_code)

    def refresher(self, observation: Observation | None) -> RefreshCopy:
        """What a service calls under its locks, before the rules look at the account."""

        def refresh(session: Session) -> None:
            if observation is None or observation.state is None:
                return
            unfinished = unfinished_operations(
                session, ExternalOperation.account_id == observation.account_id
            )
            refresh_copy(
                session,
                self._clock,
                observation.account_id,
                observation.state,
                read_at=observation.read_at,
                unrecorded_groups=[
                    code for row in unfinished for code in step_of(row).adding(session, row)
                ],
                leaving_groups=[
                    code for row in unfinished for code in step_of(row).removing(session, row)
                ],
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
        still pending is returned instead of a second one (FR-EXE-04). For a privileged account
        the operation is ``manual`` and nothing is to be carried out. The caller holds the locks
        under which the service decided. Raises DomainError while a move or a leaver of the same
        person is pending, and for a move or a leaver while anything of theirs is."""
        step = STEPS[change.kind]
        read = observation is not None and observation.employee_id == change.employee_id
        hidden = read and observation is not None and observation.state is None
        manual = hidden or session.get_one(Account, change.account_id).is_privileged
        if not (manual or read or not step.reads_before):
            raise DomainError(
                "directory_state_stale", "Trạng thái tài khoản vừa thay đổi, vui lòng thử lại."
            )
        existing = _same_unfinished(session, change)
        if existing is not None:
            return existing, False
        _require_no_conflict(session, change)
        now = self._clock.now()
        state = ExternalOperationState.MANUAL if manual else ExternalOperationState.PENDING
        operation = ExternalOperation(
            kind=change.kind.value,
            employee_id=change.employee_id,
            account_id=change.account_id,
            target_code=change.target_code,
            params=dict(change.params),
            context=change.context.model_dump(mode="json"),
            decision=change.decision.model_dump(mode="json"),
            state=state.value,
            attempts=0 if manual else 1,
            next_attempt_at=now if manual else now + LEASE,
            command_sent=False,
            tool_invocation_id=tool_invocation_id,
            approval_id=approval_id,
            created_at=now,
        )
        session.add(operation)
        session.flush()
        if manual:
            self._hand_over(session, operation)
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

    def outcome(self, operation_id: int) -> tuple[ExternalOperationState, dict[str, Any]]:
        """Where an operation stands, and what is known of how it ended: ``ticket_number`` and,
        once done, the data the service returned."""
        with self._sessions() as session:
            operation = session.get_one(ExternalOperation, operation_id)
        data = dict(operation.params.get("result", {}))
        if ticket_number := operation.params.get("ticket_number"):
            data["ticket_number"] = ticket_number
        return ExternalOperationState(operation.state), data

    def manual_of(self, ticket_number: str) -> int | None:
        """The change made by hand that waits on this ticket."""
        with self._sessions() as session:
            return session.scalars(
                select(ExternalOperation.id).where(
                    ExternalOperation.state == ExternalOperationState.MANUAL.value,
                    ExternalOperation.params["ticket_number"].astext == ticket_number,
                )
            ).first()

    def inspect(self, operation_id: int) -> DirectoryAccount:
        """Read with the read-only account what an IT admin has made. Raises ``DirectoryError``."""
        with self._sessions() as session:
            operation = session.get_one(ExternalOperation, operation_id)
            username = session.get_one(Account, operation.account_id).username
        return self._directory.inspect_account(username)

    def confirm_manual(
        self, session: Session, operation_id: int, found: DirectoryAccount, *, role: str | None
    ) -> None:
        """Write down a change made by hand, in the transaction that resolves its ticket. Raises
        DomainError, so that neither happens, when the actor is not an IT admin, the change does
        not show, or the rules would no longer allow it."""
        if role != EmployeeRole.IT_ADMIN.value:
            raise DomainError(
                "manual_admin_only", "Chỉ quản trị IT xác nhận được việc làm tay này."
            )
        operation = session.get_one(ExternalOperation, operation_id)
        current = self._lock_manual(session, operation)
        if current is None:
            return
        problem = self._confirm_locked(session, current, found)
        if problem:
            raise DomainError("manual_not_confirmed", problem)

    def _lock_manual(
        self, session: Session, operation: ExternalOperation
    ) -> ExternalOperation | None:
        self._lock_subject(session, operation)
        current = session.scalars(
            select(ExternalOperation)
            .where(ExternalOperation.id == operation.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).one()
        return current if current.state == ExternalOperationState.MANUAL.value else None

    def _confirm_locked(
        self, session: Session, operation: ExternalOperation, found: DirectoryAccount
    ) -> str | None:
        """Writes the change down, or returns what stands in the way without writing."""
        step = step_of(operation)
        account = session.get_one(Account, operation.account_id)
        aim = step.aim(session, operation, account.username)
        if missing := step.missing(found, aim):
            return f"Chưa thấy đủ ở hệ thống tài khoản, còn phải: {', '.join(missing)}."
        ctx = _context_now(session, operation)
        state = SqlStateView(session, judging=ExternalOperationKind(operation.kind))
        decision = self._policy.check(step.action(operation), ctx, state)
        reason = decision.reason if decision.outcome != "allow" else step.refusal(account)
        if reason:
            return f"Quy tắc không còn cho phép ghi nhận thay đổi này (mã lý do: {reason})."
        self._write_down(session, operation, step, ctx, decision, secret=None, notify=True)
        return None

    def check_manual_due(self, ensure_lock: Callable[[], None]) -> None:
        """For tickets resolved in an external desk: confirm the change, or note on the ticket
        what is missing and look again later."""
        ended = select(Ticket.number).where(
            Ticket.status.in_([TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value])
        )
        with self._sessions() as session:
            due = session.scalars(
                select(ExternalOperation.id)
                .where(
                    ExternalOperation.state == ExternalOperationState.MANUAL.value,
                    ExternalOperation.next_attempt_at <= self._clock.now(),
                    ExternalOperation.params["ticket_number"].astext.in_(ended),
                )
                .order_by(ExternalOperation.id)
            ).all()
        for operation_id in due:
            ensure_lock()
            try:
                self._check_manual(operation_id)
            except Exception:
                logger.exception("external operation failed", extra={"operation": operation_id})

    def _check_manual(self, operation_id: int) -> None:
        found = self.inspect(operation_id)
        with self._sessions() as session:
            current = self._lock_manual(session, session.get_one(ExternalOperation, operation_id))
            if current is None:
                return
            problem = self._confirm_locked(session, current, found)
            if problem:
                current.next_attempt_at = self._clock.now() + MANUAL_CHECK_INTERVAL
                if current.last_error != problem:
                    current.last_error = problem
                    self._note_on_ticket(session, current, problem)
            session.commit()

    def _note_on_ticket(self, session: Session, operation: ExternalOperation, note: str) -> None:
        ticket = session.scalars(
            select(Ticket).where(Ticket.number == operation.params["ticket_number"])
        ).one()
        history.add_event(
            session,
            system_context(ActionContext.model_validate(operation.context)),
            ticket,
            TicketEventType.COMMENT,
            self._clock.now(),
            {"text": note},
        )

    def work(self, ensure_lock: Callable[[], None]) -> None:
        """One worker pass."""
        self.resume_due(ensure_lock)
        self.check_manual_due(ensure_lock)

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
            aim = step.aim(session, operation, username)
        if resumed and not self._still_wanted(operation, step, aim):
            return
        self._mark_command_sent(operation)
        secret = step.send(self._directory, aim, self._rng)
        if not step.confirmed(self._directory.read_account(username), aim):
            raise TemporaryDirectoryError("Hệ thống tài khoản chưa ghi nhận thay đổi.")
        self._complete(operation, step, secret, notify=resumed)

    def _still_wanted(self, operation: ExternalOperation, step: Step, aim: Aim) -> bool:
        """Whether to go on with an operation that was left (FR-EXE-05). When not, it is closed
        here."""
        observation = (
            self._read(operation.employee_id, operation.account_id, aim.username)
            if step.reads_before
            else None
        )
        with self._sessions() as session:
            current = self._lock(session, operation)
            self.refresher(observation)(session)
            account = session.get_one(Account, current.account_id)
            wanted = current.command_sent and (
                step.must_finish(current)
                or (
                    observation is not None
                    and observation.state is not None
                    and step.present(observation.state, account, aim)
                )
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
        reason = reason or step.refusal(account)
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
            self._write_down(session, current, step, ctx, decision, secret=secret, notify=notify)
            session.commit()

    def _write_down(
        self,
        session: Session,
        current: ExternalOperation,
        step: Step,
        ctx: ActionContext,
        decision: Decision,
        *,
        secret: str | None,
        notify: bool,
    ) -> None:
        result = step.complete(session, current, ctx, decision, secret, self._clock)
        current.params = {**current.params, "result": result.data}
        # The ticket of a change made by hand stays the one the IT admin worked on.
        by_hand = current.state == ExternalOperationState.MANUAL.value
        if not by_hand and (ticket_number := result.data.get("ticket_number")):
            _keep_ticket_number(current, ticket_number)
        # A change made by hand was answered as such; that answer stays.
        if current.state == ExternalOperationState.PENDING.value:
            _settle_invocation(
                session,
                current,
                result_content("ok", result.data, decision.rule_ids),
                InvocationDecision.ALLOW,
                decision,
            )
        # An executed approval announces itself.
        # An administrator's unlock has no ticket and nobody waiting in a conversation.
        ticket_number = current.params.get("ticket_number")
        if notify and current.approval_id is None and ticket_number:
            title = step.subject(session, current).title
            self._tell(session, current, ticket_number, f"Đã hoàn tất: {title}.")
        self._close(current, ExternalOperationState.DONE, None)

    def _lock(self, session: Session, operation: ExternalOperation) -> ExternalOperation:
        """The locks the services take, in their order, then the operation row."""
        self._lock_subject(session, operation)
        return _lock_row(session, operation)

    def _lock_subject(self, session: Session, operation: ExternalOperation) -> None:
        if operation.approval_id is None:
            lock_employee_quota(session, operation.employee_id)
            # A leaver closes their waiting requests: those are locked before the account.
            if operation.kind == ExternalOperationKind.OFFBOARD.value:
                departure.lock_requests_of(session, operation.employee_id)
        else:
            approvals.lock_approval(session, operation.approval_id)
        session.execute(
            select(Account.id).where(Account.id == operation.account_id).with_for_update()
        )

    def _close(
        self, operation: ExternalOperation, state: ExternalOperationState, error: str | None
    ) -> None:
        operation.state = state.value
        operation.last_error = error
        # The phone number of a new hire is kept with their device only.
        operation.params = {k: v for k, v in operation.params.items() if k not in _PERSONAL_PARAMS}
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
            action=step.action_type(operation).value,
            target_type="employee" if approval_id is None else "approval",
            target_id=operation.employee_id if approval_id is None else approval_id,
            outcome=outcome,
            decision=decision,
            details=details,
        )

    def _requester_context(self, session: Session, operation: ExternalOperation) -> ActionContext:
        """Whose ticket an IT follow-up is."""
        ctx = ActionContext.model_validate(operation.context)
        if operation.approval_id is None:
            return ctx
        # The approver authorised it, but the ticket is the requester's.
        approval = session.get_one(ApprovalRequest, operation.approval_id)
        return ActionContext(
            channel="system",
            authenticated_employee_id=operation.employee_id,
            conversation_id=session.get_one(Ticket, approval.ticket_id).conversation_id,
            policy_mode=ctx.policy_mode,
            request_id=ctx.request_id,
        )

    def _file_for_it(
        self, session: Session, operation: ExternalOperation, step: Step, reason: str
    ) -> Ticket:
        ctx = self._requester_context(session, operation)
        subject = step.subject(session, operation)
        description = (
            f"Chưa thực hiện được trên hệ thống tài khoản (mã lý do: {reason}). Cần kiểm tra và "
            "xử lý tay."
        )
        if step.must_finish(operation) and operation.command_sent:
            description += _UNDELIVERED_NOTE
        return self._open_admin_ticket(
            session, ctx, subject, f"Chưa thực hiện được: {subject.title}", description
        )

    def _open_admin_ticket(
        self,
        session: Session,
        ctx: ActionContext,
        subject: Subject,
        title: str,
        description: str,
    ) -> Ticket:
        draft = TicketDraft(
            type=subject.type,
            service_code=None,
            category=subject.category,
            subcategory=subject.subcategory,
            subject=title[:MAX_SUBJECT_CHARS],
            description=description,
            assigned_group=AssignedGroup.IT_ADMIN,
        )
        return open_own_ticket(session, ctx, draft, clock=self._clock)

    def _hand_over(self, session: Session, operation: ExternalOperation) -> None:
        """FR-IDP-14: a ticket for an IT admin and an audit row, at once. Nothing is executed."""
        step = step_of(operation)
        ctx = self._requester_context(session, operation)
        decision = Decision.model_validate(operation.decision)
        subject = step.subject(session, operation)
        code = session.scalars(
            select(Employee.code).where(Employee.id == operation.employee_id)
        ).one()
        description = (
            f"Tài khoản đặc quyền của nhân viên {code}: hệ thống không tự thay đổi trên hệ thống "
            f"tài khoản. Cần làm tay ở đó: {subject.title}."
        )
        approval = (
            session.get_one(ApprovalRequest, operation.approval_id)
            if operation.approval_id is not None
            else None
        )
        if approval is not None:
            description += f" Đã được duyệt theo yêu cầu {approval.number}."
        ticket = self._open_admin_ticket(
            session, ctx, subject, f"Làm tay: {subject.title}", description
        )
        _keep_ticket_number(operation, ticket.number)
        self._audit_end(
            session,
            operation,
            step,
            ActionContext.model_validate(operation.context),
            AuditOutcome.ERROR,
            decision,
            {"result": "manual_required", "ticket_number": ticket.number},
        )
        if approval is not None:
            waiting = session.get_one(Ticket, approval.ticket_id)
            if waiting.conversation_id is not None:
                self._publish_note(session, waiting.conversation_id, waiting.number, _MANUAL_NOTE)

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
        if conversation_id is not None:
            self._publish_note(session, conversation_id, ticket_number, note)

    def _publish_note(
        self, session: Session, conversation_id: int, ticket_number: str, note: str
    ) -> None:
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


def _same_unfinished(session: Session, change: PendingChange) -> ExternalOperation | None:
    """The same change still pending, or still waiting for an IT admin with an open ticket."""
    rows = session.scalars(
        select(ExternalOperation).where(
            ExternalOperation.kind == change.kind.value,
            ExternalOperation.employee_id == change.employee_id,
            ExternalOperation.target_code == change.target_code,
            ExternalOperation.state.in_(
                [ExternalOperationState.PENDING.value, ExternalOperationState.MANUAL.value]
            ),
        )
    ).all()
    for row in rows:
        if row.state == ExternalOperationState.PENDING.value:
            return row
        ended = session.scalars(
            select(Ticket.id).where(
                Ticket.number == row.params["ticket_number"], Ticket.status.in_(_ENDED_TICKETS)
            )
        ).first()
        if ended is None:
            return row
    return None


def _require_no_conflict(session: Session, change: PendingChange) -> None:
    """A move or a leaver changes the whole account: no other change may run beside it."""
    pending = session.scalars(
        select(ExternalOperation.kind).where(
            ExternalOperation.employee_id == change.employee_id,
            ExternalOperation.state == ExternalOperationState.PENDING.value,
        )
    ).all()
    lifecycle = {change.kind, *map(ExternalOperationKind, pending)} & set(LIFECYCLE_KINDS)
    if pending and lifecycle:
        raise DomainError("operation_pending", _BUSY_MESSAGE)


def _context_now(session: Session, operation: ExternalOperation) -> ActionContext:
    """Who is asking, as the database has it now. An approval is carried out by the system."""
    stored = ActionContext.model_validate(operation.context)
    if operation.approval_id is not None:
        return stored
    if stored.channel == "portal":
        # Whoever asked: the person themselves, HR or an administrator.
        return _portal_context_now(session, stored.authenticated_employee_id, stored)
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


def _portal_context_now(
    session: Session, employee_id: int | None, stored: ActionContext
) -> ActionContext:
    """Somebody who is no longer an active employee counts as nobody."""
    if employee_id is None:
        return system_context(stored)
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
