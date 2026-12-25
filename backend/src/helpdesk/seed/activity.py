"""Two weeks of work for the demo database, so that every page has something to try: tickets in
each status, approvals to decide, a catalogue request to deliver, an overdue ticket.

Everything is done through the services, as a person or the assistant would do it, with a clock
that starts in the past. So the rules, the SLA and the audit log hold for this data too. There are
no conversations: answers of the assistant are not made up.
"""

from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, FrozenClock
from helpdesk.core.errors import DomainError
from helpdesk.models.enums import Impact, TicketCategory, TicketStatus, TicketType, Urgency
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Employee
from helpdesk.policy.context import ActionContext, Channel
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.context import build_portal_context
from helpdesk.services.desk import desk_actions, ticket_lifecycle, ticket_reply
from helpdesk.services.requests import access, approvals, catalog
from helpdesk.services.result import ServiceResult
from helpdesk.services.tickets import filing, sla
from helpdesk.services.tickets.taxonomy import ServiceCode

_L1, _L2, _ADMIN = "NV0005", "NV0006", "NV0004"
_S = TicketStatus


class _Office:
    """The people of the company acting one after the other."""

    def __init__(self, session: Session, now: datetime, secret: str) -> None:
        self._session = session
        self._now = now
        self._secret = secret
        self.clock = FrozenClock(now)
        self.policy = PolicyEngine(self.clock)

    def at(self, working_days_ago: int, hours: float = 0) -> None:
        """``hours`` after the same time of day, that many working days ago."""
        moment = self._now
        for _ in range(working_days_ago):
            moment -= timedelta(days=1)
            while not sla.is_workday(moment):
                moment -= timedelta(days=1)
        self.clock.advance(moment + timedelta(hours=hours) - self.clock.now())

    def person(self, code: str, channel: Channel = "portal") -> ActionContext:
        employee = self._session.scalars(select(Employee.id).where(Employee.code == code)).one()
        ctx = build_portal_context(
            self._session, employee, policy_mode="enforce", request_id="demo-data"
        )
        if channel == "portal":
            return ctx
        return ctx.model_copy(update={"channel": channel, "actor_employee_id": None})

    def _done(self, result: ServiceResult) -> ServiceResult:
        if not result.ok:
            raise DomainError("demo_data_refused", f"{result.decision.rule_ids}: demo data refused")
        return result

    def incident(
        self,
        code: str,
        kind: tuple[TicketCategory, str],
        subject: str,
        description: str,
        weight: tuple[Impact, Urgency],
        tried: str | None = None,
    ) -> str:
        draft = filing.TicketDraft(
            type=TicketType.INCIDENT,
            service_code="SV-12",
            category=kind[0],
            subcategory=kind[1],
            subject=subject,
            description=description,
            impact=weight[0],
            urgency=weight[1],
            agent_summary=f"Các bước đã thử: {tried}" if tried else None,
        )
        return self._file(code, draft)

    def question(self, code: str, service: ServiceCode, subject: str, description: str) -> str:
        draft = filing.TicketDraft(
            type=TicketType.INQUIRY,
            service_code=service,
            category=TicketCategory.OTHER,
            subcategory="other",
            subject=subject,
            description=description,
        )
        return self._file(code, draft)

    def _file(self, code: str, draft: filing.TicketDraft) -> str:
        ctx = self.person(code, "agent")
        result = filing.create_ticket(
            self._session, ctx, draft, policy=self.policy, clock=self.clock
        )
        return self._done(result).data["ticket_number"]

    def move(
        self, staff: str, number: str, *statuses: TicketStatus, note: str | None = None
    ) -> None:
        """Take the ticket when it is still new, then through ``statuses``."""
        ctx = self.person(staff)
        ticket = self._session.scalars(select(Ticket).where(Ticket.number == number)).one()
        if ticket.status == _S.NEW.value:
            self._done(
                desk_actions.triage_ticket(
                    self._session,
                    ctx,
                    number,
                    priority=None,
                    note=None,
                    policy=self.policy,
                    clock=self.clock,
                )
            )
            self._done(
                desk_actions.claim_ticket(
                    self._session, ctx, number, policy=self.policy, clock=self.clock
                )
            )
        for status in statuses:
            self._done(
                desk_actions.change_ticket_status(
                    self._session,
                    ctx,
                    number,
                    status,
                    note=note if status is statuses[-1] else None,
                    policy=self.policy,
                    clock=self.clock,
                )
            )

    def note(self, staff: str, number: str, text: str) -> None:
        self._done(
            desk_actions.add_ticket_note(
                self._session,
                self.person(staff),
                number,
                text,
                policy=self.policy,
                clock=self.clock,
            )
        )

    def reply(self, code: str, number: str, text: str) -> None:
        self._done(
            ticket_reply.reply_to_ticket(
                self._session,
                self.person(code),
                number,
                text,
                policy=self.policy,
                clock=self.clock,
                secret=self._secret,
            )
        )

    def duplicate(self, staff: str, number: str, parent: str) -> None:
        self._done(
            desk_actions.link_duplicate(
                self._session,
                self.person(staff),
                number,
                parent,
                policy=self.policy,
                clock=self.clock,
            )
        )

    def cancel(self, code: str, number: str) -> None:
        self._done(
            ticket_lifecycle.cancel_ticket(
                self._session, self.person(code), number, policy=self.policy, clock=self.clock
            )
        )

    def ask_access(self, code: str, resource: str, why: str) -> str:
        result = access.request_access(
            self._session,
            self.person(code, "agent"),
            resource_code=resource,
            justification=why,
            policy=self.policy,
            clock=self.clock,
        )
        return result.data["approval_number"]

    def ask_item(self, code: str, item: str, why: str) -> ServiceResult:
        return catalog.request_item(
            self._session,
            self.person(code, "agent"),
            item_code=item,
            justification=why,
            policy=self.policy,
            clock=self.clock,
        )

    def decide(self, code: str, approval: str, *, approve: bool, note: str | None = None) -> None:
        approval_id = approvals.approval_id_by_number(self._session, approval)
        if approval_id is None:
            raise DomainError("demo_data_refused", f"no approval {approval}")
        ctx = self.person(code)
        self._done(
            approvals.decide(
                self._session,
                ctx,
                approval_id,
                approve=approve,
                note=note,
                policy=self.policy,
                clock=self.clock,
            )
        )

    def close_old(self) -> None:
        ctx = ActionContext(channel="system")
        self._done(
            ticket_lifecycle.close_resolved_tickets(
                self._session, ctx, policy=self.policy, clock=self.clock
            )
        )


