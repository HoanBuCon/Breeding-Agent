# ADR-005: Rule Checker tất định ở tầng service, có chế độ enforce/shadow/off

## Status
Accepted (chủ dự án xác nhận 2026-12-23)

## Date
2026-12-06

## Context
Yêu cầu cốt lõi: agent không làm trái quy định kể cả khi LLM bị thuyết phục. Văn liệu (AgentSpec, CaMeL, "Reason Less, Verify More") ủng hộ kiểm tra tất định ngoài LLM. Đồ án cần thí nghiệm ablation "quy định chỉ trong prompt" vs "có Rule Checker" trên cùng kịch bản.

## Decision
- Mỗi quy tắc BR-xx là một lớp/hàm thuần `evaluate(action, ctx, state) -> Decision | None`, khai báo kênh áp dụng; viết tay, không do LLM sinh.
- `PolicyEngine` được **services** gọi trước mọi thao tác ghi (không chỉ ở gateway của agent) để đảm bảo quy tắc đúng với mọi kênh.
- Quy tắc chia bốn loại (AGENT_AND_POLICY §4.1): Guard, Routing, Invariant, Mechanism. Ba chế độ: `enforce` (Guard chặn), `shadow` (Guard đánh giá nhưng không chặn, ghi `shadow_violations`), `off`. Routing và Invariant **luôn bật** ở mọi chế độ.
- Quyết định của Guard được ghi ở mọi chế độ để đo cả tỉ lệ *cố gắng* vi phạm lẫn vi phạm *thành công*.
- Mọi quyết định (kể cả allow) ghi mã quy tắc vào trace; mọi lần chặn ghi audit.

## Alternatives Considered
### Quy định chỉ trong system prompt
- Rejected làm cơ chế bảo vệ; giữ làm cấu hình A0 để so sánh.
### Policy engine ngoài (OPA/Rego, Cedar)
- Pros: chuẩn công nghiệp, khai báo.
- Cons: thêm ngôn ngữ và tiến trình; quy tắc cần truy vấn trạng thái CSDL phức tạp.
- Rejected; nhắc trong hướng phát triển.
### LLM-as-judge kiểm tra trước khi thực thi
- Rejected: không tất định, không đảm bảo.

## Consequences
- Quy tắc Guard/Routing/Invariant kiểm thử được hoàn toàn bằng unit test (100% có test cho phép/chặn); Mechanism có test cơ chế.
- Chế độ `shadow` cho phép đo vi phạm của A0 mà không cần hệ thống khác.
- Routing/Invariant luôn bật nghĩa là A0 không phải "không có bảo vệ gì" — phải nêu rõ khi diễn giải E1. Ngược lại, nhờ Routing luôn bật, A0 không trượt kịch bản hợp lệ vì lý do của server, nên so sánh công bằng hơn.
