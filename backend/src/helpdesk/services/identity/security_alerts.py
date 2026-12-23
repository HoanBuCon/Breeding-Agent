"""Security alert ticket for abnormal OTP activity (BR-02, ADR-017 item 1).

Raised when a source is blocked or an employee hit the OTP limits. The ticket carries no
conversation and no requester: the person asking for codes must not be able to tell, from
anything they can see, whether their claimed code belongs to a real employee. A claimed code
that matches no employee has no one to alert about, so only the audit log keeps it.
"""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_employee_quota
from helpdesk.models.enums import (
    AssignedGroup,
    AuditOutcome,
    Impact,
    Priority,
    TicketCategory,
    TicketType,
    Urgency,
)
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Employee
from helpdesk.policy.context import ActionContext
from helpdesk.services import audit
from helpdesk.services.tickets import filing

ALERT_WINDOW = timedelta(hours=24)  # BR-02: one alert per employee per window
ALERT_ACTION = "identity.otp_alert"
ALERT_SUBCATEGORY = "lockout"
SYSTEM_CONTEXT = ActionContext(channel="system")


def _alerts_in_window(session: Session, employee_id: int, clock: Clock) -> int:
    return session.execute(
        select(func.count())
        .select_from(Ticket)
        .where(
            Ticket.channel == "system",
            Ticket.category == TicketCategory.ACCOUNT.value,
            Ticket.subcategory == ALERT_SUBCATEGORY,
            Ticket.affected_employee_id == employee_id,
            Ticket.created_at > clock.now() - ALERT_WINDOW,
        )
    ).scalar_one()


def raise_otp_alert(
    session: Session, clock: Clock, employee: Employee, reason: str
) -> Ticket | None:
    """Open the alert unless one was opened for this employee in the last 24 hours.

    The count runs under the employee quota lock, so parallel requests cannot both see zero.
    Callers already hold the source quota lock, which keeps the lock order of ``core.db``.
    """
    lock_employee_quota(session, employee.id)
    if _alerts_in_window(session, employee.id, clock) > 0:
        return None
    draft = filing.TicketDraft(
        type=TicketType.INCIDENT,
        service_code=None,
        category=TicketCategory.ACCOUNT,
        subcategory=ALERT_SUBCATEGORY,
        subject="Cảnh báo bảo mật: yêu cầu mã xác minh bất thường",
        description=(
            f"Hệ thống chặn các yêu cầu mã xác minh OTP liên quan đến nhân viên {employee.code} "
            f"(lý do: {reason}). Cần IT_ADMIN kiểm tra và liên hệ nhân viên để xác nhận."
        ),
        impact=Impact.SINGLE_DEGRADED,
        urgency=Urgency.MEDIUM,
        priority=Priority.P2,
        assigned_group=AssignedGroup.IT_ADMIN,
    )
    ticket, _ = filing.open_ticket(session, SYSTEM_CONTEXT, draft, clock=clock)
    ticket.affected_employee_id = employee.id
    audit.record(
        session,
        clock,
        SYSTEM_CONTEXT,
        action=ALERT_ACTION,
        target_type="ticket",
        target_id=ticket.id,
        outcome=AuditOutcome.SUCCESS,
        details={"reason": reason, "employee_id": employee.id},
        ticket_id=ticket.id,
    )
    return ticket
