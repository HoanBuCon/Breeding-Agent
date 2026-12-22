# HO-013 — API cho giao diện: lấp các chỗ thiếu HO-010 ghi lại (FR-CHAT-04/05, FR-TKT-05, FR-APR-02, NFR-SEC-03)

> Ngày: 2026-12-18 · Commit: chưa commit (nhánh `feat/api-web-gaps`, xếp chồng trên `feat/ticket-auto-close`) · Mốc ROADMAP: M3 · Trạng thái: **Xong**, chưa gọi LLM thật, chưa review độc lập

## 1. Mục tiêu và truy vết
Giao diện web (HO-010, nhánh `feat/m3-web`) ghi 10 chỗ API thiếu hoặc khó dùng. Bản này làm các mục 2, 3, 4, 5, 6, 8, 9 (đánh số theo HO-010 mục 5). Không làm mục 1 (liệt kê hội thoại ẩn danh, liên quan bảo mật, chờ chủ dự án quyết), mục 7 và mục 10.
- Truy vết: FR-CHAT-04, FR-CHAT-05, FR-TKT-05, FR-APR-02, BR-19 (quyền xem tài liệu), BR-20 (trích dẫn), NFR-SEC-03; HO-007 (API), HO-011 (vòng đời ticket).

## 2. Đã làm
| Mục HO-010 | Thành phần | File chính | Ghi chú |
|---|---|---|---|
| (8) | `GET /conversations/{id}/messages` bỏ tin assistant không có chữ | `services/conversations.py` (`shown_messages`) | Lọc ở SQL: nội dung phải có ít nhất một ký tự không phải khoảng trắng |
| (9) | `MessageOut.citations` | `services/knowledge/citations.py`, `api/routers/conversations.py`, `api/schemas.py` (`CitationOut`) | Xem mục 3 |
| (4) | Trường `string` đổi thành enum | `api/schemas.py` | Danh sách ở mục 3 |
| (3) | Mô tả SSE trong OpenAPI | `api/schemas.py` (`StreamEvent` và 5 model), `api/openapi.py` | Định dạng khung đang phát không đổi |
| (2) | Không lặp thẻ kết quả phê duyệt | `api/routers/events.py`, `ConversationOut.last_event_id` | Xem mục 3 |
| (5) | `GET /approvals` | `services/approvals.py`, `api/routers/approvals.py` | Thêm `action_type`, `status`, `ticket_subject`; tham số `status` |
| (6) | Cổng IT và danh sách | `services/ticket_portal.py`, `api/routers/desk.py`, `api/routers/tickets.py` | `q`, `mine`; phân trang có `total` |

**Chuỗi lý do chuyển người** (`agent/nodes/handoff.py`): mô tả ticket chuyển giao dùng nhãn tiếng Việt thay mã (`user_requested` thành "người dùng yêu cầu gặp nhân viên IT" và 5 lý do khác); mã gốc vẫn nằm trong payload sự kiện `escalated`. Chuỗi do hàm cố định sinh, không đụng prompt hay graph. Hằng `REASON_*` chuyển từ `runtime.py` sang `handoff.py`.

**Mã trích dẫn khi mất quyền:** `[CS-001#1]` vẫn nằm trong `content` khi người xem không còn quyền; tiêu đề không lộ, chỉ lộ mã tài liệu. Chấp nhận được.

Test mới: `backend/tests/integration/api/test_web_gaps.py`, `backend/tests/unit/agent/test_handoff_summary.py`. Hàm `file_access_request` trong `tests/support/api_support.py` thêm tham số `requester` (tùy chọn).

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
**Bảng thay đổi hành vi API** (người làm giao diện cần cập nhật các dòng đánh dấu PHÁ TƯƠNG THÍCH).

