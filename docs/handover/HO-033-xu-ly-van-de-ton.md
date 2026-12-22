# HO-033 — Xử lý vấn đề tồn ở backend: yêu cầu danh mục khi tự giải quyết, ticket trùng, quét phê duyệt, kiểm tên model

> Ngày: 2026-12-22 · Nhánh: `fix/open-issues` (chưa commit) · Mốc ROADMAP: M6 · Trạng thái: **Xong**, chưa gọi LLM thật

## 1. Mục tiêu và truy vết
- Người yêu cầu biết món nào bị hủy khi ticket tự giải quyết, và mở lại thì yêu cầu quay về hàng đợi.
- Người có ticket trùng biết ticket gốc đã kết thúc ra sao.
- Yêu cầu phê duyệt quá hạn hoặc mất người duyệt không còn kẹt chờ.
- Cảnh báo sớm khi `LLM_MODEL` sai.
- Truy vết: FR-TKT-08, SRS A7, BR-10, FR-TKT-09, FR-APR-04 (P2), BR-07, BR-08, BR-09, ADR-004 mục 4.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Thông báo món bị hủy | `services/ticket_lifecycle.py` (`_resolve_one`, `CANCELLED_ITEM_NOTE`) | Câu nối vào `public_note`; không có món thì giữ nguyên |
| Lý do hệ thống vào hội thoại | `services/tickets.py` (`change_status`) | Sự kiện `ticket_status_changed` có thêm `note` khi có `public_note` |
| Khôi phục khi mở lại | `services/catalog.py` (`restore_after_reopen`), `services/catalog_state.py` | Sự kiện tự giải quyết ghi `cancelled_catalog_request_id`; gọi từ `reopen_ticket` và cổng IT (`resolved` về `triaged`) |
| Thông báo ticket trùng | `services/tickets.py` (`_notify_duplicates`) | Gắn ở `change_status` nên mọi đường kết thúc ticket đều đi qua |
| Quét phê duyệt | `services/approvals.py` (`sweep_requests`), `approval_actions/` (`route`) | Chạy trong `apply_ticket_lifecycle`: lúc API khởi động và `helpdesk-admin close-resolved-tickets` |
| Kiểm tên model | `agent/llm/model_check.py`, `api/app.py` | Chỉ khi có khóa; timeout 5 giây; chỉ cảnh báo |
| Hành động chính sách | `policy/context.py` | `approval.sweep`, `approval.expire`, `approval.reassign`; chưa có rule |

### Phần giao diện
| Vấn đề | File chính | Ghi chú |
|---|---|---|
| Thẻ thông báo hiển thị `note` | `features/chat/events.ts`, `Notices.tsx` | Trạng thái không đổi (thông báo ticket trùng) thì hiện "Cập nhật về" ticket thay vì "chuyển sang" |
| VD-010 đổi mật khẩu | `features/chat/ChatPage.tsx` | Người đang bị buộc đổi mật khẩu mở `/chat` được đưa tới trang đổi mật khẩu |
| VD-011 liên kết số ticket | `lib/ticketLinks.ts`, `SafeMarkdown.tsx`, `Bubble.tsx` | Số `INC`/`REQ`/`INQ` trong câu trả lời thành liên kết khi đã đăng nhập; không đụng khối mã |
| VD-012 tải lại khi hỏng chunk | `components/ErrorBoundary.tsx` | Nút **Thử lại** tải lại cả trang khi lỗi là không tải được module |
| VD-032 ai đọc tin nhắn | `features/chat/ConversationView.tsx` | Dòng cố định dưới ô nhập |
| Cảnh báo rời trang | `lib/useUnsavedWarning.ts`, form phê duyệt và cổng IT | Chỉ khi đóng hoặc tải lại tab; **chưa chặn** điều hướng trong ứng dụng (cần data router) |
| Nhãn tiếng Việt cho mã lý do | `lib/format.ts`, `lib/timeline.ts` | Mã chưa có nhãn không hiện nguyên văn |