def _two_weeks_ago(office: _Office) -> None:
    office.at(9)
    outlook = office.incident(
        "NV0026",
        (TicketCategory.EMAIL, "outlook_client"),
        "Outlook không mở được",
        "Outlook báo lỗi hồ sơ khi mở, máy khác vẫn đọc được thư.",
        (Impact.SINGLE_BLOCKED, Urgency.MEDIUM),
        "khởi động lại máy, mở Outlook ở chế độ an toàn",
    )
    office.at(9, 1)
    office.move(_L2, outlook, _S.IN_PROGRESS, _S.RESOLVED, note="Đã tạo lại hồ sơ Outlook.")
    office.at(8)
    mouse = office.incident(
        "NV0022",
        (TicketCategory.HARDWARE, "peripheral"),
        "Chuột bị nhảy con trỏ",
        "Con trỏ tự nhảy khi di chuột, đổi cổng USB không hết.",
        (Impact.SINGLE_DEGRADED, Urgency.LOW),
    )
    office.at(8, 0.5)
    office.cancel("NV0022", mouse)
    office.at(7)
    rejected = office.ask_access("NV0026", "MB-KETOAN", "Muốn xem thư hóa đơn của khách hàng.")
    office.at(7, 1)
    office.decide(
        "NV0010", rejected, approve=False, note="Cần hóa đơn nào thì gửi yêu cầu cho phòng Kế toán."
    )
    granted = office.ask_access("NV0027", "MB-HOTRO", "Trực hỗ trợ khách hàng trong tháng này.")
    office.at(7, 2)
    office.decide(_ADMIN, granted, approve=True, note="Đồng ý.")