| Endpoint | Thay đổi | Tương thích |
|---|---|---|
| `GET /conversations/{id}/messages` | Không còn tin assistant rỗng; mỗi phần tử có thêm `citations: [{ref, document_code, ord, document_title, heading}]` (luôn có, rỗng cho tin của người dùng) | Thêm trường; số `seq` có thể thiếu quãng |
| `GET /conversations/{id}` và `POST /conversations` | Thêm `last_event_id` (số, 0 khi chưa có sự kiện) và `first_unreported_event_id` (id sự kiện outbox cũ nhất agent chưa báo, `null` nếu không có). Mở hội thoại thì nối stream với `after_id = first_unreported_event_id - 1` để thẻ kết quả chưa báo vẫn hiện; **không** dùng `last_event_id` làm `after_id` lúc mở. Chỉ đọc, không ghi `delivered_at` | Thêm trường |
| `GET /conversations/{id}/events` | Thêm tham số `after_id` (0..10^18-1) | Tùy chọn. Không truyền: hành vi cũ |
| `GET /approvals` | Mỗi phần tử có thêm `action_type`, `status`, `ticket_subject`; tham số `status` (lặp được) lọc theo trạng thái; phân trang `limit` (1..100, mặc định 50) và `offset` (0..10^6); thêm `total` (số yêu cầu khớp bộ lọc, trước `limit`/`offset`); `pending_count` vẫn là số đang chờ, không phụ thuộc bộ lọc | Thêm trường; không truyền `status` thì như cũ, thêm `total` |
| `POST /approvals/{số}/decision` | Từ chối (`approve=false`) bắt buộc `note` có chữ: thiếu hoặc chỉ khoảng trắng thì 422, mã `invalid_rejection_reason`, yêu cầu vẫn `pending`. Duyệt vẫn không cần ghi chú. Người không phải người duyệt vẫn nhận 404 (kiểm quyền trước kiểm lý do) | Chặt hơn: client cũ gửi từ chối không lý do sẽ nhận 422 |
| `GET /approvals/{số}` | `action_type` và `status` chuyển lên bản tóm tắt, giá trị không đổi | Tương thích |
| `GET /desk/tickets` | Thêm `q` (tối đa 100 ký tự, không chứa ký tự điều khiển kể cả NUL, nếu không thì 422) và `mine` (bool) | Tùy chọn |
| `GET /tickets` | **PHÁ TƯƠNG THÍCH:** trả `{items, total}` thay vì mảng; thêm `limit` (1..100, mặc định 50) và `offset` (0..10^6, cùng trần ở `/desk/tickets` và `/approvals`; vượt thì 422) | Giao diện phải đọc `.items` |
| Các schema trả về | Trường đóng đổi thành enum (xem dưới); giá trị chuỗi trên dây không đổi | Kiểu sinh ra thay đổi: `string` thành union literal |

**Trường đổi thành enum** (tên enum lấy từ `models/enums.py`): `UserOut.role` và `DemoAccountOut.role` (`EmployeeRole`); `ConversationOut.status` và `ConversationListItem.status` (`ConversationStatus`); `TurnOut.ui_action` (`Literal["otp_input"]`, OpenAPI hiển thị là `const`); `TicketSummaryOut.type/category/priority/status/assigned_group`; `TicketEventOut.event_type/actor_type`; `requester_verification` của ticket và phê duyệt; `DeskTicketOut.channel/impact/urgency`; `TicketActionOut.status/priority`; `ApprovalSummaryOut.action_type/status`; `DecisionOut.approval_status/ticket_status`; `PhoneMessageOut.kind`. `subcategory` vẫn là chuỗi tự do (do phân loại ticket định nghĩa). `payload` của `TicketEventOut` và `details` của phê duyệt vẫn là object tự do, đã có `description` nêu khóa phụ thuộc loại.

**(9) Trích dẫn.** Mẫu `[MÃ#n]` do agent viết trong câu trả lời; `agent/nodes/finalize.py` kiểm theo BR-20 (mã phải nằm trong tài liệu đã truy xuất) và `agent/nodes/citations.cited_refs` là bộ nhận dạng duy nhất. API gọi lại chính hàm này để lấy mã, rồi `services/knowledge/citations.resolve` tra tên tài liệu và tiêu đề mục (`heading_path`). Số mục là `ord` của đoạn (`DocumentChunk.ord`), cũng là số sau dấu `#`. Quyền xem tính **tại lúc xem**, không phải lúc agent trả lời, dùng đúng `allowed_document_ids` (ACL và RLS của BR-19) với ngữ cảnh của chủ hội thoại: nhân viên đã đăng nhập theo phòng ban và vai trò hiện tại; hội thoại ẩn danh, hoặc nhân viên không còn `active`, chỉ thấy tài liệu `public`. Mã không có, số mục không tồn tại, hoặc tài liệu bị cấm thì bỏ im lặng, không báo lỗi và không lộ tiêu đề. Chỉ tin assistant có `citations`. Chữ trong `content` vẫn giữ nguyên mẫu `[MÃ#n]`; giao diện nối nhãn bằng `ref`.

