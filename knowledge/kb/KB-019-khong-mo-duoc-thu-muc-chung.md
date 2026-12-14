---
code: KB-019
title: Không mở được thư mục chung (bị từ chối truy cập)
kind: troubleshooting
visibility: internal
owner: NV0005
version: "1.0"
effective_date: 2026-01-05
source_note: Tài liệu giả lập do dự án soạn
---

## Khi nào dùng hướng dẫn này

Dùng khi bạn mở một thư mục chung của công ty và gặp thông báo "Bị từ chối truy cập", "Bạn không có quyền", hoặc thư mục từng mở được nay không mở nữa. Nếu thông báo là không tìm thấy đường dẫn hay không có mạng, nguyên nhân khác: xem phần phân biệt bên dưới. Nguyên tắc cấp quyền nằm ở CS-002.

## Phân biệt các thông báo

- **Bị từ chối truy cập**: đường truyền tốt, nhưng tài khoản của bạn chưa có quyền với thư mục đó.
- **Không tìm thấy đường dẫn hoặc hết thời gian chờ**: nghi ngờ mạng. Nếu bạn ở ngoài văn phòng, kết nối VPN trước (xem KB-002). Nếu ở văn phòng, kiểm tra Wi-Fi hoặc dây mạng (KB-003, KB-011).
- **Yêu cầu đăng nhập lại liên tục**: có thể bạn vừa đổi mật khẩu công ty. Đăng nhập lại bằng mật khẩu mới. Tài khoản bị khóa xem KB-001.

## Thư mục nào ai có sẵn quyền

Mọi nhân viên có quyền vào Thư mục Chung toàn công ty. Thư mục có độ nhạy bình thường của chính phòng bạn được cấp ngay khi xin, ví dụ Thư mục Chứng từ Kế toán cho phòng Kế toán hoặc Thư mục Tài liệu Kỹ thuật cho phòng Kỹ thuật và Phát triển sản phẩm. Một số phòng còn được cấp sẵn quyền vào thư mục chính của mình ngay khi vào phòng.

Cần chủ sở hữu duyệt trong các trường hợp sau:

- Thư mục có độ nhạy cao như Thư mục Bảng lương, Thư mục Hồ sơ nhân sự, Thư mục Hợp đồng Kinh doanh.
- Thư mục của phòng khác phòng bạn.
- Kho mã nguồn (xem KB-020) và hộp thư chung.

Vì vậy nhân viên không tự xem được thư mục chứa lương, hồ sơ cá nhân hay hợp đồng của phòng khác nếu chưa được duyệt.

## Các bước tự kiểm tra

1. Xác nhận bạn mở đúng thư mục. Tên gần giống nhau dễ gây nhầm giữa thư mục của phòng bạn và của phòng khác.
2. Kiểm tra bạn đang đăng nhập máy bằng đúng tài khoản công ty của mình, không phải tài khoản dùng chung hay tài khoản cũ.
3. Nếu bạn vừa chuyển phòng, quyền của phòng cũ đã được thu hồi và bạn có quyền mặc định của phòng mới (CS-002). Cần quyền cũ thì phải xin lại.
4. Nếu quyền vừa được duyệt hoặc vừa được cấp, đăng xuất rồi đăng nhập lại, hoặc khởi động lại máy, để máy nhận quyền mới.
5. Hỏi một đồng nghiệp cùng phòng xem họ có mở được không. Nếu họ mở được, bạn chưa được cấp quyền; nếu họ cũng không mở được, đây có thể là sự cố chung.

## Cách xin quyền

1. Chat với trợ lý IT, nêu tên thư mục cần vào và lý do công việc cụ thể.
2. Thư mục bình thường thuộc phòng bạn hoặc toàn công ty: quyền được cấp ngay.
3. Thư mục có độ nhạy cao hoặc thuộc phòng khác: yêu cầu gửi tới chủ sở hữu thư mục (mặc định là trưởng phòng của phòng sở hữu). Trưởng phòng của bạn được thông báo để nắm tình hình. Khi được duyệt, hệ thống tự cấp quyền; không cần chờ nhân viên IT làm thủ công.
4. Nếu chủ sở hữu trùng với bạn hoặc không còn hoạt động, yêu cầu chuyển cho quản lý trực tiếp của bạn, rồi Giám đốc.

Quyền chỉ cấp cho đúng bạn và đúng yêu cầu đó; không xin hộ người khác.

## Điều không nên làm

- Không nhờ đồng nghiệp chép tệp từ thư mục bạn chưa có quyền, và không dùng tài khoản của họ để vào. Việc này vi phạm quy định bảo vệ thông tin (CS-008).
- Không chép dữ liệu thư mục sang USB hay ổ cứng di động (CS-007).

## Khi nào cần tạo ticket

Yêu cầu quyền nên làm qua chat. Chọn "Gặp kỹ thuật viên" khi: tài nguyên không có trong danh sách trợ lý đưa ra; bạn cho rằng việc cấp quyền bị từ chối nhầm; bạn đã được duyệt mà vẫn không vào được sau khi đăng nhập lại. Ticket thuộc nhóm quyền truy cập, danh mục con thư mục chung, do kỹ thuật viên hỗ trợ L1 xử lý. Hãy ghi:

- Tên thư mục chính xác, thông báo lỗi nguyên văn.
- Bạn ở văn phòng hay kết nối VPN.
- Quyền từng dùng được hay chưa bao giờ có; thời điểm bắt đầu lỗi.
- Mã yêu cầu hoặc ticket xin quyền trước đó nếu có.

IT làm việc từ 08:00 đến 17:30, thứ Hai đến thứ Sáu và không trực ngoài giờ.
