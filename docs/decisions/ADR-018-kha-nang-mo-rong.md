# ADR-018: Khả năng mở rộng sang nghiệp vụ Helpdesk/IT khác

## Status
Accepted — yêu cầu do chủ dự án bổ sung ngày 2026-12-15. Bổ sung cho ADR-005, ADR-006, ADR-009, ADR-013, ADR-016; không thay thế quyết định nào.

## Date
2026-12-15

## Context
Hệ thống (agent, Rule Checker, nghiệp vụ, kho tài liệu, harness đánh giá) phải mở rộng được sau này: thêm tính năng, thêm nghiệp vụ Helpdesk/IT, tích hợp hệ thống ngoài, mà không phải viết lại phần lõi.

Hai ràng buộc kéo ngược lại: thời gian 6 tuần, và tiêu chuẩn code của dự án không cho phép lớp trừu tượng phục vụ nhu cầu chưa có.

## Decision
1. **Mở rộng qua điểm mở rộng có tên, trong cùng mã nguồn.** Một nghiệp vụ mới là một lát cắt dọc: service + quy tắc BR + tool + tài liệu + kịch bản đánh giá, đăng ký vào các bảng đăng ký có sẵn. Danh sách điểm mở rộng và các bước ở [ARCHITECTURE §9](../design/ARCHITECTURE.md).
2. **Phần lõi không biết tên nghiệp vụ**: graph, gateway, engine của Rule Checker, vòng chạy và bộ chấm của harness không rẽ nhánh theo mã dịch vụ hay tên tool. Cần hành vi riêng thì khai báo ở nơi đăng ký (`ToolSpec`, `Rule`, kịch bản YAML).
3. **Mở rộng không được nới an toàn.** Nghiệp vụ mới vẫn qua một đường ghi duy nhất, `PolicyEngine`, audit và `required_identity`; không có đường tắt cho phần thêm sau.
4. **Chỉ tách lớp chung khi có trường hợp dùng thứ hai thật.** Ví dụ: khâu thực thi phê duyệt chỉ tách theo `action_type` khi làm SV-06..08, không dựng trước.
5. **Tích hợp hệ thống ngoài** (Active Directory, ServiceNow, email, chat công ty) đặt sau một interface ở tầng service, theo cách `ChatProvider` đang làm với LLM. Đồ án không cài đặt tích hợp nào (URD §5) và code chưa có interface nào cho các hệ thống này: theo mục 4, interface chỉ được viết cùng tích hợp đầu tiên, trong một ADR riêng.

## Alternatives Considered

### Hệ thống plugin nạp động (entry points, thư mục plugin)
- Ưu: bên thứ ba thêm nghiệp vụ mà không sửa mã nguồn.
- Nhược: phải giữ ổn định API công khai, quản lý phiên bản, và tin cậy mã ngoài chạy cạnh Rule Checker.
- Loại: chưa có bên thứ ba nào; rủi ro an toàn cao hơn lợi ích.

### Khai báo toàn bộ nghiệp vụ bằng cấu hình (workflow/rule engine dạng YAML)
- Ưu: thêm quy trình không cần lập trình.
- Nhược: phải tự viết một ngôn ngữ quy trình; quy tắc an toàn khó kiểm tra kiểu và khó test hơn code.
- Loại: quá lớn so với phạm vi. Phần vốn là dữ liệu (danh mục, tài liệu, tài nguyên) vẫn để ở dạng dữ liệu.

### Nhiều agent, mỗi nghiệp vụ một agent
- Ưu: prompt và tập tool mỗi agent nhỏ.
- Nhược: thêm lỗi điều phối, khó đánh giá, tốn lời gọi LLM.
- Loại ở hiện tại. Xem lại khi số tool làm giảm độ chính xác chọn tool (đo bằng harness); khi đó thêm subgraph theo nhóm nghiệp vụ.

## Consequences
- NFR-EXT-01..04 trong SRS là tiêu chí kiểm được. **SV-06..08 là phép thử thật**: đây là nghiệp vụ đầu tiên thêm vào sau khi lõi đã chạy; bản bàn giao của nó phải liệt kê file lõi nào đã phải sửa và vì sao.
- Thêm giá trị enum hoặc bảng phải sửa ERD và dựng lại CSDL bằng `helpdesk-admin reset-db` (xóa dữ liệu đang có); ràng buộc này là chủ đích, vì CSDL chỉ nhận giá trị hợp lệ. Chưa có migration (ADR-015 mục 9): triển khai nào cần giữ dữ liệu giữa các phiên bản thì phải thêm Alembic trước. *Cập nhật 2026-12-23:* CSDL cần giữ dữ liệu thì dùng migration và `helpdesk-admin upgrade-db` (HO-037).
- Mỗi tool mới làm prompt dài hơn và có thể ảnh hưởng hành vi cũ, nên phải chạy lại bộ kịch bản hồi quy.
- Các chỗ code hiện chưa đạt ghi ở ARCHITECTURE §9.3.
