"""Replacing the device that receives codes (BR-17): an IT admin does it on the desk, from the
``account/mfa_device`` ticket of the person, after checking who they are (URD 3.6).

Devices are kept here whichever system holds the accounts. The number goes into the device row
only: never into the audit log, a ticket event or a log line. Services never commit.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError, InvalidInputError, NotFoundError
from helpdesk.core.security import Secret
from helpdesk.models.enums import (
    TERMINAL_TICKET_STATUSES,
    DeviceMessageKind,
    DeviceVerification,
    TicketCategory,
    TicketEventType,
)
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Employee
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.desk import ticket_views
from helpdesk.services.identity import phone, verification
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import filing, history

_DEVICE_SUBCATEGORY = "mfa_device"
_PHONE_LIKE = re.compile(r"(?:\+84|(?<!\d)0)(?:[ .\-]?\d){8,}")
_VERIFICATION_LABELS = {
    DeviceVerification.CALL_BACK_EXTENSION: "gọi lại số máy lẻ trong danh bạ",
    DeviceVerification.MANAGER_CONFIRMATION: "quản lý trực tiếp xác nhận",
    DeviceVerification.IN_PERSON: "gặp trực tiếp",
}
_OLD_DEVICE_NOTICE = (
    "Thiết bị này không còn nhận mã xác minh của bạn: quản trị IT vừa đăng ký thiết bị khác. "
    "Nếu bạn không yêu cầu việc này, hãy báo ngay cho bộ phận IT."
)


def change_otp_device(
    session: Session,
    ctx: ActionContext,
    ticket_number: str,
    phone_number: str,
    verified_by: DeviceVerification,
    note: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
    secret: str,
    demo_phone_secret: Secret | None = None,
) -> ServiceResult:
    """Register ``phone_number`` for the requester of the ticket, retire the old device and the
    codes waiting on it. The ticket stays as it is. Raises NotFoundError for an unknown ticket and
    DomainError for a ticket of another kind, one already ended or without a requester, a number
    in use and a note that holds a number."""
    requester_id = _lock_requester(session, ticket_number)
    ticket = ticket_views.ticket_by_number(session, ticket_number, lock=True)
    action = Action(
        type=ActionType.CHANGE_OTP_DEVICE,
        ticket_id=ticket.id if ticket else None,
        target_employee_id=requester_id,
    )
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return audit.deny(session, clock, ctx, action.type, decision, audit.on_ticket(ticket))
    if ticket is None:
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    _require_device_ticket(ticket)
    assert requester_id is not None  # noqa: S101 - _require_device_ticket refused otherwise
    _check_note(note)
    phone.require_free_number(session, phone_number, employee_id=requester_id)
    replaced = _replace_device(
        session,
        session.get_one(Employee, requester_id),
        phone_number,
        clock=clock,
        secret=secret,
        demo_phone_secret=demo_phone_secret,
    )
    now = clock.now()
    text = (
        "Đã đổi thiết bị nhận mã xác minh đã đăng ký. "
        f"Cách xác minh: {_VERIFICATION_LABELS[verified_by]}. Ghi chú: {note.strip()}"
    )
    history.add_event(session, ctx, ticket, TicketEventType.COMMENT, now, {"text": text})
    ticket.updated_at = now
    audit.succeed(
        session,
        clock,
        ctx,
        action.type,
        decision,
        audit.AuditTarget("employee", requester_id, ticket.id),
        details={
            "ticket_number": ticket.number,
            "verification_method": verified_by.value,
            "replaced": replaced,
        },
    )
    return ServiceResult(decision, history.ticket_data(ticket))


def _lock_requester(session: Session, ticket_number: str) -> int | None:
    """Quota lock, then the employee row, before the ticket row: a code being sent or the person
    being offboarded finishes first."""
    requester_id = session.scalars(
        select(Ticket.requester_id).where(Ticket.number == ticket_number)
    ).first()
    if requester_id is not None:
        lock_employee_quota(session, requester_id)
        session.execute(
            select(Employee.id).where(Employee.id == requester_id).with_for_update(key_share=True)
        )
    return requester_id


def _require_device_ticket(ticket: Ticket) -> None:
    if (
        ticket.category != TicketCategory.ACCOUNT.value
        or ticket.subcategory != _DEVICE_SUBCATEGORY
        or ticket.status in TERMINAL_TICKET_STATUSES
        or ticket.requester_id is None
    ):
        raise DomainError(
            "not_a_device_ticket",
            "Chỉ đổi thiết bị từ một ticket thiết bị xác minh đang mở và có người yêu cầu.",
        )


def _check_note(note: str) -> None:
    filing.check_text(note, "ghi chú xác minh", filing.MAX_TEXT_CHARS)
    if _PHONE_LIKE.search(note):
        raise InvalidInputError(
            "phone_number_in_note", "Không ghi số điện thoại vào ghi chú xác minh."
        )


def _replace_device(
    session: Session,
    employee: Employee,
    phone_number: str,
    *,
    clock: Clock,
    secret: str,
    demo_phone_secret: Secret | None,
) -> bool:
    """True when there was a device to retire."""
    old = verification.active_device(session, employee.id)
    if old is not None and phone.same_number(old.address, phone_number):
        raise DomainError("device_unchanged", "Số này đang là thiết bị đã đăng ký của người đó.")
    verification.cancel_pending_codes(session, secret, employee.id)
    if old is not None:
        verification.send_device_message(
            session, clock, old, DeviceMessageKind.NOTICE, _OLD_DEVICE_NOTICE
        )
        old.is_active = False
        session.flush()  # one active device per employee (ERD invariant 1)
    token_hash = phone.demo_phone_hash(employee, demo_phone_secret)
    phone.register_phone(session, employee.id, phone_number, clock, token_hash)
    return old is not None
