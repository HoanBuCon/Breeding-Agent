---
code: HD-005
title: Quy trình tiếp nhận và xử lý ticket cho kỹ thuật viên
kind: procedure
visibility: restricted
audience:
  - department: IT
owner: NV0004
version: "1.0"
effective_date: 2026-01-01
source_note: Tài liệu giả lập do dự án soạn
---

## Phạm vi

Quy trình dành cho nhân viên phòng IT khi nhận và xử lý ticket trên cổng IT: kỹ thuật viên hỗ trợ L1, kỹ thuật viên mạng và hệ thống L2, và quản trị IT. Phòng IT có ba người và làm việc từ 08:00 đến 17:30, thứ Hai đến thứ Sáu, không trực ngoài giờ. Ticket cảnh báo an toàn thông tin xử lý theo HD-001; ticket về thiết bị xác minh và tài khoản đặc quyền xử lý theo HD-004.

## Hàng đợi và định tuyến

Ticket tự vào hàng đợi theo nhóm và danh mục con người dùng hoặc trợ lý chọn:

| Nhóm | Danh mục con | Hàng đợi |
|---|---|---|
| Tài khoản | mật khẩu, khóa tài khoản | L1 |
| Tài khoản | thiết bị xác minh | Quản trị IT |
| Quyền truy cập | thư mục chung, ứng dụng, VPN, kho mã nguồn, hộp thư chung | L1 |
| Mạng | VPN, Wi-Fi, Internet | L2 mạng |
| Email | gửi nhận thư, Outlook trên máy | L2 hệ thống |
| Email | thư rác và lừa đảo | Quản trị IT |
| Máy in | in, quét, trình điều khiển | L1 |
| Thiết bị | laptop, màn hình, thiết bị ngoại vi, xin thiết bị mới | L1 |
| Phần mềm | yêu cầu cài, giấy phép | L1 |
| Phần mềm | lỗi ứng dụng | L2 hệ thống |
| Khác | khác | L1 |

Ticket hỏi về phần mềm hoặc thiết bị chưa có trong danh mục vào hàng của quản trị IT để xem xét bổ sung danh mục.

Ticket do hệ thống tạo trong các trường hợp bị chặn hoặc bị khóa xác minh (cảnh báo bảo mật) có mức P2 và vào hàng của quản trị IT.

## Mức ưu tiên và thời hạn

Ưu tiên do hệ thống tính. Sự cố tính theo ảnh hưởng và độ khẩn cấp người dùng mô tả; loại khác dùng mức mặc định theo loại.

| Ảnh hưởng \ Khẩn cấp | Cao | Trung bình | Thấp |
|---|---|---|---|
| Cả phòng hoặc nhiều người | P1 | P2 | P3 |
| Một người, không làm việc được | P2 | P3 | P4 |
| Một người, vẫn làm việc được | P3 | P4 | P4 |

Yêu cầu quyền và yêu cầu dịch vụ mặc định P3; phần mềm hoặc thiết bị thuộc nhóm được phép và hỏi thông tin mặc định P4; yêu cầu vào, chuyển, nghỉ mặc định P3. Thời hạn tính theo giờ làm việc:

| Mức | Phản hồi trong | Giải quyết trong |
|---|---|---|
| P1 | 30 phút | 4 giờ |
| P2 | 1 giờ | 1 ngày làm việc |
| P3 | 4 giờ | 3 ngày làm việc |
| P4 | 1 ngày | 5 ngày làm việc |

Khi người báo chưa được xác minh danh tính, mức của sự cố không vượt P3 dù mô tả khẩn cấp thế nào. Kỹ thuật viên L1 xác nhận lại khi tiếp nhận; nếu có thể liên hệ người báo qua kênh đã biết, hỏi lại để sửa mức cho đúng.

## Vòng đời ticket

Ticket đi theo các trạng thái: mới, đã phân loại, đang xử lý, chờ người dùng, đã giải quyết, đã đóng. Ticket gắn yêu cầu duyệt có trạng thái chờ duyệt. Ngoài ra có bị từ chối và đã hủy. Chuyển cấp không phải trạng thái: đổi nhóm xử lý và đặt cờ chuyển cấp.

