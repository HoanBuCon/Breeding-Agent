# HO-027 — Mở khóa tài khoản bị giữ vì bảo mật, hủy ticket, ticket trùng, chuyển nhóm

> Ngày: 2026-12-22 · PR: `feat/install-hardening` · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- `it_admin` mở khóa tài khoản `security_hold` trên cổng IT sau khi ghi cách đã xác minh người.
- Người yêu cầu tự hủy ticket của mình khi chưa ai xử lý; yêu cầu phê duyệt đang chờ và yêu cầu danh mục đi kèm kết thúc theo.
- IT đánh dấu ticket trùng và chuyển ticket sang nhóm khác.
- Truy vết: FR-ACC-03, BR-04, FR-TKT-02, FR-TKT-09, WORKFLOWS §3.1, §3.4, §3.5.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Quy tắc | `policy/rules/br_04_release_hold.py` | Mã BR-04, loại `invariant`, xét cả ba kênh; chỉ `portal` + `it_admin` được. Phải xét mọi kênh vì engine cho phép khi không quy tắc nào lên tiếng |
| Mở khóa | `services/accounts.py` (`release_security_hold`, `list_security_holds`) | Khóa hạn mức nhân viên rồi khóa hàng `accounts`; audit `account.release_security_hold` kèm ghi chú, lý do khóa cũ. Bật cờ buộc đổi mật khẩu và ghi `password_changed_at`: phiên có từ trước khi khóa bị đóng |
| Yêu cầu danh mục theo ticket | `services/catalog_state.py` (`follow_ticket`), `services/ticket_portal.py` | Sửa lỗi có từ trước: IT giải quyết hoặc hủy ticket trên cổng IT mà yêu cầu danh mục vẫn `queued` (trái bất biến 14 của ERD) |
| Đặt lại mật khẩu khi mở khóa | `services/accounts.py` (`_issue_temporary_password`, dùng chung với SV-01) | Tùy chọn `reset_password`; không có thiết bị thì từ chối trước khi ghi. Không tính vào BR-06. Audit ghi `credential_reset`, không ghi mật khẩu |
| Ticket trùng | `services/ticket_portal.py` (`link_duplicate`), `POST /api/desk/tickets/{number}/duplicate`, `features/desk/DuplicateForm.tsx` | Khóa hai hàng `tickets` bằng một câu lệnh theo thứ tự `id`, rồi mới kiểm tra điều kiện |
| Chuyển nhóm | `services/ticket_portal.py` (`change_group`), `POST /api/desk/tickets/{number}/group`, `features/desk/GroupForm.tsx` | Hệ thống không lưu ai thuộc nhóm nào nên luôn bỏ người nhận; rời L1 thì bật `escalated` |
| Ticket tự giải quyết | `services/catalog_state.py` (`cancel_undelivered`) | Yêu cầu danh mục `queued` chuyển `cancelled` |
| Đăng nhập khi buộc đổi mật khẩu | `features/auth/LoginPage.tsx` | Sửa lỗi có từ trước thấy khi chạy thật: sau đăng nhập bị đưa về trang chat báo lỗi thay vì trang đổi mật khẩu |
| Hủy ticket | `services/ticket_lifecycle.py` (`cancel_ticket`) | Dùng lại `catalog.cancel_request`, `approvals.withdraw`, `tickets.change_status`; audit `ticket.cancel` |
| API | `GET /api/desk/security-holds`, `POST /api/desk/security-holds/{employee_code}/release`, `POST /api/tickets/{number}/cancel`; `can_cancel` trong chi tiết ticket của tôi | |
| Giao diện | `features/security/`, `features/tickets/CancelTicketDialog.tsx`, mục **Tài khoản bị giữ** | Chỉ `it_admin`, tải khi mở; thanh điều hướng đáy cho nhãn xuống hai dòng vì `it_admin` có sáu mục |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- `POST .../release` mở cho mọi vai trò IT ở router để lần thử của `it_agent` tới được quy tắc và được ghi `denied`. Người không thuộc IT bị chặn ở router, không có dòng audit (giống các thao tác khác của cổng IT).
- **Thứ tự khóa khi hủy:** khóa hàng phê duyệt trước, rồi hàng ticket, đúng thứ tự của `approvals.decide` (phê duyệt, ticket, yêu cầu danh mục). Trạng thái được đọc sau khi đã khóa, nên người duyệt quyết định trước thì người hủy thấy trạng thái mới.
- `approvals.withdraw` đổi trạng thái ticket mà không báo cho hội thoại; `cancel_ticket` tự phát sự kiện `ticket_status_changed`. Dòng lịch sử của đường này ghi tác nhân **Hệ thống** (hành vi sẵn có của `withdraw`); người hủy nằm trong audit.
- Ticket của món đã giao rồi được mở lại: hủy chỉ đổi ticket, yêu cầu danh mục giữ `fulfilled`.
- Lịch sử `linked` không hiện cho người yêu cầu; ghi chú công khai khi đóng vì trùng không nêu số ticket kia; API của người yêu cầu chỉ trả số ticket gốc khi ticket đó của chính họ.
- Ticket trùng và chuyển nhóm dùng quy tắc SEC-03; chuyển ticket đồng nghiệp đang giữ chỉ `it_admin`, như giao việc.
- SRS BR-04 ghi kênh `agent`; luật mở khóa nay xét cả `portal` và `system` cho hành động mới. Đã sửa SRS (v0.5.4).

