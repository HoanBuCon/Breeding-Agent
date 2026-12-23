# ADR-001: Tự xây hệ thống helpdesk mô phỏng dạng modular monolith

## Status
Accepted (chủ dự án xác nhận 2026-12-23) — **phần nền tảng lưu trữ bị thay bởi ADR-015** (PostgreSQL qua Docker thay SQLite một file; tiêu chí "hội đồng tự cài được" không còn là ràng buộc vì hội đồng không tự cài đặt, chủ dự án chạy demo). Phần còn lại (tự xây helpdesk mô phỏng thay vì tích hợp sản phẩm có sẵn) giữ nguyên

## Date
2026-12-06

## Context
Agent cần một hệ thống helpdesk "chạy được như thật" để thao tác: danh bạ, tài khoản, nhóm quyền, tài nguyên, danh mục phần mềm, ticket, phê duyệt, KB, audit. Đánh giá cần reset trạng thái hàng trăm lần và chấm theo trạng thái CSDL. Ràng buộc: 6 tuần, một người, laptop Windows (ổ C còn ~10 GB, Docker không chạy thường xuyên), hội đồng phải cài được.

## Decision
Tự xây helpdesk tối giản trong cùng codebase Python, dạng **modular monolith** (một tiến trình, module nghiệp vụ tách rõ), CSDL SQLite. Đặt tên trạng thái/trường theo thông lệ của GLPI/Zammad/ITIL để giống hệ thống thật.

## Alternatives Considered
### Tích hợp Zammad (Ruby, PostgreSQL, Elasticsearch)
- Pros: Hệ thống thật, REST API tốt.
- Cons: Docker ≥ 4 GB RAM; không có RBAC theo phòng ban, approval, service catalog đúng nhu cầu; reset trạng thái chậm.
- Rejected: chi phí hạ tầng và tích hợp vượt ngân sách thời gian; khó chấm theo trạng thái.
### Tích hợp GLPI / iTop (PHP, MySQL)
- Pros: ITSM + CMDB đầy đủ nhất.
- Cons: Khác stack, học API/plugin tốn thời gian, schema rất lớn khó reset và viết grader.
- Rejected: như trên.
### Microservices
- Rejected: không có nhu cầu scale độc lập; tăng độ phức tạp triển khai.

## Consequences
- Toàn quyền với schema → grader đơn giản, reset bằng copy file.
- Phải tự viết phần nghiệp vụ (ước tính ~1,5 tuần) — đã có trong roadmap.
- Báo cáo phải giải thích lựa chọn bằng tiêu chí đo được (RAM, thời gian reset, khả năng chấm) và nêu hạn chế "không phải hệ thống ITSM thật".
- Lớp services là ranh giới adapter: có thể thay bằng tích hợp hệ thống thật trong hướng phát triển.
