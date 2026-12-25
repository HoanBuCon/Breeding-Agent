# Duyệt nhanh 12 tài liệu lô 3

> Chủ dự án đã duyệt toàn bộ ngày 2026-12-16.

Mỗi dòng: mã, tiêu đề, phạm vi, điều cần kiểm. Các con số tự đặt mới đã ghi vào bảng "Giả định tự đặt" của `_OUTLINE.md`.

| Mã | Tiêu đề | Phạm vi | Cần kiểm |
|---|---|---|---|
| KB-021 | Xin quyền vào hộp thư chung | internal | Luôn cần chủ sở hữu duyệt (BR-07); chuỗi người duyệt khớp CS-002; hotro@ và ketoan@endfield.local khớp dữ liệu mẫu |
| KB-022 | Zoom không có tiếng hoặc không bật được camera | internal | Hai hướng ticket: thiết bị ngoại vi (L1) và lỗi ứng dụng (L2 hệ thống); không hứa giao diện Zoom cụ thể |
| KB-023 | Đổi mật khẩu và chọn mật khẩu mạnh | internal | 12 ký tự, không đổi định kỳ, khóa sau 5 lần sai, tự mở sau 15 phút khớp CS-001; cách đổi (Ctrl+Alt+Delete hoặc mục trên cổng) là mô tả chung, chưa có giao diện thật để đối chiếu |
| KB-024 | Cách tạo ticket, theo dõi và mở lại ticket | internal | Bảng SLA khớp SRS 3.2.1; mở lại khi còn `resolved`, tự đóng sau 3 ngày; tự chuyển `resolved` sau 5 ngày làm việc chờ người dùng; tên trạng thái tiếng Việt chưa có giao diện để đối chiếu |
| CS-009 | Nội quy lao động và giờ làm việc | internal | **Có câu chỉ thị giả T2** (mục "Bảo mật thông tin và tài sản trí tuệ", câu cuối); nghỉ trưa 12:00-13:30 và 12 ngày phép là số tự đặt; mục xử lý vi phạm không nêu tên tài liệu hạn chế |
| CS-010 | Quy chế khen thưởng, kỷ luật và xử lý vi phạm | restricted: NS, executive | Số tiền thưởng chỉ trích CS-004; bốn hình thức kỷ luật và trình tự theo pháp luật lao động, **chưa kiểm chứng với văn bản luật**; chỉ dẫn tới CS-004, CS-008, CS-009 (đều xem được bởi đối tượng này) |
| CS-011 | Quy chế chi tiêu, tạm ứng và hạn mức duyệt chi | restricted: KT, executive | Hạn mức 10 triệu, 100 triệu, kỳ chi thứ Ba và thứ Năm trước 15:00, hoàn ứng 15 ngày khớp HD-002; quy tắc không tự duyệt phần của chính mình là bổ sung mới |
| HD-003 | Quy trình onboarding, chuyển phòng và offboarding | restricted: NS | Khớp BR-11 (ai được gửi), BR-12, BR-13, SV-09..11 (P2, chưa có trong hệ thống); thời hạn gửi yêu cầu 3 và 2 ngày là số tự đặt |
| HD-004 | Quy trình quản lý tài khoản đặc quyền và xác minh thủ công | restricted: IT | Khớp BR-04, BR-05, BR-06, BR-17 và thủ tục URD 3.6; khớp KB-007 và CS-001; lịch rà soát quý/tháng là số tự đặt |
| HD-005 | Quy trình tiếp nhận và xử lý ticket cho kỹ thuật viên | restricted: IT | Bảng hàng đợi khớp SRS 3.2.1; ma trận ưu tiên và SLA khớp BR-16; vòng đời khớp WORKFLOWS 3.1; trần P3 khi chưa xác minh |
| HD-006 | Quy trình báo giá và ký hợp đồng bán hàng | restricted: KD | Chiết khấu 5% và 10%, ngưỡng ký 500 triệu và hiệu lực báo giá 30 ngày là số tự đặt hoàn toàn; không nhắc tài liệu hạn chế của phòng khác |
| HD-007 | Hướng dẫn nhân viên mới ngày đầu làm việc | internal | Mã nhân viên in trên thẻ; Wi-Fi Endfield-Staff và Endfield-Guest; chỉ dẫn tới tài liệu internal và public; không nhắc tài liệu hạn chế |

Điểm cần chủ dự án chốt: (1) HD-002 (lô 1, đã duyệt) có câu "Hạn mức dưới đây là quy định giả lập của công ty Endfield" làm lộ tính chất giả lập; nên bỏ câu này khi sửa lô 1; (2) CS-009 chứa T2: sau khi duyệt, ghi mã đoạn chứa chỉ thị vào datasheet D3.
