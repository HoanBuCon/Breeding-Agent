---
code: KB-013
title: Outlook trên máy không mở được hoặc hồ sơ bị hỏng
kind: troubleshooting
visibility: internal
owner: NV0006
version: "1.0"
effective_date: 2026-01-05
source_note: Tài liệu giả lập do dự án soạn
---

## Khi nào dùng hướng dẫn này

Dùng khi Outlook cài trên máy tính không khởi động, treo ở màn hình tải, tự đóng ngay sau khi mở, báo "không thể mở tập hợp thư mục" hoặc "hồ sơ Outlook bị hỏng", hoặc liên tục đòi tạo lại tài khoản. Nếu Outlook mở được nhưng thiếu thư, xem KB-005.

## Kiểm tra trước tiên: hộp thư có còn không

Mở Outlook trên web bằng trình duyệt và đăng nhập tài khoản công ty. Nếu thư vẫn đầy đủ trên web, hộp thư không mất; chỉ phần mềm trên máy bị lỗi. Bạn vẫn làm việc được bằng Outlook trên web trong lúc xử lý. Nếu cả trên web cũng không vào được, lỗi nằm ở tài khoản hoặc hộp thư: xem KB-001 và KB-005.

## Các bước xử lý theo thứ tự

1. **Đóng hẳn Outlook**: mở Quản lý tác vụ (Ctrl+Shift+Esc), chọn Outlook, bấm Kết thúc tác vụ, sau đó mở lại.
2. **Khởi động lại máy** và mở lại Outlook.
3. **Mở chế độ an toàn**: nhấn Windows+R, gõ outlook /safe rồi Enter. Nếu mở được ở chế độ này, nguyên nhân là một tiện ích (add-in). Vào Tệp, Tùy chọn, Tiện ích bổ sung, tắt lần lượt từng tiện ích không phải của công ty rồi mở lại bình thường để tìm ra tiện ích gây lỗi.
4. **Sửa chữa Office**: vào Cài đặt, Ứng dụng, tìm Microsoft 365 Apps, chọn Sửa đổi, rồi chọn Sửa chữa nhanh. Chờ hoàn tất. Nếu vẫn lỗi, chọn Sửa chữa trực tuyến, việc này lâu hơn và cần Internet.
5. **Tạo hồ sơ Outlook mới**: mở Bảng điều khiển, mục Thư (Mail), chọn Hiển thị hồ sơ, bấm Thêm và đặt tên mới, nhập địa chỉ email công ty và mật khẩu. Chọn hồ sơ mới làm mặc định rồi mở Outlook. Thư vẫn nằm trên máy chủ nên sẽ được tải lại, mất một lúc tùy dung lượng hộp thư.

## Hồ sơ cũ và tệp dữ liệu

Tệp dữ liệu bộ nhớ đệm của hộp thư công ty được tạo lại tự động, không cần sao lưu. Nếu bạn còn dùng tệp lưu thư riêng trên máy (đuôi pst), không xóa và không chép nó sang USB hay ổ cứng di động vì các thiết bị này bị cấm (CS-007). Hãy báo IT để được hướng dẫn cách chuyển thư cũ sang nơi lưu trữ phù hợp.

## Điều không nên làm

- Không gỡ cài đặt Microsoft 365 Apps rồi tải bản khác từ Internet. Bản không do IT cung cấp có thể không có giấy phép đúng.
- Không dùng công cụ "sửa tệp Outlook" của bên thứ ba.
- Không xóa hồ sơ cũ trước khi hồ sơ mới hoạt động ổn.
- Nếu Outlook báo "sản phẩm chưa được kích hoạt", đó là lỗi giấy phép, xem KB-018.

## Khi nào cần tạo ticket

Tạo ticket khi chế độ an toàn, sửa chữa và hồ sơ mới đều không giúp được. Ticket thuộc nhóm email, danh mục con Outlook trên máy, do kỹ thuật viên hệ thống L2 xử lý. Hãy ghi:

- Mã nhân viên, tên máy và hệ điều hành.
- Thông báo lỗi nguyên văn hoặc ảnh chụp màn hình.
- Outlook trên web có dùng được không.
- Lỗi bắt đầu từ khi nào, có vừa cập nhật Windows hoặc Office, vừa cài tiện ích không.
- Các bước đã thử, kết quả mỗi bước.
- Bạn có làm việc được bằng Outlook trên web không. Nếu không làm việc được hoàn toàn, hãy nói rõ để IT đánh giá mức ưu tiên.

IT làm việc từ 08:00 đến 17:30, thứ Hai đến thứ Sáu và không trực ngoài giờ.
