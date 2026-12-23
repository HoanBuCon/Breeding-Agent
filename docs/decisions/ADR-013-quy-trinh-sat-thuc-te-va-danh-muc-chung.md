# ADR-013: Quy trình nghiệp vụ sát thực tế bằng dữ liệu và tài liệu, không bằng thêm module

## Status
Accepted (chủ dự án xác nhận 2026-12-23)

Cập nhật: SV-11 (cùng SV-05, SV-09, SV-10) đã làm trên cổng web (HO-031); tool `submit_jml_request` của agent chưa làm.

## Date
2026-12-06

## Context
- Câu hỏi phản biện: phòng ban và quy trình trong URD v0.2 có sát thực tế hay chỉ là demo?
- Đánh giá: danh mục dịch vụ v0.2 (mật khẩu, mở khóa, cấp quyền, phần mềm, JML, sự cố, hỏi đáp) đúng phần việc L1 của service desk thật. Điểm yếu nằm ở chỗ: quy trình chưa có bảng phân vai, thiếu yêu cầu thiết bị (rất phổ biến), vòng đời ticket chưa có tạm dừng SLA/tự đóng/mở lại, phòng IT 5/55 người là dư so với SME (các nguồn tham khảo về tỉ lệ nhân sự IT rất phân tán và chủ yếu là nguồn thứ cấp — chỉ dùng làm định hướng).
- Ràng buộc: không làm phình dự án.

## Decision
1. URD §3.6: bảng RACI + luồng tổng quát cho từng dịch vụ.
2. Gộp phần mềm và thiết bị thành **một danh mục** (`catalog_items.kind`), một service, một quy tắc BR-10; hộp thư chung mô hình là **tài nguyên** (`resources.type = shared_mailbox`) đi qua SV-03/04 sẵn có.
3. Phân loại ticket 2 cấp (SRS §3.2.1) quyết định hàng đợi; vòng đời có tạm dừng SLA khi chờ (FR-TKT-07), tự đóng sau 3 ngày và mở lại (FR-TKT-08).
4. Phòng IT 3 người (1 `it_admin`, 2 `it_agent`).
5. Bù thời gian: SV-11 (offboarding) xuống P2.
6. Kiểm chứng ngoài (khuyến khích): xin góp ý của người làm IT tại doanh nghiệp về bảng RACI; nếu không làm được, ghi là hạn chế.

## Alternatives Considered
### Thêm module CMDB / quản lý tài sản / change management
- Rejected: phình phạm vi, không phục vụ câu hỏi nghiên cứu về agent.
### Giữ bảng phần mềm riêng và thêm bảng thiết bị riêng
- Cons: hai service, hai bộ quy tắc gần như giống hệt.
- Rejected.
### Giữ SV-11 ở P1
- Cons: không còn thời gian cho tài liệu nội bộ; JML chỉ một nhánh (không có onboarding/mover) không tạo được câu chuyện trọn vẹn.
- Rejected.

## Consequences
- ERD: `catalog_items`/`catalog_requests` thay `software_*`; `tickets` thêm `subcategory`, `sla_paused_since`, `sla_paused_seconds`, `reopen_count`.
- Tool `search_catalog`, `request_catalog_item`, `reopen_my_ticket`; `submit_jml_request` xuống P2.
- Độ "sát thực tế" vẫn là thiết kế của sinh viên dựa trên thông lệ ITIL/ITSM mã nguồn mở — ghi rõ trong báo cáo, không tuyên bố là khảo sát doanh nghiệp.
