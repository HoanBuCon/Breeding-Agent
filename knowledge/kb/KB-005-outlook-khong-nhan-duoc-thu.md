---
code: KB-005
title: Outlook không nhận được thư
kind: troubleshooting
visibility: internal
owner: NV0006
version: "1.0"
effective_date: 2026-01-05
source_note: Tài liệu giả lập do dự án soạn
---

## Khi nào dùng hướng dẫn này

Dùng khi bạn chờ một thư nhưng không thấy trong hộp thư đến của Outlook, Outlook chỉ nhận thư chậm, hoặc Outlook báo không kết nối được máy chủ thư. Hướng dẫn áp dụng cho hộp thư công ty trên Outlook máy tính và Outlook trên web.

## Xác định phạm vi lỗi

Trước hết hãy phân biệt hai tình huống, vì cách xử lý khác nhau:

- **Không nhận được thư từ một người hoặc một nơi cụ thể**, các thư khác vẫn về bình thường. Thường do thư bị lọc, bị chặn hoặc người gửi gõ sai địa chỉ.
- **Không nhận được bất kỳ thư nào**, hoặc Outlook báo mất kết nối. Thường do mạng, mật khẩu hoặc hộp thư đầy.

## Kiểm tra khi thiếu thư từ một người cụ thể

1. Mở thư mục Thư rác (Junk) và thư mục Thư đã lọc, tìm tên người gửi. Nếu thấy, chọn "Không phải thư rác" và thêm người gửi vào danh sách người gửi an toàn.
2. Kiểm tra quy tắc (Rules) trong Outlook. Một quy tắc tự chuyển thư vào thư mục khác hoặc xóa thư có thể che mất thư. Tạm tắt các quy tắc để thử.
3. Nếu dùng chế độ hộp thư đến được ưu tiên, kiểm tra tab còn lại.
4. Nhờ người gửi kiểm tra địa chỉ nhận. Địa chỉ công ty có dạng tên.họ ở miền nội bộ của Endfield; gõ sai một ký tự là thư đi chỗ khác. Nhờ họ gửi lại và đọc thông báo trả lại (nếu có).
5. Với thư từ bên ngoài công ty chứa tệp đính kèm lớn hoặc tệp nén, hệ thống lọc thư có thể giữ lại. Nhờ người gửi gửi liên kết thay cho tệp.

## Kiểm tra khi không nhận được thư nào

1. Nhìn góc dưới cửa sổ Outlook. Nếu có chữ "Làm việc ngoại tuyến" hoặc "Đã ngắt kết nối", vào thẻ Gửi/Nhận và tắt chế độ làm việc ngoại tuyến.
2. Kiểm tra Internet. Mở Outlook trên web bằng trình duyệt. Nếu thư về bình thường trên web mà Outlook máy tính không có, lỗi nằm ở phần mềm trên máy; xem hướng dẫn về lỗi Outlook trên máy khi có.
3. Nếu Outlook liên tục hỏi mật khẩu, bạn có thể vừa đổi mật khẩu công ty. Nhập lại mật khẩu mới. Nếu tài khoản bị khóa, xem KB-001.
4. Kiểm tra dung lượng hộp thư. Hộp thư đầy sẽ từ chối thư mới. Xóa các thư lớn, dọn thư mục Thư đã xóa, rồi chờ vài phút.
5. Đóng hẳn Outlook, mở lại. Nếu chưa được, khởi động lại máy.

## Nên ghi lại điều gì

Nếu cần báo IT, hãy gom trước: địa chỉ người gửi, ngày giờ gửi chính xác, tiêu đề thư, và nếu người gửi nhận được thông báo thư bị trả lại thì chép nguyên văn nội dung thông báo đó. Thông báo trả lại thường chứa mã lỗi giúp kỹ thuật viên biết nguyên nhân trong vài phút.

## Khi nào cần tạo ticket

Tạo ticket khi đã thử đủ các bước phù hợp mà vẫn thiếu thư, hoặc khi nhiều người cùng không nhận được thư. Ticket thuộc nhóm email, danh mục con gửi nhận thư (hoặc Outlook trên máy nếu lỗi chỉ ở ứng dụng trên máy bạn), do kỹ thuật viên hệ thống L2 xử lý. Hãy ghi:

- Mã nhân viên và địa chỉ hộp thư bị ảnh hưởng.
- Lỗi chỉ ở Outlook máy tính hay cả trên web.
- Các thư bị thiếu (người gửi, thời điểm, tiêu đề).
- Số người bị ảnh hưởng, ví dụ cả phòng.
- Bạn có làm việc được không. Nếu thiếu thư làm bạn không xử lý được công việc gấp, hãy nói rõ để IT đánh giá mức khẩn cấp.

Với hộp thư chung như hotro@endfield.local hoặc ketoan@endfield.local, lỗi nhận thư thường liên quan đến quyền truy cập; hãy kiểm tra bạn đã được cấp quyền vào hộp thư đó chưa. Quyền vào hộp thư chung luôn cần chủ sở hữu duyệt.

IT làm việc từ 08:00 đến 17:30, thứ Hai đến thứ Sáu và không trực ngoài giờ.
