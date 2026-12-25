"""Argument fields shared by the ticket and intake tools.

Every closed set is an enum so the model picks from a list; the (category, subcategory) pair and
the incident rule are checked by the same functions the ticket service uses.
"""

from typing import Annotated

from pydantic import Field

from helpdesk.models.enums import Impact, TicketCategory, TicketType, Urgency
from helpdesk.services.tickets import filing, taxonomy
from helpdesk.services.tickets.taxonomy import ServiceCode, Subcategory

MAX_SUBJECT = filing.MAX_SUBJECT_CHARS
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
    "single_blocked = một người, không làm được việc đang cần và chưa có cách thay thế (kể cả khi "
    "còn việc khác để làm); single_degraded = một người, vẫn làm được việc đó dù chậm, bất tiện "
    "hoặc phải làm cách khác. Chọn theo đúng lời người dùng, không phóng đại."
)
URGENCY_HELP = (
    "Mức khẩn cấp, chỉ khi type là incident, theo hạn chót hoặc rủi ro người dùng nêu. Xét lần "
    "lượt, lấy mức đầu tiên đúng: high = việc bị ảnh hưởng phải xong hôm nay hoặc ngày mai (không "
    "tính khi chính người dùng nói chưa gấp hoặc chỉ mong được xem trong ngày), máy làm việc duy "
    "nhất không dùng được, mất dữ liệu, hoặc rủi ro bảo mật (email lừa đảo hoặc spam đáng ngờ "
    "luôn là high); medium = cần trong vài ngày tới, hoặc không làm được việc đang cần mà không "
    "rõ hạn hay chưa gấp; low = vẫn làm được việc đó và không có hạn."
)
CATEGORY_HELP = (
    "Danh mục: account (tài khoản), access (quyền truy cập), software, network, email, "
    "printer, hardware, other."
)
SUBCATEGORY_HELP = (
    "Danh mục con, phải khớp danh mục: account: password, lockout, mfa_device · access: "
    "file_share, application, vpn, repository, shared_mailbox · network: vpn_connect, wifi, "
    "internet · email: send_receive, outlook_client, spam_phishing · printer: print_fail, "
    "scan, driver · hardware: laptop (cả pin, sạc, bản lề), monitor (cả màn hình của laptop), "
    "peripheral (chuột, bàn phím, tai nghe), request_new (chỉ khi món xin không có trong danh "
    "mục; món có trong danh mục thì lấy đúng danh mục con của món đó) · software: "
    "install_request, app_error, license · other: other. Mạng chậm hoặc chập chờn ở một chỗ "
    "ngồi hay khu vực là wifi; không ra được internet là internet."
)
SERVICE_HELP = (
    "Mã dịch vụ SV-01..SV-13: SV-12 hỗ trợ sự cố, SV-13 hỏi quy định, SV-01 đặt lại mật "
    "khẩu, SV-02 mở khóa tài khoản, SV-03 xin quyền tài nguyên của chính phòng mình hoặc dùng "
    "chung toàn công ty, SV-04 xin quyền tài nguyên nhạy cảm, của phòng khác hoặc hộp thư chung "
    "(cần duyệt). Phần mềm, thiết bị chọn theo chính sách trong danh mục: SV-06 = allowed, "
    "SV-07 = approval_required, SV-08 = banned hoặc không có trong danh mục (không có trong danh "
    "mục thì type là inquiry)."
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
