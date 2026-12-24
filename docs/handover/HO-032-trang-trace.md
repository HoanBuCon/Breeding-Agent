# HO-032 — Trang trace hội thoại cho quản trị IT (FR-AUD-03, UR-E2)

> Ngày: 2026-12-22 · Nhánh `feat/conversation-trace` · Mốc ROADMAP: M5 · Trạng thái: **Xong** (lời gọi con của `doc_qa` chưa có dữ liệu để hiện, xem mục 3)

## 1. Mục tiêu và truy vết
Cổng IT có trang `/desk/trace` và `/desk/trace/:publicId` để quản trị IT xem lại agent đã làm gì trong một hội thoại: tin nhắn, lời gọi tool (được phép hay bị chặn, theo quy tắc nào), lời gọi LLM, sự kiện hệ thống, ticket phát sinh.
- Truy vết: FR-AUD-03 (phần P2), FR-AUD-02, UR-E2, UR-E1, NFR-SEC-03, NFR-SEC-05, ADR-017 mục 9 và 11, ERD §2.6.
- Không đổi lược đồ CSDL, không sửa `agent/`.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Service đọc | `backend/src/helpdesk/services/trace_viewer.py` | `list_conversations`, `get_trace`, `TraceFilter`. Chỉ đọc; tự kiểm vai trò `it_admin` |
| API | `api/routers/trace.py`, `api/schemas_trace.py` | `GET /api/desk/trace`, `GET /api/desk/trace/{public_id}` |
| Trang | `frontend/src/features/trace/` | Bộ lọc và trang nằm trong URL |
| Điều hướng | `App.tsx`, `Sidebar.tsx`, `lib/breadcrumb.ts`, `features/audit/AuditTable.tsx` | Mã hội thoại ở trang audit dẫn sang trace |
| Test | `backend/tests/integration/api/test_conversation_trace.py`, `frontend/src/test/trace.test.tsx` | |

Danh sách: mới nhất trước; lọc `ticket`, `employee` (khớp người đăng nhập, đã xác minh OTP hoặc tự khai), `conversation`, `blocked`; `limit` 1 đến 100. Số câu lệnh SQL không tăng theo số dòng.

Chi tiết: phân trang theo lượt (`limit` mặc định 20, giao diện dùng 25, tối đa 100). Lượt mở bằng tin của người dùng; "lượt 0" là phần xảy ra trước tin đầu tiên. Phần tổng hợp tính trên cả hội thoại.

## 3. Quyết định trong lúc làm
- **Quyền:** chỉ `it_admin` (SRS §2.2, như trang audit). Đọc trace không ghi audit, theo tiền lệ HO-022 (đọc nhật ký và xuất CSV cũng không ghi). Từ HO-045, mở trace và xuất CSV đều ghi audit.
- **Bị chặn** = `decision` là `denied` hoặc `needs_verification`. `needs_approval` không tính vì yêu cầu đi tiếp tới người duyệt. Ở chế độ shadow lời gọi không bị tính là chặn nhưng giao diện hiện phán quyết của quy tắc.
- **Tài liệu hạn chế (NFR-SEC-05):** đoạn trích, tiêu đề, mục chỉ trả về nếu người xem được đọc tài liệu đó (`allowed_document_ids`); tài liệu không còn tồn tại coi như không được đọc. Khi một lời gọi chạm tài liệu người xem không đọc được: bỏ bản nháp, phần còn thiếu, điểm xếp hạng và mã của các đoạn ẩn (chỉ còn số lượng). Từ sau lời gọi đó, **mọi văn bản do model viết** (câu trả lời, tham số và kết quả tool) bị ẩn vì có thể lặp lại nội dung; tên tool, quyết định, quy tắc, độ trễ vẫn hiện. Đây là lựa chọn thiên về an toàn, chặt hơn ADR-017 mục 11.
- **Lập luận thô và OTP:** service không đọc checkpoint (nơi có `reasoning_content`) và `device_messages` (nơi có OTP, mật khẩu tạm). Tin nhắn đã được lọc bí mật trước khi lưu. Khóa đuôi `_id` và khóa chứa `reasoning` bị bỏ khỏi JSON trả ra.
- **Sự kiện hệ thống** trả đúng `payload_for_agent` (thứ agent được báo), không trả lý do từ chối của người duyệt.
- **Lời gọi không chạy** (hết ngân sách, chờ OTP, lượt bị ngắt) không có dòng `tool_invocations`; hiện từ `messages.tool_calls` với trạng thái "Không thực thi".
- **Lời gọi con của `doc_qa`:** trang lồng theo `parent_invocation_id`, nhưng code agent hiện **chưa ghi** dòng con nào (chỉ có cột trong lược đồ), nên trên dữ liệu thật không có lời gọi lồng; phần lồng mới kiểm bằng dữ liệu test. Đã có dữ liệu từ HO-045.
- Lời gọi LLM và sự kiện được xếp vào lượt theo thời gian (không có khóa ngoại tới tin nhắn). Lượt tiếp tục sau khi nhập OTP không có tin mới của người dùng nên nằm trong lượt trước.

