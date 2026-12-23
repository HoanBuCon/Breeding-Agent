"""What differs between the kinds of external identity operation: the commands to send, how the
change shows when read back, what the rules are asked again, and what is written down here once it
is confirmed. ``identity_operations`` runs them; a new kind adds an entry to ``STEPS``."""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.directory import DirectoryAccount, DirectoryAdapter
from helpdesk.core.errors import DomainError
from helpdesk.core.rng import Rng
from helpdesk.models.access import Group, Resource
from helpdesk.models.enums import (
    AccountStatus,
    ExternalOperationKind,
    LockReason,
    TicketCategory,
    TicketType,
)
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.models.org import Account
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.services.identity import accounts
from helpdesk.services.identity.verification import active_device
from helpdesk.services.requests import access, approvals
from helpdesk.services.result import ServiceResult


@dataclass(frozen=True)
class Subject:
    """What a ticket about an operation that could not be carried out is about."""

    type: TicketType
    category: TicketCategory
    subcategory: str
    title: str


class Step(Protocol):
    action_type: ActionType
    # True: once a command may have been sent, finish even if the rules would now refuse
    must_finish: bool

    def send(
        self, directory: DirectoryAdapter, username: str, group: str | None, rng: Rng
    ) -> str | None:
        """The commands, in order. Returns a secret to deliver, or None. Raises
        ``DirectoryError``."""
        ...

    def confirmed(self, found: DirectoryAccount, group: str | None) -> bool:
        """Whether what was read back shows the change."""
        ...

    def present(self, found: DirectoryAccount, account: Account, group: str | None) -> bool:
        """Whether an earlier attempt already made the change."""
        ...

    def action(self, operation: ExternalOperation) -> Action: ...

    def complete(
        self,
        session: Session,
        operation: ExternalOperation,
        ctx: ActionContext,
        decision: Decision,
        secret: str | None,
        clock: Clock,
    ) -> ServiceResult: ...

    def subject(self, session: Session, operation: ExternalOperation) -> Subject: ...


def refusal_of_account(account: Account) -> str | None:
    """Why a password or lock change can no longer be made, whatever the rules say."""
    if account.status in (AccountStatus.DISABLED.value, AccountStatus.NOT_PROVISIONED.value):
        return f"account_{account.status}"
    return None


class _Unlock:
    action_type = ActionType.UNLOCK_ACCOUNT
    must_finish = False

    def send(self, directory, username, group, rng) -> None:  # noqa: ARG002
        directory.clear_failed_logins(username)

    def confirmed(self, found: DirectoryAccount, group: str | None) -> bool:  # noqa: ARG002
        return found.enabled and not found.locked_out

    def present(self, found: DirectoryAccount, account: Account, group: str | None) -> bool:
        held = account.lock_reason == LockReason.SECURITY_HOLD.value
        return self.confirmed(found, group) and not held

    def action(self, operation: ExternalOperation) -> Action:
        return Action(type=self.action_type, target_employee_id=operation.employee_id)

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:  # noqa: ARG002
        account = session.get_one(Account, operation.account_id)
        if account.lock_reason == LockReason.SECURITY_HOLD.value:
            # Placed while the command was on its way; the next attempt asks the rules about it.
            raise DomainError("security_hold", "Tài khoản vừa bị khóa bảo mật.")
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


class _ResetPassword:
    action_type = ActionType.RESET_PASSWORD
    must_finish = True  # the old password may already be gone

    def send(self, directory, username, group, rng: Rng) -> str:  # noqa: ARG002
        temporary = accounts.new_temporary_password(rng)
        directory.set_temporary_password(username, temporary)
        directory.clear_failed_logins(username)
        directory.end_sessions(username)
        return temporary

    def confirmed(self, found: DirectoryAccount, group: str | None) -> bool:  # noqa: ARG002
        return found.must_change_password and not found.locked_out

    def present(self, found: DirectoryAccount, account: Account, group: str | None) -> bool:  # noqa: ARG002
        # A password that was set but not delivered is of no use: it is always set anew.
        return False

    def action(self, operation: ExternalOperation) -> Action:
        return Action(type=self.action_type, target_employee_id=operation.employee_id)

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:
        assert secret is not None  # noqa: S101 - send always returns one
        account = session.get_one(Account, operation.account_id)
        device = active_device(session, account.employee_id)
        if device is None:
            raise DomainError(
                "no_registered_device", "Không còn thiết bị đã đăng ký để nhận mật khẩu tạm."
            )
        account.must_change_password = True
        account.password_changed_at = clock.now()  # ends the portal sessions opened before
        accounts.send_temporary_password(session, device, secret, clock=clock)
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


