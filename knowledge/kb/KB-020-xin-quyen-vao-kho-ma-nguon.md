---
code: KB-020
title: Xin quyền vào kho mã nguồn
kind: howto
visibility: internal
owner: NV0004
version: "1.0"
effective_date: 2026-01-05
source_note: Tài liệu giả lập do dự án soạn
---

## Khi nào dùng hướng dẫn này

Dùng khi bạn cần đọc hoặc đóng góp vào Kho mã nguồn sản phẩm của công ty và chưa có quyền, hoặc quyền đã bị thu hồi sau khi bạn chuyển phòng. Nguyên tắc chung về cấp quyền nằm ở CS-002.

## Vì sao kho mã nguồn luôn cần duyệt

Kho mã nguồn sản phẩm thuộc phòng Kỹ thuật và Phát triển sản phẩm và được xếp vào tài nguyên có độ nhạy cao. Mã nguồn là tài sản cốt lõi của công ty, nên mọi yêu cầu vào kho đều cần chủ sở hữu duyệt, kể cả khi người xin thuộc phòng Kỹ thuật và Phát triển sản phẩm. Quyền mặc định của phòng này gồm Thư mục Tài liệu Kỹ thuật và VPN, không gồm kho mã nguồn.

## Cách xin quyền

1. Chat với trợ lý IT: "Tôi cần quyền vào Kho mã nguồn sản phẩm".
2. Nêu lý do cụ thể. Một lý do tốt cho biết bạn tham gia việc gì, cần đọc hay cần ghi, và cần trong bao lâu. Ví dụ: "Tham gia sửa lỗi module báo giá trong 3 tuần, cần đọc và đẩy mã lên nhánh của mình". Lý do chung chung như "để làm việc" dễ bị người duyệt hỏi lại.
3. Trợ lý kiểm tra tài khoản của bạn đang hoạt động, tìm đúng tài nguyên, rồi tạo yêu cầu duyệt. Trợ lý không cấp quyền trực tiếp.
4. Chủ sở hữu kho nhận yêu cầu trên cổng nhân viên, đọc lý do bạn nêu nguyên văn rồi duyệt hoặc từ chối kèm ghi chú.
5. Khi được duyệt, hệ thống tự cấp quyền cho đúng bạn, đúng yêu cầu đó. Không cần nhân viên IT làm thủ công. Bạn nhận thông báo kết quả trong hội thoại và trong ticket.

Trưởng phòng của bạn được thông báo về yêu cầu để nắm tình hình, nhưng không phải người quyết định nếu không phải chủ sở hữu.

## Nếu chủ sở hữu không duyệt được

Người duyệt không được là chính người xin và phải đang hoạt động. Nếu chủ sở hữu kho không còn hoạt động hoặc chính là bạn, yêu cầu chuyển cho quản lý trực tiếp của bạn; nếu cũng không có, chuyển cho Giám đốc; nếu bạn là Giám đốc thì trưởng phòng IT duyệt. Trưởng phòng được xác định theo hồ sơ phòng ban, không theo vai trò trên hệ thống. Cần bàn giao quyền sở hữu kho khi chủ sở hữu nghỉ việc; đó là việc của trưởng phòng (CS-002).

## Sau khi có quyền

- Làm việc từ xa cần kết nối VPN của công ty (CS-006). Quyền vào VPN cấp ngay cho mọi nhân viên, xem KB-002.
- Không chép mã nguồn sang USB, ổ cứng di động hay dịch vụ lưu trữ ngoài (CS-007, CS-008).
- Không chia sẻ thông tin đăng nhập hoặc khóa truy cập của bạn. Nghi lộ thì đổi ngay và báo IT.
- Quyền được rà soát định kỳ bởi chủ sở hữu và có thể bị thu hồi khi không còn cần.

## Khi bị từ chối

Đọc ghi chú của người duyệt trong ticket. Nếu lý do là thiếu thông tin, gửi lại yêu cầu mới với lý do rõ hơn hoặc trao đổi trực tiếp với người duyệt. Một yêu cầu bị từ chối không tự chuyển thành quyền ở nơi khác.

## Khi nào cần tạo ticket

Chọn "Gặp kỹ thuật viên" nếu trợ lý không tìm thấy kho bạn cần, nếu bạn được duyệt mà vẫn không vào được, hoặc nếu bạn cho rằng yêu cầu bị từ chối nhầm. Ticket thuộc nhóm quyền truy cập, danh mục con kho mã nguồn, do kỹ thuật viên L1 xử lý. Hãy ghi:

- Tên kho, lý do công việc, quyền cần (đọc hoặc ghi) và thời gian cần dùng.
- Mã ticket hoặc yêu cầu duyệt trước đó.
- Thông báo lỗi khi bạn thử truy cập, nguyên văn.
- Bạn đang ở văn phòng hay kết nối VPN.

IT làm việc 08:00 đến 17:30, thứ Hai đến thứ Sáu và không trực ngoài giờ. Thời gian ticket chờ duyệt không tính vào thời hạn xử lý của IT.
