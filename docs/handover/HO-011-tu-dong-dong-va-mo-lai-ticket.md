# HO-011 — Vòng đời cuối của ticket: tự giải quyết khi không phản hồi, tự đóng, mở lại (FR-TKT-08, SRS A7)

> Ngày: 2026-12-17 · Commit: chưa commit (nhánh `feat/ticket-auto-close`) · Mốc ROADMAP: M3 · Trạng thái: **Xong**, chưa gọi LLM thật

## 1. Mục tiêu và truy vết
Ticket `resolved` tự chuyển `closed` sau 3 ngày làm việc (lịch SLA, chủ dự án chốt 2026-12-16); trước hạn đó người yêu cầu mở lại được qua agent hoặc cổng, ticket về `triaged` và `reopen_count` tăng 1.
- Truy vết: FR-TKT-08, UR-A6, WORKFLOWS §3.1, tool `reopen_my_ticket`, `POST /api/tickets/{số}/reopen`, lệnh `helpdesk-admin close-resolved-tickets`, bảng `tickets` (`resolved_at`, `closed_at`, `reopen_count`), `ticket_events` (`reopened`, `auto_closed`).

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Service tự đóng và mở lại | `services/ticket_lifecycle.py` | `close_resolved_tickets` (kênh `system`), `reopen_ticket`, `auto_close_deadline`, hằng `AUTO_CLOSE_WORKING_DAYS = 3` |
| Việc chạy theo lệnh và lúc khởi động | `agent/housekeeping.py`, `cli.py` (`close-resolved-tickets [--database]`), `api/app.py` (`_close_resolved_tickets_at_startup`) | Lỗi lúc khởi động chỉ ghi log. Đặt ở tầng `agent` vì `cli` và `api` không import nhau |
| Tool agent | `agent/tools/tickets.py` (`reopen_my_ticket`, ghi, `login`) | Đứng sau `get_my_tickets` trong `TICKET_TOOLS` nên thứ tự tool ở `toolset` đổi (prompt cache mất một lần) |
| Endpoint | `api/routers/tickets.py` (`tickets_reopen_mine`), `api/schemas.py` (`ReopenRequest`, `ReopenedTicketOut`) | 404 ticket người khác, 409 sai trạng thái hoặc quá hạn, 422 thiếu hoặc dài quá lý do |
| Hành động chính sách | `policy/context.py`: `ticket.reopen`, `ticket.auto_close` | Đi qua `PolicyEngine.check`, hiện chưa có rule |
| Lý do mở lại vào sự kiện | `services/tickets.py` (`change_status(reopen_reason=...)`), `ticket_portal.py` | Người yêu cầu đọc được `reason` của sự kiện `reopened` và thấy sự kiện `auto_closed` |
| Tài liệu | SRS FR-TKT-08 và A7, AGENT_AND_POLICY (bảng tool, đoạn trước BR-19), ERD (`reopen_count`, payload sự kiện), WORKFLOWS §3.1 | WORKFLOWS vốn đã ghi "3 ngày làm việc", chỉ thêm "(lịch SLA)" |
| Test | `tests/integration/services/test_ticket_lifecycle.py` (19), `tests/integration/api/test_tickets_and_approvals.py` (+6), `tests/integration/api/test_startup_closing.py` (4), `tests/integration/gateway/test_gateway_ticket_tools.py` (+4), `tests/unit/tickets/test_ticket_tool_schemas.py` (+7) | |

