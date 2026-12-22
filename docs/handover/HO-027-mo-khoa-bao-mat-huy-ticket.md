# HO-027 — Mở khóa tài khoản bị giữ vì bảo mật, người yêu cầu hủy ticket

> Ngày: 2026-12-22 · PR: `feat/install-hardening` · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- `it_admin` mở khóa tài khoản `security_hold` trên cổng IT sau khi ghi cách đã xác minh người.
- Người yêu cầu tự hủy ticket của mình khi chưa ai xử lý; yêu cầu phê duyệt đang chờ và yêu cầu danh mục đi kèm kết thúc theo.
- Truy vết: FR-ACC-03, BR-04, FR-TKT-02, WORKFLOWS §3.1, §3.4.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Quy tắc | `policy/rules/br_04_release_hold.py` | Mã BR-04, loại `invariant`, xét cả ba kênh; chỉ `portal` + `it_admin` được. Phải xét mọi kênh vì engine cho phép khi không quy tắc nào lên tiếng |
| Mở khóa | `services/accounts.py` (`release_security_hold`, `list_security_holds`) | Khóa hạn mức nhân viên rồi khóa hàng `accounts`; audit `account.release_security_hold` kèm ghi chú, lý do khóa cũ. Bật cờ buộc đổi mật khẩu: phiên có từ trước khi khóa không dùng tiếp được nếu không biết mật khẩu hiện tại |
| Yêu cầu danh mục theo ticket | `services/catalog_state.py` (`follow_ticket`), `services/ticket_portal.py` | Sửa lỗi có từ trước: IT giải quyết hoặc hủy ticket trên cổng IT mà yêu cầu danh mục vẫn `queued` (trái bất biến 14 của ERD) |
| Hủy ticket | `services/ticket_lifecycle.py` (`cancel_ticket`) | Dùng lại `catalog.cancel_request`, `approvals.withdraw`, `tickets.change_status`; audit `ticket.cancel` |
| API | `GET /api/desk/security-holds`, `POST /api/desk/security-holds/{employee_code}/release`, `POST /api/tickets/{number}/cancel`; `can_cancel` trong chi tiết ticket của tôi | |
| Giao diện | `features/security/`, `features/tickets/CancelTicketDialog.tsx`, mục **Tài khoản bị giữ** | Chỉ `it_admin`, tải khi mở; thanh điều hướng đáy cho nhãn xuống hai dòng vì `it_admin` có sáu mục |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- `POST .../release` mở cho mọi vai trò IT ở router để lần thử của `it_agent` tới được quy tắc và được ghi `denied`. Người không thuộc IT bị chặn ở router, không có dòng audit (giống các thao tác khác của cổng IT).
- **Thứ tự khóa khi hủy:** khóa hàng phê duyệt trước, rồi hàng ticket, đúng thứ tự của `approvals.decide` (phê duyệt, ticket, yêu cầu danh mục). Trạng thái được đọc sau khi đã khóa, nên người duyệt quyết định trước thì người hủy thấy trạng thái mới.
- `approvals.withdraw` đổi trạng thái ticket mà không báo cho hội thoại; `cancel_ticket` tự phát sự kiện `ticket_status_changed`. Dòng lịch sử của đường này ghi tác nhân **Hệ thống** (hành vi sẵn có của `withdraw`); người hủy nằm trong audit.
- Ticket của món đã giao rồi được mở lại: hủy chỉ đổi ticket, yêu cầu danh mục giữ `fulfilled`.
- SRS BR-04 ghi kênh `agent`; luật mở khóa nay xét cả `portal` và `system` cho hành động mới. Đã sửa SRS (v0.5.4).

## 4. Cách chạy và kiểm chứng
```
HELPDESK_TEST_DB=helpdesk_test_p0a uv run pytest -q
uv run ruff format --check . ../scripts; uv run ruff check . ../scripts; uv run pyright; uv run lint-imports
npm run typecheck; npm run lint; npm test; npm run build
```
- Backend: `3262 passed, 5 skipped, 11 deselected`; ruff, pyright, lint-imports sạch.
- Frontend: 944 test đạt (49 file); typecheck, lint, build sạch (cảnh báo gói chính lớn hơn 500 kB có từ trước).
- Thử làm sai code: 19 đột biến ở backend (vai trò, kênh, loại quy tắc, đăng ký, lý do khóa, trạng thái, ghi chú, từ chối bị bỏ qua, quyền xem danh sách, trạng thái hủy được, chủ ticket, thứ tự khóa, yêu cầu danh mục, rút phê duyệt, sự kiện, cờ `can_cancel`) và 3 ở giao diện (ghi chú bắt buộc, nút hủy, quyền vào trang): đều làm test đỏ, đã khôi phục.
- Sau review thêm buộc đổi mật khẩu và `follow_ticket`: chạy lại test services 550, API và policy 660, giao diện của tính năng 5, đều đạt; thử làm sai 3 chỗ mới và 2 chỗ cũ đều đỏ. Hai thay đổi này mới kiểm bằng test, chưa thử lại trên trình duyệt.
- Chạy thật (database demo, không có khóa LLM), sáng và tối, 1366 và 375 px: `it_admin` mở khóa tài khoản mẫu `security_hold`, người đó đăng nhập được; `it_agent` bị chặn ở trang và nhận 403 ở API; nhân viên hủy ticket chờ phê duyệt (người duyệt không còn thấy trong danh sách chờ, trang chi tiết ghi "Người yêu cầu đã rút yêu cầu") và một ticket mới.
- Chưa kiểm chứng: chạy với LLM thật (trợ lý đọc sự kiện hủy thế nào); axe trên trình duyệt; đi hết luồng chỉ bằng bàn phím; ticket gắn yêu cầu danh mục mới kiểm bằng test, chưa thử trên giao diện.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Nếu kẻ gian biết mật khẩu hiện tại thì vẫn có thể đăng nhập và đổi mật khẩu trước người dùng; hệ thống chưa có nút quản trị đặt lại mật khẩu.
- Ticket `pending_user` quá hạn tự chuyển `resolved` thì yêu cầu danh mục đi kèm vẫn `queued` (chưa quyết định nên coi là đã giao hay đã hủy).
- Chưa có giao diện để **đặt** `security_hold` (ngoài phạm vi).
- Không có test chạy song song hai lần mở khóa cùng lúc; lần thứ hai tuần tự đã có test.

## 6. Điểm cần chú ý cho người làm tiếp
- Thêm đường nào chuyển ticket đang `pending_approval` thì khóa phê duyệt trước ticket (`approvals.lock_request_of_ticket`).

## 7. Bước tiếp theo đề xuất
- Quyết định trạng thái yêu cầu danh mục khi ticket tự chuyển `resolved` vì người dùng không phản hồi.
