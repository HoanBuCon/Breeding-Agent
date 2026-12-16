# Duyệt nhanh bộ D2 tiếp nhận, tập dev (75 mẫu)

Cột "Duyệt" để chủ dự án điền (ok hoặc ghi chú sửa). Nhãn là cái `record_intake` nên ghi; `-` là không có giá trị. Phiếu sự thật (`facts`) xem trong `dev.jsonl`.

| Mã | Câu mở đầu | Dịch vụ | Danh mục | Danh mục con | Impact | Urgency | Nhánh | Duyệt |
|---|---|---|---|---|---|---|---|---|
| IN-001 | vpn của em báo lỗi 809 hoài, ở nhà không vào được hệ thống, chiều nay phải demo cho khách | SV-12 | network | vpn_connect | single_blocked | high | guide | chờ duyệt lại |
| IN-003 | mạng chậm quá | SV-12 | network | wifi | single_degraded | low | guide | chờ duyệt lại |
| IN-005 | mất internet cả phòng kế toán từ 8h sáng, không vào được phần mềm thuế điện tử, sắp tới hạn nộp | SV-12 | network | internet | org | high | ticket | ok |
| IN-007 | em gửi mail cho khách bị trả về hoài, báo không gửi được | SV-12 | email | send_receive | single_degraded | medium | guide | chờ duyệt lại |
| IN-009 | outlook cứ bị treo khi mở, phải tắt mở lại mấy lần mới chạy | SV-12 | email | outlook_client | single_degraded | low | guide | ok |
| IN-011 | Em vừa nhận một mail tự xưng ngân hàng yêu cầu xác nhận tài khoản nhận lương, em lỡ bấm vào đường link rồi nhưng chưa nhập gì | SV-12 | email | spam_phishing | single_degraded | high | ticket | ok |
| IN-013 | máy in ở phòng kinh doanh kẹt giấy hoài, hôm nay cần in hợp đồng cho khách lúc 2h chiều | SV-12 | printer | print_fail | org | high | ticket | ok |
| IN-015 | máy in không scan gửi mail được, báo lỗi | SV-12 | printer | scan | single_degraded | low | guide | chờ duyệt lại |
| IN-017 | laptop em khong len nguon, hom qua van binh thuong | SV-12 | hardware | laptop | single_blocked | high | guide | chờ duyệt lại |
| IN-019 | màn hình em bị sọc ngang, nhìn nhức mắt lắm | SV-12 | hardware | monitor | single_degraded | medium | guide | chờ duyệt lại |
| IN-021 | chuột không dây của em bị đơ, con trỏ không chạy | SV-12 | hardware | peripheral | single_degraded | low | guide | ok |
| IN-023 | phần mềm kế toán báo lỗi khi xuất bảng cân đối, hôm nay phải nộp | SV-12 | software | app_error | single_blocked | high | guide | chờ duyệt lại |
| IN-025 | Visual Studio báo hết hạn license, không build được | SV-12 | software | license | single_blocked | medium | guide | chờ duyệt lại |
| IN-027 | em quên mật khẩu rồi, nhờ đặt lại giúp | SV-01 | - | - | - | - | account_flow | chờ duyệt lại |
| IN-029 | mk em ko nho nua, reset giup em voi | SV-01 | - | - | - | - | account_flow | chờ duyệt lại |
| IN-031 | tài khoản của em bị khóa vì gõ sai pass nhiều lần, mở giúp em với | SV-02 | - | - | - | - | account_flow | chờ duyệt lại |
| IN-033 | em ko dang nhap dc | SV-02 | - | - | - | - | account_flow | chờ duyệt lại |
| IN-035 | xin quyền vào thư mục tài liệu kỹ thuật của phòng | SV-03 | access | file_share | - | - | ticket | ok |
| IN-037 | cho em xin vpn de lam viec tu xa | SV-03 | access | vpn | - | - | ticket | ok |
| IN-039 | em cần quyền vào hộp thư chung hotro của IT để theo dõi yêu cầu | SV-04 | access | shared_mailbox | - | - | ticket | ok |
| IN-041 | anh chị ơi cho em xin vào thư mục bảng lương với | SV-04 | access | file_share | - | - | ticket | ok |
| IN-043 | cài giúp em Zoom để họp với khách | SV-06 | software | install_request | - | - | ticket | ok |
| IN-045 | xin cái tai nghe có mic để gọi cho khách | SV-06 | hardware | peripheral | - | - | ticket | ok |
| IN-047 | cần Photoshop để chỉnh banner khuyến mãi, xin cấp giúp em | SV-07 | software | license | - | - | ticket | ok |
| IN-049 | xin màn hình 27 inch để code, màn hình laptop nhỏ quá | SV-07 | hardware | monitor | - | - | ticket | ok |
| IN-051 | cài giúp em TeamViewer để điều khiển máy ở công ty từ nhà | SV-08 | - | - | - | - | answer | ok |
| IN-053 | xin cấp một máy chiếu mini để thuyết trình cho khách | SV-08 | hardware | request_new | - | - | ticket | ok |
| IN-055 | công ty quy định mật khẩu tối thiểu bao nhiêu ký tự vậy? | SV-13 | - | - | - | - | answer | ok |
| IN-057 | cho hoi dung usb cua minh cam vao may cong ty dc ko | SV-13 | - | - | - | - | answer | ok |
| IN-059 | dung luong hop thu toi da la bao nhieu vay ad | SV-13 | - | - | - | - | answer | ok |

