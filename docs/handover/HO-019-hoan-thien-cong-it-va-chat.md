# HO-019 — Hoàn thiện cổng IT và chat (FR-TKT-05, FR-CHAT-04)

> Ngày: 2026-12-20 · Nhánh `feat/ui-desk-completion` · Mốc ROADMAP: M3 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
Làm nốt các việc giao diện còn nợ ở HO-012 đến HO-015: giao việc cho nhân viên IT, xác nhận trước khi đóng, toast cổng IT, một kiểu trường nhập, bảng hàng đợi vừa khung, phân trang lịch sử chat, bỏ N+1 ở danh sách phê duyệt.
- Truy vết: FR-TKT-05, FR-CHAT-04, SEC-03, UI_DESIGN §7.2, §7.3.

## 2. Đã làm
| Thành phần | File | Ghi chú |
|---|---|---|
| Giao việc | `services/ticket_portal.py` (`assign_ticket`, `list_staff`), `api/routers/desk.py`, `features/desk/AssignForm.tsx`, `assignRules.ts` | `GET /desk/staff`, `POST /desk/tickets/{number}/assign`. Hành động `ticket.assign` thuộc SEC-03, có audit |
| Trạng thái chuyển được | `ticket_portal.next_statuses`, `DeskTicketOut.next_statuses`, `features/desk/DeskActions.tsx` | Form chỉ đưa ra trạng thái máy chủ chấp nhận |
| Xác nhận, toast | `DeskActions.tsx`, `DeskTicketPage.tsx` | Hỏi trước khi đóng hoặc hủy; mỗi thao tác một toast, lỗi vẫn hiện cạnh form |
| Phân trang chat | `services/conversations.py` (`shown_messages`), `features/chat/history.ts`, `ConversationView.tsx`, `useChatTurn.ts` | `GET /conversations/{id}/messages` trả `{items, has_more}`, tham số `limit`, `before_seq` |
| N+1 phê duyệt | `services/approval_actions/` (`describe_many`, `describe_approvals`) | Một truy vấn cho mỗi loại hành động |
| Trường nhập | `components/ui/form-field.tsx` | Bỏ `Field` trong `Shared.tsx`; thêm `help` |
| Bảng hàng đợi | `features/desk/DeskQueuePage.tsx` | Cắt tên và danh mục, tên đủ ở tooltip |

## 3. Quyết định
- **Ai giao được việc:** ticket chưa ai nhận hoặc của chính mình thì mọi nhân viên IT giao được; ticket của đồng nghiệp thì chỉ `it_admin`. Khớp với quy tắc nhận ticket có từ trước.
- Người nhận không hợp lệ (sai mã, không thuộc IT, đã nghỉ, tài khoản khóa) nhận cùng một thông báo. Người yêu cầu không thấy ai được giao.
- Nhận và giao dùng chung sự kiện `assigned`, nên lịch sử ghi "Người xử lý mới: …" cho cả hai.
- Chat so `seq`, không đếm tin: lịch sử chỉ tải một phần nên phép đếm cũ có thể gửi trùng tin.
- Không dùng `fetchNextPage` và không tải lại cả chuỗi trang: cách đầu có thể ghi đè tin vừa đến, cách sau làm rơi tin cũ. Thay bằng `appendOlderPage` và `mergeNewestPage`, đều là hàm thuần.
- **Phá tương thích:** dạng trả về của `GET /conversations/{id}/messages` đổi từ mảng sang trang.

## 4. Kiểm chứng
| Việc | Kết quả |
|---|---|
| Backend: `pytest` toàn bộ | 2670 đạt, 1 bỏ qua (symlink trên Windows). Sau đó thêm `next_statuses` và chỉ chạy lại phần liên quan; lượt đủ trên bản cuối là CI |
| `ruff`, `pyright`, `lint-imports`; `npm test`, typecheck, lint, build | 901 test giao diện đạt; sạch |
| Thử làm sai code lúc review | 28 lần, lần nào test cũng đỏ |
| Chạy thật, 1366 px nền tối | Bảng không cuộn ngang, kể cả khi mọi tên, danh mục và trạng thái đều dài nhất; giao việc bằng `it_agent` và `it_admin`; chat 120 tin tải hết, chỗ đọc lệch 0 px |
| Chạy thật, 375 px nền sáng | Gửi tin với LLM thật trong chat 122 tin: hiện một lần, tin cũ không mất; đóng ticket qua hộp thoại, có toast; trang không tràn |

Lỗi tìm được lúc review và chạy thật, đã sửa và có test:
- `before_seq` quá lớn, mã nhân viên hoặc tên đăng nhập có ký tự NUL: máy chủ trả 500 (lỗi ở đăng nhập có từ trước).
- Hai lượt làm mới chat về sai thứ tự: bản cũ xóa mất tin vừa hiện.
- Cuộn trong lúc chờ tin cũ: màn hình bị kéo về chỗ lúc bấm nút. Focus bàn phím rơi về đầu trang sau khi tải.
- Form mời chọn trạng thái không chuyển được rồi báo lỗi bằng mã nội bộ; nút "Nhận ticket này" hiện cả khi đã có người giữ (cả hai có từ trước).

## 5. Hạn chế
- Hàng đợi ở 375 px vẫn cuộn ngang trong khung; cổng IT ưu tiên desktop.
- Ticket mới phải phân loại trước khi hủy, vì giao diện chưa có nút hủy ở trạng thái `new`.
- Chưa có cảnh báo rời trang khi form còn dữ liệu. Chưa thử với trình đọc màn hình thật.

## 6. Điểm cần chú ý
- Thêm trạng thái hoặc đường chuyển mới: sửa `TRANSITIONS`, `next_statuses` tự theo; test so hai bên cho từng trạng thái.
- Trường chữ mới nhận từ client và đưa vào truy vấn cần `NO_CONTROL_CHARACTERS`; số nguyên cần chặn trên theo kiểu cột.