### Bổ sung sau review của tech-lead (2026-12-17)
| Việc | Chỗ làm | Ghi chú |
|---|---|---|
| `pending_user` không phản hồi 5 ngày làm việc → `resolved` | `ticket_lifecycle.resolve_unanswered_tickets`, hằng `NO_REPLY_WORKING_DAYS = 5`, `NO_REPLY_NOTE` | Tính từ `sla_paused_since` (đặt khi vào `pending_user`, đặt lại mỗi lần vào lại, nên một phản hồi làm lại từ đầu). Audit `ticket.auto_resolve`. Ghi chú nằm ở `public_note` của sự kiện `status_changed` (người yêu cầu đọc được; `note` của IT vẫn ẩn) |
| Một lần chạy làm cả hai | `apply_ticket_lifecycle` (đóng trước, rồi giải quyết), `agent/housekeeping.run_ticket_lifecycle` | Ticket vừa sang `resolved` có hạn đóng ở tương lai nên không bị đóng cùng lần; thứ tự gọi chỉ là phòng thủ, đảo thứ tự không làm test đỏ (mutant tương đương) |
| Ticket lỗi không hủy cả lô | `_process_due`: mỗi ticket một savepoint, `DomainError` được ghi log kèm số ticket và đưa vào `data["skipped"]` | Ticket `resolved` thiếu `resolved_at` (hoặc `pending_user` thiếu `sla_paused_since`) nay được truy vấn lấy ra để báo, không bị bỏ qua mãi. CLI in `skipped` ra stderr và thoát mã 1 |
| Test lifespan | `tests/integration/api/test_startup_closing.py::test_the_production_lifespan_...` | Giả `build_run_context`, `open_configured_runtime`; bỏ lời gọi ở lifespan thì đỏ |
| `reopen_until` | `MyTicketOut.reopen_until` (null nếu không `resolved`) | Giao diện dùng để hiện nút mở lại; chưa sửa `frontend/` |
| Đổi tên | `close_resolved_tickets` ở `housekeeping` thành `run_ticket_lifecycle`; CLI in `closed N ticket(s)` và `resolved N ticket(s)` | |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- **Thời điểm bắt đầu** là `tickets.resolved_at` (đã có, đặt khi sang `resolved`, xóa khi mở lại): không thêm cột, không migration. Hạn = `sla.add_working_time(resolved_at, 3 * WORKING_DAY)`; ví dụ resolved thứ Năm 10:00 thì hạn là thứ Ba tuần sau 10:00.
- **Đúng hạn thuộc phía tự đóng**: tại `now >= hạn` ticket bị đóng và không mở lại được; trước hạn một chút thì ngược lại. Không có thời điểm nào vừa mở lại được vừa bị đóng, và không có khoảng hở. Ticket quá hạn mà tác vụ chưa chạy vẫn **không** mở lại được.
- **Tên tool** theo AGENT_AND_POLICY có sẵn (`reopen_my_ticket`), không phải `reopen_ticket` như yêu cầu giao việc.
- **Quyền sở hữu kiểm ở service** (`ticket.requester_id == ctx.effective_employee_id`), ticket người khác và người chưa xác minh đều ra `ticket_not_found` (NotFoundError, 404). Vì là lỗi được raise nên giao dịch bị hủy và **không có dòng audit** cho lần dò này (gateway vẫn ghi `tool_invocations`). Nếu cần audit các lần dò, chuyển phần kiểm này thành rule chính sách kèm `StateView` biết chủ ticket.
- Tool dùng `required_identity="login"` (như bảng tool); người chỉ xác minh OTP không gọi được. Cổng dùng người đăng nhập.
- Tool không có `natural_key`: gọi lặp thì ticket đã `triaged` nên trả lỗi `ticket_not_resolved`, `reopen_count` không tăng (có test).
- Không đặt giới hạn số lần mở lại (SRS không có); chỉ đếm.
- Nhân viên IT chuyển `resolved` về `triaged` qua cổng IT vẫn tăng `reopen_count` như trước, sự kiện `reopened` của họ không có `reason` (ghi chú của IT không lộ cho người yêu cầu).
- Tự đóng làm cả đợt trong một giao dịch: một ticket lỗi bất ngờ thì cả đợt hủy, lần chạy sau thử lại.
- Bộ lọc SQL `resolved_at <= now - 28,5 giờ` chỉ để thu hẹp ứng viên; quyết định thật là `now >= hạn` tính theo lịch.

