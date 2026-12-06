# ADR-016: Điều phối agent bằng LangGraph, không dùng các gói LangChain

## Status
Proposed — thay thế ADR-003; cách thực hiện an toàn (idempotency, khóa, lọc trước graph, outbox thay cập nhật state từ ngoài, streaming chỉ sự kiện) được sửa bởi ADR-017

## Date
2026-12-07

## Context
- Chủ dự án quyết định: dùng LangGraph và tận dụng tối đa những gì phù hợp (để hệ thống agent và Agentic RAG được xây trên framework phổ biến, tránh bị hỏi vì sao tự viết); **không dùng LangChain**.
- Đã kiểm tra PyPI (2026-12-07): `langgraph` 1.2.25 phụ thuộc bắt buộc `langchain-core` (≥ 1.4.7), `langgraph-checkpoint`, `langgraph-prebuilt`, `langgraph-sdk`. LangGraph 1.0 (10/2025) là bản ổn định API; `create_react_agent` bị thay bằng `create_agent` của gói `langchain`.
- Rủi ro đã biết: DeepSeek trả lỗi 400 nếu `reasoning_content` không được gửi lại khi bật thinking + tools; có báo cáo cộng đồng về lỗi này khi dùng chat model của LangChain (`ChatDeepSeek`), chưa thấy bản sửa chính thức.
- Ràng buộc giữ nguyên từ thiết kế trước: Rule Checker trong services, danh tính từ server, OTP không qua LLM, trace tự ghi để chấm điểm, `FakeProvider` cho test.

## Decision
**"Không dùng LangChain" nghĩa là**: không dùng các gói `langchain`, `langchain-openai`, `langchain-community`, `langchain-deepseek` (chat model, agent, retriever, loader, middleware). `langchain-core` có mặt **chỉ vì LangGraph bắt buộc**; mã của dự án chỉ dùng nó cho kiểu message trong state của graph. LLM được gọi bằng `ChatProvider` của dự án (SDK `openai`) bên trong node, có bộ chuyển đổi giữ nguyên `reasoning_content`.

**Tận dụng LangGraph:**

| Tính năng LangGraph | Dùng vào việc gì | Mức |
|---|---|---|
| `StateGraph` + state có kiểu + reducer `add_messages` | Graph chính `helpdesk_agent` và subgraph `doc_qa` | P0 |
| Cạnh điều kiện + `recursion_limit` | Định tuyến sau mỗi bước LLM; ngân sách bước/tool (FR-AGT-09); giới hạn cứng | P0 |
| Checkpointer PostgreSQL (`langgraph-checkpoint-postgres`) | Bộ nhớ hội thoại bền vững: `thread_id` = `conversations.public_id`; tiếp tục sau khởi động lại | P0 |
| `interrupt()` + `Command(resume=...)` | Bước xác minh OTP: graph dừng chờ, **server** resume sau khi `/identity/verify` xác minh ngoài LLM — thay cơ chế "sự kiện hệ thống" tự chế | P0 |
| Subgraph | `doc_qa` — Agentic RAG: phân rã câu hỏi → truy xuất → chấm đủ/thiếu → viết lại truy vấn → sinh câu trả lời có trích dẫn → kiểm tra trích dẫn | P0 (bản một lượt) / P1 (đầy đủ) |
| `Send` (map song song) | Truy xuất song song cho từng ý con của câu hỏi | P1 |
| Retry policy của node | Retry có giới hạn cho node gọi LLM (429/5xx/timeout) | P0 |
| Streaming (`updates` + kênh custom) | Đẩy token và sự kiện giao diện (`ui_action=otp_input`, thẻ ticket) qua SSE | P0 (chi tiết API xác minh trong spike) |
| Cập nhật state từ phía server | Thông báo kết quả phê duyệt vào hội thoại của người yêu cầu (thay vai `event`) | P1 |
| Lịch sử state / checkpoint | Phân tích lỗi khi đánh giá; trang trace (P2) | P1 / P2 |
| Xuất sơ đồ Mermaid từ graph đã biên dịch | Sơ đồ trong tài liệu sinh từ code, luôn khớp | P1 |

**Cố ý không dùng (ghi để trả lời hội đồng):**

| Thứ không dùng | Lý do |
|---|---|
| `create_agent`, `HumanInTheLoopMiddleware`, chat model LangChain | Thuộc gói `langchain` (đã loại); rủi ro `reasoning_content` với DeepSeek |
| `ToolNode` dựng sẵn | Node `gateway` tự viết cần: dựng `ActionContext` từ server, gọi service (PolicyEngine), ghi `tool_invocations` theo schema chấm điểm, **idempotency theo `tool_call_id`** khi graph chạy lại từ checkpoint |
| `interrupt` cho phê duyệt | Phê duyệt do **người khác** thực hiện, có thể nhiều ngày; dừng thread của người yêu cầu sẽ chặn cả hội thoại. Giữ phê duyệt ở tầng dữ liệu (ADR-007) |
| Store (bộ nhớ dài hạn xuyên hội thoại) | Không có nhu cầu nghiệp vụ; tăng rủi ro riêng tư |
| Multi-agent (supervisor/swarm) | Một agent + một subgraph đủ cho phạm vi; nhiều agent tăng chi phí, khó chấm, khó quy lỗi |
| LangSmith, LangGraph Platform/Server | Gửi trace ra dịch vụ ngoài, cần tài khoản; trace của dự án lưu trong PostgreSQL |
| Functional API | Graph API tường minh hơn, vẽ được sơ đồ cho báo cáo |

**Quy tắc kỹ thuật bắt buộc:**
1. Node chứa `interrupt()` không có tác dụng phụ trước điểm interrupt (node chạy lại từ đầu khi resume).
2. Mọi tool ghi idempotent theo `tool_call_id` (UNIQUE trong `tool_invocations`): chạy lại từ checkpoint trả lại kết quả đã lưu, không ghi lần hai.
3. Chỉ server resume interrupt; không có API cho client gửi giá trị resume tùy ý.
4. State của graph không chứa OTP, mật khẩu (đầu vào đã qua bộ lọc bí mật trước khi vào graph).
5. Test graph bằng `FakeProvider` + checkpointer trong bộ nhớ; không gọi mạng.

## Alternatives Considered
### Vòng lặp tự viết (ADR-003)
- Pros: ít phụ thuộc, kiểm soát hoàn toàn.
- Cons: tự làm persistence, retry, pause/resume; khó trả lời câu hỏi "vì sao không dùng framework".
- Superseded theo quyết định của chủ dự án; các ưu điểm kiểm soát được giữ bằng node tự viết và provider riêng.
### LangGraph + LangChain đầy đủ (`create_agent`, `ChatDeepSeek`)
- Rejected: chủ dự án loại LangChain; rủi ro `reasoning_content`.
### PydanticAI / OpenAI Agents SDK
- Rejected như ADR-003.

## Consequences
- Thêm khoảng 1,5–2 ngày công học và tích hợp (graph, interrupt, checkpointer Postgres, streaming) so với vòng lặp tự viết; bù một phần vì không tự viết persistence/retry.
- Bảng `messages` chỉ còn là bản ghi hiển thị/kiểm toán (đã lọc); ngữ cảnh gửi LLM (kể cả `reasoning_content`) nằm trong checkpoint.
- Tên API cụ thể (tham số retry, chế độ stream) xác minh bằng tài liệu chính thức trong spike tuần 1, ghi vào bản bàn giao đầu tiên.