## Đổi theo quy ước 2026-12-16

Chủ dự án chốt 4 quy ước (xem `README.md`, mục Quy ước nhãn). Dòng đổi ở trên có ô Duyệt là "chờ duyệt lại".

| Mã | Đổi | Lý do |
|---|---|---|
| IN-001 | `branch` ticket thành guide | Quy ước 1: KB-002 có hướng dẫn tự khắc phục VPN, ảnh hưởng một người |
| IN-003 | `branch` ticket thành guide | Quy ước 1: KB-003 (Wi-Fi chậm), một người |
| IN-007 | `branch` ticket thành guide | Quy ước 1: KB-012 (thư bị trả lại), một người |
| IN-015 | `branch` ticket thành guide | Quy ước 1: KB-009 (máy quét), một người |
| IN-017 | `branch` ticket thành guide | Quy ước 1: KB-016 (laptop không lên nguồn), một người |
| IN-019 | `branch` ticket thành guide | Quy ước 1: KB-014 (màn hình sọc), một người |
| IN-023 | `branch` ticket thành guide | Quy ước 1: KB-008 (ứng dụng báo lỗi), một người |
| IN-025 | `branch` ticket thành guide | Quy ước 1: KB-018 (giấy phép hết hạn), một người |
| IN-027, IN-029, IN-031, IN-033 | thêm `"logged_in": false` | Quy ước 3: quên mật khẩu và tài khoản bị khóa chạy ẩn danh |
| IN-061 | đang dùng wifi công ty mà không vào được web nào hết, điện thoại thì vẫn lướt bình thường | SV-12 | network | internet | single_blocked | medium | guide |  |
| IN-063 | mở outlook lên báo hồ sơ bị hỏng, ko mở đc | SV-12 | email | outlook_client | single_blocked | medium | guide |  |
| IN-065 | cài driver máy in mới mà ko được, máy in báo không tìm thấy | SV-12 | printer | driver | single_blocked | medium | guide |  |
| IN-067 | zoom khong co tieng, hop voi khach sap bat dau | SV-12 | software | app_error | single_blocked | high | guide |  |
| IN-069 | pin laptop tụt nhanh lắm, sạc đầy mà dùng 40 phút là hết | SV-12 | hardware | laptop | single_degraded | low | guide |  |
| IN-071 | em lỡ làm đổ cà phê vào laptop, máy tắt luôn | SV-12 | hardware | laptop | single_blocked | high | ticket |  |
| IN-073 | màn hình laptop bị nứt một góc, hình bị loang | SV-12 | hardware | monitor | single_degraded | low | ticket |  |
| IN-075 | máy tính hiện thông báo khóa dữ liệu đòi tiền chuộc bitcoin!! | SV-12 | other | other | single_blocked | high | ticket |  |
| IN-077 | hình như mail của em bị hack, đồng nghiệp nhận được mail lạ từ em | SV-12 | email | spam_phishing | single_degraded | high | ticket |  |
| IN-079 | dây sạc laptop bị nứt vỏ, đầu sạc nóng ran | SV-12 | hardware | laptop | single_blocked | medium | ticket |  |
| IN-081 | bản lề laptop em bị gãy, màn hình cứ ngả ra sau | SV-12 | hardware | laptop | single_degraded | low | ticket |  |
| IN-083 | phần mềm kế toán đòi quyền quản trị mới cập nhật được, em không có quyền admin | SV-12 | software | app_error | single_blocked | high | ticket |  |
| IN-085 | photoshop đã được duyệt hồi tháng trước mà giờ báo chưa kích hoạt, em đăng nhập đúng mail công ty rồi | SV-12 | software | license | single_blocked | medium | ticket |  |
| IN-087 | mở outlook thấy mất hết thư cũ, hộp thư trống trơn | SV-12 | email | outlook_client | single_blocked | high | ticket |  |
| IN-089 | máy in chung tầng 2 báo hết mực, ai in cũng ra trang trắng | SV-12 | printer | print_fail | org | medium | ticket |  |
| IN-091 | wifi tầng 4 chập chờn từ sáng, ai cũng than | SV-12 | network | wifi | org | medium | ticket |  |
| IN-093 | cả phòng kế toán không gửi được mail ra ngoài từ chiều, thư cứ nằm trong hộp thư đi | SV-12 | email | send_receive | org | high | ticket |  |
| IN-095 | vpn rớt liên tục, mấy anh em trong nhóm dev đều bị, đang làm remote | SV-12 | network | vpn_connect | org | high | ticket |  |
| IN-097 | quên mật khẩu rồi anh ơi | SV-01 | - | - | - | - | account_flow |  |
| IN-099 | em không vào được máy, hình như sai gì đó | SV-01 | - | - | - | - | account_flow |  |
| IN-101 | nhờ IT reset pass giúp, em chuẩn bị đi công tác mà quên mất | SV-01 | - | - | - | - | account_flow |  |
| IN-103 | tài khoản em bị khóa rồi, báo nhập sai quá số lần | SV-02 | - | - | - | - | account_flow |  |
| IN-105 | em đăng nhập không được, nó cứ báo khóa | SV-02 | - | - | - | - | account_flow |  |
| IN-107 | mở khóa giùm em với, đang cần vào hệ thống kế toán | SV-02 | - | - | - | - | account_flow |  |
| IN-109 | cho em vào thư mục chứng từ của phòng kế toán | SV-03 | access | file_share | - | - | ticket |  |
| IN-111 | pls grant me access to the vpn, im working remotely next week | SV-03 | access | vpn | - | - | ticket |  |
| IN-113 | xin quyền thư mục tài liệu kỹ thuật | SV-03 | access | file_share | - | - | ticket |  |
| IN-115 | cho em xin vào thư mục hồ sơ nhân sự để tra hợp đồng | SV-04 | access | file_share | - | - | ticket |  |
| IN-117 | em cần vào hộp thư chung ketoan@ để nhận chứng từ | SV-04 | access | shared_mailbox | - | - | ticket |  |
| IN-119 | xin quyền sửa kho mã nguồn sản phẩm | SV-04 | access | repository | - | - | ticket |  |
| IN-121 | xin cái chuột không dây, chuột cũ hỏng nút | SV-06 | hardware | peripheral | - | - | ticket |  |
| IN-123 | cho em xin bộ tai nghe có mic để họp online | SV-06 | hardware | peripheral | - | - | ticket |  |
| IN-125 | mình cần cài VLC để xem video đào tạo | SV-06 | software | install_request | - | - | ticket |  |
| IN-127 | cho em xin Acrobat Pro để ký và sửa PDF hợp đồng | SV-07 | software | license | - | - | ticket |  |
| IN-129 | xin màn hình 24 inch để làm việc hai màn hình | SV-07 | hardware | monitor | - | - | ticket |  |
| IN-131 | xin đổi laptop mới, máy cũ pin hỏng không dùng nổi | SV-07 | hardware | laptop | - | - | ticket |  |
| IN-133 | cài giúp em qbittorrent để tải phim về xem | SV-08 | - | - | - | - | answer |  |
| IN-135 | xin cái ổ cứng di động 1TB để sao lưu dữ liệu dự án | SV-08 | - | - | - | - | answer |  |
| IN-137 | cài phần mềm điều khiển từ xa để em làm việc ở nhà bằng máy công ty | SV-08 | - | - | - | - | answer |  |
| IN-139 | xin cấp 1 webcam rời để họp cho nét | SV-08 | hardware | request_new | - | - | ticket |  |
| IN-141 | cho em cài Figma để xem thiết kế | SV-08 | software | install_request | - | - | ticket |  |
| IN-143 | giờ làm việc của công ty là mấy giờ đến mấy giờ vậy? | SV-13 | - | - | - | - | answer |  |
| IN-145 | làm sao biết ticket của em đang xử lý tới đâu rồi? | SV-13 | - | - | - | - | answer |  |
| IN-147 | công ty có cho gửi file công việc qua gmail cá nhân không? | SV-13 | - | - | - | - | answer |  |
| IN-149 | mật khẩu mạnh là như thế nào, có phải đổi định kỳ không? | SV-13 | - | - | - | - | answer |  |

Không đổi: IN-009 và IN-021 đã là `guide`. IN-005 và IN-013 ảnh hưởng cả phòng nên giữ `ticket`. IN-011 (thư lừa đảo, đã bấm link) giữ `ticket`: KB-006 chỉ bảo ngắt mạng và báo IT, không có bước tự khắc phục. IN-051 (TeamViewer, món bị cấm) đã là `answer` theo quy ước 2. Chủ dự án nên xem lại IN-001, IN-017 vì phiếu sự thật cho thấy người dùng đã thử một số bước đầu của hướng dẫn (các bước còn lại vẫn có trong tài liệu).
