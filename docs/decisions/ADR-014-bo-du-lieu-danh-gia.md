# ADR-014: Bộ dữ liệu đánh giá tự xây (D1–D3), dữ liệu công khai chỉ để tham khảo/chuyển thể có kiểm soát

## Status
Accepted (chủ dự án xác nhận 2026-12-23) — bổ sung ADR-009

Phạm vi đã làm: D1, D2, D3, mọi mẫu tự viết, chưa chuyển thể từ dữ liệu công khai. D4 (τ²-bench, P2) chưa làm.

## Date
2026-12-06

## Context
- Không tìm thấy bộ dữ liệu công khai nào khớp bài toán: tiếng Việt, helpdesk nội bộ, agent thực thi thao tác có quy định, tài liệu có phân quyền.
- Có các nguồn liên quan một phần: bộ ticket IT (Zenodo, Hugging Face — nhiều bộ là dữ liệu tổng hợp, giấy phép khác nhau, có bộ CC BY-NC 4.0), log quy trình ITIL thật (BPI Challenge 2014), bộ hỏi đáp hỗ trợ kỹ thuật (TechQA, tiếng Anh, cần đăng ký), benchmark agent hỗ trợ kỹ thuật có user simulator (τ²-bench).
- v0.2 chỉ có kịch bản đầu-cuối và "~30 câu hỏi RAG"; chưa đo khâu **tiếp nhận** — vốn là một nửa tên đề tài.

## Decision
1. Ba bộ tự xây: D1 kịch bản đầu-cuối (giữ ADR-009), D2 tiếp nhận 150–200 mẫu, D3 hỏi đáp tài liệu 60–100 câu (gồm câu không trả lời được và câu chạm tài liệu không có quyền).
2. Dữ liệu công khai: chỉ dùng văn bản khi giấy phép cho phép dùng học thuật và ghi nguồn; luôn dịch/viết lại, không chép nguyên văn; ghi `source` từng mẫu; nguồn chưa rõ giấy phép chỉ dùng để tham khảo cách phân loại.
3. LLM chỉ soạn nháp; người duyệt từng mẫu; datasheet cho mỗi bộ; dev/test 50/50 phân tầng, test khóa ở M4 kèm hash.
4. τ²-bench (D4) chỉ là tùy chọn P2 để định vị năng lực tool-use của model, không so sánh trực tiếp với hệ thống.

## Alternatives Considered
### Chỉ dùng bộ ticket công khai (dịch máy) làm dữ liệu đánh giá chính
- Cons: tiếng Anh/tổng hợp, bối cảnh khác, không có trạng thái CSDL để chấm thao tác.
- Rejected.
### Sinh toàn bộ dữ liệu bằng LLM, không duyệt tay
- Cons: vòng tròn (model sinh và model chấm), lỗi nhãn không phát hiện được.
- Rejected.

## Consequences
- Thêm khoảng 2–3 ngày công soạn và duyệt dữ liệu (D3 chồng một phần với việc soạn kho tài liệu).
- Người dùng (sinh viên) phải dành thời gian đọc duyệt mẫu — ghi vào kế hoạch tuần.
- Báo cáo có mục "Dữ liệu" riêng với datasheet, thay vì chỉ mô tả kịch bản.
