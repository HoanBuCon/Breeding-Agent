# HO-007 — REST API FastAPI (backend của mốc M3)

> Ngày: 2026-12-16 · Commit: chưa commit · Mốc ROADMAP: M3 · Trạng thái: **Xong phần backend, đã review** (tech-lead và một agent audit bảo mật độc lập; các phát hiện đã sửa, xem mục 3), chưa có giao diện nối vào

## 1. Mục tiêu và truy vết
API cho cổng nhân viên, cổng IT và trang điện thoại mô phỏng; giao diện React làm ở đợt sau và sinh kiểu TypeScript từ OpenAPI của API này. API chỉ **gọi lại** `AgentRuntime` (khóa hội thoại, lọc bí mật, kiểm interrupt, xác minh OTP, resume) và các service; không viết lại luồng nào.
- Truy vết: FR-AUTH-01..05, FR-CHAT-01..04, FR-ID-04/05, FR-APR-02/03, FR-TKT-05/09 (phần P0), FR-AUD-01 (audit của đăng nhập và thao tác cổng IT), NFR-SEC-01..03, NFR-SEC-06; ADR-017 mục 4, 7, 9.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| App, cấu hình, lỗi, CSRF, cookie | `api/{app,config,errors,security,deps,hub,schemas}.py` | `create_app(core)`; `app = create_app()` dựng tài nguyên thật ở lifespan |
| Auth | `api/routers/auth.py`, `services/auth.py` | đăng nhập, khóa sau 5 lần, đổi mật khẩu, đăng nhập nhanh demo |
| Hội thoại | `api/routers/conversations.py` | mở, danh sách, lịch sử, gửi tin, OTP, gặp kỹ thuật viên |
| SSE | `api/routers/events.py`, `api/hub.py` | tiến trình, câu trả lời, sự kiện outbox |
| Ticket của tôi, phê duyệt | `api/routers/{tickets,approvals}.py` | |
| Cổng IT | `api/routers/desk.py`, `services/ticket_portal.py`, `policy/rules/sec_03_staff_only.py` | |
| Điện thoại mô phỏng | `api/routers/phone.py`, `services/phone.py` | chỉ khi `DEMO_MODE` |
| Dựng runtime thật dùng chung | `agent/bootstrap.py` | `cli chat` và API cùng dùng |
| Test | `tests/integration/api/` (119), `tests/unit/api/` (14), `tests/integration/services/test_{auth_service,ticket_portal_service}.py`, `tests/unit/policy/test_sec_03_staff_only.py` | |

### Endpoint (tiền tố `/api`; vai trò: V = khách, U = đã đăng nhập, S = IT)
| Method, đường dẫn | Vai trò | Việc |
|---|---|---|
| GET `/health` | V | trạng thái và `demo_mode` (để giao diện biết có hiện nút demo) |
| POST `/auth/login` | V | tên đăng nhập, mật khẩu; đặt cookie phiên |
| POST `/auth/logout` | V | xóa cookie |
| GET `/auth/me` | U (kể cả đang chờ đổi mật khẩu) | thông tin người dùng, số yêu cầu chờ duyệt |
| POST `/auth/change-password` | U (kể cả đang chờ đổi mật khẩu) | đổi mật khẩu, cấp lại cookie |
| GET `/auth/demo-accounts`, POST `/auth/demo-login` | V, **chỉ demo** (ngoài demo: 404) | danh sách persona kèm token điện thoại; đăng nhập không mật khẩu |
| POST `/conversations` | V hoặc U | mở hội thoại: ẩn danh (cookie hội thoại) hoặc của người đăng nhập |
| GET `/conversations` | U | hội thoại của tôi |
| GET `/conversations/{id}`, `/messages` | chủ hội thoại | trạng thái (có `awaiting_otp`), lịch sử |
| POST `/conversations/{id}/messages` | chủ hội thoại | gửi tin, trả câu trả lời nguyên khối |
| POST `/conversations/{id}/otp` | chủ hội thoại | nhập OTP; server xác minh rồi mới resume |
| POST `/conversations/{id}/handoff` | chủ hội thoại | "Gặp kỹ thuật viên": ticket kèm tóm tắt |
| GET `/conversations/{id}/events` | chủ hội thoại | SSE |
| GET `/tickets`, `/tickets/{số}` | U | ticket của tôi (không thấy ghi chú nội bộ của IT) |
| GET `/approvals`, `/approvals/{số}`; POST `/approvals/{số}/decision` | U (người được giao duyệt) | danh sách chờ + số đếm, chi tiết, duyệt hoặc từ chối kèm ghi chú |
| GET `/desk/tickets`; GET `/desk/tickets/{số}` | S | hàng đợi lọc `status` (nhiều giá trị), `priority`, `group`, `limit`, `offset`; chi tiết + sự kiện |
| POST `/desk/tickets/{số}/claim`, `/triage`, `/status`, `/notes` | S | nhận; xác nhận hoặc sửa ưu tiên khi `new` sang `triaged`; đổi trạng thái (kể cả đóng); ghi chú nội bộ |
| GET `/phone/{token}` | V, **chỉ demo** | tin nhắn của thiết bị có token đó, `after_id` để lấy phần mới |