**(2) Thẻ phê duyệt lặp lại.** Nguyên nhân: kết nối đầu tiên (không có `Last-Event-ID`) nhận mọi sự kiện outbox chưa được agent báo (`delivered_at` rỗng), mà việc đánh dấu đã báo thuộc về agent ở lượt kế tiếp (ADR-017 mục 9); luồng xem không được tự đánh dấu, nếu không agent sẽ không bao giờ nói kết quả cho người dùng. Cách chọn: giữ nguyên ngữ nghĩa đó và cho client nói mình đã thấy gì. `ConversationOut.last_event_id` cho biết outbox đang ở đâu; client mở stream với `?after_id=<id đã thấy>`. Header `Last-Event-ID` của lần nối lại luôn thắng `after_id` (id nằm trong header là mới hơn). Phương án đã bỏ: đánh dấu đã giao khi stream gửi thành công, vì phá việc agent báo tin ở lượt sau; và một cờ "đã xem" riêng, vì cần cột mới (không đổi migration). Hệ quả cho giao diện: muốn thẻ chỉ hiện đúng một lần, cần ghi lại id lớn nhất đã hiển thị cho mỗi hội thoại (ví dụ `localStorage`) và dùng nó làm `after_id`; `last_event_id` dùng được làm giá trị ban đầu nếu giao diện coi những gì có trước khi mở là đã thấy.

**(3) SSE trong OpenAPI.** `api/openapi.py` thêm 5 model vào `components.schemas` (`ProgressEvent`, `UiActionEvent`, `ReplyEvent`, `ApprovalDecidedEvent`, `TicketStatusChangedEvent`) và đặt response `text/event-stream` của `conversations_events` thành `oneOf` có `discriminator: type`. Kiểu của model lấy từ chính nơi phát sự kiện (`agent/nodes/gateway_step.py`, `routers/conversations.py`, `services/approvals.py`, `services/tickets.py`). `ApprovalDecidedEvent` cho phép trường thừa (`extra="allow"`) vì loại phê duyệt mới thêm khóa mô tả riêng. Test `test_events_really_sent_match_the_published_models` kiểm sự kiện thật đọc từ stream khớp model.

**(5) Lịch sử phê duyệt.** Mặc định (không `status`) giữ hành vi cũ: chỉ `pending`, cũ nhất trước. Có `status`: các yêu cầu của chính người duyệt ở trạng thái đó, mới nhất trước (trừ khi chỉ hỏi `pending`). Điều kiện `approver_id == người gọi` áp dụng cho mọi trường hợp, nên người khác nhận danh sách rỗng. Phân trang như `/tickets`: `limit`, `offset`, `total` của danh sách đã lọc. Hằng `MAX_PAGE_SIZE` và `MAX_PAGE_OFFSET` nằm chung ở `services/paging.py` (trước đây `MAX_PAGE` và `MAX_QUEUE_PAGE` trùng nhau). Lý do từ chối bắt buộc (FR-APR-02, đã sửa SRS) kiểm trong `approvals.decide` sau bước kiểm quyền; đường đóng yêu cầu khác (hết hạn, người xin rút) không đi qua `decide` nên không bị chặn.

