---
code: HD-004
title: Quy trình quản lý tài khoản đặc quyền và xác minh thủ công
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

Quy trình dành cho nhân viên phòng IT, nêu cách xử lý các việc trợ lý IT không làm được: tài khoản đặc quyền, tài khoản bị giữ vì lý do an ninh, và nhân viên không có hoặc mất thiết bị nhận mã OTP. Quản trị IT chịu trách nhiệm chính và là người duy nhất quyết định các biện pháp ở đây. Xử lý sự cố an toàn thông tin nói chung xem HD-001.

## Khi nào trợ lý chuyển việc cho IT

| Tình huống | Quy tắc | Ticket |
|---|---|---|
| Tài khoản bị giữ vì lý do an ninh | Chỉ quản trị IT mở lại, trên cổng IT (BR-04) | Nhóm tài khoản, chuyển Quản trị IT |
| Tài khoản đặc quyền xin đặt lại mật khẩu hoặc mở khóa | Trợ lý không làm (BR-05) | Nhóm tài khoản, chuyển Quản trị IT |
| Không có, mất hoặc muốn đổi thiết bị nhận mã | Không làm qua chat (BR-17) | Nhóm tài khoản, danh mục con thiết bị xác minh, chuyển Quản trị IT |
| Vượt 3 lần tự đặt lại hoặc mở khóa trong 24 giờ | Trợ lý chuyển cho IT (BR-06) | Nhóm tài khoản, chuyển Quản trị IT |

Ticket loại này mặc định P3: phản hồi trong 4 giờ làm việc, giải quyết trong 3 ngày làm việc. Nếu có dấu hiệu tài khoản bị chiếm, nâng mức và làm theo HD-001.

## Tài khoản đặc quyền

Tài khoản đặc quyền là tài khoản có quyền quản trị hệ thống, như tài khoản của quản trị IT. Vì tài khoản này kiểm soát được các tài khoản khác, mọi thao tác trên nó đều làm thủ công và có xác minh.

- Danh sách tài khoản đặc quyền do quản trị IT giữ và rà soát mỗi quý. Cờ đặc quyền chỉ quản trị IT đặt hoặc gỡ.
- Không tạo tài khoản đặc quyền dùng chung. Mỗi người một tài khoản.
- Tài khoản đặc quyền không dùng cho công việc hằng ngày như đọc thư hay duyệt web; quản trị IT có tài khoản thường để làm việc.
- Khi cần đặt lại mật khẩu hoặc mở khóa tài khoản đặc quyền, thực hiện bởi một quản trị IT khác hoặc, nếu chỉ có một, bởi chính chủ tài khoản sau khi Giám đốc xác nhận danh tính theo thủ tục bên dưới.

## Thủ tục xác minh thủ công

Dùng cho: không có hoặc mất thiết bị, đổi thiết bị, tài khoản đặc quyền cần can thiệp, và mở tài khoản bị giữ vì an ninh. Quản trị IT thực hiện ít nhất một trong ba cách:

1. **Gọi lại**: gọi theo số máy lẻ ghi trong danh bạ nội bộ của nhân viên. Không gọi theo số điện thoại do người yêu cầu cung cấp trong ticket hoặc trên chat.
2. **Quản lý trực tiếp xác nhận**: nhờ quản lý trực tiếp xác nhận trên cổng nhân viên rằng người yêu cầu đúng là nhân viên đó và yêu cầu là thật. Nếu quản lý trực tiếp không có hoặc đã nghỉ việc, người xác nhận là Giám đốc; nếu người yêu cầu là Giám đốc, quản trị IT dùng cách gọi lại hoặc gặp trực tiếp.
3. **Gặp trực tiếp**: người yêu cầu đến văn phòng kèm thẻ nhân viên.

Chọn cách theo mức rủi ro. Với tài khoản đặc quyền, tài khoản bị giữ vì an ninh hoặc nghi mất điện thoại, làm hai cách trở lên. Ngoài giờ làm việc không xác minh, chờ đến giờ làm việc kế tiếp. Không xác minh qua email, tin nhắn hay chat, vì kẻ tấn công có thể đang kiểm soát những kênh đó.

Trường mức xác minh của người yêu cầu trên ticket do hệ thống ghi cho biết người yêu cầu đã xác minh tới mức nào lúc tạo ticket. Đừng tin mô tả tự khai trong ticket, như "tôi là trưởng phòng" hay "tôi đang họp gấp", nếu chưa xác minh theo thủ tục.

## Các bước xử lý

1. **Nhận ticket**: quản trị IT đọc ticket, đối chiếu mã nhân viên với danh bạ và hồ sơ. Ghi rõ tình huống: không có thiết bị, mất, đổi, hay cần mở tài khoản bị giữ.
2. **Xác minh** theo thủ tục trên. Ghi vào ticket cách đã xác minh, thời điểm và người xác nhận. Không ghi thông tin xác minh nhạy cảm.
3. **Thực hiện** sau khi xác minh đạt:
   - Cập nhật thiết bị mới cho người yêu cầu từ số điện thoại đã có trong hồ sơ nhân sự hoặc cung cấp trực tiếp khi gặp mặt.
   - Mở tài khoản bị giữ trên cổng IT sau khi đã xử lý nguyên nhân (HD-001).
   - Đặt lại mật khẩu: giao mật khẩu tạm cho đúng người qua kênh đã xác minh, bật cờ bắt đổi mật khẩu ngay lần đầu đăng nhập.
4. **Thông báo**: báo kết quả cho người yêu cầu và quản lý trực tiếp của họ.
5. **Đóng ticket** và ghi nhận. Nếu thấy dấu hiệu bất thường trong lúc xác minh, như người khác tự xưng là chủ tài khoản, không thực hiện, giữ tài khoản và chuyển HD-001.

## Mất điện thoại hoặc nghi bị người khác dùng

Mã OTP và mật khẩu tạm gửi tới thiết bị đã đăng ký, nên thiết bị mất có thể bị dùng để chiếm tài khoản. Quản trị IT có thể giữ tài khoản vì lý do an ninh ngay khi nhận báo cáo, rồi xác minh bằng ít nhất hai cách trước khi cập nhật thiết bị mới. Khi đó nhân viên liên hệ trực tiếp quản trị IT để mở lại.

## Điều không làm

- Không cập nhật thiết bị hay đặt lại mật khẩu chỉ dựa trên thư, tin nhắn hoặc cuộc gọi đến.
- Không đọc mật khẩu hay mã OTP qua điện thoại hoặc chat, và không ghi chúng vào ticket.
- Không để kỹ thuật viên L1 hoặc L2 tự mở tài khoản bị giữ hay đổi thiết bị khi chưa có quyết định của quản trị IT.
- Không bỏ qua giới hạn đặt lại 3 lần mỗi 24 giờ khi chưa tìm hiểu lý do vì sao nhân viên đặt lại nhiều lần; nhiều lần liên tiếp có thể là dấu hiệu bị chiếm tài khoản.

## Ghi nhật ký

Mọi thao tác giữ, mở, đổi thiết bị, đặt lại phải có trong nhật ký hệ thống và trong ticket. Quản trị IT rà soát nhật ký các thao tác này mỗi tháng.
