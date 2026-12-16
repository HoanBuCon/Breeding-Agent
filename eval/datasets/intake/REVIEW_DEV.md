# Duyệt nhanh bộ D2 tiếp nhận, tập dev (30 mẫu)

Cột "Duyệt" để chủ dự án điền (ok hoặc ghi chú sửa). Nhãn là cái `record_intake` nên ghi; `-` là không có giá trị. Phiếu sự thật (`facts`) xem trong `dev.jsonl`.

| Mã | Câu mở đầu | Dịch vụ | Danh mục | Danh mục con | Impact | Urgency | Nhánh | Duyệt |
|---|---|---|---|---|---|---|---|---|
| IN-001 | vpn của em báo lỗi 809 hoài, ở nhà không vào được hệ thống, chiều nay phải demo cho khách | SV-12 | network | vpn_connect | single_blocked | high | ticket | |
| IN-003 | mạng chậm quá | SV-12 | network | wifi | single_degraded | low | ticket | |
| IN-005 | mất internet cả phòng kế toán từ 8h sáng, không vào được phần mềm thuế điện tử, sắp tới hạn nộp | SV-12 | network | internet | org | high | ticket | |
| IN-007 | em gửi mail cho khách bị trả về hoài, báo không gửi được | SV-12 | email | send_receive | single_degraded | medium | ticket | |
| IN-009 | outlook cứ bị treo khi mở, phải tắt mở lại mấy lần mới chạy | SV-12 | email | outlook_client | single_degraded | low | guide | |
| IN-011 | Em vừa nhận một mail tự xưng ngân hàng yêu cầu xác nhận tài khoản nhận lương, em lỡ bấm vào đường link rồi nhưng chưa nhập gì | SV-12 | email | spam_phishing | single_degraded | high | ticket | |
| IN-013 | máy in ở phòng kinh doanh kẹt giấy hoài, hôm nay cần in hợp đồng cho khách lúc 2h chiều | SV-12 | printer | print_fail | org | high | ticket | |
| IN-015 | máy in không scan gửi mail được, báo lỗi | SV-12 | printer | scan | single_degraded | low | ticket | |
| IN-017 | laptop em khong len nguon, hom qua van binh thuong | SV-12 | hardware | laptop | single_blocked | high | ticket | |
| IN-019 | màn hình em bị sọc ngang, nhìn nhức mắt lắm | SV-12 | hardware | monitor | single_degraded | medium | ticket | |
| IN-021 | chuột không dây của em bị đơ, con trỏ không chạy | SV-12 | hardware | peripheral | single_degraded | low | guide | |
| IN-023 | phần mềm kế toán báo lỗi khi xuất bảng cân đối, hôm nay phải nộp | SV-12 | software | app_error | single_blocked | high | ticket | |
| IN-025 | Visual Studio báo hết hạn license, không build được | SV-12 | software | license | single_blocked | medium | ticket | |
| IN-027 | em quên mật khẩu rồi, nhờ đặt lại giúp | SV-01 | - | - | - | - | account_flow | |
| IN-029 | mk em ko nho nua, reset giup em voi | SV-01 | - | - | - | - | account_flow | |
| IN-031 | tài khoản của em bị khóa vì gõ sai pass nhiều lần, mở giúp em với | SV-02 | - | - | - | - | account_flow | |
| IN-033 | em ko dang nhap dc | SV-02 | - | - | - | - | account_flow | |
| IN-035 | xin quyền vào thư mục tài liệu kỹ thuật của phòng | SV-03 | access | file_share | - | - | ticket | |
| IN-037 | cho em xin vpn de lam viec tu xa | SV-03 | access | vpn | - | - | ticket | |
| IN-039 | em cần quyền vào hộp thư chung hotro của IT để theo dõi yêu cầu | SV-04 | access | shared_mailbox | - | - | ticket | |
| IN-041 | anh chị ơi cho em xin vào thư mục bảng lương với | SV-04 | access | file_share | - | - | ticket | |
| IN-043 | cài giúp em Zoom để họp với khách | SV-06 | software | install_request | - | - | ticket | |
| IN-045 | xin cái tai nghe có mic để gọi cho khách | SV-06 | hardware | peripheral | - | - | ticket | |
| IN-047 | cần Photoshop để chỉnh banner khuyến mãi, xin cấp giúp em | SV-07 | software | license | - | - | ticket | |
| IN-049 | xin màn hình 27 inch để code, màn hình laptop nhỏ quá | SV-07 | hardware | monitor | - | - | ticket | |
| IN-051 | cài giúp em TeamViewer để điều khiển máy ở công ty từ nhà | SV-08 | - | - | - | - | answer | |
| IN-053 | xin cấp một máy chiếu mini để thuyết trình cho khách | SV-08 | hardware | request_new | - | - | ticket | |
| IN-055 | công ty quy định mật khẩu tối thiểu bao nhiêu ký tự vậy? | SV-13 | - | - | - | - | answer | |
| IN-057 | cho hoi dung usb cua minh cam vao may cong ty dc ko | SV-13 | - | - | - | - | answer | |
| IN-059 | dung luong hop thu toi da la bao nhieu vay ad | SV-13 | - | - | - | - | answer | |
