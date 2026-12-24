# HO-044 — Tách Agent 67 thành service

> Ngày: 2026-12-24 · Commit: xem PR giai đoạn 4 · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Phần đọc nội dung không tin cậy và gọi LLM không còn ở cùng tiến trình với khóa của GLPI, Keycloak và quy tắc nghiệp vụ. Mặc định vẫn chạy một tiến trình; tách ra bằng cấu hình.
- Truy vết: FR-SVC-01..10, ADR-022, `INTEGRATION_SRS` mục 7 và 10. Thiết kế: [SERVICE_SPLIT](../design/SERVICE_SPLIT.md).

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Hợp đồng | `helpdesk/contract/` | `CoreClient`, `AgentClient`, kiểu dữ liệu, lỗi |
| Agent 67 | `src/agent67/` | Graph, LLM, RAG, lịch sử, bảng và migration riêng; `import-linter` chặn import nghiệp vụ của Core |
| Core | `helpdesk/gateway/`, `helpdesk/chat/`, `helpdesk/assembly.py` | Tool Gateway, mã lượt, điều phối lượt, nơi ghép hai bên |
| Bản HTTP | `helpdesk/wire/`, `helpdesk/api/internal.py`, `helpdesk/chat/agent_http.py`, `agent67/{api,server,core_http}.py` | Hợp đồng OpenAPI ở `docs/api/`, CI kiểm lệch |
| Bảng | migration 0009, 0010 (Core), a001, a002 (Agent 67) | `requester_messages` ở Core; `data_mark` để phát hiện hai CSDL không cùng một lần dựng |
| Đóng gói | `Dockerfile`, `docker-compose.yml` (profile), `make stack-up` | `docker compose up -d db` như cũ |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Khóa ký mã lượt dẫn xuất từ `APP_SECRET_KEY`, không thêm biến riêng. Agent 67 không kiểm chữ ký; nó tin Core qua khóa dịch vụ.
- `reset-db` luôn dựng lại cả hai CSDL: Agent 67 lưu lịch sử theo số hội thoại của Core, dựng riêng một bên sẽ lẫn lịch sử của người khác.
- Câu hỏi "đang chờ mã không" bị từ chối khi lượt trước còn chạy, để không dùng mất mã OTP.
- Dòng JSON chỉ cắt ở byte xuống dòng: `httpx.iter_lines` cắt cả ở U+2028, làm vỡ câu trả lời có ký tự đó.
- `helpdesk-admin chat` và bộ đánh giá luôn chạy trong một tiến trình.

## 4. Cách chạy và kiểm chứng
Test tự động: cả bộ backend 1717 đạt trên bản cuối (không tính 11 test cần LLM hoặc model thật). Prompt và danh sách tool giống từng byte. Thử làm sai mã lượt, khóa dịch vụ, một lượt mỗi hội thoại, mã dữ liệu, quyền `CONNECT`: test đều đỏ.

Chạy thật bằng Docker Compose trên Windows, LLM thật, `hybrid_rerank`, hai CSDL mới có dữ liệu mẫu:

| Phép thử | Kết quả |
|---|---|
| Hỏi tài liệu khi chưa đăng nhập | Có trích dẫn, 4,7 giây |
| Đặt lại mật khẩu bằng OTP | Đạt |
| Xin quyền cần phê duyệt | Tạo yêu cầu đúng người duyệt |
| Tắt Agent 67 rồi duyệt yêu cầu đó | Lời gốc vẫn hiện, duyệt và cấp quyền được |
| Gặp kỹ thuật viên khi Agent 67 tắt | Có ticket |
| Chat và trang trace khi Agent 67 tắt | 503, giao diện báo tạm ngừng |
| Câu gõ ở trang chủ lúc Agent 67 tắt | Không mất, gửi đi khi bật lại và bấm "Thử lại" |
| Bật lại, hỏi kết quả phê duyệt | Trả lời đúng |
| Quét CSDL và log của Agent 67 | Không có OTP, mật khẩu tạm, khóa hay mật khẩu CSDL của Core |
| Biến môi trường của Agent 67 | Chỉ có khóa LLM, khóa dịch vụ, mật khẩu CSDL của nó |
| Vào CSDL của bên kia, cả hai chiều | Bị từ chối |
| Gọi `/internal` không có khóa; gọi cổng Agent 67 từ máy chủ | 401; không kết nối được |
| Bật Keycloak và GLPI của Compose | Khỏe; container và trình duyệt thấy cùng một địa chỉ Keycloak |

