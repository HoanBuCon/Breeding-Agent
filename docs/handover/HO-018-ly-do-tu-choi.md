# HO-018 — Người yêu cầu thấy lý do từ chối phê duyệt (FR-APR-02, FR-APR-03)

> Ngày: 2026-12-19 · Nhánh `feat/rejection-reason` · Mốc ROADMAP: M3 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
Từ chối đã bắt buộc ghi lý do, nhưng người yêu cầu chỉ biết "bị từ chối". Nay họ đọc được lý do ở thẻ kết quả trong hội thoại và ở lịch sử ticket. Lý do là lời tự do của người khác, nên không đi vào ngữ cảnh của agent.
- Truy vết: FR-APR-02, FR-APR-03, FR-CHAT-05, ADR-017 mục 9, UI_DESIGN §7.3, §7.7.

## 2. Đã làm
| Thành phần | File | Ghi chú |
|---|---|---|
| Ghi lý do | `services/approvals.py` | Khóa `rejection_reason` trong sự kiện ticket và `conversation_events`; khác `reason` (lý do máy của `execution_failed`) |
| Giấu với agent | `services/events.py` (`payload_for_agent`), `agent/nodes/prepare.py` | Loại khóa ẩn, thêm câu cố định để agent chỉ chỗ xem; áp cho cả message gửi LLM và bản chép trong `messages` |
| Quyền xem | `services/ticket_portal.py` | Người yêu cầu đọc được `rejection_reason`; nhân viên IT thấy như trước |
| API | `api/schemas.py`, `frontend/openapi.json` | `ApprovalDecidedEvent.rejection_reason` |
| Thẻ và lịch sử | `features/chat/events.ts`, `Notices.tsx`, `lib/timeline.ts`, `components/Shared.tsx` | Nguyên văn, giữ xuống dòng, ngắt từ dài |
| Form của người duyệt | `features/approvals/ApprovalPage.tsx` | Báo trước ai đọc được; giới hạn ô nhập sửa từ 1000 còn 500 ký tự cho khớp service |

## 3. Quyết định
- **Ghi chú khi duyệt không gửi đi.** Form nói rõ điều này.
- **Agent không đọc lý do.** Đây là đường chèn chỉ thị gián tiếp từ người duyệt, và agent không cần nội dung để trả lời. Đổi lại, hỏi agent "vì sao bị từ chối" thì chỉ nhận được chỗ xem.
- Thêm trường tự do khác vào sự kiện thì phải thêm khóa vào `AGENT_HIDDEN_PAYLOAD_KEYS`; danh sách này chặn theo tên, khóa mới không tự được giấu.

## 4. Kiểm chứng
| Việc | Kết quả |
|---|---|
| Backend: `pytest` toàn bộ; `ruff`, `pyright`, `lint-imports` | 2609 đạt, 1 bỏ qua (symlink trên Windows); sạch |
| Frontend: `npm test`, typecheck, lint, build | 829 đạt; sạch |
| Thử làm sai code | 15 lần (6 backend, 9 giao diện), lần nào test cũng đỏ |
| Chạy thật, LLM thật, 375 px, sáng và tối | Xin quyền → từ chối với lý do nhiều dòng, có đường dẫn dài và câu chèn chỉ thị → lý do hiện ở thẻ và trang ticket, trang không tràn. Hỏi "vì sao bị từ chối": agent chỉ chỗ xem, không bịa; message lưu trong CSDL không có lý do |

Chạy thật lộ một lỗi có sẵn: lịch sử ghi người từ chối là "Người yêu cầu", vì server lưu cả hai là `employee`. Đã sửa thành "Người duyệt" ở `lib/timeline.ts`.

## 5. Hạn chế
- Yêu cầu bị từ chối trước bản này không hiện lý do, vì sự kiện cũ không có trường đó. Không bổ sung ngược: khi viết, người duyệt chưa được báo là người yêu cầu sẽ đọc.
- Thẻ trong chat chỉ hiện khi đang mở hội thoại hoặc khi sự kiện chưa được agent báo; về sau xem ở trang ticket.
