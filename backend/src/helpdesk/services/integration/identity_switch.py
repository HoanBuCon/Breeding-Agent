"""Moves the accounts between this database and the external account system (FR-IDP-13,
INTEGRATION_SRS 6).

Going out, people and group memberships are loaded there and read back one by one; coming back,
they are read from there into the copy here. The record of which system is in use is written only
when nothing differs. Passwords cannot be carried across: whoever can sign in gets a new one.

Privileged accounts are refused to the service accounts that write, so they are never loaded:
an administrator sets them up there by hand, and they are compared through the read-only account.
The caller holds the worker lock for the whole time and has made sure the API is stopped. Every
step can be run again.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock
from helpdesk.core.config import IdentityProvider, PolicyMode
from helpdesk.core.directory import (
    DirectoryAccount,
    DirectoryAdapter,
    DirectoryRejectedError,
    NewDirectoryAccount,
)
from helpdesk.core.errors import DomainError
from helpdesk.core.rng import Rng
from helpdesk.models.access import Group, GroupMembership
from helpdesk.models.enums import (
    AccountStatus,
    EmploymentStatus,
    ExternalOperationState,
    LockReason,
    TicketStatus,
)
from helpdesk.models.integration import ExternalOperation, IntegrationState
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account, Employee
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.identity import account_state, accounts
from helpdesk.services.identity.verification import active_device
from helpdesk.services.integration.identity_copy import refresh_copy
from helpdesk.services.state_view import SqlStateView, stored_identity_provider

_REQUEST_ID = "switch-identity"


@dataclass(frozen=True)
class AccountDifference:
    who: str
    reason: str


@dataclass(frozen=True)
class IdentitySwitchReport:
    """``changed`` is False when nothing was recorded: the accounts already were where wanted,
    ``differences`` stand in the way. Employee codes in ``privileged`` were compared but given no
    password there, those in ``without_password`` cannot sign in."""

    changed: bool
    compared: int = 0
    differences: tuple[AccountDifference, ...] = ()
    privileged: tuple[str, ...] = ()
    without_password: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Person:
    employee_id: int
    code: str
    full_name: str
    email: str
    account_id: int
    username: str
    status: str
    lock_reason: str | None
    is_privileged: bool
    groups: frozenset[str]
    has_left: bool

    @property
    def may_sign_in(self) -> bool:
        held = self.lock_reason == LockReason.SECURITY_HOLD.value
        return self.status != AccountStatus.DISABLED.value and not held


class IdentitySwitch:
    """``sessions`` use the application role; ``owner_sessions`` may write the record. With a
    ``demo_password`` everybody gets that lasting password instead of a temporary one."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        owner_sessions: sessionmaker[Session],
        clock: Clock,
        rng: Rng,
        directory: DirectoryAdapter,
        policy: PolicyEngine,
        ensure_lock: Callable[[], None],
        *,
        policy_mode: PolicyMode = "enforce",
        demo_password: str | None = None,
    ) -> None:
        self._sessions = sessions
        self._owner_sessions = owner_sessions
        self._clock = clock
        self._rng = rng
        self._directory = directory
        self._policy = policy
        self._ensure_lock = ensure_lock
        self._policy_mode: PolicyMode = policy_mode
        self._demo_password = demo_password

    def run(self, target: IdentityProvider) -> IdentitySwitchReport:
        """Raises DomainError while a change of the external system is pending, and
        ``DirectoryError`` when that system cannot be used; nothing is recorded then."""
        with self._sessions() as session:
            current = stored_identity_provider(session)
            if current == target.value:
                return IdentitySwitchReport(changed=False)
            _require_nothing_pending(session)
            people = _people(session)
            known_groups = frozenset(session.scalars(select(Group.code)))
        outward = target is IdentityProvider.KEYCLOAK
        hidden = self._directory.privileged_usernames()
        differences = []
        privileged = []
        for person in people:
            self._ensure_lock()
            unwritable = person.is_privileged or person.username.casefold() in hidden
            if unwritable:
                privileged.append(person.code)
            try:
                if outward:
                    problem = (
                        self._compare_hidden(person)
                        if unwritable
                        else self._load_there(person, known_groups)
                    )
                else:
                    problem = self._bring_back(person, known_groups, hidden=unwritable)
            except DirectoryRejectedError as error:
                problem = error.message
            if problem:
                differences.append(AccountDifference(person.code, problem))
        if outward:
            differences += self._strangers(people, hidden)
        report = IdentitySwitchReport(
            changed=False,
            compared=len(people),
            differences=tuple(differences),
            privileged=tuple(privileged),
        )
        if differences:
            return report
        if outward:
            writable = [person for person in people if person.code not in report.privileged]
            without = self._hand_out_passwords(writable)
            with self._owner_sessions() as session:
                self._record(session, current, target, report, without)
                session.commit()
        else:
            # One transaction: nobody is left with a new password and the old record.
            with self._owner_sessions() as session:
                without = self._set_local_passwords(session, people)
                self._record(session, current, target, report, without)
                session.commit()
        return IdentitySwitchReport(
            changed=True,
            compared=report.compared,
            privileged=report.privileged,
            without_password=without,
        )

    def _load_there(self, person: _Person, known_groups: frozenset[str]) -> str | None:
        """Create or correct the account there; what still differs afterwards."""
        username = person.username
        self._directory.create_account(
            NewDirectoryAccount(username, person.code, person.full_name, person.email)
        )
        found = self._directory.read_account(username)
        if missing := person.groups - found.groups:
            self._directory.join_groups(username, missing)
        if extra := (found.groups & known_groups) - person.groups:
            self._directory.leave_groups(username, extra)
        if not person.may_sign_in:
            self._directory.disable_account(username)
        elif not found.enabled:
            self._directory.enable_account(username)
        return _difference(person, self._directory.read_account(username))

    def _compare_hidden(self, person: _Person) -> str | None:
        return _difference(person, self._directory.inspect_account(person.username))

    def _strangers(self, people: list[_Person], hidden: frozenset[str]) -> list[AccountDifference]:
        """Accounts that can sign in there and belong to nobody here."""
        expected = {person.username.casefold() for person in people}
        enabled = {
            name.casefold() for name, active in self._directory.list_accounts().items() if active
        }
        return [
            AccountDifference(username, "có ở hệ thống tài khoản mà không có ở đây")
            for username in sorted((enabled | hidden) - expected)
        ]

    def _bring_back(
        self, person: _Person, known_groups: frozenset[str], *, hidden: bool
    ) -> str | None:
        read = self._directory.inspect_account if hidden else self._directory.read_account
        read_at = self._clock.now()
        found = read(person.username)
        with self._sessions() as session:
            refresh_copy(session, self._clock, person.account_id, found, read_at=read_at)
            session.commit()
        # BR-12 holds wherever the account is kept.
        if person.has_left and (found.enabled or found.groups):
            return "đã nghỉ việc mà còn đăng nhập được hoặc còn nhóm"
        if unknown := found.groups - known_groups:
            return f"thuộc nhóm không có ở đây: {', '.join(sorted(unknown))}"
        return None

    def _hand_out_passwords(self, people: list[_Person]) -> tuple[str, ...]:
        """Over there, one person at a time; each message is committed once its password works."""
        without = []
        for person in people:
            if not person.may_sign_in:
                continue
            self._ensure_lock()
            if self._demo_password is not None:
                self._directory.set_password(person.username, self._demo_password)
                continue
            with self._sessions() as session:
                account = session.get_one(Account, person.account_id)
                device = active_device(session, person.employee_id)
                if device is None:
                    without.append(person.code)
                    continue
                temporary = accounts.new_temporary_password(self._rng)
                self._directory.set_temporary_password(person.username, temporary)
                self._directory.end_sessions(person.username)
                account.must_change_password = True
                account.password_changed_at = self._clock.now()
                accounts.send_temporary_password(session, device, temporary, clock=self._clock)
                session.commit()
        return tuple(without)

    def _set_local_passwords(self, session: Session, people: list[_Person]) -> tuple[str, ...]:
        """Whoever cannot be given a new password loses the old one."""
        without = []
        for person in people:
            account = session.get_one(Account, person.account_id, with_for_update=True)
            if account.lock_reason == LockReason.FAILED_LOGINS.value:
                account_state.release_lock(account)
            device = active_device(session, person.employee_id)
            may_sign_in = (
                account.status != AccountStatus.DISABLED.value
                and account.lock_reason != LockReason.SECURITY_HOLD.value
            )
            if may_sign_in and self._demo_password is not None:
                account_state.set_password(
                    account, self._demo_password, temporary=False, now=self._clock.now()
                )
            elif may_sign_in and device is not None:
                accounts.issue_temporary_password(
                    session, account, device, clock=self._clock, rng=self._rng
                )
            else:
                account.password_hash = None
                if may_sign_in:
                    without.append(person.code)
        return tuple(without)

    def _record(
        self,
        session: Session,
        current: str,
        target: IdentityProvider,
        report: IdentitySwitchReport,
        without_password: tuple[str, ...],
    ) -> None:
        ctx = ActionContext(channel="system", policy_mode=self._policy_mode, request_id=_REQUEST_ID)
        action = Action(type=ActionType.SWITCH_IDENTITY)
        self._ensure_lock()
        decision: Decision = self._policy.check(action, ctx, SqlStateView(session))
        if decision.outcome != "allow":
            raise DomainError("switch_denied", "Quy tắc không cho chuyển nơi giữ tài khoản.")
        session.execute(
            update(IntegrationState).values(
                identity_provider=target.value, updated_at=self._clock.now()
            )
        )
        audit.succeed(
            session,
            self._clock,
            ctx,
            action.type,
            decision,
            audit.AuditTarget("integration_state", 1),
            details={
                "from": current,
                "to": target.value,
                "compared": report.compared,
                "privileged": list(report.privileged),
                "no_device": list(without_password),
            },
        )


