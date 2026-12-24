# HO-043 — Đăng nhập chung GLPI bằng Keycloak và nghiệm thu giai đoạn 3

> Ngày: 2026-12-24 · Commit: xem PR giai đoạn 3 · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Nhân viên IT vào GLPI bằng tài khoản Keycloak, không cần mật khẩu riêng.
- Truy vết: FR-INT-15; `INTEGRATION_SRS` mục 9, mục 10 (3c).

## 2. Đã làm
Chỉ là cấu hình ở GLPI và Keycloak, **không có code mới** trong repo. Các bước ở [INSTALL](../guides/INSTALL.md) mục 8.

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Dùng bản ổn định 1.4.0; hai bản 1.4.1 mới hơn là bản thử nghiệm.
- Tắt tự tạo người dùng: ai có tài khoản ở GLPI là do quản trị quyết định. Tắt đồng bộ khi đăng nhập: khi bật, plugin ghép người theo cả email, nên đổi email ở Keycloak có thể vào nhầm tài khoản (đọc từ mã plugin, chưa tái hiện).
- Plugin tự tải dữ liệu vị trí IP từ mạng theo lịch: đã tắt trong bản thử.

## 4. Cách chạy và kiểm chứng
Chạy thật GLPI 12.0.3, samlSSO 1.4.0 (đã so SHA-256), Keycloak 26.8.4 (`start-dev`), HTTP trên một máy, người dùng tạm:

| Phép thử | Kết quả |
|---|---|
| Người có tài khoản External ở GLPI | Vào được |
| Cùng một tài khoản vào GLPI và vào cổng web | Vào được cả hai |
| Người có ở Keycloak, không có ở GLPI | Bị từ chối, 403 |
| Tên trùng tài khoản nội bộ của GLPI (`tech`) | Bị từ chối, 403 |
| Gửi lại phản hồi SAML đã dùng, từ phiên khác | Bị từ chối, 400 |
| Sửa tên trong phản hồi | Bị từ chối, 400 |
| Bỏ chữ ký và sửa tên | Bị từ chối, 400 |
| Tài khoản dịch vụ của adapter đọc ticket sau khi cài plugin | Vẫn đọc được |

Cả bộ test trên nhánh sau khi gộp `develop` (không gọi mạng ngoài): backend 1679 đạt (621 + 266 + 228 + 564, 9 bỏ chọn), giao diện 221 đạt. Lúc máy hết RAM vì chạy cùng GLPI và Keycloak, bộ giao diện có đỏ vì quá giờ; chạy lại khi máy rảnh thì đạt. Một lần đỏ khác là lỗi thật: trang chủ của khách gọi thừa `/api/health`, đã sửa trong `Layout.tsx`.

Nghiệm thu giai đoạn 3b với LLM thật (UC-01..03): xem [HO-042](HO-042-keycloak-oidc-doi-soat.md) mục 4.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Vô hiệu hóa người ở Keycloak không kết thúc ngay phiên GLPI đang mở: chưa thử, giới hạn 5 phút của FR-IDP-09 chỉ áp cho cổng web.
- Chưa thử đăng xuất chung, HTTPS, mã hóa assertion.
- Mới đọc lướt mã plugin (phần ghép người dùng đọc kỹ), không phải kiểm toán bảo mật.

## 6. Điểm cần chú ý cho người làm tiếp
- Nâng phiên bản GLPI, Keycloak hoặc plugin thì chạy lại các phép thử ở mục 4.
- Đổi địa chỉ GLPI thì phải sửa cả Client ID và ACS ở Keycloak.

## 7. Bước tiếp theo đề xuất
- Giai đoạn 4: tách service.