**(6) Tìm kiếm.** `q` so khớp một phần mã hoặc tiêu đề, không phân biệt hoa thường; `%`, `_` và `\` là ký tự thường (đã escape), đo bằng test. `mine=true` chỉ lấy ticket có `assignee_id` là người gọi. Danh sách nhân viên IT để giao việc (phần cuối của mục 6 HO-010) chưa làm: không có trong yêu cầu của lượt này.

Không đổi migration, không thêm phụ thuộc. Không có `scripts/export_openapi.py` ở nhánh này nên không xuất lại `openapi.json`; người làm giao diện chạy lại `npm run api:sync` từ `create_app().openapi()`.

## 4. Cách chạy và kiểm chứng
```
cd backend
uv run ruff format --check .
uv run ruff check .
uv run pyright
uv run lint-imports
HELPDESK_TEST_DB=helpdesk_test_apifix uv run pytest -q tests --ignore=tests/integration/eval
```
Kết quả thật (sau vòng sửa theo review): `ruff format --check` và `ruff check` sạch, pyright 0 lỗi, lint-imports 3 kept, pytest toàn bộ `2428 passed, 1 skipped, 2 deselected`. Phần **chưa kiểm chứng**: chưa gọi LLM thật, chưa thử trên trình duyệt với giao diện, chưa chạy `npm run api:sync` để xem kiểu sinh ra.

Thử làm sai code 17 lần (đảo hoặc bỏ điều kiện, chạy `tests/integration/api`, khôi phục): 15 lần test đỏ. Còn 2 lần vẫn xanh: bỏ bộ lọc `Document.id.in_(allowed)` trong `citations.resolve` (tầng RLS của CSDL vẫn chặn, nên kết quả không đổi; đó là lớp bảo vệ thứ hai theo BR-19) và bỏ trần độ dài số mục (PostgreSQL so số rất lớn mà không lỗi). Lần sau đã thêm test cho số mục khổng lồ; lần đầu giữ nguyên, không thêm test vì lớp RLS làm nó tương đương.

Vòng sửa theo review, thử làm sai code 15 lần (mỗi lần sửa một điều kiện, chạy test liên quan, khôi phục): 13 lần đỏ ngay. Hai lần (bỏ điều kiện `delivered_at IS NULL`, hoặc đổi `min` thành `max`, trong `events.first_unreported_event_id`) vẫn xanh vì các test đầu chỉ có một sự kiện; đã thêm `test_the_first_unreported_event_is_the_oldest_one_still_waiting` (ba sự kiện, một đã báo) và cả hai đều đỏ khi thử lại. Các lần thử: bỏ `offset`, bỏ trần `limit`, `total` lấy từ độ dài trang, bỏ `le` của `limit` (phê duyệt); bỏ `pattern` của `q`; bỏ trần `offset` ở từng route trong ba route; bỏ tra nhãn lý do; đổi nhãn `user_requested`; bỏ kiểm lý do từ chối, đảo thành kiểm khi duyệt, và đưa kiểm lý do lên trước kiểm quyền (người lạ sẽ thấy 422 thay vì 404).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Mục 1 HO-010 (liệt kê hội thoại ẩn danh), mục 7 (kênh đẩy số phê duyệt), mục 10 (hủy yêu cầu duyệt, hủy ticket; đã làm ở HO-027).
- Danh sách nhân viên IT để giao việc cho người khác.
- N+1 ở `describe` trong danh sách phê duyệt (mỗi dòng một truy vấn mô tả): nợ kỹ thuật, bị chặn bởi `limit` (tối đa 100).
- Nhánh `except DomainError` trong `_viewer_context` đã bỏ: `Owned` đã trả 404 cho nhân viên không còn `active` (có test), nên nhánh chỉ tới được khi bị vô hiệu hóa đúng giữa hai lần đọc; khi đó trả 401 (fail closed).
- Trích dẫn không chỉ ra đoạn có còn khớp bản tài liệu mới hay không: nếu tài liệu được nạp lại và đoạn đổi số, `ord` có thể trỏ sang đoạn khác. Chưa có phiên bản đoạn.
- Mỗi lần mở lịch sử hội thoại có thêm 2 truy vấn cho trích dẫn (một tra ACL, một tra đoạn), không phụ thuộc số tin.

## 6. Điểm cần chú ý cho người làm tiếp
- `GET /tickets` đổi dạng trả về: mọi nơi dùng danh sách phải sửa.
- Mã tài liệu trong `citations` đã qua ACL; không dùng `content` để tự suy ra nguồn.
- `after_id` chỉ lọc sự kiện của hội thoại mà người gọi sở hữu (`Owned`); không bao giờ nhận id hội thoại khác.

## 7. Bước tiếp theo đề xuất
- Giao diện: đọc `.items` của `/tickets`, dùng `citations` để hiện tên tài liệu, truyền `after_id`, thêm màn lịch sử phê duyệt, ô tìm và lọc "của tôi" ở cổng IT.
- Thêm `scripts/export_openapi.py` và bước CI so `openapi.json` với `create_app().openapi()` (đã nêu ở HO-010).
