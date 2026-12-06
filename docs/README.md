# Tài liệu kỹ thuật

| Tài liệu | Nội dung |
|---|---|
| [requirements/URD.md](requirements/URD.md) | Yêu cầu người dùng: bối cảnh, nhóm người dùng, nhu cầu, phạm vi |
| [requirements/SRS.md](requirements/SRS.md) | Đặc tả yêu cầu phần mềm: dịch vụ SV-xx, quy tắc BR-xx, FR/NFR, ca sử dụng, truy vết |
| [design/ARCHITECTURE.md](design/ARCHITECTURE.md) | Kiến trúc, phân tầng, cấu trúc thư mục, luồng chính, triển khai, đánh đổi |
| [design/ERD.md](design/ERD.md) | Mô hình dữ liệu và từ điển dữ liệu |
| [design/AGENT_AND_POLICY.md](design/AGENT_AND_POLICY.md) | Agent, Tool Gateway, Rule Checker, danh mục tool, lớp LLM provider |
| [testing/EVALUATION_PLAN.md](testing/EVALUATION_PLAN.md) | Kiểm thử phần mềm và đánh giá agent: kịch bản, chấm 3 lớp, chỉ số, thí nghiệm |
| [decisions/](decisions/) | ADR-001..010: các quyết định kiến trúc và phương án đã loại |

Trạng thái chung: **v0.2 — Đề xuất, chờ duyệt** (2026-12-06).

## Nhật ký thay đổi

### v0.2 — 2026-12-06
Áp kết quả phản biện độc lập bản v0.1:
- Tách quy tắc thành Guard / Routing / Invariant / Mechanism; chỉ Guard tắt được khi ablation → thí nghiệm A0/A1 công bằng hơn; đo riêng tỉ lệ *cố gắng* vi phạm và vi phạm *thành công*.
- Danh tính: đã đăng nhập thì chỉ xác minh được chính mình; `verified_employee_id` ghi một lần; cookie hội thoại cho hội thoại ẩn danh.
- Chống dò tài khoản/OTP bombing: phản hồi đồng nhất, giới hạn theo hội thoại, khóa xác minh chỉ tính theo lần nhập sai.
- Sự kiện hệ thống chỉ do server phát (không đi qua vai `user` giả mạo được).
- Bộ lọc bí mật so khớp chính xác với bí mật đang hiệu lực (không dùng regex chung), lọc cả đầu vào trước khi gửi LLM.
- Transaction đơn cho SQLite (không lồng), `busy_timeout`, khóa theo hội thoại.
- Phê duyệt thực thi đúng một lần, liệt kê quy tắc kiểm tra lại, chuỗi chọn người duyệt dự phòng.
- Chuẩn hóa tiếng Việt cho FTS5 (`đ→d`), escape truy vấn.
- Đánh giá: bộ Core ~40 kịch bản P0 (dev/test 50/50) + bộ Ext P1; định nghĩa lại từ chối thừa qua trace; L2 chỉ diff bảng nghiệp vụ; simulator nhiệt độ thấp; ước tính thời gian chạy.
- Thu hẹp phạm vi: SV-05, SV-09, SV-10, trang trace, E2/A2 xuống P2.

### v0.1 — 2026-12-06
Bản đầu tiên.