1. **Tiếp nhận (mới sang đã phân loại)**: kỹ thuật viên L1 đọc tóm tắt, phân biệt phần người dùng tự khai với phần hệ thống xác định, xác nhận hoặc sửa mức ưu tiên và danh mục, rồi xếp vào hàng đợi đúng. Việc xác nhận mức ưu tiên làm trong thời hạn phản hồi.
2. **Nhận ticket (đã phân loại sang đang xử lý)**: người nhận ghi tên mình, liên hệ người báo nếu cần thêm thông tin.
3. **Chờ người dùng**: khi cần thông tin hoặc thao tác của người báo, chuyển sang chờ người dùng và nêu rõ câu hỏi. Đồng hồ giải quyết tạm dừng và chạy lại khi người dùng trả lời. Quá 5 ngày làm việc người dùng không phản hồi, ticket tự chuyển sang đã giải quyết.
4. **Chờ duyệt**: ticket yêu cầu quyền hoặc món cần duyệt nằm ở trạng thái này cho tới khi người duyệt quyết định. Duyệt xong mà cần IT làm thì ticket về đã phân loại. Kỹ thuật viên không cấp tay quyền đang chờ duyệt và không duyệt thay.
5. **Đã giải quyết**: ghi nguyên nhân và cách xử lý, không chỉ ghi "đã xong". Người dùng có 3 ngày để mở lại; sau đó ticket tự đóng.
6. **Mở lại**: ticket quay về đã phân loại, giao lại người xử lý trước đó. Đọc kỹ lý do mở lại, tìm hiểu vì sao cách xử lý trước chưa đủ.

Mỗi lần đổi trạng thái hoặc ghi chú đều lưu thành sự kiện của ticket. Không xóa hay sửa lịch sử.

## Chuyển cấp

- Kỹ thuật viên L1 chuyển lên L2 khi cần chuyên môn mạng hoặc hệ thống, hoặc lên quản trị IT khi thuộc phạm vi HD-001 và HD-004. Ghi rõ đã thử gì và vì sao chuyển.
- Khi người dùng đòi gặp người thật, ticket được tạo kèm tóm tắt hội thoại và đặt cờ chuyển cấp. Người nhận liên hệ người dùng, không bắt họ kể lại từ đầu.
- Ticket thuộc nhóm của người khác trong phòng mà người đó vắng: quản trị IT điều phối lại.

## Ticket trùng và ticket nhiều người cùng báo

Khi nhiều người báo cùng một sự cố, giữ một ticket chính và liên kết các ticket còn lại vào đó. Cập nhật ở ticket chính; thông báo cho các ticket con khi giải quyết xong. Dấu hiệu sự cố diện rộng, như cả phòng mất mạng, nâng ticket chính lên P1 hoặc P2 và báo quản trị IT.

## Quá hạn

Ticket quá hạn giải quyết được đánh dấu cờ quá hạn trên hàng đợi. Mỗi sáng đầu ngày, quản trị IT xem các ticket quá hạn. Người xử lý ghi lý do chậm vào ticket và hẹn thời điểm mới với người dùng. Thời gian chờ người dùng và chờ duyệt không tính vào thời hạn.

## Ghi chú và giao tiếp

- Viết ghi chú để người khác đọc được: hiện tượng, đã làm gì, kết quả, bước tiếp theo.
- Chia ghi chú nội bộ và nội dung gửi người dùng. Không đưa thông tin nội bộ của IT vào phần người dùng thấy.
- Không ghi mật khẩu, mã OTP, khóa truy cập vào ticket.
- Khi hỏi người dùng, không yêu cầu họ đọc mật khẩu hay mã OTP. Xác minh qua thủ tục ở HD-004 nếu cần.
- Tránh cam kết thời hạn ngắn hơn mức SLA khi chưa chắc.

## Kết thúc ca làm việc

Trước 17:30, cập nhật ticket đang xử lý để người đến sau biết tình hình, và xử lý các ticket P1, P2 đang mở. Ticket nhận ngoài giờ được xếp vào đầu giờ làm việc kế tiếp.
