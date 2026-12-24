# ADR-021: Keycloak giữ đăng nhập và nhóm; thực thi hai bước

## Status
Accepted. Chủ dự án chốt hướng và duyệt đặc tả ngày 2026-12-23: dùng Keycloak, cho nó giữ trạng thái khóa, mật khẩu và thành viên nhóm, thực thi hai bước, giữ mật khẩu tạm. Chi tiết ở [đặc tả tích hợp](../requirements/INTEGRATION_SRS.md); tiến độ code theo các HO từ HO-037. Khi áp dụng sẽ sửa cách thực hiện ở mục 2 của [ADR-017](ADR-017-an-toan-thuc-thi-graph.md), chỉ cho thao tác ra ngoài.

## Date
2026-12-23

## Context
Hiện agent mở khóa và đặt lại mật khẩu trên bảng `accounts` mô phỏng. Khi đăng nhập nằm ở Keycloak, bản sao đó luôn cũ, và báo "đã mở khóa" từ bản sao là sai. Gateway đang bọc cả lời gọi tool trong một giao dịch: gọi mạng ở giữa thì giữ khóa dòng (trái TH-09). Nếu tiến trình chết sau khi Keycloak đã đổi mật khẩu, giao dịch bị hủy và không còn dấu vết, người dùng mất mật khẩu cũ mà không nhận được mật khẩu mới.

## Decision
1. `IDENTITY_PROVIDER=simulated|keycloak`, đặt sau interface `DirectoryAdapter`.
2. **Hai bước:** giao dịch 1 kiểm quy tắc và ghi thao tác đang chờ; gọi ra ngoài rồi đọc lại; giao dịch 2 ghi kết quả. Worker làm tiếp thao tác bị bỏ dở. Thao tác tại chỗ vẫn trong một giao dịch.
3. Core sinh mật khẩu tạm, gửi tới thiết bị đã đăng ký, không lưu trong thao tác chờ.
4. Mở khóa chỉ xóa bộ đếm nhập sai. Lý do khóa bảo mật ở Core.
5. Hai tài khoản dịch vụ, phân quyền theo nhóm; người đặc quyền bị từ chối tường minh ở Keycloak.
6. Đăng nhập OIDC, token chỉ ở Core.

**Ngoại lệ TH-08 (có phạm vi):** mật khẩu, trạng thái khóa và vô hiệu hóa, thành viên nhóm thực tế lấy theo Keycloak. Căn cứ cấp quyền, phê duyệt và audit vẫn ở Core. Nâng cấp: hệ thống khác thì thêm adapter; mỗi lần nâng Keycloak chạy lại bộ thử phân quyền. Quay lại: `switch-identity --to simulated`, mọi người phải đặt lại mật khẩu.

## Alternatives Considered
### Chỉ dùng Keycloak để đăng nhập
- Ít việc. Loại vì agent sẽ báo đã mở khóa trong khi tài khoản thật vẫn khóa.
### Gọi Keycloak trong giao dịch
- Ít sửa code. Loại vì trái TH-09 và có lỗi mất mật khẩu nêu trên.
### Gửi link để người dùng tự đặt mật khẩu
- Core không bao giờ thấy mật khẩu. Loại vì link đi tới email công ty mà người mất mật khẩu có thể không mở được, và phải đổi mô tả tool nên phải đo lại agent.
### Samba AD DC
- Nối GLPI qua LDAP dễ hơn. Để dự phòng: container cần quyền cao trên máy. Keycloak đã qua hai điều kiện dừng khi thử.

## Consequences
- `tool_invocations` có thêm trạng thái chờ kết quả bên ngoài; phê duyệt có khoảng thời gian đã duyệt nhưng chưa thực thi.
- "Đúng một lần" với hệ thống ngoài nghĩa là làm lại không đổi kết quả, không phải chỉ gọi một lần.
- Keycloak không có quyền riêng cho mở khóa, nên tài khoản dịch vụ sửa hoặc xóa được người dùng thường. Rủi ro này được chấp nhận kèm biện pháp giảm trong đặc tả mục 4.3.
- Keycloak ngừng thì SV-01 đến SV-05 và đăng nhập ngừng theo; tạo ticket ẩn danh vẫn được.
