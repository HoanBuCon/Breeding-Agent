# ADR-023: Phạm vi môi trường đã kiểm và phần chấp nhận chưa kiểm

## Status
Accepted. Chủ dự án quyết ngày 2026-12-24.

## Date
2026-12-24

## Context
Dự án chỉ có một máy Windows 11 để phát triển và thử. Không có máy Linux thật, không có thiết bị cảm ứng, chỉ thử trên trình duyệt nhân Chromium. Nếu không ghi rõ, người đọc dễ hiểu nhầm là hệ thống đã được kiểm trên mọi môi trường.

## Decision
1. Môi trường được kiểm: Windows 11 với Docker Desktop, trình duyệt Edge và Chromium ở bề ngang 1366 px và 375 px (giả lập kích thước, dùng chuột). CI chạy test và build trên Linux, nhưng không mở giao diện.
2. Chấp nhận chưa kiểm, không coi là điều kiện hoàn thành:
   - `make db-up`, `make demo` và giao diện trên máy Linux thật; macOS;
   - Firefox, Safari;
   - thiết bị cảm ứng thật, trình đọc màn hình.
3. Code vẫn viết theo chuẩn chung (không dùng tính năng riêng của một trình duyệt, đường dẫn không phụ thuộc hệ điều hành), nhưng tài liệu không được nói các môi trường ở mục 2 là đã hỗ trợ.
4. Tài liệu và báo cáo nhắc tới khả năng chạy phải dẫn ADR này.

## Alternatives Considered
### Thử trên máy ảo hoặc dịch vụ thiết bị từ xa
- Loại trong giai đoạn này: máy thử chỉ có 16 GB RAM, dịch vụ ngoài tốn phí.
### Cài thêm Firefox trên máy hiện có
- Kiểm được một phần. Để lại, làm khi chủ dự án cần.

## Consequences
- Có thể có lỗi giao diện chỉ lộ trên trình duyệt hoặc thiết bị chưa thử.
- Khi có thiết bị: chạy kịch bản ở `docs/guides/DEMO.md`, ghi kết quả vào bàn giao và cập nhật mục 1.
