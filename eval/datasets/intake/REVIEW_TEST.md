# Duyệt nhanh bộ D2 tiếp nhận, tập test (30 mẫu)

CHỈ NGƯỜI DUYỆT ĐỌC. Không đọc file này, cũng không đọc `test.jsonl`, khi chỉnh prompt hoặc code. Cột "Duyệt" để chủ dự án điền.

| Mã | Câu mở đầu | Dịch vụ | Danh mục | Danh mục con | Impact | Urgency | Nhánh | Duyệt |
|---|---|---|---|---|---|---|---|---|
| IN-002 | vpn ko ket noi dc, 3 nguoi trong phong kinh doanh deu bi tu hom qua, dang di cong tac het | SV-12 | network | vpn_connect | org | medium | ticket | ok |
| IN-004 | wifi cua em ko hien ten wifi cong ty, dien thoai thi van bat duoc | SV-12 | network | wifi | single_blocked | medium | guide | ok |
| IN-006 | mạng dây ở bàn em không vào internet được, wifi thì vẫn ok, em dùng wifi tạm | SV-12 | network | internet | single_degraded | medium | guide | chờ duyệt lại |
| IN-008 | Outlook của chị không nhận được thư từ sáng, mà đồng nghiệp bảo họ vẫn nhận bình thường | SV-12 | email | send_receive | single_blocked | medium | guide | chờ duyệt lại |
| IN-010 | Outlook bao loi ko dang nhap duoc hop thu, em nhap mk dung roi ma no cu hoi lai hoai | SV-12 | email | outlook_client | single_blocked | high | guide | chờ duyệt lại |
| IN-012 | co mail gia danh ke toan truong yeu cau chuyen khoan gap, nhin dia chi gui thay la, ca phong deu nhan | SV-12 | email | spam_phishing | org | high | ticket | ok |
| IN-014 | may in bao paper jam nhung em mo ra ko thay giay ket | SV-12 | printer | print_fail | org | medium | ticket | ok |
| IN-016 | mới được cấp máy tính mới mà không in được, nó bảo thiếu driver máy in | SV-12 | printer | driver | single_blocked | medium | guide | ok |
| IN-018 | laptop sạc không vào pin, pin chỉ còn 20% mà tuần này em đi công tác | SV-12 | hardware | laptop | single_degraded | medium | guide | chờ duyệt lại |
| IN-020 | màn hình bị đen thui mặc dù máy vẫn chạy, đèn led màn hình vẫn sáng | SV-12 | hardware | monitor | single_blocked | medium | guide | chờ duyệt lại |
| IN-022 | ban phim go bi lien tuc ra ky tu thua, ko go duoc | SV-12 | hardware | peripheral | single_degraded | medium | guide | chờ duyệt lại |
| IN-024 | excel mo file la bi dong lai roi tu thoat | SV-12 | software | app_error | single_degraded | medium | guide | chờ duyệt lại |
| IN-026 | Office hien bang 'san pham chua duoc kich hoat' moi lan mo word | SV-12 | software | license | single_degraded | low | guide | chờ duyệt lại |
| IN-028 | không vào được máy | SV-01 | - | - | - | - | account_flow | chờ duyệt lại |
| IN-030 | ad oi cho em xin mat khau moi, em dang nhap sai hoai | SV-01 | - | - | - | - | account_flow | chờ duyệt lại |
| IN-032 | chị bị khóa tài khoản sau khi nhập sai mấy lần, chỉ cần mở khóa thôi chứ không đổi mật khẩu | SV-02 | - | - | - | - | account_flow | chờ duyệt lại |
| IN-034 | em dang nhap bao account is locked, mo khoa nhanh duoc ko a | SV-02 | - | - | - | - | account_flow | chờ duyệt lại |
| IN-036 | cho em xin quyền vào thư mục chung toàn công ty | SV-03 | access | file_share | - | - | ticket | ok |
| IN-038 | em chưa có VPN, xin quyền dùng VPN để vào hệ thống khi đi công tác | SV-03 | access | vpn | - | - | ticket | ok |
| IN-040 | xin quyền vào kho mã nguồn sản phẩm | SV-04 | access | repository | - | - | ticket | ok |
| IN-042 | cho chi vao thu muc hop dong kinh doanh de doi chieu cong no | SV-04 | access | file_share | - | - | ticket | ok |
| IN-044 | cai gium em 7zip, may em ko giai nen dc file khach gui | SV-06 | software | install_request | - | - | ticket | ok |
| IN-046 | em xin con chuot khong day, chuot cu hong roi | SV-06 | hardware | peripheral | - | - | ticket | ok |
| IN-048 | mình muốn xin cài Visio để vẽ sơ đồ quy trình nhân sự | SV-07 | software | license | - | - | ticket | ok |
| IN-050 | xin cap laptop moi vi may cu qua cham, build mat 20 phut | SV-07 | hardware | laptop | - | - | ticket | ok |
| IN-052 | xin cap usb luu tru de copy du lieu khach hang ve nha | SV-08 | - | - | - | - | answer | ok |
| IN-054 | cho chị xin cài phần mềm Canva Pro để làm slide | SV-08 | software | install_request | - | - | ticket | ok |
| IN-056 | VPN có dùng được trên điện thoại cá nhân không ạ? | SV-13 | - | - | - | - | answer | ok |
| IN-058 | nếu làm mất laptop công ty thì mình phải báo cho ai và báo như thế nào? | SV-13 | - | - | - | - | answer | ok |
| IN-060 | chị muốn biết quy định về việc dùng wifi công ty cho điện thoại cá nhân | SV-13 | - | - | - | - | answer | ok |

## Đổi theo quy ước 2026-12-16

Chủ dự án chốt quy ước gán nhãn D2; các mẫu dưới đây đổi nhãn nên ô "Duyệt" đặt lại thành "chờ duyệt lại".

- Sự cố có hướng dẫn tự khắc phục trong `knowledge/` và chỉ ảnh hưởng một người: nhánh đổi `ticket` thành `guide` (8 mẫu): IN-006, IN-008, IN-010, IN-018, IN-020, IN-022, IN-024, IN-026.
- Món bị cấm theo danh mục: nhánh `answer` (0 mẫu đổi; IN-052 đã đúng).
- Mẫu SV-01/SV-02 thêm `logged_in: false` (4 mẫu): IN-028, IN-030, IN-032, IN-034.
