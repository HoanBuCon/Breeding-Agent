---
code: KB-010
title: Cài và sửa trình điều khiển máy in
kind: howto
visibility: internal
owner: NV0005
version: "1.0"
effective_date: 2026-01-05
source_note: Tài liệu giả lập do dự án soạn
---

## Khi nào dùng hướng dẫn này

Dùng khi bạn chuyển sang máy tính mới hoặc chuyển chỗ ngồi và cần thêm máy in, khi máy in đã thêm trước đây bỗng báo "Trình điều khiển không khả dụng", hoặc khi bản in ra ký tự lạ, sai khổ giấy, mất tính năng in hai mặt. Nếu lỗi là lệnh in kẹt hoặc máy ngoại tuyến, xem KB-004.

## Trình điều khiển là gì và vì sao không tự tải

Trình điều khiển (driver) là phần mềm giúp máy tính nói chuyện được với một dòng máy in cụ thể. Phòng IT chuẩn bị sẵn bản đúng cho từng máy in dùng chung của công ty. Không tải trình điều khiển từ trang web bên ngoài, từ thư hoặc từ USB người khác đưa, vì đây là cách phổ biến để phát tán mã độc. Phần mềm không có trong danh mục của công ty không được tự cài (CS-003).

## Thêm máy in dùng chung

1. Xác định tên máy in. Tên được dán trên thân máy.
2. Mở Cài đặt, vào mục Máy in và máy quét, chọn thêm máy in và chọn tên đó trong danh sách máy in của công ty.
3. Chờ hệ thống tự cài. Nếu máy tính báo cần quyền quản trị để cài, dừng lại và tạo ticket; không tìm cách vượt qua thông báo này.
4. In một trang thử từ phần thuộc tính của máy in. Nếu trang thử ra bình thường, đặt máy in đó làm mặc định nếu bạn muốn.

Máy tính phải đang ở mạng văn phòng. Máy in dùng chung không thêm được khi bạn đang dùng VPN từ xa hoặc mạng khách.

## Sửa máy in đã thêm nhưng lỗi trình điều khiển

1. Khởi động lại máy tính trước. Nhiều lỗi trình điều khiển biến mất sau khi khởi động lại.
2. Vào Máy in và máy quét, chọn máy in lỗi, chọn Gỡ thiết bị rồi thêm lại theo các bước trên.
3. Nếu bạn có nhiều máy in cùng dòng, chắc rằng mình chọn đúng tên đã dán trên thân máy, không phải một máy cùng tên ở tầng khác.
4. Nếu bản in sai khổ giấy hoặc mất in hai mặt, mở tùy chọn in của máy in và đặt lại khổ giấy, chế độ in hai mặt. Nếu tùy chọn không còn trong danh sách, trình điều khiển đang thiếu hoặc cài sai bản.
5. Nếu lỗi chỉ xảy ra với một ứng dụng, thử in từ ứng dụng khác hoặc lưu thành PDF rồi in.

## Điều không nên làm

- Không cài phần mềm tự xưng "cập nhật trình điều khiển" hoặc "sửa lỗi máy in" tìm thấy trên mạng.
- Không tắt phần mềm bảo mật để cài trình điều khiển.
- Không dùng máy in cá nhân cắm vào máy tính công ty. Máy in cá nhân không được hỗ trợ và có thể kéo theo phần mềm không được duyệt.

## Khi nào cần tạo ticket

Tạo ticket khi thêm lại vẫn lỗi, khi máy báo cần quyền quản trị, hoặc khi máy in mới của công ty chưa có trong danh sách. Ticket thuộc nhóm máy in, danh mục con trình điều khiển, do kỹ thuật viên hỗ trợ L1 xử lý. Hãy ghi:

- Tên máy in và vị trí.
- Tên máy tính và hệ điều hành.
- Thông báo lỗi nguyên văn hoặc ảnh chụp màn hình.
- Bạn vừa chuyển máy, chuyển chỗ ngồi hay cập nhật hệ điều hành.
- Các bước đã thử.

Yêu cầu cài phần mềm mới nằm ở dịch vụ yêu cầu phần mềm, xem KB-017. IT làm việc 08:00 đến 17:30, thứ Hai đến thứ Sáu và không trực ngoài giờ.
