---
code: HD-001
title: Quy trình xử lý sự cố an toàn thông tin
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

Quy trình dành cho nhân viên phòng IT khi tiếp nhận báo cáo về thư lừa đảo, lộ mật khẩu hoặc mã OTP, nghi ngờ tài khoản bị chiếm, máy nhiễm mã độc hay rò rỉ dữ liệu. Quản trị IT chịu trách nhiệm chính và quyết định các biện pháp mạnh như giữ tài khoản.

## Nguồn tiếp nhận

- Nhân viên báo qua trợ lý IT hoặc nút gặp kỹ thuật viên, danh mục email, danh mục con thư rác và lừa đảo.
- Hệ thống tự tạo ticket cảnh báo khi một nguồn bị chặn vì xin mã OTP hoặc nhập sai quá giới hạn, hoặc khi một nhân viên bị khóa xác minh 24 giờ.
- Kỹ thuật viên tự phát hiện khi xử lý ticket khác.

Ticket cảnh báo do hệ thống tạo có mức ưu tiên P2. Mỗi nhân viên có tối đa một ticket cảnh báo mỗi 24 giờ để tránh làm ngập hàng đợi.

## Phân loại mức độ

Đánh giá nhanh bằng ba câu hỏi:

1. Có thông tin đăng nhập hoặc mã OTP đã bị lộ không?
2. Có dấu hiệu tài khoản đã bị dùng bởi người khác không (đăng nhập lạ, thư gửi đi lạ, quyền thay đổi lạ)?
3. Có nhiều người hoặc dữ liệu nhạy cảm bị ảnh hưởng không?

Nếu câu trả lời cho câu hai hoặc câu ba là có, nâng lên P1 (phản hồi trong 30 phút làm việc, giải quyết trong 4 giờ làm việc). Nếu chỉ có thư nghi ngờ nhưng chưa ai thao tác, giữ mức P2 (phản hồi trong 1 giờ, giải quyết trong 1 ngày làm việc).

## Các bước xử lý

1. **Ghi nhận**: mở hoặc cập nhật ticket, ghi chính xác ai báo, lúc nào, và các hành động người báo đã làm. Văn bản agent tóm tắt chỉ là tham khảo, cần đối chiếu lại với người báo.
2. **Khoanh vùng**: xác định tài khoản và máy bị ảnh hưởng, và các hộp thư hoặc thư mục họ có quyền truy cập.
3. **Cô lập**:
   - Nếu nghi tài khoản bị chiếm, quản trị IT chuyển tài khoản sang trạng thái giữ vì lý do an ninh. Chỉ quản trị IT mở lại được, trên cổng IT. Trợ lý không mở khóa loại này.
   - Nếu máy nhiễm mã độc, yêu cầu ngắt mạng nhưng giữ máy bật để bảo toàn bằng chứng.
4. **Bảo toàn bằng chứng**: lưu thư gốc (tiêu đề đầy đủ), ảnh chụp màn hình, thời điểm, nhật ký đăng nhập. Không xóa thư gốc cho đến khi đã lưu.
5. **Xử lý gốc**:
   - Đặt lại mật khẩu sau khi xác minh chủ tài khoản bằng thủ tục xác minh thủ công nếu thiết bị nhận mã cũng có thể đã bị lộ.
   - Thu hồi các quyền cấp bất thường trong khoảng nghi ngờ.
   - Xóa thư lừa đảo khỏi các hộp thư khác, chặn người gửi.
6. **Thông báo**: báo cho trưởng phòng của nhân viên bị ảnh hưởng. Với sự cố ảnh hưởng nhiều người hoặc dữ liệu nhạy cảm, quản trị IT báo Giám đốc trong vòng 4 giờ làm việc. Nếu có thể liên quan dữ liệu cá nhân, Giám đốc quyết định nghĩa vụ báo cáo bên ngoài theo quy định hiện hành.
7. **Khôi phục**: mở lại tài khoản sau khi xác minh, bắt đổi mật khẩu, hướng dẫn nhân viên kiểm tra lại các thiết bị.
8. **Đóng ticket và rút kinh nghiệm**: ghi nguyên nhân, biện pháp, thời gian xử lý. Nếu là chiến dịch lừa đảo mới, gửi cảnh báo nội bộ.

## Giờ làm việc và ngoài giờ

Phòng IT không trực ngoài giờ 08:00 đến 17:30, thứ Hai đến thứ Sáu. Báo cáo gửi ngoài giờ được xử lý vào đầu giờ làm việc kế tiếp. Với sự cố nghiêm trọng xảy ra ngoài giờ, quản trị IT có thể xử lý ngay nếu nhận được thông báo và tự đánh giá cần thiết.

## Vai trò

- Quản trị IT: quyết định giữ tài khoản, mở lại, liên hệ Giám đốc, chịu trách nhiệm kết quả.
- Kỹ thuật viên mạng và hệ thống (L2): khoanh vùng, thu thập nhật ký, xử lý kỹ thuật.
- Kỹ thuật viên L1: tiếp nhận, hướng dẫn nhân viên các bước ban đầu, cập nhật ticket.

## Ghi chép

Mọi bước giữ, mở, đặt lại phải ghi vào ticket và nhật ký hệ thống. Không ghi mật khẩu hay mã OTP vào ticket.
