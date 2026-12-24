"""Joiner, mover and leaver on the portal (SV-09..11, FR-JML, BR-11, BR-12).

Same pattern as ``identity/accounts.py``: quota lock of the person concerned, then their rows
``FOR UPDATE``, then ``policy.check``, then the change with its ticket, ``jml_requests`` row and
audit row in the caller's transaction. A denial is a result; a business refusal raises
``DomainError`` before any write. Services never commit.

With an ``external`` account system each operation returns the change still to be made, and
``record_onboard``, ``record_transfer`` or ``record_offboard`` writes it down once that system
confirms it.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.contract.enums import EmployeeRole
from helpdesk.core.clock import VIETNAM_TIME, Clock
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.core.rng import Rng
from helpdesk.core.security import Secret
from helpdesk.models.access import Group, GroupMembership, Resource
from helpdesk.models.catalog import CatalogItem, JmlRequest
from helpdesk.models.enums import (
    STAFF_ROLES,
    USABLE_ACCOUNT_STATUSES,
    AccountStatus,
    EmploymentStatus,
    ExternalOperationKind,
    GrantedVia,
    GroupKind,
    JmlKind,
    JmlStatus,
    TicketCategory,
    TicketStatus,
    TicketType,
)
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account, Department, Employee, RegisteredDevice
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.context import require_local_identity
from helpdesk.services.identity import account_state
from helpdesk.services.identity.accounts import (
    issue_temporary_password,
    send_temporary_password,
)
from helpdesk.services.identity.phone import demo_phone_hash, register_phone, require_free_number
from helpdesk.services.identity.verification import active_device
from helpdesk.services.paging import MAX_PAGE_SIZE
from helpdesk.services.person_search import person_matches
from helpdesk.services.requests import departure
from helpdesk.services.requests.access import COMPANY_WIDE_GROUP_CODE
from helpdesk.services.result import PendingChange, RefreshCopy, ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets.filing import MAX_SUBJECT_CHARS, TicketDraft, open_own_ticket
from helpdesk.services.tickets.taxonomy import ServiceCode


@dataclass(frozen=True, slots=True)
class _Subject:
    """The person an operation is about, rows locked."""

    employee: Employee
    account: Account | None


def _lock_subject(
    session: Session,
    employee_code: str,
    before_rows: Callable[[Session, int], None] | None = None,
) -> _Subject | None:
    """``before_rows`` takes the locks that come between the quota lock and the rows."""
    target = session.scalars(select(Employee.id).where(Employee.code == employee_code)).first()
    if target is None:
        return None
    lock_employee_quota(session, target)
    if before_rows is not None:
        before_rows(session, target)
    # NO KEY UPDATE: an approval executing for this person holds their account row and then
    # takes a key share on this row through its foreign keys; FOR UPDATE would deadlock.
    employee = session.scalars(
        select(Employee)
        .where(Employee.id == target)
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    ).one()
    account = session.scalars(
        select(Account)
        .where(Account.employee_id == target)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()
    return _Subject(employee, account)


def _relock(
    session: Session,
    employee_id: int,
    before_rows: Callable[[Session, int], None] | None = None,
) -> _Subject:
    """``_lock_subject`` for a change confirmed over there, whose person is already known."""
    code = session.scalars(select(Employee.code).where(Employee.id == employee_id)).one()
    subject = _lock_subject(session, code, before_rows)
    assert subject is not None  # noqa: S101 - employees are never deleted
    return subject


def _check(
    session: Session,
    ctx: ActionContext,
    action_type: ActionType,
    employee_code: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
    external: RefreshCopy | None,
    before_rows: Callable[[Session, int], None] | None = None,
) -> tuple[Decision, _Subject | None]:
    """Lock the person and ask the rules. A denial is audited here. An unknown code is only
    reported (NotFoundError) to someone the rules would have let act."""
    if external is None:
        require_local_identity(session)
    subject = _lock_subject(session, employee_code, before_rows)
    if external is not None:
        external(session)
    target_id = subject.employee.id if subject else None
    action = Action(type=action_type, target_employee_id=target_id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        audit.deny(
            session, clock, ctx, action_type, decision, audit.AuditTarget("employee", target_id)
        )
    elif subject is None:
        raise NotFoundError("employee_not_found", "Không tìm thấy nhân viên.")
    return decision, subject


def _headed_departments(session: Session, employee_id: int) -> Sequence[Department]:
    return session.scalars(
        select(Department)
        .where(Department.head_employee_id == employee_id)
        .order_by(Department.code)
    ).all()


def _held_group_codes(
    session: Session, account: Account, *conditions: ColumnElement[bool]
) -> list[str]:
    """Codes of the groups the account is in that match ``conditions``."""
    return list(
        session.scalars(
            select(Group.code)
            .join(GroupMembership, GroupMembership.group_id == Group.id)
            .where(GroupMembership.account_id == account.id, *conditions)
            .order_by(Group.code)
        )
    )


def _onboarding_group_ids(session: Session, department_id: int) -> list[int]:
    company_wide = session.scalars(select(Group.id).where(Group.code == COMPANY_WIDE_GROUP_CODE))
    return [*_default_group_ids(session, department_id), *company_wide]


def _default_group_ids(session: Session, department_id: int) -> list[int]:
    """The department's own group. Department baselines of resource groups live only in the seed
    fixtures, so they are not granted here."""
    return list(
        session.scalars(
            select(Group.id).where(
                Group.kind == GroupKind.DEPARTMENT_DEFAULT.value,
                Group.department_id == department_id,
            )
        )
    )


def _join_groups(
    session: Session, account: Account, group_ids: list[int], ticket: Ticket, clock: Clock
) -> list[str]:
    if not group_ids:
        return []
    added = session.scalars(
        pg_insert(GroupMembership)
        .values(
            [
                {
                    "group_id": group_id,
                    "account_id": account.id,
                    "granted_at": clock.now(),
                    "granted_via": GrantedVia.JML.value,
                    "source_ticket_id": ticket.id,
                }
                for group_id in group_ids
            ]
        )
        .on_conflict_do_nothing(index_elements=["group_id", "account_id"])
        .returning(GroupMembership.group_id)
    ).all()
    return _group_codes(session, added)


def _leave_groups(
    session: Session, account: Account, *conditions: ColumnElement[bool]
) -> list[str]:
    """Remove the memberships whose group matches ``conditions`` (all of them without any)."""
    removed = session.scalars(
        delete(GroupMembership)
        .where(
            GroupMembership.account_id == account.id,
            GroupMembership.group_id.in_(select(Group.id).where(*conditions)),
        )
        .returning(GroupMembership.group_id)
    ).all()
    return _group_codes(session, removed)


def _group_codes(session: Session, group_ids: Sequence[int]) -> list[str]:
    return list(
        session.scalars(select(Group.code).where(Group.id.in_(group_ids)).order_by(Group.code))
    )


def _file_case(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    kind: JmlKind,
    subject: _Subject,
    *,
    service_code: ServiceCode,
    title: str,
    target_department_id: int | None = None,
) -> Ticket:
    """The ``resolved`` REQ ticket of the person acting, and the ``jml_requests`` row."""
    employee = subject.employee
    ticket = open_own_ticket(
        session,
        ctx,
        TicketDraft(
            type=TicketType.JML,
            service_code=service_code,
            category=TicketCategory.OTHER,
            subcategory="other",
            subject=f"{title} {employee.code} {employee.full_name}"[:MAX_SUBJECT_CHARS],
            description=f"{title} nhân viên {employee.code}, thực hiện trên cổng.",
        ),
        clock=clock,
        status=TicketStatus.RESOLVED,
    )
    requested_by = ctx.authenticated_employee_id
    assert requested_by is not None  # noqa: S101 - BR-11 denies an anonymous requester
    session.add(
        JmlRequest(
            kind=kind.value,
            subject_employee_id=employee.id,
            requested_by_id=requested_by,
            target_department_id=target_department_id,
            effective_date=clock.now().astimezone(VIETNAM_TIME).date(),
            status=JmlStatus.COMPLETED.value,
            ticket_id=ticket.id,
        )
    )
    return ticket


def _finish(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    action_type: ActionType,
    decision: Decision,
    subject: _Subject,
    ticket: Ticket,
    details: dict[str, Any],
) -> ServiceResult:
    session.flush()
    audit.succeed(
        session,
        clock,
        ctx,
        action_type,
        decision,
        audit.AuditTarget("employee", subject.employee.id, ticket.id),
        details={**details, "ticket_number": ticket.number},
    )
    return ServiceResult(
        decision,
        {"employee_code": subject.employee.code, "ticket_number": ticket.number, **details},
    )


def _new_account(session: Session, employee: Employee) -> Account:
    username = employee.email.split("@", 1)[0].lower()
    if session.scalars(select(Account.id).where(Account.username == username)).first():
        raise DomainError(
            "username_taken",
            "Tên đăng nhập suy ra từ email đã có người dùng. Hãy nhờ quản trị IT tạo tài khoản.",
        )
    account = Account(
        employee_id=employee.id,
        username=username,
        status=AccountStatus.NOT_PROVISIONED.value,
    )
    session.add(account)
    session.flush()
    return account


def _device_of_new_hire(
    session: Session, subject: _Subject, phone_number: str | None
) -> RegisteredDevice | None:
    """Everything that must hold before onboarding writes. Returns the registered device, or None
    when ``phone_number`` is to be registered. A number is never taken for a profile that already
    has a device: HR could otherwise redirect the temporary password."""
    if subject.employee.employment_status != EmploymentStatus.PRE_HIRE.value:
        raise DomainError(
            "not_pre_hire",
            "Chỉ tiếp nhận được hồ sơ chưa vào làm (có thể người này đã được tiếp nhận).",
        )
    account = subject.account
    if account is not None and account.status != AccountStatus.NOT_PROVISIONED.value:
        raise DomainError("account_already_provisioned", "Tài khoản đã được cấp phát trước đó.")
    device = active_device(session, subject.employee.id)
    if device is None and phone_number is None:
        raise DomainError(
            "no_registered_device",
            "Hồ sơ chưa có thiết bị đã đăng ký nên không có nơi gửi mật khẩu tạm. "
            "Hãy nhập số điện thoại của nhân viên để đăng ký khi tiếp nhận.",
        )
    if device is not None and phone_number is not None:
        raise DomainError(
            "device_already_registered",
            "Hồ sơ đã có thiết bị đã đăng ký nên không nhận số điện thoại khác. "
            "Hãy bỏ trống ô số điện thoại; muốn đổi thiết bị, nhờ quản trị IT.",
        )
    return device


def onboard(
    session: Session,
    ctx: ActionContext,
    employee_code: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
    rng: Rng,
    phone_number: str | None = None,
    demo_phone_secret: Secret | None = None,
    external: RefreshCopy | None = None,
) -> ServiceResult:
    """SV-09: activate a ``pre_hire`` profile and its account, join the default groups and send
    a temporary password to the registered device (never returned). A profile without a device
    needs ``phone_number``, which is registered here. Raises DomainError for a profile that is not
    ``pre_hire`` (a second click included), and for a missing or unwanted phone number."""
    action = ActionType.ONBOARD_EMPLOYEE
    decision, subject = _check(
        session, ctx, action, employee_code, policy=policy, clock=clock, external=external
    )
    if decision.outcome != "allow" or subject is None:
        return ServiceResult(decision)
    _device_of_new_hire(session, subject, phone_number)
    employee = subject.employee
    if phone_number is not None:
        require_free_number(session, phone_number, employee_id=employee.id)
    account = subject.account or _new_account(session, employee)
    token_hash = demo_phone_hash(employee, demo_phone_secret)
    if external is not None:
        group_ids = _onboarding_group_ids(session, employee.department_id)
        params = {"add": _group_codes(session, group_ids)}
        if phone_number is not None:
            params |= {"phone_number": phone_number, "phone_token_hash": token_hash}
        return ServiceResult(
            decision,
            pending=PendingChange(
                ExternalOperationKind.ONBOARD,
                employee.id,
                account.id,
                ctx,
                decision,
                params=params,
            ),
        )
    return _apply_onboard(
        session,
        ctx,
        clock,
        decision,
        _Subject(employee, account),
        phone_number=phone_number,
        phone_token_hash=token_hash,
        give_password=lambda device: issue_temporary_password(
            session, account, device, clock=clock, rng=rng
        ),
    )


def record_onboard(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    employee_id: int,
    *,
    phone_number: str | None,
    phone_token_hash: str | None,
    temporary_password: str,
) -> ServiceResult:
    """Write down an onboarding the external system has made, and send the password it was given
    to the registered device."""
    subject = _relock(session, employee_id)
    account = subject.account
    assert account is not None  # noqa: S101 - made when the operation was recorded

    def give_password(device: RegisteredDevice) -> None:
        account.must_change_password = True
        account.password_changed_at = clock.now()
        send_temporary_password(session, device, temporary_password, clock=clock)

    return _apply_onboard(
        session,
        ctx,
        clock,
        decision,
        subject,
        phone_number=phone_number,
        phone_token_hash=phone_token_hash,
        give_password=give_password,
    )


def _apply_onboard(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    subject: _Subject,
    *,
    phone_number: str | None,
    phone_token_hash: str | None,
    give_password: Callable[[RegisteredDevice], None],
) -> ServiceResult:
    employee, account = subject.employee, subject.account
    assert account is not None  # noqa: S101 - onboarding makes it first
    device = active_device(session, employee.id)
    registering = device is None
    if device is None:
        assert phone_number is not None  # noqa: S101 - _device_of_new_hire refused otherwise
        device = register_phone(session, employee.id, phone_number, clock, phone_token_hash)
    employee.employment_status = EmploymentStatus.ACTIVE.value
    account.status = AccountStatus.ACTIVE.value
    give_password(device)
    ticket = _file_case(
        session, ctx, clock, JmlKind.JOINER, subject, service_code="SV-09", title="Tiếp nhận"
    )
    group_ids = _onboarding_group_ids(session, employee.department_id)
    added = _join_groups(session, account, group_ids, ticket, clock)
    # The number itself is personal data and stays out of the audit log.
    details = {
        "added_groups": added,
        "delivered_to": device.kind,
        "device_registered": registering,
    }
    return _finish(
        session, ctx, clock, ActionType.ONBOARD_EMPLOYEE, decision, subject, ticket, details
    )


def transfer(
    session: Session,
    ctx: ActionContext,
    employee_code: str,
    department_code: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
    external: RefreshCopy | None = None,
) -> ServiceResult:
    """SV-10: move an active employee. The groups of the old department, its resources included,
    are removed; company-wide ones and grants from other departments stay. Raises DomainError for
    the current department (a second click included) and for a department head."""
    action = ActionType.TRANSFER_EMPLOYEE
    decision, subject = _check(
        session, ctx, action, employee_code, policy=policy, clock=clock, external=external
    )
    if decision.outcome != "allow" or subject is None:
        return ServiceResult(decision)
    employee, account = subject.employee, subject.account
    if employee.employment_status != EmploymentStatus.ACTIVE.value:
        raise DomainError("employee_not_active", "Chỉ chuyển phòng được nhân viên đang làm việc.")
    department = _department(session, department_code)
    if department.id == employee.department_id:
        raise DomainError("already_in_department", "Nhân viên đã ở phòng này.")
    if _headed_departments(session, employee.id):
        raise DomainError(
            "is_department_head",
            "Người này đang là trưởng phòng. Cần đổi trưởng phòng trước khi chuyển.",
        )
    if account is None or account.status not in USABLE_ACCOUNT_STATUSES:
        raise DomainError("account_not_usable", "Tài khoản của người này không còn sử dụng được.")
    if external is not None:
        leaving = _held_group_codes(session, account, Group.department_id == employee.department_id)
        joining = _group_codes(session, _default_group_ids(session, department.id))
        return ServiceResult(
            decision,
            pending=PendingChange(
                ExternalOperationKind.TRANSFER,
                employee.id,
                account.id,
                ctx,
                decision,
                target_code=department.code,
                params={"add": joining, "remove": leaving},
            ),
        )
    return _apply_transfer(session, ctx, clock, decision, subject, department)


def record_transfer(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    employee_id: int,
    department_code: str,
) -> ServiceResult:
    """Write down a move whose groups the external system has changed."""
    subject = _relock(session, employee_id)
    department = _department(session, department_code)
    return _apply_transfer(session, ctx, clock, decision, subject, department)


def _department(session: Session, code: str) -> Department:
    department = session.scalars(select(Department).where(Department.code == code)).first()
    if department is None:
        raise NotFoundError("department_not_found", "Không tìm thấy phòng ban.")
    return department


def _apply_transfer(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    subject: _Subject,
    department: Department,
) -> ServiceResult:
    employee, account = subject.employee, subject.account
    assert account is not None  # noqa: S101 - a transfer needs a usable account
    old_department_id = employee.department_id
    old_code = session.scalars(
        select(Department.code).where(Department.id == old_department_id)
    ).one()
    employee.department_id = department.id
    # The approver chain falls back to the manager (BR-08): the old head must not stay in it.
    if department.head_employee_id is not None:
        employee.manager_id = department.head_employee_id
    ticket = _file_case(
        session,
        ctx,
        clock,
        JmlKind.MOVER,
        subject,
        service_code="SV-10",
        title="Chuyển phòng",
        target_department_id=department.id,
    )
    removed = _leave_groups(session, account, Group.department_id == old_department_id)
    added = _join_groups(
        session, account, _default_group_ids(session, department.id), ticket, clock
    )
    details = {
        "from_department": old_code,
        "to_department": department.code,
        "removed_groups": removed,
        "added_groups": added,
    }
    return _finish(
        session, ctx, clock, ActionType.TRANSFER_EMPLOYEE, decision, subject, ticket, details
    )


def _handover_blockers(session: Session, employee_id: int) -> list[str]:
    """What would be left without anybody responsible."""
    blockers = [f"trưởng phòng {d.name}" for d in _headed_departments(session, employee_id)]
    resources = session.scalars(
        select(Resource.code)
        .where(Resource.owner_employee_id == employee_id)
        .order_by(Resource.code)
    ).all()
    if resources:
        blockers.append(f"chủ sở hữu tài nguyên {', '.join(resources)}")
    items = session.scalars(
        select(CatalogItem.code)
        .where(CatalogItem.owner_employee_id == employee_id)
        .order_by(CatalogItem.code)
    ).all()
    if items:
        blockers.append(f"người duyệt danh mục {', '.join(items)}")
    return blockers


def _can_be_offboarded(session: Session, subject: _Subject) -> bool:
    """An active employee, or one already marked as gone whose access was never removed."""
    status = subject.employee.employment_status
    if status == EmploymentStatus.ACTIVE.value:
        return True
    if status != EmploymentStatus.TERMINATED.value or subject.account is None:
        return False
    return (
        subject.account.status != AccountStatus.DISABLED.value
        or _membership_count(session, subject.account) > 0
    )


def _membership_count(session: Session, account: Account) -> int:
    return session.execute(
        select(func.count())
        .select_from(GroupMembership)
        .where(GroupMembership.account_id == account.id)
    ).scalar_one()


def _deactivate_devices(session: Session, employee_id: int) -> int:
    """Codes and passwords must not reach the phone of somebody who left. Rows are kept."""
    deactivated = session.scalars(
        update(RegisteredDevice)
        .where(RegisteredDevice.employee_id == employee_id, RegisteredDevice.is_active.is_(True))
        .values(is_active=False)
        .returning(RegisteredDevice.id)
    ).all()
    return len(deactivated)


def _verify_offboarded(session: Session, employee_id: int) -> None:
    """BR-12, read back from the database inside the same transaction; raising rolls it back."""
    row = session.execute(
        select(Account.id, Account.status).where(Account.employee_id == employee_id)
    ).first()
    if row is None:
        return
    account_id, status = row
    groups = session.execute(
        select(func.count())
        .select_from(GroupMembership)
        .where(GroupMembership.account_id == account_id)
    ).scalar_one()
    if status != AccountStatus.DISABLED.value or groups:
        raise DomainError(
            "offboarding_incomplete",
            "Không vô hiệu hóa hoặc gỡ hết quyền được, chưa có gì thay đổi. Hãy chuyển cho IT.",
        )


def offboard(
    session: Session,
    ctx: ActionContext,
    employee_code: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
    external: RefreshCopy | None = None,
) -> ServiceResult:
    """SV-11: mark the employee ``terminated``, disable the account (which ends their sessions),
    remove every group, deactivate their devices and close their waiting requests. Raises
    DomainError while they still head a department or own a resource or catalogue item, when there
    is nothing left to remove (a second click included) and when the BR-12 check after the change
    fails."""
    action = ActionType.OFFBOARD_EMPLOYEE
    decision, subject = _check(
        session,
        ctx,
        action,
        employee_code,
        policy=policy,
        clock=clock,
        external=external,
        before_rows=departure.lock_requests_of,
    )
    if decision.outcome != "allow" or subject is None:
        return ServiceResult(decision)
    if not _can_be_offboarded(session, subject):
        raise DomainError(
            "nothing_to_offboard",
            "Nhân viên này chưa vào làm hoặc đã được cho nghỉ và gỡ hết quyền.",
        )
    employee, account = subject.employee, subject.account
    blockers = _handover_blockers(session, employee.id)
    if blockers:
        raise DomainError(
            "handover_required",
            f"Cần bàn giao trước khi cho nghỉ: {'; '.join(blockers)}.",
        )
    # Somebody never given an account has nothing over there.
    if (
        external is not None
        and account is not None
        and account.status != AccountStatus.NOT_PROVISIONED.value
    ):
        return ServiceResult(
            decision,
            pending=PendingChange(
                ExternalOperationKind.OFFBOARD,
                employee.id,
                account.id,
                ctx,
                decision,
                params={"remove": _held_group_codes(session, account)},
            ),
        )
    return _apply_offboard(session, ctx, clock, decision, subject)


def record_offboard(
    session: Session, ctx: ActionContext, clock: Clock, decision: Decision, employee_id: int
) -> ServiceResult:
    """Write down a leaver whose account the external system has disabled and emptied."""
    subject = _relock(session, employee_id, departure.lock_requests_of)
    return _apply_offboard(session, ctx, clock, decision, subject)


def _apply_offboard(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    decision: Decision,
    subject: _Subject,
) -> ServiceResult:
    employee, account = subject.employee, subject.account
    employee.employment_status = EmploymentStatus.TERMINATED.value
    employee.end_date = employee.end_date or clock.now().astimezone(VIETNAM_TIME).date()
    removed: list[str] = []
    if account is not None:
        account_state.disable(account, clock.now())
        removed = _leave_groups(session, account)
    deactivated = _deactivate_devices(session, employee.id)
    ticket = _file_case(
        session, ctx, clock, JmlKind.LEAVER, subject, service_code="SV-11", title="Cho nghỉ việc"
    )
    session.flush()
    _verify_offboarded(session, employee.id)
    cancelled = departure.cancel_open_requests(
        session, ctx, employee.id, decision=decision, clock=clock
    )
    details = {
        "removed_groups": removed,
        "devices_deactivated": deactivated,
        "cancelled_requests": cancelled,
    }
    return _finish(
        session, ctx, clock, ActionType.OFFBOARD_EMPLOYEE, decision, subject, ticket, details
    )


def _is_hr(ctx: ActionContext) -> bool:
    return ctx.role == EmployeeRole.HR.value


def _people_of(session: Session, ctx: ActionContext, requester: int) -> list[ColumnElement[bool]]:
    """Everyone for HR, their departments for a head; never the caller, IT staff or privileged
    accounts (BR-11)."""
    privileged = select(Account.employee_id).where(Account.is_privileged.is_(True))
    conditions: list[ColumnElement[bool]] = [
        Employee.id != requester,
        Employee.role.not_in(sorted(STAFF_ROLES)),
        Employee.id.not_in(privileged),
    ]
    if not _is_hr(ctx):
        headed = [d.id for d in _headed_departments(session, requester)]
        conditions.append(Employee.department_id.in_(headed))
    return conditions


def can_manage_people(session: Session, ctx: ActionContext) -> bool:
    """Whether the logged-in person has anyone to act on. The head of IT has nobody: IT staff are
    not handled here."""
    requester = ctx.authenticated_employee_id
    if requester is None:
        return False
    someone = select(Employee.id).where(*_people_of(session, ctx, requester)).limit(1)
    return session.scalars(someone).first() is not None


def _require_people_manager(session: Session, ctx: ActionContext) -> int:
    requester = ctx.authenticated_employee_id
    if requester is None or not (_is_hr(ctx) or _headed_departments(session, requester)):
        raise ForbiddenError(
            "people_managers_only", "Chỉ phòng Nhân sự hoặc trưởng phòng mới xem được mục này."
        )
    return requester


def _offered_actions(is_hr: bool, employment: str, account_status: str | None) -> list[str]:
    """Buttons for one row of the list. A hint only: each operation checks the rules again."""
    if employment == EmploymentStatus.PRE_HIRE.value:
        return ["onboard"] if is_hr else []
    if employment == EmploymentStatus.ACTIVE.value:
        return ["transfer", "offboard"] if is_hr else ["offboard"]
    left_open = account_status is not None and account_status != AccountStatus.DISABLED.value
    return ["offboard"] if left_open else []


def list_people(
    session: Session,
    ctx: ActionContext,
    *,
    text: str | None = None,
    limit: int = MAX_PAGE_SIZE,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """The people the caller may act on, by code, and how many match ``text`` (part of the code
    or the name, never a pattern)."""
    requester = _require_people_manager(session, ctx)
    is_hr = _is_hr(ctx)
    conditions = _people_of(session, ctx, requester)
    if text is not None and text.strip():
        conditions.append(person_matches(text))
    total = session.execute(
        select(func.count()).select_from(Employee).where(*conditions)
    ).scalar_one()
    has_device = (
        select(RegisteredDevice.id)
        .where(RegisteredDevice.employee_id == Employee.id, RegisteredDevice.is_active)
        .exists()
    )
    rows = session.execute(
        select(Employee, Department, Account.status, has_device)
        .join(Department, Department.id == Employee.department_id)
        .outerjoin(Account, Account.employee_id == Employee.id)
        .where(*conditions)
        .order_by(Employee.code)
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    ).all()
    return [
        {
            "employee_code": employee.code,
            "full_name": employee.full_name,
            "title": employee.title,
            "department_code": department.code,
            "department_name": department.name,
            "employment_status": employee.employment_status,
            "account_status": account_status,
            "has_device": device,
            "actions": _offered_actions(is_hr, employee.employment_status, account_status),
        }
        for employee, department, account_status, device in rows
    ], total


def list_departments(session: Session, ctx: ActionContext) -> list[dict[str, str]]:
    """Departments, for choosing where to move someone."""
    _require_people_manager(session, ctx)
    rows = session.scalars(select(Department).order_by(Department.name))
    return [{"code": d.code, "name": d.name} for d in rows]
