# HO-029 — Giữ mã OTP khi người dùng nhắn tin

> Ngày: 2026-12-22 · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Trước đây, nhắn tin trong lúc chờ nhập mã làm ô nhập đóng lại dù mã vẫn còn hạn. Agent gửi mã mới, vài lần là chạm giới hạn BR-02. Lỗi lộ ra ở tập test (SV01-a-02, SV01-d-04).
- Truy vết: SV-01, SV-02, FR-CHAT-02, FR-ID-01, FR-ID-02, BR-02, UC-01.

## 2. Đã làm
| Thành phần | File | Ghi chú |
|---|---|---|
| Runtime | `agent/runtime.py` | Mã còn hạn thì câu trả lời kèm `ui_action=otp_input`; nhập mã sau khi đã nhắn tin mở một lượt mới bằng sự kiện hệ thống |
| Node chờ OTP | `agent/nodes/await_otp.py` | Trạng thái `message_instead` thay `cancelled_by_user`: báo agent mã còn hiệu lực, không gửi mã mới |
| Dịch vụ danh tính | `services/identity.py` | Nguồn bị chặn vì sai quá 5 lần thì thử thách bị đóng |
| API | `api/routers/conversations.py` | Sự kiện trả lời của nút gặp kỹ thuật viên kèm `ui_action`, trước đó làm giao diện đóng ô nhập |

Giao diện không phải sửa: ô nhập hiện theo `ui_action` và `awaiting_otp`.

## 3. Quyết định trong lúc làm
- Giới hạn BR-02 giữ nguyên: 5 phút, 3 lần sai mỗi mã, hạn mức theo hội thoại, nguồn và nhân viên.
- Mọi kết quả cuối đều đóng thử thách. Nhờ vậy một mã mở tối đa một lượt agent; nếu không đóng khi nguồn bị chặn, mỗi lần nhập tiếp sẽ tốn một lượt gọi LLM.
- Không cấm bằng code việc agent gọi `start_identity_verification` khi mã cũ còn hạn, vì người dùng có thể thật sự cần mã mới. Việc này chỉ dựa vào lời dặn, và vẫn bị BR-02 giới hạn.

## 4. Kiểm chứng
- Bộ test backend: 1793 passed, 1 skipped (unit); 566 + 947 passed (tích hợp, hai nhóm). Sau đó sửa thêm sự kiện của nút gặp kỹ thuật viên và chạy lại ba file test API liên quan: 147 passed; cả bộ trên bản cuối do CI chạy.
- Thử làm sai 6 điều kiện, mỗi lần đều có test đỏ; test của nút gặp kỹ thuật viên đỏ trước khi sửa.
- LLM thật, 2026-12-22: SV01-a-01 với người mô phỏng được dặn nhắn hai tin trước khi nhập mã, 3/3 lượt đạt, mỗi lượt chỉ gửi một mã. 8 kịch bản `dev` của SV-01 và SV-02, mỗi kịch bản một lượt: 8/8 đạt.
- Trình duyệt, LLM thật: nhắn tin, bấm gặp kỹ thuật viên và tải lại trang khi đang chờ mã, ô nhập vẫn mở; nhập mã đầu tiên thì mật khẩu được đặt lại.
- Tập test không chạy lại, nên chưa có số đo cho thấy điểm tập test tăng.

## 5. Hạn chế
- Ô nhập không tự biến mất đúng lúc mã hết hạn; nhập mã khi đó thì agent báo mã đã hết hạn.

## 6. Điểm cần chú ý
- Có hai đường đưa kết quả xác minh tới agent: `Command(resume=...)` khi thread đang ở `interrupt`, và một lượt mới khi không. Thêm trạng thái kết quả mới thì phải đóng thử thách ở `verify_otp`.
