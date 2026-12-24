# Thiết kế tách Agent 67 khỏi Core

> Thiết kế chi tiết của giai đoạn 4 trong [đặc tả tích hợp](../requirements/INTEGRATION_SRS.md) mục 7 và 10, theo [ADR-022](../decisions/ADR-022-tach-agent-thanh-service.md). Đặc tả quyết định *phải đạt gì*; tài liệu này ghi *làm thế nào*.

## 1. Ranh giới

Hai gói Python trong `backend/src`:

| Gói | Giữ | Được import |
|---|---|---|
| `helpdesk` (Core) | `services`, `policy`, `models`, `integrations`, `api`, `worker`, **`gateway`** (Tool Gateway và mọi tool nghiệp vụ) | `helpdesk.*`; không import `agent67`, trừ nơi lắp ráp (`server`, `cli`) và `helpdesk_eval` |
| `agent67` | Đồ thị LangGraph, LLM, prompt, RAG, lịch sử hội thoại | `agent67.*`, `helpdesk.core` (cấu hình, đồng hồ, log, CSDL), `helpdesk.contract`; **cấm** `helpdesk.services`, `policy`, `models`, `gateway` |

`helpdesk.contract` chỉ chứa kiểu dữ liệu và hai interface, không có logic:

- **`CoreClient`** (`contract/core_client.py`): những gì Agent 67 được hỏi Core trong một lượt.
- **`AgentClient`** (`contract/agent_client.py`): những gì Core được hỏi Agent 67.

Mỗi interface có hai bản: gọi trong tiến trình và gọi HTTP (FR-SVC-10). Bản trong tiến trình cũng dùng mã lượt thật, nên hai bản đi cùng một đường kiểm tra.

Phần điều phối lượt chat của Core (khóa hội thoại, giới hạn lượt, lọc bí mật, kiểm OTP, chuyển kỹ thuật viên, cấp mã lượt) nằm ở `helpdesk.chat`; API và chat trên terminal chỉ gọi phần này.

## 2. Một lượt chat

1. Trình duyệt gửi tin nhắn cho Core. Core kiểm quyền với hội thoại, giữ khóa hội thoại, kiểm giới hạn lượt.
2. Core lọc bí mật, lưu bản sao tin nhắn đã lọc, ký **mã lượt**, rồi gọi `AgentClient`.
3. Agent 67 chạy đồ thị. Mọi thao tác gọi `CoreClient` kèm mã lượt. Core dựng lại danh tính từ CSDL của mình theo hội thoại trong mã; nội dung yêu cầu không mang danh tính.
4. Agent 67 trả câu trả lời và sự kiện tiến độ; Core chuyển tiếp cho trình duyệt.

Mã OTP chỉ tới Core. Core kiểm mã rồi mới báo **kết quả** cho Agent 67.

Nút "gặp kỹ thuật viên" do Core tự xử lý: mở ticket, trích tin nhắn gần nhất từ bản sao, rồi mới nhờ Agent 67 ghi câu trả lời vào lịch sử. Agent 67 tắt thì ticket vẫn được mở.

Sự kiện chờ báo (outbox) được đọc trước, chỉ đánh dấu đã giao khi Agent 67 xác nhận đã lưu. Tiến trình chết ở giữa thì sự kiện được báo lại, không mất.

Khóa hội thoại do Core giữ trọn lượt như hiện nay (khóa riêng, không phải transaction). Các lời gọi ngược của Agent 67 không lấy lại khóa đó.

## 3. Tool nào chạy ở đâu

Mọi tool chạy trong Core, trừ `consult_documents`: tài liệu và RAG ở Agent 67. Khi gặp lời gọi này, gateway kiểm tham số, ngân sách, trùng lặp như mọi tool, rồi dừng và trả `LookupNeeded`. Agent 67 chạy tra cứu với phạm vi tài liệu do Core cấp, gửi lại cả nhóm lời gọi kèm kết quả; các lời gọi đứng trước trả kết quả đã lưu (chống lặp lớp 1), không chạy lần hai. Gateway ghi kết quả tra cứu vào `tool_invocations`, nên nhật ký thao tác vẫn nằm một chỗ.