### Service mới (đúng mẫu `accounts.py`)
- `services/auth.py`: `login`, `login_as_demo`, `change_own_password`, `session_account`. Qua `PolicyEngine.check` (chưa có quy tắc nào chặn) và audit cùng transaction; từ chối trả về giá trị, không raise.
- `services/ticket_portal.py`: đọc cho người yêu cầu và cổng IT; ghi: `claim_ticket`, `triage_ticket`, `change_ticket_status`, `add_ticket_note`. Có test cho phép và chặn (`test_ticket_portal_service.py`, `test_sec_03_staff_only.py`).
- `services/phone.py`, `services/context.build_portal_context`, thêm hàm vào `conversations` (hạn mức ẩn danh, tra theo `public_id`, kiểm token, lịch sử, danh sách), `events.list_for_stream/last_event_id`, `approvals.count_pending_for/approval_detail/approval_id_by_number`.
- Quy tắc `SEC-03` (invariant, kênh `portal`): thao tác cổng IT chỉ cho `it_agent`/`it_admin`. Thêm vào `DEFAULT_RULES`, sửa `test_default_rules_order_and_kinds`. Không phải BR-xx nên chưa vào SRS.
- `AgentRuntime.request_human` và `pending_ui_action` (nút "Gặp kỹ thuật viên" cần lock hội thoại và state graph, chỉ runtime làm được).

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- **Đường dẫn OTP**: tài liệu ghi `POST /identity/verify`; code dùng `POST /conversations/{id}/otp` (gắn với hội thoại, dùng chung kiểm chủ quyền). Đã sửa ARCHITECTURE §5.1, WORKFLOWS §7.3, AGENT_AND_POLICY, ERD. ADR-016 còn nhắc tên cũ, không sửa ADR.
- **Kết quả lượt resume sau OTP**: tài liệu nói đi qua SSE, không qua request xác minh. Code trả cả hai: response của `/otp` mang câu trả lời và SSE cũng nhận sự kiện `reply`. Client dùng một trong hai.
- **Câu trả lời của lượt gửi tin** trả trong response của POST (nguyên khối); SSE mang tiến trình (`progress`, `ui_action`) và `reply` cho người xem khác (tab thứ hai).
- **Phiên không lưu phía server**: cookie ký chứa mã nhân viên và "dấu mật khẩu" (`password_changed_at`). Đổi hoặc đặt lại mật khẩu làm mọi cookie cũ hết hiệu lực; tài khoản bị khóa, vô hiệu hoặc nhân viên nghỉ việc cũng vậy (kiểm ở mỗi request). Đăng xuất chỉ xóa cookie của trình duyệt, cookie đã sao chép vẫn dùng được tới hết 8 giờ hoặc tới khi đổi mật khẩu.
- **Nguồn của BR-02** = (cookie `hd_client`, mạng IP rút gọn /24 hoặc /48 của kết nối; không tin `X-Forwarded-For`). `hd_client` do server cấp và ký (itsdangerous, salt riêng); cookie thiếu, sai chữ ký hoặc tự bịa bị bỏ qua và server cấp id mới. Vì xóa cookie vẫn đổi được nguồn, thêm **trần theo mạng**: 20 hội thoại ẩn danh mỗi giờ (`ANONYMOUS_CONVERSATIONS_PER_NETWORK`), đếm từ dòng audit `conversation.open_anonymous` mang khóa băm của mạng (không thêm bảng, không lưu địa chỉ thô). Hai khóa (nguồn rồi mạng) lấy trước khi đếm.
- **Giới hạn đăng nhập theo mạng**: 20 lần đoán sai mỗi 15 phút (`LOGIN_FAILURES_PER_NETWORK`, `LOGIN_FAILURE_WINDOW`) tính từ audit `auth.login`; vượt thì 429 `too_many_attempts` **trước** khi kiểm mật khẩu và có audit `denied`. Các lần bị chặn không tự tính vào bộ đếm nên mạng bị chặn tự ra sau cửa sổ. `source_key` của ngữ cảnh đăng nhập là khóa băm của mạng, không phải IP thô.
- **Bận thì báo bận**: `AgentRuntime.lock_timeout` (API đặt `API_CONVERSATION_LOCK_TIMEOUT_SECONDS`, 3 giây; terminal chat để None) cho khóa hội thoại; hết hạn thì 409 `conversation_busy` cho tin nhắn, OTP và nút gặp kỹ thuật viên. Khóa vẫn giữ suốt lượt và nhả trong `finally`. Giới hạn 20 lượt kiểm trong khóa qua tham số `admit` của `send_message`.
- **`request_id`** là uuid4 ngẫu nhiên mỗi request (middleware ASGI thuần), có trong `request.state` và header `X-Request-ID` (không có trên phản hồi 500 do `ServerErrorMiddleware` gửi).
- **Người yêu cầu chỉ thấy các trường cho phép của sự kiện ticket** (`from`/`to` của đổi trạng thái, số phê duyệt, v.v.); ghi chú đi kèm đổi trạng thái hoặc phân loại ở lại với IT.
- **Phê duyệt**: người không được giao duyệt nhận 404 cho mọi yêu cầu duyệt, mọi trạng thái; vẫn gọi `decide` để ghi audit lần thử.
- **`demo-login`** chỉ nhận mã thuộc `demo_accounts`; mã khác 404. **`Last-Event-ID`** chỉ nhận `[0-9]{1,18}`, khác thì coi như không có.
- **CSRF**: dependency toàn ứng dụng `verify_csrf`: mọi POST phải có `X-Requested-With: helpdesk-web`, và nếu có `Origin` thì phải thuộc `API_CORS_ORIGINS` hoặc cùng host. Máy khách sinh từ OpenAPI phải gửi header này.
- **Lỗi** luôn có dạng `{"error": {"code", "message"}}`. Lỗi 422 của pydantic bị bỏ phần `input` (có thể là mật khẩu hoặc OTP). Lỗi 500 không kèm nội dung ngoại lệ.
- **Trạng thái HTTP**: không phải chủ hội thoại hoặc không phải người duyệt: 404 (không lộ sự tồn tại); người yêu cầu tự duyệt: 403 `self_approval`; vượt hạn mức: 429; đang chờ đổi mật khẩu: 403 `password_change_required`; xung đột trạng thái: 409.
- **Cổng IT**: nhân viên IT không chuyển được ticket `pending_approval` (chỉ phê duyệt mới đưa nó đi, tránh bỏ qua duyệt) và không chuyển thẳng `new` sang `triaged` (phải qua `triage` để xác nhận hoặc sửa ưu tiên). Sửa ưu tiên tính lại hạn SLA từ lúc tạo. Ghi chú IT là sự kiện `comment`, người yêu cầu không thấy. "Ghi chú xác minh thủ công" (URD §3.6) dùng chính loại ghi chú này, không có trường riêng.
- **SSE**: kết nối tự kết thúc sau `API_SSE_MAX_SECONDS` (300), trình duyệt nối lại với `Last-Event-ID`. Chỉ sự kiện outbox có `id:`. Không có `Last-Event-ID` thì nhận các sự kiện chưa được agent báo; người xem **không** đánh dấu đã giao.
- Đã thêm `ForbiddenError` vào `core/errors.py`, `agent/bootstrap.py` (tách khỏi `cli chat`), tham số cấu hình `API_*` (`api/config.py`, mẫu trong `.env.example`).
- Nút "Gặp kỹ thuật viên" ghi ticket ở kênh `portal` (hành động của người), khác `escalate_to_human` của agent (kênh `agent`).

