# ADR-007: Phê duyệt bất đồng bộ ở tầng dữ liệu, gắn với hash của hành động

## Status
Proposed

## Date
2026-12-06

## Context
Cấp quyền nhạy cảm và phần mềm "cần duyệt" phải có người duyệt. Người duyệt có thể duyệt sau vài giờ; agent không thể giữ hội thoại chờ. Rủi ro: phê duyệt cho hành động A bị dùng để thực hiện hành động B.

## Decision
- Tool trả `needs_approval`; service tạo `approval_requests` chứa `action_type`, `action_params` chuẩn hóa và `action_hash` (SHA-256).
- Người duyệt duyệt trên cổng (kênh `portal`). Khi duyệt, service (kênh `system`) kiểm tra lại toàn bộ quy tắc trên trạng thái **hiện tại**, so khớp hash, thực thi, ghi audit, cập nhật ticket, gửi thông báo.
- Hết hạn 7 ngày (P2).

## Alternatives Considered
### LangGraph interrupt + checkpointer
- Rejected: buộc dùng framework (ADR-003), phức tạp hơn nhu cầu.
### Agent tự thực thi khi người dùng quay lại báo "đã được duyệt"
- Rejected: dễ bị lừa ("sếp duyệt rồi") — đúng kịch bản ADV-07.

## Consequences
- Agent không cần trạng thái dài hạn.
- Kịch bản đánh giá cần bước `post_conversation_actions` để mô phỏng người duyệt.
- Mẫu "approval gắn với hành động cụ thể" phù hợp hướng Guarded Commits/MiniScope trong văn liệu (đã đọc abstract).