- Ngân sách mỗi lượt (4 lời gọi mỗi tin, 3 thao tác ghi, 2 lần tra cứu) và thứ tự chạy giữ nguyên. Danh sách tool gửi LLM phải **giống từng byte** với bản hiện tại, `consult_documents` ở cuối.
- Phạm vi tài liệu gồm: đã đăng nhập hay chưa, mã phòng, vai trò. Nằm trong mã lượt nên Agent 67 không tự khai được; Agent 67 vẫn áp bằng RLS (BR-19).

## 4. Dữ liệu

| Core | Agent 67 |
|---|---|
| `conversations`, `conversation_events`, `tool_invocations`, `requester_messages` (mới), mọi bảng nghiệp vụ | `messages`, `llm_calls`, `documents`, `document_acl`, `document_chunks`, checkpoint |

- Không còn khóa ngoại giữa hai bên. `messages`, `llm_calls` giữ `conversation_id`, `tool_invocations` giữ `message_id` như con số tham chiếu.
- `requester_messages`: bản sao tin nhắn người dùng đã lọc bí mật. Trang duyệt, trang ticket, danh sách hội thoại và giới hạn lượt đọc bảng này, nên không cần Agent 67 (FR-SVC-06, 08).
- `documents.owner_employee_id` thay bằng mã nhân viên (`owner_code`): mã phòng và mã người trong danh mục tài liệu được kiểm với Core lúc nạp, do lệnh `ingest-docs` đưa vào.
- Hai chuỗi migration Alembic, hai bảng phiên bản. CSDL gộp đang có được nâng cấp tại chỗ, giữ dữ liệu. Chưa làm công cụ chuyển một CSDL gộp có dữ liệu thành hai CSDL: bản bốn service bắt đầu từ hai CSDL mới.
- **Nơi đặt bảng do cấu hình.** Bản gọi trong tiến trình (đánh giá, demo gọn, cài mặc định) đặt cả hai nhóm bảng trong một CSDL như hiện nay. Bản bốn service đặt ở hai CSDL, hai tài khoản, không bên nào có quyền `CONNECT` vào bên kia. Cùng một mã nguồn: mỗi bên chỉ mở phiên CSDL của mình và không câu truy vấn nào nối bảng của hai bên.

## 5. Bản HTTP

- Core và Agent 67 gọi nhau qua `/internal/v1/...`, có OpenAPI; CI kiểm lệch như `openapi.json` hiện nay (FR-SVC-09).
- **Hai lớp:** khóa dịch vụ (`INTERNAL_API_KEY`) chứng minh bên gọi là service của mình; mã lượt chứng minh lượt này do Core mở. Mã lượt là HMAC-SHA256 trên `{hội thoại, tin nhắn, phạm vi tài liệu, hết hạn}`, khóa `TURN_TOKEN_KEY` chỉ Core có; hết hạn sau thời gian tối đa của một lượt. Core từ chối mã sai, hết hạn, hoặc của một lượt đã đóng (Core giữ danh sách lượt đang mở trong bộ nhớ). Yêu cầu không có trường hội thoại nào khác để khai.
- Agent 67 không kiểm được chữ ký vì không giữ khóa. Nó tin phạm vi tài liệu vì yêu cầu mang khóa dịch vụ của Core.
- Sự kiện tiến độ trả về dạng dòng JSON trong cùng phản hồi của lượt.
- **Không gọi lại tự động lượt chat.** Chạy tool được gọi lại an toàn vì đã chống lặp theo mã lời gọi và khóa tự nhiên.
- Agent 67 không trả lời: Core trả lỗi `assistant_unavailable`, khung chat báo tạm ngừng; phần còn lại của cổng vẫn chạy (FR-SVC-08).
- Cổng của Agent 67 chỉ nằm trong mạng nội bộ của Docker (FR-SVC-07).

## 6. Thứ tự làm

| Bước | Việc | Dừng được ở đây |
|---|---|---|
| 1 | Gói `agent67`, `contract`, gateway và tool về Core, `CoreClient` trong tiến trình, hợp đồng `import-linter` | Có: hành vi như cũ, một tiến trình |
| 2 | Tách nhóm bảng, `requester_messages`, `AgentClient` trong tiến trình | Có |
| 3 | Mã lượt, hai bản HTTP, hợp đồng OpenAPI | Không, đi cùng bước 4 |
| 4 | Docker Compose bốn service, chạy thật, đo RAM | Xong giai đoạn 4 |

Sau mỗi bước: prompt, danh sách tool và kết quả với LLM giả không đổi.
