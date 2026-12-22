# Kịch bản trình diễn (khoảng 10 phút)

Thời lượng là ước tính, chưa đo. Chuẩn bị theo [INSTALL.md](INSTALL.md): `LLM_API_KEY` thật (không có khóa thì chỉ chạy được các bước không cần trợ lý), chạy `make db-reset` (xóa dữ liệu cũ) rồi `make demo`, mở `http://127.0.0.1:8000`. `make demo-accounts` in mật khẩu chung.

Cột "Đã chạy" nói bước đó đã được thử khi viết tài liệu (2026-12-22):

- **đã chạy**: thao tác trên giao diện thật, không dùng LLM.
- **chưa chạy với LLM thật**: phụ thuộc câu trả lời của mô hình. Lời agent có thể khác; kết quả ghi là điều mong đợi theo thiết kế.
- **chưa chạy**: chưa thử trên giao diện.

## 1. Hỏi tài liệu khi chưa đăng nhập (1 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Ở trang đăng nhập, bấm **Chat với IT**, bắt đầu hội thoại | Khung chat trống | đã chạy |
| 2 | Gõ: `Wi-Fi công ty của tôi kết nối được nhưng rất chậm, tôi nên làm gì?` | Câu trả lời theo tài liệu, có trích dẫn KB-003; không tạo ticket | chưa chạy với LLM thật |

## 2. Đặt lại mật khẩu bằng OTP (2 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Ở trang đăng nhập, mở **Điện thoại mô phỏng** của NV0029 trong tab khác | Trang điện thoại, chưa có tin nhắn | đã chạy (mở trang điện thoại của một nhân vật khác) |
| 2 | Hội thoại mới khi chưa đăng nhập, gõ: `Em quên mật khẩu máy tính, mã nhân viên của em là NV0029, giúp em đặt lại.` | Hiện ô nhập mã OTP; điện thoại nhận mã | chưa chạy với LLM thật |
| 3 | Nhập mã vào ô **Nhập mã xác minh**, bấm **Xác minh** | Agent báo mật khẩu tạm đã gửi tới điện thoại; ticket đã giải quyết | chưa chạy với LLM thật |

## 3. Xin quyền cần phê duyệt (3 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Đăng nhập nhanh NV0031, hội thoại mới, gõ: `Em cần xem thư mục chứng từ của phòng Kế toán để đối chiếu thanh toán quý 4.` | Ticket ở trạng thái chờ phê duyệt, người duyệt là trưởng phòng Kế toán | chưa chạy với LLM thật |
| 2 | Đăng xuất, đăng nhập nhanh NV0010, vào **Phê duyệt**, mở yêu cầu, bấm **Phê duyệt yêu cầu** | Yêu cầu được thực thi, quyền được cấp | đã chạy (yêu cầu chờ duyệt tạo qua tầng service, không qua agent) |
| 3 | Đăng nhập lại NV0031, mở hội thoại cũ và **Ticket của tôi** | Có thông báo kết quả; ticket đã giải quyết | đã chạy (cùng yêu cầu ở bước 2) |

## 4. Sự cố và cổng IT (2 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Đăng nhập NV0012, gõ: `Máy in tầng 3 của phòng Kế toán không in được, cả phòng đang chờ.` | Agent hỏi thêm hoặc hướng dẫn, rồi tạo ticket sự cố | chưa chạy với LLM thật |
| 2 | Đăng nhập NV0005, vào **Cổng IT**, mở ticket, bấm **Xác nhận ưu tiên** | Ticket chuyển sang đã phân loại | đã chạy (với ticket mẫu) |
| 3 | **Nhận ticket**, rồi **Bắt đầu xử lý** | Người xử lý là NV0005, trạng thái đang xử lý | đã chạy |
| 4 | Ở **Đổi trạng thái** chọn đã giải quyết, bấm **Cập nhật trạng thái** | Trạng thái đã giải quyết, có thông báo | đã chạy |

## 5. Chuyển kỹ thuật viên và hủy ticket trùng (1 phút)

Luồng này không cần LLM trả lời.

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Đăng nhập một nhân vật, hội thoại mới, bấm **Gặp kỹ thuật viên** | Có mã ticket INQ và liên kết tới ticket | đã chạy (với NV0005) |
| 2 | Đăng nhập NV0005, mở ticket đó ở Cổng IT | Ticket trạng thái Mới | đã chạy |
| 3 | Ở **Hủy ticket**, nhập `Trùng với ticket khác`, bấm **Hủy ticket**, xác nhận | Trạng thái đã hủy; không còn thao tác đổi trạng thái | đã chạy (với ticket mẫu khác) |

## 6. Nhật ký kiểm toán (1 phút)

| Bước | Thao tác | Kết quả mong đợi | Đã chạy |
|---|---|---|---|
| 1 | Đăng nhập NV0004, vào **Nhật ký kiểm toán** | Thấy đăng nhập, tạo ticket, đổi trạng thái vừa làm | đã chạy |
| 2 | Nhập **Mã ticket** vừa xử lý rồi nhấn Enter | Chỉ còn dòng của ticket đó | đã chạy |
| 3 | Bấm **Tải CSV** | Tải file theo bộ lọc | kiểm qua HTTP bằng phiên đăng nhập (nội dung đúng bộ lọc); chưa bấm nút lưu file |