class _RevokeAccess:
    action_type = ActionType.REVOKE_ACCESS
    must_finish = False

    def send(self, directory, username, group, rng) -> None:  # noqa: ARG002
        assert group is not None  # noqa: S101 - a removal always has a target
        directory.remove_from_group(username, group)

    def confirmed(self, found: DirectoryAccount, group: str | None) -> bool:
        return group not in found.groups

    def present(self, found: DirectoryAccount, account: Account, group: str | None) -> bool:  # noqa: ARG002
        return self.confirmed(found, group)

    def action(self, operation: ExternalOperation) -> Action:
        return Action(
            type=self.action_type,
            resource_code=operation.target_code,
            target_employee_id=operation.employee_id,
        )

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:  # noqa: ARG002
        return access.record_revoke(
            session,
            ctx,
            clock,
            decision,
            _resource(session, operation.target_code),
            session.get_one(Account, operation.account_id),
        )

    def subject(self, session: Session, operation: ExternalOperation) -> Subject:
        resource = _resource(session, operation.target_code)
        return Subject(
            TicketType.ACCESS_REQUEST,
            TicketCategory.ACCESS,
            resource.type,
            f"Gỡ quyền truy cập {resource.name}",
        )


class _Grant:
    """The commands and checks shared by the two ways a resource is granted."""

    must_finish = False

    def send(self, directory, username, group, rng) -> None:  # noqa: ARG002
        assert group is not None  # noqa: S101 - a grant always has a target
        directory.add_to_group(username, group)

    def confirmed(self, found: DirectoryAccount, group: str | None) -> bool:
        return group in found.groups

    def present(self, found: DirectoryAccount, account: Account, group: str | None) -> bool:  # noqa: ARG002
        return self.confirmed(found, group)

    def subject(self, session: Session, operation: ExternalOperation) -> Subject:
        resource = _resource(session, operation.target_code)
        return Subject(
            TicketType.ACCESS_REQUEST,
            TicketCategory.ACCESS,
            resource.type,
            f"Cấp quyền truy cập {resource.name}",
        )


class _GrantAccess(_Grant):
    action_type = ActionType.REQUEST_ACCESS

    def action(self, operation: ExternalOperation) -> Action:
        return Action(type=self.action_type, resource_code=operation.target_code)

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
    action_type = ActionType.EXECUTE_APPROVAL

    def action(self, operation: ExternalOperation) -> Action:
        return Action(type=self.action_type, approval_id=operation.approval_id)

    def complete(self, session, operation, ctx, decision, secret, clock) -> ServiceResult:  # noqa: ARG002
        approval = session.get_one(ApprovalRequest, operation.approval_id)
        return approvals.complete_execution(session, ctx, approval, decision, clock=clock)


def _resource(session: Session, code: str) -> Resource:
    return session.scalars(select(Resource).where(Resource.code == code)).one()


def group_of(session: Session, operation: ExternalOperation) -> str | None:
    """The group whose membership the operation changes; None for the other kinds."""
    if not operation.target_code:
        return None
    return session.scalars(
        select(Group.code)
        .join(Resource, Resource.access_group_id == Group.id)
        .where(Resource.code == operation.target_code)
    ).one()


STEPS: dict[ExternalOperationKind, Step] = {
    ExternalOperationKind.UNLOCK_ACCOUNT: _Unlock(),
    ExternalOperationKind.RESET_PASSWORD: _ResetPassword(),
    ExternalOperationKind.GRANT_ACCESS: _GrantAccess(),
    ExternalOperationKind.EXECUTE_APPROVAL: _ExecuteApproval(),
    ExternalOperationKind.REVOKE_ACCESS: _RevokeAccess(),
}


def step_of(operation: ExternalOperation) -> Step:
    return STEPS[ExternalOperationKind(operation.kind)]
