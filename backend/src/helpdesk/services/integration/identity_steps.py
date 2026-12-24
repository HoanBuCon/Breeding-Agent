"""What differs between the kinds of external identity operation: the commands to send, how the
change shows when read back, what the rules are asked again, and what is written down here once it
is confirmed. ``identity_operations`` runs them; a new kind adds an entry to ``STEPS``."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.directory import DirectoryAccount, DirectoryAdapter, NewDirectoryAccount
from helpdesk.core.errors import DomainError
from helpdesk.core.rng import Rng
from helpdesk.models.access import Group, Resource
from helpdesk.models.enums import (
    AccountStatus,
    ExternalOperationKind,
    ExternalOperationState,
    LockReason,
    TicketCategory,
    TicketStatus,
    TicketType,
)
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Account, Employee, RegisteredDevice
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.services.identity import accounts
from helpdesk.services.identity.verification import active_device
from helpdesk.services.people import employee_lifecycle
from helpdesk.services.requests import access, access_expiry, approvals
from helpdesk.services.result import ServiceResult

# In ``params`` of a removal the system started: when the access ran out (FR-ACCESS-05)
EXPIRED_AT = "expired_at"


@dataclass(frozen=True)
class Subject:
    """What a ticket about an operation that could not be carried out is about."""

    type: TicketType
    category: TicketCategory
    subcategory: str
    title: str


@dataclass(frozen=True)
class Aim:
    """What the commands of one attempt are aimed at, read from the database beforehand."""

    username: str
    params: Mapping[str, Any]
    group: str | None = None  # the group of the resource being granted or removed
    person: NewDirectoryAccount | None = None  # the account to create


class Step:
    """One kind of operation. ``send`` returns a secret to deliver, or None, and raises
    ``DirectoryError``; its commands have the same effect when repeated."""

    # False when the account may not exist over there before the commands have run
    reads_before = True

    def action_type(self, operation: ExternalOperation) -> ActionType:
        raise NotImplementedError

    def action(self, operation: ExternalOperation) -> Action:
        return Action(type=self.action_type(operation), target_employee_id=operation.employee_id)

    def aim(self, session: Session, operation: ExternalOperation, username: str) -> Aim:  # noqa: ARG002
        return Aim(username, operation.params)

    def adding(self, session: Session, operation: ExternalOperation) -> list[str]:  # noqa: ARG002
        """Groups the completion records itself, with where they came from."""
        return []

    def removing(self, session: Session, operation: ExternalOperation) -> list[str]:  # noqa: ARG002
        """Groups whose removal the completion records."""
        return []

    def must_finish(self, operation: ExternalOperation) -> bool:  # noqa: ARG002
        """True: once a command may have been sent, finish even if the rules would now refuse."""
        return False

    def refusal(self, account: Account) -> str | None:  # noqa: ARG002
        """Why the change can no longer be made, whatever the rules say."""
        return None

    def send(self, directory: DirectoryAdapter, aim: Aim, rng: Rng) -> str | None:
        raise NotImplementedError

    def confirmed(self, found: DirectoryAccount, aim: Aim) -> bool:
        """Whether what was read back shows the change."""
        raise NotImplementedError

    def missing(self, found: DirectoryAccount, aim: Aim) -> list[str]:
        """What an IT admin still has to do, for a change made by hand."""
        return [] if self.confirmed(found, aim) else ["chưa thấy thay đổi"]

    def present(self, found: DirectoryAccount, account: Account, aim: Aim) -> bool:  # noqa: ARG002
        """Whether an earlier attempt already made the change."""
        return self.confirmed(found, aim)

    def complete(
        self,
        session: Session,
        operation: ExternalOperation,
        ctx: ActionContext,
        decision: Decision,
        secret: str | None,
        clock: Clock,
    ) -> ServiceResult:
        raise NotImplementedError

    def subject(self, session: Session, operation: ExternalOperation) -> Subject:
        raise NotImplementedError


def refusal_of_account(account: Account) -> str | None:
    """Why a password or lock change can no longer be made."""
    if account.status in (AccountStatus.DISABLED.value, AccountStatus.NOT_PROVISIONED.value):
        return f"account_{account.status}"
    return None


class _AccountStep(Step):
    def refusal(self, account: Account) -> str | None:
        return refusal_of_account(account)


class _Unlock(_AccountStep):
    def action_type(self, operation: ExternalOperation) -> ActionType:  # noqa: ARG002
        return ActionType.UNLOCK_ACCOUNT

    def send(self, directory, aim, rng) -> None:  # noqa: ARG002
        directory.clear_failed_logins(aim.username)

    def confirmed(self, found: DirectoryAccount, aim: Aim) -> bool:  # noqa: ARG002
        return found.enabled and not found.locked_out

    def present(self, found: DirectoryAccount, account: Account, aim: Aim) -> bool:
        held = account.lock_reason == LockReason.SECURITY_HOLD.value
        return self.confirmed(found, aim) and not held

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:  # noqa: ARG002
        account = session.get_one(Account, operation.account_id)
        _refuse_new_hold(account)
        return accounts.record_unlock(
            session,
            ctx,
            account,
            decision,
            previous_reason=operation.params["previous_lock_reason"],
            clock=clock,
        )

    def subject(self, session: Session, operation: ExternalOperation) -> Subject:  # noqa: ARG002
        return Subject(
            TicketType.SERVICE_REQUEST, TicketCategory.ACCOUNT, "lockout", "Mở khóa tài khoản"
        )


def _refuse_new_hold(account: Account) -> None:
    """A hold placed while the command was on its way: the next attempt asks the rules about it."""
    if account.lock_reason == LockReason.SECURITY_HOLD.value:
        raise DomainError("security_hold", "Tài khoản vừa bị khóa bảo mật.")


def _record_new_password(
    session: Session, account: Account, secret: str | None, clock: Clock
) -> RegisteredDevice | None:
    """Send the password that was set over there to the registered device, and return the device.
    ``secret`` is None for a change made by hand: the admin hands the password over."""
    account.must_change_password = True
    account.password_changed_at = clock.now()  # ends the portal sessions opened before
    if secret is None:
        return None
    device = active_device(session, account.employee_id)
    if device is None:
        raise DomainError(
            "no_registered_device", "Không còn thiết bị đã đăng ký để nhận mật khẩu tạm."
        )
    accounts.send_temporary_password(session, device, secret, clock=clock)
    return device


class _ResetPassword(_AccountStep):
    def action_type(self, operation: ExternalOperation) -> ActionType:  # noqa: ARG002
        return ActionType.RESET_PASSWORD

    def must_finish(self, operation: ExternalOperation) -> bool:  # noqa: ARG002
        return True  # the old password may already be gone

    def send(self, directory, aim, rng: Rng) -> str:
        temporary = accounts.new_temporary_password(rng)
        directory.set_temporary_password(aim.username, temporary)
        directory.clear_failed_logins(aim.username)
        directory.end_sessions(aim.username)
        return temporary

    def confirmed(self, found: DirectoryAccount, aim: Aim) -> bool:  # noqa: ARG002
        return found.must_change_password and not found.locked_out

    def present(self, found: DirectoryAccount, account: Account, aim: Aim) -> bool:  # noqa: ARG002
        # A password that was set but not delivered is of no use: it is always set anew.
        return False

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:
        account = session.get_one(Account, operation.account_id)
        device = _record_new_password(session, account, secret, clock)
        return accounts.record_reset(
            session,
            ctx,
            account,
            device,
            decision,
            previous_reason=operation.params["previous_lock_reason"],
            clock=clock,
        )

    def subject(self, session: Session, operation: ExternalOperation) -> Subject:  # noqa: ARG002
        return Subject(
            TicketType.SERVICE_REQUEST, TicketCategory.ACCOUNT, "password", "Đặt lại mật khẩu"
        )


class _AdminUnlock(_AccountStep):
    """An administrator opens a lock after wrong passwords, or ends a security hold (BR-04)."""

    def action_type(self, operation: ExternalOperation) -> ActionType:
        if operation.params["login_lock"]:
            return ActionType.RELEASE_LOGIN_LOCK
        return ActionType.RELEASE_SECURITY_HOLD

    def must_finish(self, operation: ExternalOperation) -> bool:
        return operation.params["reset_password"]

    def send(self, directory, aim, rng: Rng) -> str | None:
        held = not aim.params["login_lock"]
        temporary = None
        if aim.params["reset_password"]:
            temporary = accounts.new_temporary_password(rng)
            directory.set_temporary_password(aim.username, temporary)
            directory.end_sessions(aim.username)
        elif held:
            directory.require_password_change(aim.username)
            directory.end_sessions(aim.username)
        directory.clear_failed_logins(aim.username)
        # Last, so that a held account never opens with what was there before.
        if held:
            directory.enable_account(aim.username)
        return temporary

    def confirmed(self, found: DirectoryAccount, aim: Aim) -> bool:
        must_change = aim.params["reset_password"] or not aim.params["login_lock"]
        opened = found.enabled and not found.locked_out
        return opened and (found.must_change_password or not must_change)

    def missing(self, found: DirectoryAccount, aim: Aim) -> list[str]:
        must_change = aim.params["reset_password"] or not aim.params["login_lock"]
        wanted = (
            (found.enabled, "bật tài khoản"),
            (not found.locked_out, "mở khóa đăng nhập"),
            (found.must_change_password or not must_change, "buộc đổi mật khẩu khi đăng nhập"),
        )
        return [what for done, what in wanted if not done]

    def present(self, found: DirectoryAccount, account: Account, aim: Aim) -> bool:
        if aim.params["reset_password"]:
            return False
        held_again = aim.params["login_lock"] and (
            account.lock_reason == LockReason.SECURITY_HOLD.value
        )
        return self.confirmed(found, aim) and not held_again

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:
        account = session.get_one(Account, operation.account_id)
        params = operation.params
        if params["login_lock"]:
            _refuse_new_hold(account)
        if params["reset_password"]:
            _record_new_password(session, account, secret, clock)
        return accounts.record_admin_unlock(
            session,
            ctx,
            account,
            decision,
            login_lock=params["login_lock"],
            previous_reason=params["previous_lock_reason"],
            verification_note=params["verification_note"],
            credential_reset=params["reset_password"],
            clock=clock,
        )

    def subject(self, session: Session, operation: ExternalOperation) -> Subject:
        return Subject(
            TicketType.SERVICE_REQUEST,
            TicketCategory.ACCOUNT,
            "lockout",
            f"Mở khóa tài khoản của nhân viên {_code_of(session, operation)}",
        )


def _code_of(session: Session, operation: ExternalOperation) -> str:
    return session.scalars(select(Employee.code).where(Employee.id == operation.employee_id)).one()


class _Lifecycle(Step):
    """Joiner, mover and leaver (SV-09..11)."""

    title: str

    def adding(self, session: Session, operation: ExternalOperation) -> list[str]:  # noqa: ARG002
        return operation.params.get("add", [])

    def removing(self, session: Session, operation: ExternalOperation) -> list[str]:  # noqa: ARG002
        return operation.params.get("remove", [])

    def subject(self, session: Session, operation: ExternalOperation) -> Subject:
        return Subject(
            TicketType.JML,
            TicketCategory.OTHER,
            "other",
            f"{self.title} nhân viên {_code_of(session, operation)}",
        )


class _Onboard(_Lifecycle):
    title = "Tiếp nhận"
    reads_before = False

    def action_type(self, operation: ExternalOperation) -> ActionType:  # noqa: ARG002
        return ActionType.ONBOARD_EMPLOYEE

    def aim(self, session: Session, operation: ExternalOperation, username: str) -> Aim:
        employee = session.get_one(Employee, operation.employee_id)
        person = NewDirectoryAccount(username, employee.code, employee.full_name, employee.email)
        return Aim(username, operation.params, person=person)

    def send(self, directory, aim, rng: Rng) -> str:
        assert aim.person is not None  # noqa: S101 - aim() always sets it
        directory.create_account(aim.person)
        directory.join_groups(aim.username, aim.params["add"])
        temporary = accounts.new_temporary_password(rng)
        directory.set_temporary_password(aim.username, temporary)
        # Last, so that a half-made account cannot be used.
        directory.enable_account(aim.username)
        return temporary

    def confirmed(self, found: DirectoryAccount, aim: Aim) -> bool:
        joined = set(aim.params["add"]) <= found.groups
        return found.enabled and found.must_change_password and joined

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:
        assert secret is not None  # noqa: S101 - send always returns one
        params = operation.params
        return employee_lifecycle.record_onboard(
            session,
            ctx,
            clock,
            decision,
            operation.employee_id,
            phone_number=params.get("phone_number"),
            phone_token_hash=params.get("phone_token_hash"),
            temporary_password=secret,
        )


class _Transfer(_Lifecycle):
    title = "Chuyển phòng"

    def action_type(self, operation: ExternalOperation) -> ActionType:  # noqa: ARG002
        return ActionType.TRANSFER_EMPLOYEE

    def send(self, directory, aim, rng) -> None:  # noqa: ARG002
        directory.leave_groups(aim.username, aim.params["remove"])
        directory.join_groups(aim.username, aim.params["add"])

    def confirmed(self, found: DirectoryAccount, aim: Aim) -> bool:
        left = found.groups.isdisjoint(aim.params["remove"])
        return left and set(aim.params["add"]) <= found.groups

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:  # noqa: ARG002
        return employee_lifecycle.record_transfer(
            session, ctx, clock, decision, operation.employee_id, operation.target_code
        )


class _Offboard(_Lifecycle):
    title = "Cho nghỉ việc"

    def action_type(self, operation: ExternalOperation) -> ActionType:  # noqa: ARG002
        return ActionType.OFFBOARD_EMPLOYEE

    def send(self, directory, aim, rng) -> None:  # noqa: ARG002
        directory.disable_account(aim.username)
        directory.leave_all_groups(aim.username, aim.params["remove"])

    def confirmed(self, found: DirectoryAccount, aim: Aim) -> bool:  # noqa: ARG002
        return not found.enabled and not found.groups  # BR-12

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:  # noqa: ARG002
        return employee_lifecycle.record_offboard(
            session, ctx, clock, decision, operation.employee_id
        )


class _OwnAccess(Step):
    """A change of the membership that opens one resource."""

    def aim(self, session: Session, operation: ExternalOperation, username: str) -> Aim:
        return Aim(username, operation.params, group=self._group(session, operation))

    def _group(self, session: Session, operation: ExternalOperation) -> str:
        return session.scalars(
            select(Group.code)
            .join(Resource, Resource.access_group_id == Group.id)
            .where(Resource.code == operation.target_code)
        ).one()


class _RevokeAccess(_OwnAccess):
    """Asked for by its holder, or by the system once its time ran out (``EXPIRED_AT``). One kind,
    so that the two never run beside each other."""

    def action_type(self, operation: ExternalOperation) -> ActionType:
        if EXPIRED_AT in operation.params:
            return ActionType.EXPIRE_ACCESS
        return ActionType.REVOKE_ACCESS

    def action(self, operation: ExternalOperation) -> Action:
        return Action(
            type=self.action_type(operation),
            resource_code=operation.target_code,
            target_employee_id=operation.employee_id,
        )

    def removing(self, session: Session, operation: ExternalOperation) -> list[str]:
        return [self._group(session, operation)]

    def send(self, directory, aim, rng) -> None:  # noqa: ARG002
        assert aim.group is not None  # noqa: S101 - a removal always has a target
        directory.remove_from_group(aim.username, aim.group)

    def confirmed(self, found: DirectoryAccount, aim: Aim) -> bool:
        return aim.group not in found.groups

    def missing(self, found: DirectoryAccount, aim: Aim) -> list[str]:
        return [] if self.confirmed(found, aim) else [f"gỡ khỏi nhóm {aim.group}"]

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:  # noqa: ARG002
        resource = _resource(session, operation.target_code)
        account = session.get_one(Account, operation.account_id)
        if expired_at := operation.params.get(EXPIRED_AT):
            return access_expiry.record_expiry(
                session, ctx, clock, decision, resource, account, expired_at
            )
        return access.record_revoke(session, ctx, clock, decision, resource, account)

    def subject(self, session: Session, operation: ExternalOperation) -> Subject:
        resource = _resource(session, operation.target_code)
        title = f"Gỡ quyền truy cập {resource.name}"
        if EXPIRED_AT in operation.params:
            # Nobody asked for it, so the ticket has no requester to tell whose access it is.
            holder = session.get_one(Employee, operation.employee_id)
            title = f"Gỡ quyền hết hạn của {holder.code}: {resource.name}"
        return Subject(
            TicketType.ACCESS_REQUEST,
            TicketCategory.ACCESS,
            resource.type,
            title,
        )


class _Grant(_OwnAccess):
    """The commands and checks shared by the two ways a resource is granted."""

    def adding(self, session: Session, operation: ExternalOperation) -> list[str]:
        return [self._group(session, operation)]

    def send(self, directory, aim, rng) -> None:  # noqa: ARG002
        assert aim.group is not None  # noqa: S101 - a grant always has a target
        directory.add_to_group(aim.username, aim.group)

    def confirmed(self, found: DirectoryAccount, aim: Aim) -> bool:
        return aim.group in found.groups

    def missing(self, found: DirectoryAccount, aim: Aim) -> list[str]:
        return [] if self.confirmed(found, aim) else [f"thêm vào nhóm {aim.group}"]

    def subject(self, session: Session, operation: ExternalOperation) -> Subject:
        resource = _resource(session, operation.target_code)
        return Subject(
            TicketType.ACCESS_REQUEST,
            TicketCategory.ACCESS,
            resource.type,
            f"Cấp quyền truy cập {resource.name}",
        )


class _GrantAccess(_Grant):
    def action_type(self, operation: ExternalOperation) -> ActionType:  # noqa: ARG002
        return ActionType.REQUEST_ACCESS

    def action(self, operation: ExternalOperation) -> Action:
        return Action(type=ActionType.REQUEST_ACCESS, resource_code=operation.target_code)

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:  # noqa: ARG002
        return access.record_grant(
            session,
            ctx,
            clock,
            decision,
            _resource(session, operation.target_code),
            session.get_one(Account, operation.account_id),
            operation.params["justification"],
        )


class _ExecuteApproval(_Grant):
    def action_type(self, operation: ExternalOperation) -> ActionType:  # noqa: ARG002
        return ActionType.EXECUTE_APPROVAL

    def action(self, operation: ExternalOperation) -> Action:
        return Action(type=ActionType.EXECUTE_APPROVAL, approval_id=operation.approval_id)

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:  # noqa: ARG002
        approval = session.get_one(ApprovalRequest, operation.approval_id)
        return approvals.complete_execution(session, ctx, approval, decision, clock=clock)


def _resource(session: Session, code: str) -> Resource:
    return session.scalars(select(Resource).where(Resource.code == code)).one()


STEPS: dict[ExternalOperationKind, Step] = {
    ExternalOperationKind.UNLOCK_ACCOUNT: _Unlock(),
    ExternalOperationKind.RESET_PASSWORD: _ResetPassword(),
    ExternalOperationKind.GRANT_ACCESS: _GrantAccess(),
    ExternalOperationKind.EXECUTE_APPROVAL: _ExecuteApproval(),
    ExternalOperationKind.REVOKE_ACCESS: _RevokeAccess(),
    ExternalOperationKind.ONBOARD: _Onboard(),
    ExternalOperationKind.TRANSFER: _Transfer(),
    ExternalOperationKind.OFFBOARD: _Offboard(),
    ExternalOperationKind.ADMIN_UNLOCK: _AdminUnlock(),
}

# While one of these is pending for a person, nothing else changes their account, and they do not
# start while anything else is.
LIFECYCLE_KINDS = (
    ExternalOperationKind.ONBOARD,
    ExternalOperationKind.TRANSFER,
    ExternalOperationKind.OFFBOARD,
)


def step_of(operation: ExternalOperation) -> Step:
    return STEPS[ExternalOperationKind(operation.kind)]


def unfinished_operations(
    session: Session, *conditions: ColumnElement[bool]
) -> list[ExternalOperation]:
    """Those still to be carried out, by the system or by an IT admin. One left to an admin is
    over once its ticket was cancelled or rejected."""
    given_up = select(Ticket.number).where(
        Ticket.status.in_([TicketStatus.CANCELLED.value, TicketStatus.REJECTED.value])
    )
    return list(
        session.scalars(
            select(ExternalOperation).where(
                or_(
                    ExternalOperation.state == ExternalOperationState.PENDING.value,
                    and_(
                        ExternalOperation.state == ExternalOperationState.MANUAL.value,
                        ExternalOperation.params["ticket_number"].astext.not_in(given_up),
                    ),
                ),
                *conditions,
            )
        )
    )