- **Chi phí LLM của `doc_qa`:** `llm_calls` của các bước tách câu hỏi, viết lại, soạn trả lời mang `conversation_id` của lượt tra cứu (`BoundProvider.for_conversation`, mỗi lời gọi một đối tượng mới nên hai hội thoại chạy cùng lúc không lẫn). Dòng ghi **trước** thay đổi này vẫn là NULL nên trace của hội thoại cũ thiếu phần đó; lời gọi không có hội thoại vẫn ghi NULL.

## 4. Cách chạy và kiểm chứng
```
cd backend
HELPDESK_TEST_DB=helpdesk_test_b PYTHONUTF8=1 uv run pytest tests/integration/api/test_conversation_trace.py tests/integration/api/test_audit_log.py tests/integration/api/test_app.py tests/unit/test_code_style.py -q
cd ../frontend
npx vitest run src/test/trace.test.tsx src/test/audit.test.tsx src/test/shell.test.tsx src/test/app.test.tsx src/test/lazy-pages.test.tsx src/test/accessibility.test.tsx src/test/screens.test.tsx src/lib/breadcrumb.test.ts
```
- Kết quả thật: backend `520 passed` (bốn file trên); `ruff format --check`, `ruff check`, `pyright` (0 lỗi), `lint-imports` (3 hợp đồng giữ) sạch. Frontend: `typecheck`, `lint` sạch, `183 passed` (8 file). Chưa chạy lại toàn bộ test.
- Thử làm sai: backend 20 điều kiện, frontend 13 điều kiện, mỗi điều kiện đều có test đỏ (hai điều kiện backend lúc đầu xanh, đã thêm test).
- Test chứng minh OTP không lộ: chạy luồng OTP thật qua API với model giả (gõ mã vào chat và vào ô nhập), rồi kiểm phản hồi trace không chứa mã và không chứa `reasoning_content`.
- Chạy thật trên trình duyệt (CSDL riêng `helpdesk_trace_demo`, dữ liệu mẫu ghi qua service, không gọi LLM): 1366 px nền tối và 375 px nền sáng; lộ hai lỗi test không thấy, đã sửa (lời gọi không chạy đứng sai thứ tự; breadcrumb mang mã hội thoại dài bị cắt ở 375 px).
- Trace của hai hội thoại chạy với LLM thật (2026-12-22): lời gọi `doc_qa` gắn đúng hội thoại, chi phí khớp bảng `llm_calls`.
- **Chưa kiểm chứng:** hội thoại hàng trăm lượt (thời gian phản hồi); nền sáng ở 1366 px và nền tối ở 375 px.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Đọc trace không để lại dấu vết kiểm toán (ai đã xem hội thoại nào).
- Một request đọc toàn bộ dòng của hội thoại rồi mới cắt trang; đủ cho quy mô đồ án.
- Chưa có liên kết từ trang chi tiết ticket sang trace (dùng `/desk/trace?ticket=...`).
- Người dùng có thể tự dán nội dung nhạy cảm vào tin nhắn của mình; tin người dùng không bị ẩn (trừ bí mật đã lọc lúc lưu).
- Màn hình hẹp: thanh điều hướng dưới hiện 4 mục đầu, các mục sau nằm trong nút "Thêm"; mục có badge phải thuộc 4 mục đầu.

## 6. Điểm cần chú ý cho người làm tiếp
- Tool mới trả đoạn tài liệu phải ghi mã đoạn ở `data.citations[].ref`, `data.retrieved[].ref` hoặc `trace.stage_scores`; ghi ở chỗ khác thì bộ ẩn theo quyền không thấy.
- Không thêm đường đọc checkpoint hay `device_messages` vào service này.

## 7. Bước tiếp theo đề xuất
- Ghi dòng `tool_invocations` con trong `doc_qa` nếu muốn thấy từng lần truy xuất (đang đóng băng `agent/`).
- Liên kết từ trang chi tiết ticket.