## 4. Cách chạy và kiểm chứng
```
cd backend
uv run uvicorn helpdesk.api.app:app --port 8000      # cần PostgreSQL và .env; DEMO_MODE=true để có điện thoại và đăng nhập nhanh
# OpenAPI: http://127.0.0.1:8000/openapi.json, giao diện thử: /docs
HELPDESK_TEST_DB=helpdesk_test_api uv run pytest tests/unit tests/integration --ignore=tests/integration/eval
```
- Kết quả thật (lần cuối 2026-12-16): xem mục "Kết quả" cuối file.
- Kiểm tra tay: khởi động `uvicorn` thật trên database `helpdesk` đã seed; `/api/health` 200, `/api/auth/demo-accounts` 200, POST không có header CSRF 403, `demo-login` NV0001 rồi `/auth/me`, mở hội thoại, gọi cổng IT bằng tài khoản không phải IT: 403.
- Lần review sau (10 mục): mỗi điều kiện mới đều đã bị đảo thử và bộ test đỏ: điều kiện `conversation_id` của `list_for_stream`, lọc payload sự kiện cho người yêu cầu, chỗ kiểm 20 lượt trong khóa, timeout của khóa (treo), cookie `hd_client` ký, trần mạng, ngưỡng đăng nhập theo mạng, không tính lần bị chặn, `request_id` ngẫu nhiên, IP băm trong audit, 404 cho người lạ khi duyệt, `demo-login` theo persona, parse `Last-Event-ID`.
- Tech-lead tự chạy lại 10 đột biến cho các điều kiện trên: 9 bị bắt; bỏ khóa đếm trần theo mạng thì sống sót (test tuần tự không thấy cuộc đua), đã thêm `test_the_network_count_waits_for_another_request_of_the_same_network` (giữ khóa mạng ở transaction khác, request thứ hai phải chờ tới `lock_timeout`); chạy lại thì bị bắt.
- Đã thử làm sai code (đột biến) cho: CSRF header, kiểm `Origin`, kiểm token hội thoại ẩn danh, kiểm chủ hội thoại đã đăng nhập, vai trò IT ở service (SEC-03), ngưỡng khóa 5 lần, dấu mật khẩu của phiên, chặn đổi mật khẩu đang chờ, hạn mức 5 hội thoại và 20 lượt, bật demo, chặn đổi trạng thái `pending_approval`, bỏ qua `triage`, lọc ghi chú nội bộ, kiểm người duyệt, outbox đã giao, rò chi tiết lỗi 500: bộ test bắt được tất cả. Riêng dependency `staff_user` ở router: bỏ đi vẫn còn 403 vì service tự kiểm (hai lớp), nên test không phân biệt được từng lớp.
- **Chưa kiểm chứng**: gọi LLM thật qua API (test chỉ dùng `FakeProvider`); SSE qua trình duyệt thật và qua proxy của Vite; nhiều worker uvicorn (hub chỉ trong một tiến trình); tải đồng thời; CORS với giao diện thật; `Secure` cookie dưới HTTPS.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Không có: trang audit (P1), trace (P2), hết hạn phê duyệt, rút yêu cầu (`approvals.withdraw` chưa có endpoint), liên kết ticket trùng (FR-TKT-09 phần P1), mở lại ticket của người yêu cầu (FR-TKT-08), danh bạ và quản trị.
- 5 lần sai mật khẩu khóa tài khoản 15 phút (đúng FR-AUTH-02) nên người biết tên đăng nhập khóa được tài khoản đó; giới hạn theo mạng (20 lần/15 phút) chỉ làm chậm, không ngăn kẻ có nhiều mạng.
- L2: `API_COOKIE_SECURE` mặc định false để chạy localhost qua http; bật khi triển khai HTTPS.
- L3: đăng xuất chỉ xóa cookie, không thu hồi phiên (không có kho phiên phía server); cookie đã sao chép sống tới hết hạn hoặc tới khi đổi mật khẩu.
- L6: chưa giới hạn số luồng SSE mỗi người hoặc mỗi mạng; mỗi luồng tự đóng sau 300 giây.
- `password_stamp` tính theo giây: hai lần đổi mật khẩu trong cùng một giây có cùng dấu.
- Trần 20 hội thoại theo mạng cũng chặn người dùng thật sau một NAT chung nếu quá 20 hội thoại ẩn danh một giờ.
- Hub SSE nằm trong bộ nhớ một tiến trình; chạy nhiều worker cần kênh dùng chung (PostgreSQL `LISTEN`).
- Mỗi request đọc người dùng từ CSDL ở dependency rồi mở transaction riêng cho việc chính (hai kết nối ngắn); chưa đo.
- `GET /phone/{token}` để token trên đường dẫn nên có trong log truy cập của uvicorn; chấp nhận được vì chỉ ở chế độ demo.
- `awaiting_otp` đọc state graph ở mỗi lần GET hội thoại.

