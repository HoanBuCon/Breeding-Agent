"""Argument fields shared by the ticket and intake tools.

Every closed set is an enum so the model picks from a list; the (category, subcategory) pair and
the incident rule are checked by the same functions the ticket service uses.
"""

from typing import Annotated

from pydantic import Field

from helpdesk.models.enums import Impact, TicketCategory, TicketType, Urgency
from helpdesk.services import ticket_taxonomy as taxonomy
from helpdesk.services.ticket_taxonomy import ServiceCode, Subcategory

MAX_SUBJECT = 200
MAX_DESCRIPTION = 4000
MAX_STEPS = 2000
MAX_REASON = 300
MAX_TICKET_NUMBER = 20

TICKET_TYPE_HELP = (
    "Loại ticket: incident = dịch vụ đang hỏng hoặc trục trặc; service_request = xin một thứ "
    "đã có trong danh mục (phần mềm, thiết bị); access_request = xin quyền truy cập; "
    "jml = nhân sự vào/chuyển/nghỉ; inquiry = hỏi thông tin."
)
IMPACT_HELP = (
    "Mức ảnh hưởng, chỉ khi type là incident: org = cả phòng hoặc nhiều người bị ảnh hưởng; "
    "single_blocked = một người, không làm việc được; single_degraded = một người, vẫn làm "
    "việc được. Chọn theo đúng lời người dùng, không phóng đại."
)
URGENCY_HELP = (
    "Mức khẩn cấp, chỉ khi type là incident: high = công việc quan trọng bị dừng ngay hoặc có "
    "rủi ro bảo mật; medium = cần xử lý trong ngày; low = có thể chờ. Email lừa đảo hoặc spam "
    "đáng ngờ: chọn high."
)
CATEGORY_HELP = (
    "Danh mục: account (tài khoản), access (quyền truy cập), software, network, email, "
    "printer, hardware, other."
)
SUBCATEGORY_HELP = (
    "Danh mục con, phải khớp danh mục: account: password, lockout, mfa_device · access: "
    "file_share, application, vpn, repository, shared_mailbox · network: vpn_connect, wifi, "
    "internet · email: send_receive, outlook_client, spam_phishing · printer: print_fail, "
    "scan, driver · hardware: laptop, monitor, peripheral, request_new · software: "
    "install_request, app_error, license · other: other."
)
SERVICE_HELP = (
    "Mã dịch vụ SV-01..SV-13: SV-12 hỗ trợ sự cố, SV-13 hỏi quy định, SV-01 đặt lại mật "
    "khẩu, SV-02 mở khóa tài khoản, SV-03 xin quyền tài nguyên của chính phòng mình hoặc dùng "
    "chung toàn công ty, SV-04 xin quyền tài nguyên nhạy cảm hoặc của phòng khác (cần duyệt), "
    "SV-06..08 danh mục phần mềm/thiết bị (SV-08: món không có trong danh mục, dùng với "
    "type inquiry)."
)
UNVERIFIED_NOTE = (
    "Khi danh tính người dùng chưa được xác minh, mọi thông tin về họ (tên, mã, phòng ban) "
    "phải viết dạng 'người dùng tự khai là ...', không khẳng định như sự thật."
)

TicketTypeField = Annotated[TicketType, Field(description=TICKET_TYPE_HELP)]
CategoryField = Annotated[TicketCategory, Field(description=CATEGORY_HELP)]
SubcategoryField = Annotated[Subcategory, Field(description=SUBCATEGORY_HELP)]
ServiceField = Annotated[ServiceCode, Field(description=SERVICE_HELP)]
ImpactField = Annotated[Impact | None, Field(description=IMPACT_HELP)]
UrgencyField = Annotated[Urgency | None, Field(description=URGENCY_HELP)]


def check_classification(
    ticket_type: TicketType | None,
    category: TicketCategory | None,
    subcategory: str | None,
    impact: Impact | None,
    urgency: Urgency | None,
) -> None:
    """Raises ValueError with a message the model can act on."""
    if category is not None and subcategory is not None:
        problem = taxonomy.classification_error(category, subcategory)
        if problem:
            raise ValueError(problem)
    if ticket_type is not None:
        problem = taxonomy.incident_error(ticket_type, impact, urgency)
        if problem:
            raise ValueError(problem)
