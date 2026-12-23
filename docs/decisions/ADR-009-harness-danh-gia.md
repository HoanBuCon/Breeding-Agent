# ADR-009: Harness đánh giá tự viết theo mẫu τ²-bench, chấm 3 lớp

## Status
Accepted (chủ dự án xác nhận 2026-12-23)

## Date
2026-12-06

## Context
Không có benchmark công khai cho helpdesk nội bộ có tool ghi (khảo sát 2026-12-06). τ²-bench có cấu trúc phù hợp (DB + tools + policy + tasks, user simulator, tool của người dùng) nhưng domain khác. Văn liệu 2026 chỉ ra chấm chỉ theo trạng thái cuối bỏ sót vi phạm quy trình.

## Decision
- Package `helpdesk_eval` riêng: kịch bản YAML, user simulator LLM có tool người dùng (`read_my_phone`, `submit_otp`), runner chạy mỗi lần trên bản sao CSDL sạch, grader 3 lớp (trạng thái, tác dụng phụ, quy trình), báo cáo Markdown + CSV.
- Không phụ thuộc mã nguồn τ²-bench (chỉ học cấu trúc) để tránh ràng buộc phiên bản.

## Alternatives Considered
### Dùng trực tiếp τ²-bench làm khung, viết domain mới
- Pros: có sẵn runner, metric.
- Cons: phải theo cấu trúc dữ liệu và vòng đời của họ; hệ thống helpdesk của đồ án có API/UI riêng, tích hợp hai chiều tốn công.
- Rejected; có thể nêu như hướng phát triển (đóng góp domain cho τ²).
### DeepEval/promptfoo
- Rejected làm khung chính (thiên về chấm văn bản); có thể dùng phụ cho RAG.

## Consequences
- Tự viết ~1 tuần công (tuần 4).
- Kết quả không so sánh trực tiếp được với số liệu τ-bench công bố — nêu rõ trong báo cáo.