Test: `frontend/src/test/open-issues.test.tsx`.

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- **Khôi phục có điều kiện.** Không khôi phục khi người đó đã có yêu cầu khác đang mở cho cùng món, hoặc guard BR-10 (món bị cấm, giới hạn thiết bị) không còn cho phép. Ticket vẫn mở lại; yêu cầu giữ `cancelled`; IT thấy ghi chú `comment`, audit ghi lại.
- **Chỉ khôi phục yêu cầu do chính lần giải quyết gần nhất hủy**, nhận biết bằng khóa trong payload sự kiện (không đổi lược đồ). Ticket tự giải quyết **trước** thay đổi này không có khóa nên không được khôi phục.
- **Thông báo ticket trùng:** ticket con giữ `cancelled`. Mỗi ticket con nhận tối đa một thông báo cho mỗi loại kết cục: `resolved`, và `cancelled` hoặc `rejected`. Đóng (`closed`) và giải quyết lại không báo thêm. Hủy sau khi đã báo giải quyết thì báo thêm một lần.
- Thông báo đó là sự kiện ticket loại `linked` (người yêu cầu chỉ đọc những `linked` có `public_note`), tác nhân ghi là hệ thống, và `conversation_events` loại `ticket_status_changed` với `from_status` = `to_status` = `cancelled` kèm `note`. Không thêm `kind` mới vì cột có ràng buộc CHECK.
- **Hết hạn** dùng lại `_expire_if_outdated`; đường này nay báo người yêu cầu cả khi chính họ xin lại (trước đây im lặng). Rút yêu cầu vẫn im lặng ở đường cũ.
- **Người duyệt mới** lấy từ đúng rule định tuyến (BR-07 hoặc BR-10, trong đó gọi `select_approver`) trên trạng thái hiện tại. Rule trả lời khác "cần duyệt" (người yêu cầu nghỉ việc, chính sách đã đổi) hoặc không còn ai hợp lệ thì giữ nguyên và cảnh báo (`unrouted`); yêu cầu sẽ hết hạn sau 7 ngày. `action_hash` không chứa người duyệt.
- Người duyệt mới không được đẩy thông báo: hệ thống không có cơ chế đó, họ thấy ở danh sách và số chờ duyệt.
- Quét phê duyệt đi cùng tác vụ tự đóng ticket thay vì lệnh riêng. Lệnh thoát mã 1 khi có `skipped` hoặc `unrouted`.

## 4. Cách chạy và kiểm chứng
```
cd backend
uv run ruff format --check . ../scripts; uv run ruff check . ../scripts; uv run pyright; uv run lint-imports
HELPDESK_TEST_DB=helpdesk_test_c uv run pytest -q tests/unit tests/integration/services tests/integration/api tests/integration/gateway tests/integration/graph
```
- Test mới: `test_auto_resolved_catalog.py`, `test_duplicate_notices.py`, `test_approval_sweep.py`, `unit/llm/test_model_check.py`, thêm vào `test_startup_closing.py`. Thử làm sai từng điều kiện mới, test đỏ.
- Phần chưa kiểm chứng: LLM thật (trợ lý đọc `note` thế nào), `list_models` với endpoint DeepSeek thật, thẻ `note` trong chat trên trình duyệt, chạy song song tác vụ quét với người duyệt đang quyết định (chỉ dựa vào khóa hàng).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Lịch sử ticket ghi "Gửi yêu cầu phê duyệt" cho lần đổi người duyệt và "Liên kết với ticket khác" cho thông báo ticket trùng, kèm ghi chú giải thích.
- Tác vụ chỉ chạy lúc khởi động và theo lệnh.

## 6. Điểm cần chú ý cho người làm tiếp
- Thêm loại phê duyệt phải cài `route` trong `approval_actions`.
- `catalog_state` cho phép `cancelled` về `queued` chỉ để phục vụ khôi phục khi mở lại.

## 7. Bước tiếp theo đề xuất
- Cân nhắc hạn mức riêng cho bản ghi tự khắc phục của người ẩn danh (VD-020).
