---
code: KB-008
title: Máy tính chậm hoặc ứng dụng báo lỗi
kind: troubleshooting
visibility: internal
owner: NV0005
version: "1.0"
effective_date: 2026-01-05
source_note: Tài liệu giả lập do dự án soạn
---

## Khi nào dùng hướng dẫn này

Dùng khi máy tính do công ty cấp chạy chậm, treo, quạt kêu to liên tục, hoặc một ứng dụng cụ thể (Office, trình duyệt, phần mềm nghiệp vụ) tự đóng, đứng hình hoặc báo lỗi.

## Phân biệt hai tình huống

- **Chậm toàn máy**: mọi thao tác đều ì ạch, kể cả mở thư mục.
- **Chỉ một ứng dụng lỗi**: các ứng dụng khác vẫn chạy bình thường.

Việc phân biệt này quyết định nhóm xử lý: lỗi một ứng dụng thuộc nhóm phần mềm, do kỹ thuật viên hệ thống L2 xử lý; chậm toàn máy thuộc nhóm máy tính, do kỹ thuật viên L1 xử lý.

## Khi cả máy chậm

1. Lưu công việc rồi khởi động lại máy. Máy chạy nhiều ngày liền mà không khởi động lại thường tích tụ tiến trình chạy ngầm.
2. Mở Quản lý tác vụ (Ctrl+Shift+Esc). Ở thẻ Tiến trình, sắp xếp theo CPU, Bộ nhớ và Ổ đĩa để xem ứng dụng nào ngốn tài nguyên. Đóng ứng dụng bạn không cần.
3. Kiểm tra ổ đĩa. Nếu ổ C còn dưới khoảng 10% dung lượng trống, máy chậm rõ rệt. Xóa tệp tải về không cần, dọn thùng rác, chuyển tệp lớn lên thư mục chung của phòng.
4. Kiểm tra cập nhật hệ điều hành đang chạy nền. Nếu máy báo đang cập nhật, hãy để hoàn tất và khởi động lại.
5. Số trình duyệt mở nhiều thẻ có thể chiếm hàng gigabyte bộ nhớ. Đóng bớt thẻ.
6. Nếu máy nóng và quạt chạy hết công suất, đặt máy ở chỗ thoáng, không để trên chăn hoặc đệm.

## Khi một ứng dụng lỗi

1. Ghi lại nguyên văn thông báo lỗi và mã lỗi, hoặc chụp màn hình.
2. Đóng hẳn ứng dụng (kiểm tra trong Quản lý tác vụ rằng không còn tiến trình), mở lại.
3. Khởi động lại máy rồi thử lại.
4. Thử với một tệp khác để biết lỗi do tệp hay do ứng dụng.
5. Nếu ứng dụng đòi kích hoạt hoặc báo hết hạn giấy phép, đây là vấn đề giấy phép chứ không phải lỗi kỹ thuật; hãy báo IT, đừng tự tìm cách kích hoạt.
6. Với trình duyệt, thử mở chế độ ẩn danh. Nếu hết lỗi, nguyên nhân thường là tiện ích mở rộng hoặc bộ nhớ đệm; xóa bộ nhớ đệm và tắt tiện ích.

## Những việc không nên làm

- Không cài phần mềm tối ưu hóa máy hay phần mềm diệt virus bên ngoài. Chúng có thể làm máy chậm hơn và xung đột với phần mềm bảo mật của công ty.
- Không dùng công cụ kích hoạt bản quyền lậu hay bản crack. Các công cụ này bị cấm vì vi phạm bản quyền và thường chứa mã độc.
- Không cài ứng dụng điều khiển từ xa bên ngoài như TeamViewer.
- Không tự tháo máy hoặc nâng cấp phần cứng.

## Khi nào cần tạo ticket

Tạo ticket nếu đã khởi động lại và máy vẫn chậm, hoặc ứng dụng vẫn lỗi sau các bước trên, hoặc lỗi lặp lại nhiều lần mỗi ngày. Hãy ghi:

- Tên máy (dán ở mặt dưới hoặc mặt sau máy) và hệ điều hành.
- Ứng dụng nào lỗi, phiên bản nếu biết, thông báo lỗi nguyên văn.
- Lỗi bắt đầu từ khi nào, có thay đổi gì trước đó (vừa cập nhật, vừa cài phần mềm, vừa làm đổ nước).
- Bạn còn làm việc được không. Nếu hoàn toàn không làm việc được, hãy nói rõ vì mức ưu tiên cao hơn khi người dùng bị gián đoạn công việc.
- Một mình bạn hay nhiều người cùng bị lỗi tương tự.

IT làm việc 08:00 đến 17:30, thứ Hai đến thứ Sáu và không trực ngoài giờ. Nếu lỗi chặn hoàn toàn công việc, hãy báo sớm trong giờ làm việc để ticket được ưu tiên đúng mức.
