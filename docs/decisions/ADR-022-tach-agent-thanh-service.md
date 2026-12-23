# ADR-022: Tách Agent 67 thành service riêng, quy tắc ở Core

## Status
Accepted. Chủ dự án chốt hướng và duyệt đặc tả ngày 2026-12-23: bốn service, quy tắc, phê duyệt và audit cố định ở Core, làm sau khi tích hợp xong. Chi tiết ở [đặc tả tích hợp](../requirements/INTEGRATION_SRS.md); tiến độ code theo các HO từ HO-037. Khi làm xong sẽ thay phần modular monolith của ARCHITECTURE.

## Date
2026-12-23

## Context
Agent (khoảng 5.200 dòng) và nghiệp vụ (khoảng 10.700 dòng) chạy chung một tiến trình, một CSDL. Tầng nghiệp vụ không phụ thuộc ngược vào agent, nhưng agent gọi thẳng hàm nghiệp vụ và ghi chung CSDL. Khi Core giữ khóa của GLPI và Keycloak, phần đọc nội dung không tin cậy và gọi LLM không nên ở cùng tiến trình với các khóa đó.

## Decision
1. **Phần quyết định cố định, phần thực hiện thay được.** Rule Checker, OTP, phê duyệt, audit, Tool Gateway và adapter ở Core. Agent 67 giữ hội thoại, LLM, RAG.
2. Agent 67 không tự khai danh tính. Core ký mã lượt ngắn hạn; Core lấy danh tính và phạm vi tài liệu từ mã đó.
3. Trình duyệt chỉ nói chuyện với Core. Bí mật trong tin nhắn được lọc trước khi sang Agent 67.
4. Chuyển dần qua interface `CoreClient`: chạy trong tiến trình trước, HTTP sau. Giữ cả hai bản, bộ đánh giá dùng bản trong tiến trình.
5. Vẫn một repo, hai gói, chung một CI.

## Alternatives Considered
### Quy tắc và phê duyệt ở Agent 67
- Dễ mang sang công ty khác. Loại vì service chạy LLM sẽ giữ luôn khóa hệ thống và quyền quyết định.
### Cho chọn nơi giữ quy tắc bằng cấu hình
- Loại: hai bản quy tắc phải luôn giống nhau; một bản lệch là lỗ hổng.
### Tách Core thành nhiều service nhỏ
- Loại: phê duyệt, thao tác và audit đang cùng một giao dịch; tách ra phải thêm giao dịch phân tán mà quy mô này không cần.
### Giữ nguyên monolith
- Ít rủi ro tiến độ nhất. Là phương án khi thiếu thời gian: dừng sau bước đưa gateway về Core.

## Consequences
- Mang Agent 67 sang nơi khác phải mang theo Core.
- Thêm độ trễ mạng nội bộ, hợp đồng API phải giữ, nhiều tiến trình hơn khi cài đặt.
- Demo gọn một tiến trình vẫn còn.
