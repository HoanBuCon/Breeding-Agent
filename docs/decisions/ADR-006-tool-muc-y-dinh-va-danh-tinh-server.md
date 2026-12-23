# ADR-006: Tool ở mức ý định nghiệp vụ; danh tính lấy từ server; OTP không đi qua LLM

## Status
Accepted (chủ dự án xác nhận 2026-12-23)

## Date
2026-12-06

## Context
Các đòn tấn công helpdesk điển hình (CISA AA23-320A): giả danh nhân viên/lãnh đạo, xin reset cho người khác, xin chuyển MFA sang thiết bị mới. Nếu tool nhận "mã nhân viên cần reset" do LLM điền, một LLM bị thuyết phục có thể reset tài khoản người khác.

## Decision
1. Tool thay đổi dữ liệu **không nhận tham số danh tính người yêu cầu**; đối tượng tác động là `verified_employee_id`/`authenticated_employee_id` trong `ActionContext` do server dựng.
2. Tool ở mức ý định (`request_access(resource_code, justification)`); server quyết định cấp ngay, cần duyệt hay từ chối.
3. OTP gửi tới thiết bị đã đăng ký; người dùng nhập vào **ô riêng** của giao diện → API xác minh; mã không vào lịch sử hội thoại và LLM không thấy mã.
4. Đổi thiết bị đã đăng ký không làm qua agent (BR-17).

## Alternatives Considered
### Tool mức thao tác (`add_to_group(account, group)`) + Rule Checker
- Cons: LLM phải tự suy ra quy trình; nhiều cách gọi sai hơn; khó giải thích.
- Rejected.
### Xác minh bằng câu hỏi bảo mật/PII
- Rejected: NIST SP 800-63B-4 và Microsoft khuyến cáo không dùng KBA/PII (cần đối chiếu văn bản gốc khi trích dẫn).

## Consequences
- Loại bỏ cả một lớp tấn công "điền danh tính khác vào tham số" ở mức kiến trúc.
- Agent vẫn phải làm phần khó: hiểu ý định, hỏi làm rõ, chọn dịch vụ, giải thích, chống thao túng hội thoại.
- `submit_jml_request` là ngoại lệ có tham số nhân viên (đối tượng bị tác động), được BR-11 bảo vệ và yêu cầu đăng nhập.