def _difference(person: _Person, found: DirectoryAccount) -> str | None:
    wrong = []
    if found.enabled != person.may_sign_in:
        wrong.append("bật hay vô hiệu hóa")
    if found.groups != person.groups:
        wrong.append("nhóm")
    return f"khác nhau ở: {', '.join(wrong)}" if wrong else None


def _require_nothing_pending(session: Session) -> None:
    """A change made by hand waits until its ticket is cancelled or refused."""
    dropped = select(Ticket.number).where(
        Ticket.status.in_([TicketStatus.CANCELLED.value, TicketStatus.REJECTED.value])
    )
    by_hand = and_(
        ExternalOperation.state == ExternalOperationState.MANUAL.value,
        ExternalOperation.params["ticket_number"].astext.not_in(dropped),
    )
    pending = session.execute(
        select(func.count())
        .select_from(ExternalOperation)
        .where(or_(ExternalOperation.state == ExternalOperationState.PENDING.value, by_hand))
    ).scalar_one()
    if pending:
        raise DomainError(
            "operations_pending",
            f"Còn {pending} thao tác tài khoản đang chờ. Cho worker làm xong rồi chạy lại.",
        )


def _people(session: Session) -> list[_Person]:
    """Everybody who was ever given an account, by employee code."""
    memberships: dict[int, set[str]] = {}
    for account_id, code in session.execute(
        select(GroupMembership.account_id, Group.code).join(
            Group, Group.id == GroupMembership.group_id
        )
    ):
        memberships.setdefault(account_id, set()).add(code)
    rows = session.execute(
        select(Employee, Account)
        .join(Account, Account.employee_id == Employee.id)
        .where(Account.status != AccountStatus.NOT_PROVISIONED.value)
        .order_by(Employee.code)
    )
    return [
        _Person(
            employee.id,
            employee.code,
            employee.full_name,
            employee.email,
            account.id,
            account.username,
            account.status,
            account.lock_reason,
            account.is_privileged,
            frozenset(memberships.get(account.id, ())),
            employee.employment_status == EmploymentStatus.TERMINATED.value,
        )
        for employee, account in rows
    ]