## 6. Điểm cần chú ý cho người làm tiếp
- Máy khách TypeScript phải gửi `X-Requested-With: helpdesk-web` cho mọi request đổi dữ liệu và `credentials: "include"`; chạy giao diện ở origin có trong `API_CORS_ORIGINS`.
- `operation_id` của các route là phần của hợp đồng sinh kiểu (ví dụ `conversations_send`); đổi tên là đổi tên hàm trong client.
- Mọi endpoint ghi dùng `transaction(core)` rồi trả `denial_response(result.decision)` khi `ServiceResult` không `ok`; đừng `raise` cho từ chối của luật, sẽ mất dòng audit.
- `AgentRuntime` giữ khóa hội thoại trong từng lượt; router không được tự lấy `conversation_lock` quanh lời gọi runtime (khóa không tái nhập, sẽ tự chờ chính mình).
- Thêm service ghi mới cho cổng: thêm `ActionType`, dùng `_open_for_desk` (khóa dòng, hỏi luật, audit từ chối) và thêm test chặn cho người không phải IT.

## 7. Bước tiếp theo đề xuất
- Dựng `web/` (Vite) sinh kiểu từ `/openapi.json`; thử tay luồng OTP và SSE trong trình duyệt thật.
- Review độc lập phần bảo mật (cookie, CSRF, kiểm chủ hội thoại) trước khi coi là xong.
- Chạy một lượt thật với DeepSeek qua API (ngoài giờ cao điểm, có trần chi phí).

## Kết quả
```
uv run ruff format --check . ../scripts   309 files already formatted
uv run ruff check . ../scripts            All checks passed!
uv run pyright                            0 errors, 0 warnings, 0 informations
uv run lint-imports                       Contracts: 3 kept, 0 broken.
HELPDESK_TEST_DB=helpdesk_test_api uv run pytest tests/unit tests/integration --ignore=tests/integration/eval
                                          2114 passed, 1 skipped, 2 deselected
```
Test mới của hạng mục: 119 (`tests/integration/api`) + 14 (`tests/unit/api`) + 16 (`tests/integration/services`, hai file auth và ticket_portal) + 30 (`tests/unit/policy/test_sec_03_staff_only.py`, kể cả tham số hóa) = 179.
