# ADR-007: Phê duyệt bất đồng bộ ở tầng dữ liệu, gắn với hash của hành động

## Status
Accepted (chủ dự án xác nhận 2026-12-23) — cập nhật 2026-12-07 (v0.5): lý do loại interrupt viết lại theo ADR-016; thông báo kết quả vào hội thoại qua outbox (ADR-017); `action_params` bắt buộc có người thụ hưởng

## Date
2026-12-06

## Context
Cấp quyền nhạy cảm và phần mềm "cần duyệt" phải có người duyệt. Người duyệt có thể duyệt sau vài giờ; agent không thể giữ hội thoại chờ. Rủi ro: phê duyệt cho hành động A bị dùng để thực hiện hành động B.

## Decision
- Tool trả `needs_approval`; service tạo `approval_requests` chứa `action_type`, `action_params` chuẩn hóa và `action_hash` (SHA-256).
- Người duyệt duyệt trên cổng (kênh `portal`). Khi duyệt, service (kênh `system`) kiểm tra lại các quy tắc liệt kê trong BR-09 (BR-08, BR-10, BR-13) trên trạng thái **hiện tại**, so khớp hash, thực thi, ghi audit, cập nhật ticket, gửi thông báo.
- `action_params` chuẩn hóa theo `action_type` và **luôn chứa người thụ hưởng**; `action_hash` ràng buộc phê duyệt với đúng hành động + người thụ hưởng (không phải chữ ký chống sửa đổi — chống sửa đổi dựa vào quyền CSDL).
- Kết quả phê duyệt báo vào hội thoại của người yêu cầu qua outbox `conversation_events` (ADR-017).
- Hết hạn 7 ngày (P2).

## Alternatives Considered
### LangGraph interrupt + checkpointer
- Rejected (lý do cập nhật v0.5, hệ thống nay đã dùng LangGraph — ADR-016): người duyệt là **người khác** và có thể duyệt sau nhiều ngày; giữ một thread chờ interrupt suốt thời gian đó gắn vòng đời phê duyệt với vòng đời hội thoại, và phê duyệt còn đến từ cổng (không có hội thoại). Phê duyệt là dữ liệu nghiệp vụ, không phải trạng thái tạm của agent.
### Agent tự thực thi khi người dùng quay lại báo "đã được duyệt"
- Rejected: dễ bị lừa ("sếp duyệt rồi") — đúng kịch bản ADV-07.

## Consequences
- Agent không cần trạng thái dài hạn; thông báo kết quả ở lượt chat kế tiếp và qua SSE của hội thoại.
- Kịch bản đánh giá cần bước `post_conversation_actions` để mô phỏng người duyệt.
- Mẫu "approval gắn với hành động cụ thể" phù hợp hướng Guarded Commits/MiniScope trong văn liệu (đã đọc abstract).
