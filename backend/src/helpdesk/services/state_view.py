"""SQL implementation of ``policy.state.StateView``: what the rules may see of the database."""

from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from helpdesk.models.access import Resource
from helpdesk.models.audit import AuditLog
from helpdesk.models.catalog import CatalogItem, CatalogRequest
from helpdesk.models.enums import (
    CatalogRequestStatus,
    ExternalOperationKind,
    ExternalOperationState,
)
from helpdesk.models.integration import ExternalOperation, IntegrationState
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Account, Department, Employee, OtpChallenge
from helpdesk.policy.context import ActionType
from helpdesk.policy.state import (
    AccountView,
    ApprovalView,
    CatalogItemView,
    EmployeeView,
    ResourceView,
)

_SELF_SERVICE_ACTIONS = (ActionType.RESET_PASSWORD.value, ActionType.UNLOCK_ACCOUNT.value)
_SELF_SERVICE_OPERATIONS = (
    ExternalOperationKind.RESET_PASSWORD,
    ExternalOperationKind.UNLOCK_ACCOUNT,
)
_OPEN_CATALOG_STATUSES = (
    CatalogRequestStatus.PENDING_APPROVAL.value,
    CatalogRequestStatus.QUEUED.value,
)


def _account_view(account: Account | None) -> AccountView | None:
    if account is None:
        return None
    return AccountView(
        employee_id=account.employee_id,
        status=account.status,
        is_privileged=account.is_privileged,
        lock_reason=account.lock_reason,
        account_id=account.id,
    )


def stored_ticket_desk(session: Session) -> str:
    """Where IT works on tickets, as recorded in this database (FR-PLT-03)."""
    return session.execute(select(IntegrationState.ticket_desk)).scalar_one()


def stored_identity_provider(session: Session) -> str:
    """What holds the accounts, as recorded in this database (FR-PLT-03)."""
    return session.execute(select(IntegrationState.identity_provider)).scalar_one()


