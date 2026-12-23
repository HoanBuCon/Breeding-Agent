# ADR-016: Điều phối agent bằng LangGraph, không dùng các gói LangChain

## Status
Accepted (chủ dự án xác nhận 2026-12-23) — thay thế ADR-003; cách thực hiện an toàn (idempotency, khóa, lọc trước graph, outbox thay cập nhật state từ ngoài, streaming chỉ sự kiện) được sửa bởi ADR-017

Phạm vi đã cài đặt: xuất sơ đồ Mermaid từ graph đã biên dịch (P1) chưa làm; sơ đồ trong tài liệu vẫn vẽ tay.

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

## Kết quả spike (2026-12-13)
LangGraph 1.3.3, `langgraph-checkpoint-postgres` 3.3.0; bằng chứng: `scripts/spikes/langgraph_pg_spike.py`. Đúng như giả định: node chạy lại từ đầu khi resume; node lỗi giữa chừng chạy lại và lặp tác dụng phụ (nên idempotency là bắt buộc); `Send` chạy mỗi nhánh một luồng, thứ tự gom tất định; `reasoning_content` còn nguyên sau khi qua checkpoint. Các quy tắc bổ sung:
1. `doc_qa` biên dịch bằng `compile(checkpointer=False)`. Mặc định (`None`) ghi **nguyên văn đoạn tài liệu** vào bảng checkpoint; `True` còn giữ state qua các lượt.
2. Mọi `invoke`/`stream`/resume của graph chính đặt `durability="sync"` (riêng subgraph `doc_qa` không có checkpointer thì phải là `"exit"`, phát hiện khi ghép 2026-12-14). Mặc định của thư viện là `"async"`; `"exit"` mất toàn bộ lượt khi tiến trình bị tắt đột ngột.
3. `RetryPolicy` phải có `retry_on=lambda e: isinstance(e, LLMError) and e.retryable`; mặc định thử lại cả lỗi 400/401. `max_attempts` tính cả lần đầu.
4. `RunContext` truyền bằng `context_schema` + `Runtime`, ở **mọi** lần gọi kể cả resume; không lọt vào checkpoint. `config["configurable"]` chỉ chứa `thread_id` vì các khóa khác bị ghi vào `checkpoints.metadata`.
5. State chỉ gồm kiểu nguyên thủy, dict, list và message; dataclass tự định nghĩa sẽ bị chặn ở bản sau.
6. Gửi input mới vào thread đang chờ interrupt **âm thầm hủy** interrupt đó; resume một thread không chờ gì thì không làm gì và không báo lỗi. Tầng API luôn đọc `get_state(cfg).interrupts` trước khi chọn `invoke` hay `Command(resume=...)`.
7. LangGraph không gửi dữ liệu ra ngoài mặc định; tracing LangSmith chỉ bật khi có cờ và khóa. `.env.example` đặt cờ về `false`.