## 4. Cách chạy và kiểm chứng
```
cd backend
uv run ruff format --check . ../scripts ; uv run ruff check . ../scripts ; uv run pyright ; uv run lint-imports
HELPDESK_TEST_DB=helpdesk_test_lifecycle uv run pytest -q tests --ignore=tests/integration/eval
uv run helpdesk-admin close-resolved-tickets --database <tên CSDL>
```
- Kết quả thật (2026-12-17, bỏ `tests/integration/eval`): `2300 passed, 1 skipped, 2 deselected`; ruff format, ruff check, pyright, lint-imports sạch.
- Chạy tay: `reset-db --database helpdesk_lifecycle_demo`, tạo 2 ticket `resolved` (một từ 2026-12-01, một mới), chạy lệnh hai lần: lần 1 `closed 1 resolved ticket(s): INC-000001`, lần 2 `closed 0`; bảng `ticket_events` có `status_changed` và `auto_closed` (actor `system`), `audit_log` có một dòng `ticket.auto_close` thành công. Đã xóa CSDL thử.
- Thử làm sai code (đảo điều kiện, chạy test, khôi phục): đảo `now < deadline`, đảo `>=` thành `>` ở mở lại, bỏ kiểm `requester is None`, đảo so sánh chủ ticket, bỏ kiểm trạng thái `resolved` khi mở lại, bỏ kiểm kênh `system`, đổi 3 ngày thành 2, bỏ lọc `status == resolved` của tác vụ, bỏ kiểm lý do, bỏ lý do khỏi sự kiện, `reopen_count += 2`, bỏ trường `reason` khỏi phần người yêu cầu đọc được: đều làm test đỏ. Với phần bổ sung (11 lần): đảo `<` thành `<=` ở hạn không phản hồi, 5 ngày thành 4, bỏ lọc `pending_user`, bỏ `public_note` khỏi trường người yêu cầu đọc được, bỏ ghi `skipped`, bỏ nhánh `resolved_at IS NULL` của truy vấn, bỏ audit, tính từ `created_at` thay vì `sla_paused_since`, `reopen_until` không kiểm trạng thái (lần đầu còn sống, thêm test ticket `closed`, nay đỏ), bỏ lời gọi ở lifespan: đều đỏ; đảo thứ tự đóng/giải quyết còn sống (tương đương). Review vòng 2: thay savepoint `begin_nested()` bằng `if True:` ban đầu còn sống (mọi ticket lỗi đều raise trước khi ghi); thêm `test_a_failure_after_a_partial_write_undoes_that_ticket_only` (lỗi chèn sau khi đã ghi trạng thái), nay đỏ khi bỏ savepoint. Hai lần đầu bộ lọc SQL (x2 và x3 khoảng cách) và nhánh `resolved_at is None` ban đầu còn sống; đã xử lý: nhân 3 làm test đỏ (nhân 2 tương đương vì khoảng ngắn nhất 3 ngày làm việc là 57 giờ), nhánh `None` thành hàm `_resolved_at` raise lỗi thay vì bỏ qua âm thầm.
- Phần **chưa kiểm chứng**: chưa gọi LLM thật (agent có biết dùng `reopen_my_ticket` đúng lúc hay không, prompt chưa nhắc tool này); chưa thử lifespan thật của API (chỉ thử hàm khởi động); chưa chạy trên giao diện.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Từ HO-033, tác vụ này còn quét yêu cầu phê duyệt (FR-APR-04).
- Tác vụ tự đóng chỉ chạy lúc API khởi động và theo lệnh: API chạy nhiều ngày liền không tự đóng cho tới lần khởi động sau (đúng yêu cầu SRS "không cần bộ lập lịch"; muốn đóng đúng hạn phải gọi lệnh bằng cron/Task Scheduler của máy).
- Không có thông báo riêng cho người yêu cầu lúc tự đóng, ngoài sự kiện `ticket_status_changed` đưa vào hội thoại của ticket (nếu có).
- Chưa có nút "mở lại" trên giao diện (frontend do nhánh khác làm); endpoint đã sẵn.
- CSDL vẫn không ràng buộc `resolved_at` khi `resolved`; tác vụ chỉ báo và bỏ qua ticket như vậy.
- Lệnh CLI thoát mã 1 khi có ticket bị bỏ qua: chưa có test riêng cho mã thoát này.

## 6. Điểm cần chú ý cho người làm tiếp
- Mọi mốc thời gian lấy từ `Clock`; không thêm `datetime.now()`.
- Đổi số ngày: sửa `AUTO_CLOSE_WORKING_DAYS`; mô tả tool và thông báo lỗi lấy từ hằng này, còn SRS và ERD phải sửa tay.
- `change_status` tự công bố `ticket_status_changed` vào hội thoại khi kênh không phải `agent`, nên tự đóng có thông báo cho agent ở lượt sau.

## 7. Bước tiếp theo đề xuất
- Thêm nút "mở lại" và hiện "tự đóng vào <hạn>" trên trang ticket (cần trả hạn trong `MyTicketOut`).
- Thêm một kịch bản đánh giá cho `reopen_my_ticket` (ở split `dev`) khi chỉnh prompt.