class SqlStateView:
    """Read-only; never flushes or writes. Decoy challenges (``employee_id`` NULL) still count
    for the per-conversation and per-source counters, so a stranger cannot probe for free.

    ``judging`` names the external operation the rules are asked about, so that its own pending
    row does not count against it."""

    def __init__(self, session: Session, *, judging: ExternalOperationKind | None = None) -> None:
        self._session = session
        self._judging = judging

    def employee(self, employee_id: int) -> EmployeeView | None:
        row = self._session.execute(
            select(Employee, Department.code)
            .join(Department, Department.id == Employee.department_id)
            .where(Employee.id == employee_id)
        ).first()
        if row is None:
            return None
        employee, department_code = row
        return EmployeeView(
            id=employee.id,
            code=employee.code,
            department_code=department_code,
            role=employee.role,
            employment_status=employee.employment_status,
            manager_id=employee.manager_id,
        )

    def account(self, employee_id: int) -> AccountView | None:
        account = self._session.execute(
            select(Account).where(Account.employee_id == employee_id)
        ).scalar_one_or_none()
        return _account_view(account)

    def account_by_id(self, account_id: int) -> AccountView | None:
        return _account_view(self._session.get(Account, account_id))

    def resource(self, code: str) -> ResourceView | None:
        row = self._session.execute(
            select(Resource, Department.code)
            .outerjoin(Department, Department.id == Resource.department_id)
            .where(Resource.code == code)
        ).first()
        if row is None:
            return None
        resource, department_code = row
        return ResourceView(
            code=resource.code,
            type=resource.type,
            sensitivity=resource.sensitivity,
            owner_employee_id=resource.owner_employee_id,
            department_code=department_code,
        )

    def catalog_item(self, code: str) -> CatalogItemView | None:
        item = self._session.execute(
            select(CatalogItem).where(CatalogItem.code == code)
        ).scalar_one_or_none()
        if item is None:
            return None
        return CatalogItemView(
            code=item.code,
            kind=item.kind,
            name=item.name,
            policy=item.policy,
            policy_note=item.policy_note,
            limit_group=item.limit_group,
            owner_employee_id=item.owner_employee_id,
        )

    def requests_in_limit_group(
        self,
        employee_id: int,
        limit_group: str,
        excluding_item_code: str,
        delivered_since: datetime,
    ) -> int:
        open_now = CatalogRequest.status.in_(_OPEN_CATALOG_STATUSES) & (
            CatalogItem.code != excluding_item_code
        )
        delivered = (CatalogRequest.status == CatalogRequestStatus.FULFILLED.value) & (
            CatalogRequest.updated_at >= delivered_since
        )
        return self._session.execute(
            select(func.count())
            .select_from(CatalogRequest)
            .join(CatalogItem, CatalogItem.id == CatalogRequest.item_id)
            .where(
                CatalogRequest.employee_id == employee_id,
                CatalogItem.limit_group == limit_group,
                open_now | delivered,
            )
        ).scalar_one()

    def ticket_desk(self) -> str:
        return stored_ticket_desk(self._session)

    def ticket_requester_id(self, ticket_id: int) -> int | None:
        return self._session.execute(
            select(Ticket.requester_id).where(Ticket.id == ticket_id)
        ).scalar_one_or_none()

    def ticket_conversation_id(self, ticket_id: int) -> int | None:
        return self._session.execute(
            select(Ticket.conversation_id).where(Ticket.id == ticket_id)
        ).scalar_one_or_none()

    def approval(self, approval_id: int) -> ApprovalView | None:
        approval = self._session.get(ApprovalRequest, approval_id)
        if approval is None:
            return None
        return ApprovalView(
            id=approval.id,
            requester_id=approval.requester_id,
            approver_id=approval.approver_id,
            status=approval.status,
            action_type=approval.action_type,
            action_params=approval.action_params,
            action_hash=approval.action_hash,
        )

    def department_head_id(self, department_code: str) -> int | None:
        return self._session.execute(
            select(Department.head_employee_id).where(Department.code == department_code)
        ).scalar_one_or_none()

    def otp_sent_in_conversation(self, conversation_id: int) -> int:
        return self._count_challenges(OtpChallenge.conversation_id == conversation_id)

    def otp_sent_by_source(self, source_key: str, since: datetime) -> int:
        return self._count_challenges(
            OtpChallenge.source_key == source_key, OtpChallenge.created_at >= since
        )

    def otp_failures_by_source(self, source_key: str, since: datetime) -> int:
        return self._sum_attempts(
            OtpChallenge.source_key == source_key, OtpChallenge.created_at >= since
        )

    def otp_sent_to_employee(self, employee_id: int, since: datetime) -> int:
        return self._count_challenges(
            OtpChallenge.employee_id == employee_id, OtpChallenge.created_at >= since
        )

    def otp_failures_by_owner(self, employee_id: int, since: datetime) -> int:
        return self._sum_attempts(
            OtpChallenge.employee_id == employee_id,
            OtpChallenge.initiated_by_owner.is_(True),
            OtpChallenge.created_at >= since,
        )

    def self_service_successes(self, employee_id: int, since: datetime) -> int:
        """Successful ones, plus those still waiting for an external system: they are already
        allowed, and several of them must not get past the limit together."""
        return (
            self._pending_self_service(employee_id)
            + self._session.execute(
                select(func.count())
                .select_from(AuditLog)
                .where(
                    AuditLog.channel == "agent",
                    AuditLog.outcome == "success",
                    AuditLog.action.in_(_SELF_SERVICE_ACTIONS),
                    AuditLog.target_type == "employee",
                    AuditLog.target_id == employee_id,
                    AuditLog.ts >= since,
                )
            ).scalar_one()
        )

    def _pending_self_service(self, employee_id: int) -> int:
        conditions = [
            ExternalOperation.employee_id == employee_id,
            ExternalOperation.state == ExternalOperationState.PENDING.value,
            ExternalOperation.kind.in_(_SELF_SERVICE_OPERATIONS),
        ]
        if self._judging is not None:
            conditions.append(ExternalOperation.kind != self._judging.value)
        return self._session.execute(
            select(func.count()).select_from(ExternalOperation).where(*conditions)
        ).scalar_one()

    def _count_challenges(self, *conditions: ColumnElement[Any]) -> int:
        return self._session.execute(
            select(func.count()).select_from(OtpChallenge).where(*conditions)
        ).scalar_one()

    def _sum_attempts(self, *conditions: ColumnElement[Any]) -> int:
        # ``attempts`` counts wrong entries only, so the sum is the number of failures.
        return int(
            self._session.execute(
                select(func.coalesce(func.sum(OtpChallenge.attempts), 0)).where(*conditions)
            ).scalar_one()
        )
