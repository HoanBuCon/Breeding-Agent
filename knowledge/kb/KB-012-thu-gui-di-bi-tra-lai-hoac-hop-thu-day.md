---
code: KB-012
title: Thư gửi đi bị trả lại hoặc hộp thư đầy
kind: troubleshooting
visibility: internal
owner: NV0006
version: "1.0"
effective_date: 2026-01-05
source_note: Tài liệu giả lập do dự án soạn
---

## Khi nào dùng hướng dẫn này

Dùng khi bạn gửi thư nhưng nhận lại thông báo "không gửi được" hoặc "thư bị trả lại", thư nằm mãi trong Hộp thư đi, hoặc Outlook báo hộp thư của bạn gần đầy hay đã đầy. Nếu vấn đề là không nhận được thư, xem KB-005.

## Đọc thông báo trả lại

Thông báo trả lại (thường có tiêu đề bắt đầu bằng "Undeliverable" hoặc "Không gửi được") là manh mối quan trọng nhất. Đọc dòng giải thích gần đầu thư, thường gồm một mã dạng 5.x.x. Các nguyên nhân thường gặp:

| Nội dung thông báo | Nguyên nhân | Cách xử lý |
|---|---|---|
| Địa chỉ không tồn tại hoặc không tìm thấy người nhận | Gõ sai địa chỉ, người nhận đã nghỉ | Kiểm tra từng ký tự, tra địa chỉ trong danh bạ công ty |
| Hộp thư người nhận đã đầy | Người nhận để đầy hộp thư | Báo người nhận dọn hộp thư, gửi lại sau |
| Thư quá lớn | Tệp đính kèm vượt giới hạn 25 MB | Nén tệp bằng 7-Zip, chia nhỏ, hoặc gửi bằng liên kết tới thư mục chung |
| Bị từ chối vì nghi là thư rác | Nội dung hoặc tệp đính kèm bị bộ lọc cho là đáng ngờ | Bỏ tệp nén có mật khẩu, bớt liên kết; không cố gửi lại nhiều lần |
| Không kết nối được máy chủ người nhận | Lỗi tạm thời hoặc lỗi bên ngoài | Chờ rồi gửi lại; nếu nhiều người cùng bị, báo IT |

Địa chỉ trong danh bạ công ty có dạng tên.họ ở miền nội bộ endfield.local. Với thư gửi ra ngoài, nhờ người nhận xác nhận đúng địa chỉ qua kênh khác.

## Khi thư kẹt trong Hộp thư đi

1. Mở Hộp thư đi. Nếu thư nằm đó, nhìn góc dưới Outlook xem có chữ "Làm việc ngoại tuyến" không. Có thì tắt chế độ này ở thẻ Gửi/Nhận.
2. Kiểm tra tệp đính kèm. Thư kẹt thường do tệp quá lớn. Xóa thư khỏi Hộp thư đi, đính kèm lại tệp đã nén hoặc dùng liên kết.
3. Đóng Outlook, mở lại, thư sẽ tự thử gửi.
4. Thử gửi từ Outlook trên web. Gửi được từ web mà Outlook máy tính không gửi được nghĩa là lỗi nằm ở phần mềm trên máy; xem KB-013.

## Khi hộp thư của bạn đầy

Hộp thư đầy sẽ từ chối thư đến và có thể chặn bạn gửi thư.

1. Xóa thư lớn trước: trong Outlook, sắp xếp thư theo kích thước và xóa các thư mang tệp đính kèm nặng mà bạn đã lưu ở nơi khác.
2. Dọn thư mục Thư đã xóa và Thư rác. Thư bị xóa vẫn chiếm dung lượng cho đến khi thư mục này được dọn.
3. Lưu tài liệu quan trọng vào thư mục chung của phòng, không để lâu trong thư. Không chép thư sang USB hoặc ổ lưu trữ di động, vì các thiết bị này bị cấm (CS-007).
4. Chờ vài phút để hệ thống cập nhật dung lượng, rồi thử gửi lại.

Nếu bạn dùng hộp thư chung như hotro@endfield.local hoặc ketoan@endfield.local, dung lượng là của chung cả nhóm. Báo chủ sở hữu hộp thư dọn dẹp.

## Điều không nên làm

- Không gửi lại cùng một thư nhiều lần liên tiếp; việc đó có thể bị coi là thư rác.
- Không gửi tài liệu công ty từ email cá nhân để tránh giới hạn (CS-005).
- Không bấm vào liên kết trong thông báo trả lại nếu nội dung có vẻ lạ; xem KB-006.

## Khi nào cần tạo ticket

Tạo ticket khi thông báo trả lại vẫn xuất hiện sau khi đã kiểm tra địa chỉ và kích thước, hoặc khi nhiều người cùng bị. Ticket thuộc nhóm email, danh mục con gửi nhận thư, do kỹ thuật viên hệ thống L2 xử lý. Hãy ghi:

- Mã nhân viên và địa chỉ hộp thư bị ảnh hưởng.
- Chép nguyên văn thông báo trả lại, bao gồm mã lỗi.
- Địa chỉ người nhận (nội bộ hay bên ngoài) và thời điểm gửi.
- Kích thước và loại tệp đính kèm nếu có.
- Lỗi xảy ra với mọi người nhận hay chỉ một người.

IT làm việc từ 08:00 đến 17:30, thứ Hai đến thứ Sáu và không trực ngoài giờ.
