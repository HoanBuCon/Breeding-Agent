# Kịch bản trình diễn (khoảng 12 phút)

Thời lượng là ước tính, chưa đo. Chuẩn bị theo [INSTALL.md](INSTALL.md): `LLM_API_KEY` thật (không có khóa thì chỉ chạy được các bước không cần trợ lý), chạy `make db-reset` (xóa dữ liệu cũ) rồi `make demo`, mở `http://127.0.0.1:8000`. `make demo-accounts` in mật khẩu chung.

Đăng nhập xong, ứng dụng mở **Trang chủ**; các mục dưới đây chọn trên thanh điều hướng. Kịch bản đã chạy một lượt với LLM thật ngày 2026-12-22 trên giao diện trước đợt thiết kế lại (nhãn và vị trí trong bảng đã sửa theo giao diện mới, chưa chạy lại cả lượt), trên Windows, trừ nút lưu file CSV (khi chạy thử, việc đổi nhân vật sau bước đăng nhập đầu tiên gọi thẳng API đăng nhập nhanh). Cột "Đã chạy" ghi điều quan sát được. Lời agent và số câu hỏi lại có thể khác ở lần chạy sau; bước ghi **LLM** phụ thuộc câu trả lời của mô hình.

## 1. Hỏi tài liệu khi chưa đăng nhập (1 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Ở trang đăng nhập, bấm **Chat với IT**, bắt đầu hội thoại | Khung chat trống | đã chạy |
| 2 | Gõ: `Wi-Fi công ty của tôi kết nối được nhưng rất chậm, tôi nên làm gì?` | Agent hỏi lại phạm vi và mức gấp, hoặc hướng dẫn ngay | đã chạy (LLM): agent hỏi lại |
| 3 | Nếu agent hỏi lại, gõ: `Chỉ mình tôi bị, tôi vẫn làm việc được và không gấp.` | Các bước xử lý có trích dẫn KB-003; không tạo ticket | đã chạy (LLM) |

## 2. Đặt lại mật khẩu bằng OTP (2 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Ở trang đăng nhập, mở **Điện thoại mô phỏng** của NV0029 trong tab khác | Trang điện thoại, chưa có tin nhắn | đã chạy |
| 2 | Hội thoại mới khi chưa đăng nhập, gõ: `Em quên mật khẩu máy tính, mã nhân viên của em là NV0029, giúp em đặt lại.` | Hiện ô nhập mã OTP; điện thoại nhận mã | đã chạy (LLM) |
| 3 | Nhập mã vào ô **Nhập mã xác minh**, bấm **Xác minh** | Agent báo mật khẩu tạm đã gửi tới điện thoại; ticket đã giải quyết | đã chạy (LLM): REQ-000001 |

## 3. Xin quyền cần phê duyệt (3 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Đăng nhập nhanh NV0031, hội thoại mới, gõ: `Em cần xem thư mục chứng từ của phòng Kế toán để đối chiếu thanh toán quý 4.` | Ticket ở trạng thái chờ phê duyệt, người duyệt là trưởng phòng Kế toán | đã chạy (LLM) |
| 2 | Đăng xuất, đăng nhập nhanh NV0010, vào **Phê duyệt**, mở yêu cầu, bấm **Phê duyệt yêu cầu** | Yêu cầu được thực thi, quyền được cấp | đã chạy |
| 3 | Đăng nhập lại NV0031, mở hội thoại cũ và **Ticket của tôi** | Có thông báo kết quả; ticket đã giải quyết | đã chạy |

## 4. Sự cố và hàng đợi IT (2 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Đăng nhập NV0012, gõ: `Máy in tầng 3 của phòng Kế toán không in được, cả phòng đang chờ.` | Agent hướng dẫn kiểm tra máy in, có trích dẫn KB-004, và hỏi kết quả | đã chạy (LLM) |
| 2 | Gõ: `Máy báo kẹt giấy nhưng bên trong không có giấy, em đã hủy lệnh in lại vẫn không được. Nhờ IT xử lý giúp.` | Agent tạo ticket sự cố, báo ưu tiên và hạn xử lý | đã chạy (LLM): INC-000001, P2 |
| 3 | Đăng nhập NV0005, vào **Hàng đợi**, mở ticket, bấm **Xác nhận ưu tiên** | Ticket chuyển sang đã phân loại | đã chạy |
| 4 | **Nhận ticket này**, rồi **Bắt đầu xử lý** | Người xử lý là NV0005, trạng thái đang xử lý | đã chạy |
| 5 | Ở **Đổi trạng thái** chọn đã giải quyết, bấm **Cập nhật** | Trạng thái đã giải quyết, có thông báo | đã chạy |

## 5. Chuyển kỹ thuật viên và hủy ticket (1 phút)

Luồng này không cần LLM trả lời.

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Đăng nhập một nhân vật, hội thoại mới, bấm **Gặp kỹ thuật viên** | Có mã ticket INQ và liên kết tới ticket | đã chạy (với NV0005) |
| 2 | Đăng nhập NV0005, mở ticket đó từ **Hàng đợi** | Ticket trạng thái Mới | đã chạy |
| 3 | Ở **Hủy ticket**, nhập `Không còn cần hỗ trợ`, bấm **Hủy ticket**, xác nhận | Trạng thái đã hủy; không còn thao tác đổi trạng thái | đã chạy. Ticket trùng dùng mục **Đánh dấu trùng**, không có trong lượt này |

## 6. Nhật ký kiểm toán (1 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Đăng nhập NV0004, vào **Nhật ký kiểm toán** | Thấy đăng nhập, tạo ticket, đổi trạng thái vừa làm | đã chạy |
| 2 | Bấm **Thêm bộ lọc**, nhập **Mã ticket** vừa xử lý rồi nhấn Enter | Chỉ còn dòng của ticket đó | đã chạy |
| 3 | Bấm **Tải CSV** | Tải file theo bộ lọc | kiểm qua HTTP bằng phiên đăng nhập (nội dung đúng bộ lọc); chưa bấm nút lưu file |

## 7. Tiếp nhận rồi cho nghỉ việc (2 phút)

Không cần LLM. Cần `make db-reset` nếu NV0019 đã được tiếp nhận trước đó. Luồng này có test tự động trên dữ liệu seed.

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Đăng nhập nhanh NV0007 (HR), vào **Nhân sự**, tìm NV0019, bấm **Tiếp nhận** | Hộp thoại hỏi số điện thoại vì hồ sơ chưa có thiết bị | đã chạy |
| 2 | Nhập `0912 345 678`, bấm **Tiếp nhận** | Thông báo kèm mã ticket REQ | đã chạy (số `0000 123 4567`) |
| 3 | Đăng xuất, mở **Điện thoại mô phỏng** của NV0019 trong tab khác | Có tin nhắn mật khẩu tạm | kiểm qua API; chưa mở trang điện thoại |
| 4 | Đăng nhập NV0019 bằng tên đăng nhập và mật khẩu tạm, đổi mật khẩu | Vào được ứng dụng | đã đăng nhập, được đưa tới trang đổi mật khẩu; bước đổi chưa bấm tay |
| 5 | Đăng nhập lại NV0007, **Nhân sự**, NV0019, **Cho nghỉ việc**, xác nhận | Tài khoản vô hiệu; liên kết điện thoại biến mất khỏi trang đăng nhập | đã chạy; liên kết kiểm qua API |