def _last_week(office: _Office) -> None:
    office.at(5)
    office.incident(  # nobody took it: overdue
        "NV0011",
        (TicketCategory.PRINTER, "scan"),
        "Máy quét không gửi file về thư mục chung",
        "Quét xong báo thành công nhưng thư mục không có file.",
        (Impact.SINGLE_DEGRADED, Urgency.MEDIUM),
    )
    office.close_old()
    office.at(3)
    vpn = office.incident(
        "NV0030",
        (TicketCategory.NETWORK, "vpn_connect"),
        "VPN hay bị ngắt khi làm ở nhà",
        "Cứ khoảng 20 phút thì VPN tự ngắt, phải kết nối lại.",
        (Impact.SINGLE_DEGRADED, Urgency.MEDIUM),
        "đổi sang mạng 4G, vẫn bị",
    )
    office.at(3, 1)
    office.move(
        _L2, vpn, _S.IN_PROGRESS, _S.PENDING_USER, note="Đã hỏi thời điểm bị ngắt gần nhất."
    )
    office.at(2)
    excel = office.incident(
        "NV0012",
        (TicketCategory.SOFTWARE, "app_error"),
        "Excel treo khi mở file đối chiếu",
        "File đối chiếu công nợ khoảng 40 MB, mở là treo.",
        (Impact.SINGLE_BLOCKED, Urgency.HIGH),
        "tắt các file khác rồi mở lại",
    )
    office.at(2, 0.5)
    office.move(_L2, excel, _S.IN_PROGRESS)
    office.reply("NV0012", excel, "File nằm ở thư mục chứng từ, tên là CongNo_Q4.")
    office.note(_L2, excel, "Nghi do liên kết ngoài trong file, đang tách thử.")


def _since_yesterday(office: _Office) -> None:
    office.at(1)
    resolved = office.incident(
        "NV0025",
        (TicketCategory.HARDWARE, "monitor"),
        "Màn hình phụ không lên",
        "Màn hình phụ báo không có tín hiệu.",
        (Impact.SINGLE_DEGRADED, Urgency.MEDIUM),
        "cắm lại dây",
    )
    office.at(1, 1)
    office.move(_L1, resolved, _S.IN_PROGRESS, _S.RESOLVED, note="Đã thay dây HDMI.")
    office.ask_access("NV0025", "KT-CHUNGTU", "Đối chiếu thanh toán của khách hàng quý 4.")
    office.ask_item("NV0025", "SW-PHOTOSHOP", "Làm ảnh giới thiệu sản phẩm cho khách hàng.")
    office.ask_item("NV0022", "SW-VSCODE", "Cần để sửa mã nguồn.")
    office.at(0, -0.6)
    wifi = office.incident(
        "NV0020",
        (TicketCategory.NETWORK, "wifi"),
        "Cả phòng Kỹ thuật mất Wi-Fi",
        "Từ đầu giờ cả phòng không vào được Wi-Fi, mạng dây vẫn dùng được.",
        (Impact.ORG, Urgency.HIGH),
    )
    office.at(0, -0.5)
    same = office.incident(
        "NV0027",
        (TicketCategory.NETWORK, "wifi"),
        "Không vào được Wi-Fi",
        "Máy tôi không kết nối được Wi-Fi phòng Kỹ thuật.",
        (Impact.SINGLE_BLOCKED, Urgency.MEDIUM),
    )
    office.at(0, -0.4)
    office.duplicate(_L2, same, wifi)
    office.incident(
        "NV0003",
        (TicketCategory.EMAIL, "spam_phishing"),
        "Thư lạ yêu cầu đăng nhập lại",
        "Nhận thư đòi đăng nhập để giữ hộp thư, chưa bấm vào liên kết.",
        (Impact.SINGLE_DEGRADED, Urgency.HIGH),
    )
    office.question(
        "NV0031",
        "SV-13",
        "Có được mang laptop công ty đi công tác nước ngoài không?",
        "Tháng sau tôi đi công tác, muốn biết cần đăng ký gì.",
    )


_STORIES: tuple[Callable[[_Office], None], ...] = (_two_weeks_ago, _last_week, _since_yesterday)


def add_activity(engine: Engine, *, clock: Clock, secret: str) -> dict[str, int]:
    """Needs the people of ``populate``. Returns how many tickets are in each status."""
    with Session(engine, expire_on_commit=False) as session, session.begin():
        if session.scalar(select(func.count()).select_from(Ticket)):
            raise DomainError("database_not_empty", "refusing to add demo tickets twice")
        office = _Office(session, clock.now(), secret)
        for story in _STORIES:
            story(office)
        return dict(Counter(session.scalars(select(Ticket.status).order_by(Ticket.status))))