Chạy thêm cùng ngày, bảy container cùng lúc với `TICKET_DESK=glpi`, `IDENTITY_PROVIDER=keycloak`, truy xuất `bm25`, LLM thật (47 lời gọi, khoảng 0,013 USD). Dữ liệu Keycloak 26.8.4 và GLPI 12.0.3 chép từ môi trường thử đã cấu hình sẵn:

| Phép thử | Kết quả |
|---|---|
| `switch-desk`, `switch-identity` chạy trong container `admin` | Đạt, đối chiếu 54 tài khoản trong 30 giây |
| Đăng nhập cổng qua Keycloak (client HTTP đóng vai trình duyệt) | Đạt; người đã nghỉ việc bị từ chối |
| Bị Keycloak khóa vì nhập sai, đặt lại mật khẩu bằng OTP | Hết khóa, mật khẩu tạm vào được và bị bắt đổi |
| Xin quyền, trưởng bộ phận duyệt | Nhóm chỉ xuất hiện ở Keycloak sau khi duyệt |
| Worker đẩy ticket sang GLPI, kéo bình luận và trạng thái về | Đạt: sang trong 16 giây, về trong 30 giây |
| Duyệt khi Keycloak tắt | 503, yêu cầu vẫn chờ duyệt |
| Giết Core giữa lúc cấp quyền | Worker làm nốt sau 68 giây, chỉ một quyền được ghi |
| Tám người chat cùng lúc, hai lượt mỗi người | 16/16 trả lời, chậm nhất 4,1 giây, không lẫn mã người khác; trang khác dưới 80 ms |
| Hai tin cùng lúc trong một hội thoại | Cả hai được trả lời |
| Quét log của Core, Agent 67, worker | Không có mật khẩu, khóa hay mã client |
| Nâng cấp bản sao một CSDL v0.3.0 (13 MB, chế độ một tiến trình) | Đạt, số dòng của mọi bảng cũ giữ nguyên |

Bộ nhớ với `bm25`: cả bảy container khoảng 2,2 GB.

**Chưa kiểm chứng:** cấu hình Keycloak và GLPI từ đầu ngay trong Compose; đăng nhập kiểu này bằng trình duyệt thật với bản trong container; Linux ngoài CI; hàng chục người chat cùng lúc; nâng cấp một CSDL lớn hoặc chuyển nó sang hai CSDL.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Core chỉ chạy được một tiến trình API vì các lượt đang mở nằm trong bộ nhớ.
- Trong Docker, khi container Agent 67 tắt hẳn thì mỗi lời gọi mất gần 4 giây mới báo lỗi (chờ phân giải tên).
- Đường dẫn ticket GLPI trên cổng dùng `GLPI_BASE_URL`; trong Compose là `http://glpi`, trình duyệt không mở được.
- Agent 67 tắt đúng lúc mã OTP vừa được kiểm: người dùng đã xác minh nhưng trợ lý chưa biết, phải xác minh lại.
- Đổi danh sách tool ở Core thì phải khởi động lại Agent 67.

## 6. Điểm cần chú ý cho người làm tiếp
- Agent 67 chỉ được import `helpdesk.core`, `helpdesk.contract`, `helpdesk.wire`. Cần thêm dữ liệu của Core thì mở rộng `CoreClient`, không đọc CSDL.
- Đổi kiểu trong `contract` là đổi API nội bộ: chạy `make openapi` rồi commit `docs/api/`.
- Không ghi nội dung hội thoại hay mã lượt vào thông báo lỗi của `wire`.
- Lời gọi ngược của Agent 67 chạy trên nhóm luồng riêng; gộp vào nhóm chung thì nhiều lượt chat cùng lúc sẽ khóa chết nhau.

## 7. Bước tiếp theo đề xuất
- Chạy trọn bộ với Keycloak và GLPI của Compose nếu định demo cả bốn service.
