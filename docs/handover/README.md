# Tài liệu bàn giao theo tính năng

Mỗi khi hoàn thành một tính năng, coding agent (hoặc người) viết một bản bàn giao theo [mẫu](_TEMPLATE.md) — xem "Định nghĩa xong" trong `CLAUDE.md` của repo. Mục đích: phiên làm việc sau (hoặc người khác) tiếp tục được mà không phải đọc lại toàn bộ lịch sử, và báo cáo đồ án có bằng chứng về những gì đã làm và đã kiểm chứng.

Quy ước:
- Tên file `HO-<số 3 chữ số>-<tên-ngắn>.md`, đánh số tăng dần, không sửa số cũ.
- Bản bàn giao là ảnh chụp tại thời điểm xong; khi tính năng được sửa lớn về sau, viết bản mới và ghi "thay thế HO-xxx" thay vì viết đè.
- Repo public: không ghi thông tin cá nhân, khóa API, nội dung khảo sát.

| Mã | Tính năng | Ngày | Mốc | Trạng thái |
|---|---|---|---|---|
| [HO-001](HO-001-nen-csdl-seed.md) | Nền CSDL, dữ liệu mẫu, lệnh quản trị | 2026-12-13 | M1 | Xong |
| [HO-002](HO-002-rule-checker-tool-gateway.md) | Rule Checker và Tool Gateway | 2026-12-13 | M1 | Xong một phần |
| [HO-003](HO-003-llm-provider-spike-graph.md) | Lớp gọi LLM và spike LangGraph, DeepSeek | 2026-12-13 | M1 | Xong |
| [HO-004](HO-004-services-agent-graph.md) | Nghiệp vụ lõi và graph hội thoại | 2026-12-14 | M2 | Chạy được, chưa review xong |
