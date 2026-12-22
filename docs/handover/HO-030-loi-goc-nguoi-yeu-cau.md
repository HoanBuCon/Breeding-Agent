# HO-030 — Hiện lời gốc của người yêu cầu

> Ngày: 2026-12-22 · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Người duyệt và IT trước đây chỉ đọc lý do, mô tả do agent ghi lại, có thể khác lời người dùng. Nay tin nhắn gốc hiện ngay phía trên.
- Truy vết: FR-APR-02, FR-AGT-12, FR-TKT-05, AGENT_AND_POLICY §9.

## 2. Đã làm
| Thành phần | File | Ghi chú |
|---|---|---|
| Truy vấn | `services/trace.py` (`requester_messages`) | Chọn tin nhắn dẫn tới ticket |
| API | `services/approvals.py`, `services/ticket_portal.py`, `api/schemas.py` | Trường `requester_messages` ở chi tiết phê duyệt và chi tiết ticket của IT; trang ticket của người yêu cầu không có |
| Giao diện | `components/Shared.tsx` (`RequesterMessages`), `ApprovalPage.tsx`, `DeskTicketPage.tsx` | Văn bản thuần; không có tin nhắn thì không hiện khung |
| Nhãn | `lib/format.ts` | Tác động `org` ghi "Cả phòng, nhiều người" thay cho "Cả tổ chức", khớp ma trận ưu tiên của SRS |

## 3. Quyết định trong lúc làm
- Chỉ hiện tin của người dùng, từ sau ticket trước đó trong cùng hội thoại tới lúc tạo ticket (hoặc yêu cầu phê duyệt), tối đa 20 tin gần nhất. Người duyệt không đọc được các yêu cầu khác của người đó. Hai ticket tạo từ cùng một tin nhắn thì cùng hiện tin đó.
- Mật khẩu và OTP đã bị bộ lọc che từ lúc lưu tin nhắn, nên "nguyên văn" trừ phần bị che.
- Không đổi lược đồ CSDL.

## 4. Kiểm chứng
- Test API trên bản có thay đổi: 388 passed, 1 failed (test mới viết sai dữ liệu, đã sửa); file test mới: 7 passed. Test giao diện: 950 passed, 1 failed (danh sách tiêu đề đã đổi, đã sửa); 5 file liên quan chạy lại: 160 passed. Cả bộ trên bản cuối do CI chạy.
- Thử làm sai 9 điều kiện: 8 đỏ ngay, 1 điều kiện phải thêm test rồi mới đỏ.
- LLM thật, 2026-12-22: xin quyền thư mục Kế toán; agent ghi "Cần xem…", trang phê duyệt hiện đúng "Em cần xem…". Đã xem trang phê duyệt ở 1366 px và trang ticket IT ở 375 px.

## 5. Hạn chế
- Người dùng nêu lý do trước khi mở một ticket khác trong cùng hội thoại thì tin đó không hiện ở ticket sau.
- Agent dùng lại ticket đang mở của cùng dịch vụ thì tin nhắn sau lúc tạo ticket không hiện.
- Khung chat chưa báo cho người dùng rằng IT và người duyệt đọc được tin nhắn; mới ghi ở USER_GUIDE.

## 6. Điểm cần chú ý
- Mốc chọn tin nhắn là `created_at` theo đồng hồ của ứng dụng; đừng đổi sang giờ của CSDL ở một phía.
