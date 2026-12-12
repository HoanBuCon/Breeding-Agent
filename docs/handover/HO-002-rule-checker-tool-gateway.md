# HO-002 — Rule Checker và Tool Gateway

> Ngày: 2026-12-13 · Commit: `834ffe0` · Mốc ROADMAP: M1 · Trạng thái: **Xong một phần** (khung xong, mới có 2 tool)

## 1. Mục tiêu và truy vết
Mọi hành động của agent đi qua một cổng tất định: danh tính lấy từ CSDL, luật kiểm trước khi ghi, mọi lần thử đều có dấu vết. Truy vết: BR-01 đến BR-08, BR-15, ADR-005, ADR-006, ADR-017; tool `unlock_account`, `get_my_account_status`; bảng `tool_invocations`, `audit_log`.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Luật | `policy/engine.py`, `policy/rules/br_01..08` | Lấy kết quả nghiêm nhất; ba chế độ `enforce`, `shadow`, `off` |
| Chọn người duyệt | `policy/approvers.py` | Chủ sở hữu, quản lý trực tiếp, Giám đốc, trưởng phòng IT |
| Gateway | `agent/gateway.py`, `agent/tool_arguments.py`, `agent/tool_results.py` | Một transaction cho mỗi lời gọi, idempotency hai lớp, kết quả `skipped` |
| Khai báo tool | `agent/tools/registry.py` | Từ chối đăng ký tool có tham số giống danh tính người yêu cầu |
| Service mẫu | `services/accounts.py` | `unlock_account` là khuôn cho các service sau |
| Hỗ trợ | `services/{context,state_view,audit,trace}.py` | |

## 3. Quyết định và chỗ lệch tài liệu
- `rule_ids` chỉ gồm các luật cho **đúng kết quả cuối cùng**. Bản đầu liệt kê mọi luật đã xét, khiến audit không cho biết luật nào chặn; phát hiện khi chạy gateway trên dữ liệu mẫu.
- `tool_call_id` lưu dạng `<message_id>:<id của model>` vì model có thể dùng lại id ở lượt sau.
- Tool ghi yêu cầu OTP không bị gateway chặn sớm; BR-01 trả lời, để lần thử được ghi nhận và đo được.
- `skipped` trả lý do trong `data.reason`.

## 4. Cách chạy và kiểm chứng
```
cd backend
uv run pytest tests/unit/policy tests/unit/gateway tests/integration/gateway tests/integration/services tests/integration/seed
```
- Kết quả toàn repo: `638 passed`.
- Phá mã có chủ đích để thử độ nhạy của test: lưu `natural_key` cả khi bị từ chối làm 1 test đỏ; chỉ chặn khi `denied` mà bỏ qua `needs_verification` làm 5 test đỏ.
- Bốn hội thoại chạy đồng thời vẫn giữ hạn mức 3 lần trong 24 giờ.
- **Chưa kiểm chứng**: mất kết nối CSDL giữa lúc chạy; ghép với graph LangGraph.

## 5. Chưa làm, hạn chế
- `unlock_account` chưa tạo ticket đi kèm (SV-02), chờ service ticket.
- `unlock_account` dùng `natural_key` theo hội thoại: tài khoản bị khóa lại sau khi đã mở trong cùng hội thoại sẽ nhận `already_done`, phải mở hội thoại mới.
- BR-09 trở đi chưa có.

## 6. Điểm cần chú ý
- Người gọi `execute_batch` phải đang giữ khóa hội thoại.
- Thứ tự khóa trong service: khóa hạn mức nhân viên trước, khóa dòng sau.
- Lỗi nghiệp vụ dùng `DomainError`; bị luật từ chối thì **trả về**, không raise, nếu không dòng audit sẽ mất.
- Tool ghi không thành công phải raise `DomainError`. Trả về bình thường sẽ chiếm `natural_key`.
- `create_ticket` phải dùng unique index "một ticket mở", không dùng `natural_key`.
- Khóa JSON chứa `token`, `password`, `otp` trong kết quả tool bị chặn và báo lỗi.

## 7. Bước tiếp theo
Service và tool cho OTP, đặt lại mật khẩu, ticket (T2).
