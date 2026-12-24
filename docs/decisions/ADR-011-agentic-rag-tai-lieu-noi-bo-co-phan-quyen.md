# ADR-011: Agentic RAG trên tài liệu nội bộ có phân quyền

## Status
Accepted (chủ dự án xác nhận 2026-12-23) — điểm 3 (hai tool + ngân sách 3 tìm/3 đọc trong prompt) **được thay bởi ADR-016**: một tool `consult_documents` chạy subgraph LangGraph `doc_qa` (decompose → retrieve → grade → rewrite ≤2 vòng → expand → generate → verify); ngân sách 2 lần `consult_documents` mỗi lượt. Điểm 1, 2, 4, 5 giữ nguyên (ở điểm 2, `not_found` đồng nhất áp cho node `expand` thay cho `read_document_section`; subgraph là luồng cố định, vẫn không có planner tự do hay agent phụ); truy vấn SQL lọc phạm vi nay chạy trên PostgreSQL (ADR-015).

## Date
2026-12-06

## Context
- v0.2 chỉ có `search_kb` trên 20–30 bài hướng dẫn IT, không phân quyền, không kiểm tra trích dẫn. Agent đã tự quyết khi nào tìm, nhưng chưa thể hiện được việc trả lời từ **tài liệu nội bộ doanh nghiệp** (chính sách, quy chế, quy trình phòng ban).
- Trong doanh nghiệp thật, rủi ro lớn nhất của chatbot trên tài liệu nội bộ là **trả lời từ tài liệu người hỏi không được xem**. Các hướng dẫn của nhà cung cấp (Azure AI Search document-level access, Amazon Bedrock Knowledge Bases) đều lọc quyền ở truy vấn truy xuất, trước khi xếp hạng, và từ chối khi thiếu thông tin quyền.
- Đề tài đã có nguyên tắc "danh tính lấy từ server, không từ tham số LLM" (ADR-006). Phân quyền tài liệu là cùng nguyên tắc áp vào dữ liệu đọc.
- Ràng buộc 6 tuần: RAG là năng lực hỗ trợ SV-12/13, không phải đóng góp chính; không được cướp thời gian của Rule Checker và harness.

## Decision
1. Kho tài liệu nội bộ giả lập 35–50 tài liệu (`documents`), ba mức phạm vi `public` / `internal` / `restricted` (`document_acl` theo phòng ban hoặc vai trò). Đoạn kế thừa phạm vi qua khóa ngoại.
2. **BR-19**: lọc phạm vi trong truy vấn SQL ở bước đầu pipeline, dùng `ActionContext`; fail-closed; không lộ sự tồn tại/tiêu đề; `read_document_section` trả `not_found` đồng nhất. Loại Mechanism, luôn bật ở mọi cấu hình.
3. Tool `search_documents` (P0) và `read_document_section` (P1). Hành vi agentic (viết lại truy vấn, đọc mục, dừng khi đủ chứng cứ, nói không biết) nằm trong prompt và **ngân sách cứng** (3 tìm + 3 đọc mỗi lượt) — không có planner hay agent phụ.
4. **BR-20**: kiểm tra trích dẫn tất định — mọi `[CODE#n]` phải thuộc tập đoạn đã truy xuất hợp lệ trong hội thoại (đọc từ `tool_invocations`); sai → sửa 1 lần → gỡ + cảnh báo.
5. Đánh giá bằng bộ D3 (mức truy xuất không cần LLM + mức đầu-cuối) và thí nghiệm E5 (một lượt vs agentic).

## Alternatives Considered
### Giữ `search_kb` như v0.2
- Pros: không tốn thêm thời gian.
- Cons: không đáp ứng nhu cầu hỏi quy định nội bộ; bỏ qua rủi ro phân quyền vốn là vấn đề thực tế.
- Rejected.
### Lọc phân quyền sau khi xếp hạng (post-filter) hoặc nhờ LLM tự bỏ đoạn không được xem
- Cons: post-filter làm top-k thiếu và dễ sót; để LLM lọc là đưa nội dung cấm vào ngữ cảnh — chính là rò rỉ.
- Rejected.
### GraphRAG / multi-agent (agent tìm kiếm riêng + agent trả lời) / planner nhiều bước
- Cons: kho nhỏ không cần; tăng mạnh độ phức tạp và chi phí; khó kiểm chứng trong 6 tuần.
- Rejected.
### Đồng bộ quyền từ hệ thống tài liệu thật
- Rejected: ngoài phạm vi (không có hệ thống thật); ghi là hạn chế.

## Consequences
- ERD đổi `kb_*` thành `documents`, `document_acl`, `document_chunks`; thêm BR-19, BR-20; FR-DOC-*, FR-AGT-11.
- Cần soạn kho tài liệu (thay phần "20–30 bài KB" cũ) và bộ D3 → khoảng +2,5–3 ngày; bù bằng hạ SV-11 xuống P2 và gộp danh mục phần mềm/thiết bị (ADR-013).
- Rò rỉ = 0 ở A1 là kết quả **do cấu trúc**; báo cáo như kiểm tra tính đúng. Câu hỏi có giá trị là chất lượng truy xuất tiếng Việt (E3) và lợi ích của hành vi agentic (E5).
