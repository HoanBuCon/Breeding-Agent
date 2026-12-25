---
code: KB-002
title: VPN không kết nối được hoặc bị ngắt liên tục
kind: troubleshooting
visibility: internal
owner: NV0006
version: "1.0"
effective_date: 2026-01-05
source_note: Tài liệu giả lập do dự án soạn
---

## Khi nào dùng hướng dẫn này

Dùng khi bạn làm việc từ xa hoặc ngoài văn phòng và ứng dụng VPN của công ty không kết nối được, kết nối rồi tự ngắt, hoặc đã kết nối nhưng không vào được thư mục chung và hệ thống nội bộ.

## Triệu chứng

- Ứng dụng VPN quay mãi ở trạng thái "đang kết nối" rồi báo hết thời gian chờ.
- Báo sai tên đăng nhập hoặc mật khẩu.
- Báo bạn chưa được cấp quyền dùng VPN.
- Kết nối được nhưng chỉ vài phút sau thì ngắt.
- Đã kết nối nhưng không mở được thư mục chung hoặc trang nội bộ.

## Các bước kiểm tra

1. Mở trình duyệt và vào một trang web bên ngoài để chắc chắn mạng Internet đang hoạt động. Nếu không có Internet, xem hướng dẫn về mạng và Wi-Fi trước.
2. Kiểm tra ngày giờ trên máy. Đồng hồ lệch nhiều so với giờ thật có thể làm kết nối bị từ chối. Bật tự động đồng bộ giờ.
3. Đóng các ứng dụng VPN khác đang chạy, nếu có. Công ty chỉ hỗ trợ ứng dụng VPN do IT cài đặt; các phần mềm điều khiển từ xa bên ngoài như TeamViewer bị cấm cài.
4. Kiểm tra địa chỉ máy chủ trong ứng dụng là vpn.endfield.local. Nếu khác, sửa lại hoặc cài lại ứng dụng theo bản IT cung cấp.
5. Đăng nhập bằng đúng tên đăng nhập và mật khẩu tài khoản công ty. Nếu báo sai mật khẩu, thử đăng nhập cổng nhân viên để xác nhận mật khẩu. Nếu tài khoản bị khóa, xem hướng dẫn KB-001.
6. Đổi mạng để loại trừ nguyên nhân tại mạng nhà: thử chia sẻ mạng từ điện thoại. Một số mạng công cộng hoặc mạng khách sạn chặn VPN.
7. Tắt rồi bật lại kết nối Wi-Fi, khởi động lại ứng dụng VPN, sau cùng khởi động lại máy.
8. Nếu VPN ngắt sau vài phút, ghi lại thời điểm ngắt, bạn đang dùng Wi-Fi hay cáp mạng, và có đang dùng tải lên hoặc tải xuống dung lượng lớn không.

## Báo chưa được cấp quyền VPN

VPN là tài nguyên dùng chung toàn công ty. Nhân viên đã đăng nhập có thể yêu cầu quyền VPN qua chat; yêu cầu thuộc loại cấp ngay, không cần duyệt (xem CS-002). Phòng Kỹ thuật và Phát triển sản phẩm và phòng IT đã có sẵn quyền này. Tài khoản đã bị vô hiệu hóa không được cấp quyền.

## Khi nào cần tạo ticket

Tạo ticket khi đã làm đủ các bước trên mà vẫn lỗi. Nhóm xử lý là kỹ thuật viên mạng (L2). Hãy ghi:

- Mã nhân viên và tên đăng nhập.
- Đang ở đâu (nhà, quán cà phê, khách hàng) và mạng đang dùng.
- Nội dung thông báo lỗi nguyên văn, hoặc chụp màn hình có thể xem được.
- Các bước bạn đã thử và kết quả.
- Lỗi chỉ xảy ra với bạn hay với đồng nghiệp khác cùng chỗ.

Nếu cả nhóm hoặc cả phòng cùng không kết nối được, hãy nói rõ, vì mức ưu tiên được tính theo số người bị ảnh hưởng và việc có làm việc được hay không. Ticket được phản hồi và xử lý trong giờ làm việc 08:00 đến 17:30, thứ Hai đến thứ Sáu theo thời hạn của mức ưu tiên. Khi ticket chuyển sang chờ bạn bổ sung thông tin, đồng hồ giải quyết tạm dừng.

## Điều không nên làm

Không cài phần mềm điều khiển từ xa ngoài danh mục để thay VPN. Không chia sẻ tài khoản công ty cho người khác dùng VPN.