## 4. Cách chạy và kiểm chứng
```
HELPDESK_TEST_DB=helpdesk_test_p0a uv run pytest -q
uv run ruff format --check . ../scripts; uv run ruff check . ../scripts; uv run pyright; uv run lint-imports
npm run typecheck; npm run lint; npm test; npm run build
```
- Backend (lượt cuối, ba nhóm song song): 571 + 361 + 2356 = `3288 passed, 5 skipped`; ruff, pyright, lint-imports sạch.
- Frontend (lượt cuối): 950 test đạt; typecheck, lint, build sạch (cảnh báo gói chính lớn hơn 500 kB có từ trước).
- Thử làm sai code: 19 đột biến ở backend (vai trò, kênh, loại quy tắc, đăng ký, lý do khóa, trạng thái, ghi chú, từ chối bị bỏ qua, quyền xem danh sách, trạng thái hủy được, chủ ticket, thứ tự khóa, yêu cầu danh mục, rút phê duyệt, sự kiện, cờ `can_cancel`) và 3 ở giao diện (ghi chú bắt buộc, nút hủy, quyền vào trang): đều làm test đỏ, đã khôi phục.
- Sau review thêm buộc đổi mật khẩu và `follow_ticket`: chạy lại test services 550, API và policy 660, giao diện của tính năng 5, đều đạt; thử làm sai 3 chỗ mới và 2 chỗ cũ đều đỏ. Buộc đổi mật khẩu đã thử lại trên trình duyệt ở đợt hai.
- Chạy thật (database demo, không có khóa LLM), sáng và tối, 1366 và 375 px: `it_admin` mở khóa tài khoản mẫu `security_hold`, người đó đăng nhập được; `it_agent` bị chặn ở trang và nhận 403 ở API; nhân viên hủy ticket chờ phê duyệt (người duyệt không còn thấy trong danh sách chờ, trang chi tiết ghi "Người yêu cầu đã rút yêu cầu") và một ticket mới.
- Đợt hai (mở khóa kèm đặt lại, ticket tự giải quyết, ticket trùng, chuyển nhóm): mỗi quy tắc mới đều đã thử làm sai code và test đỏ. Chạy thật ở 1366 và 375 px: mở khóa có đặt lại (mật khẩu tạm tới điện thoại mô phỏng, đăng nhập bị buộc đổi), mở khóa không đặt lại (phiên cũ nhận 401, mật khẩu cũ đăng nhập được nhưng bị buộc đổi), đánh dấu trùng, chuyển nhóm, người yêu cầu hủy ticket gắn yêu cầu danh mục. Đường ticket tự giải quyết chỉ kiểm bằng test.
- Chưa kiểm chứng: chạy với LLM thật (trợ lý đọc sự kiện hủy thế nào); axe trên trình duyệt; đi hết luồng chỉ bằng bàn phím.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Mở khóa mà không đặt lại mật khẩu (hoặc người không có thiết bị): ai biết mật khẩu hiện tại vẫn đăng nhập được trước người dùng.
- Đóng hoặc giải quyết ticket cha không thông báo ticket trùng; hủy ticket cha không đụng tới ticket trùng.
- Ticket tự giải quyết rồi được mở lại giữ yêu cầu danh mục ở `cancelled`; IT giao món đó thì yêu cầu không chuyển `fulfilled`.
- Trang chat không tự chuyển người đang bị buộc đổi mật khẩu sang trang đổi mật khẩu (chỉ sửa đường đăng nhập).
- Chưa có giao diện để **đặt** `security_hold` (ngoài phạm vi).
- Không có test chạy song song hai lần mở khóa cùng lúc; lần thứ hai tuần tự đã có test.

## 6. Điểm cần chú ý cho người làm tiếp
- Thêm đường nào chuyển ticket đang `pending_approval` thì khóa phê duyệt trước ticket (`approvals.lock_request_of_ticket`).

## 7. Bước tiếp theo đề xuất
- Quyết định có thông báo ticket trùng khi ticket gốc được giải quyết hay không.
