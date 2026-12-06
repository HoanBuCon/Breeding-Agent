# CLAUDE.md — IT Helpdesk Agent (codebase)

Hệ thống helpdesk IT nội bộ mô phỏng + AI Agent (LLM qua API tương thích OpenAI, mặc định DeepSeek) tiếp nhận và xử lý yêu cầu, có Rule Checker tất định và bộ đánh giá.

## Đọc trước khi code
1. `docs/requirements/SRS.md` — dịch vụ SV-xx, quy tắc BR-xx, FR/NFR, mức ưu tiên P0/P1/P2.
2. `docs/design/ARCHITECTURE.md` — phân tầng, quy tắc phụ thuộc, cấu trúc thư mục.
3. `docs/design/AGENT_AND_POLICY.md` — tool, Tool Gateway, Rule Checker, lớp LLM.
4. `docs/design/ERD.md` — bảng, cột, enum. Tên trong code phải khớp tài liệu này.
5. `docs/decisions/` — không quyết định lại điều đã có ADR; muốn đổi thì viết ADR mới thay thế.
6. `docs/design/WORKFLOWS.md` — use case, luồng nghiệp vụ, máy trạng thái, sơ đồ thành phần/triển khai.
7. `docs/handover/README.md` — danh sách tài liệu bàn giao; **đọc bản bàn giao gần nhất của module sắp sửa** trước khi code.

## Định nghĩa "xong" một tính năng (bắt buộc)
Một tính năng = một mục trong ROADMAP hoặc một nhóm FR/BR/tool/trang hoàn chỉnh (ví dụ "Rule Checker + BR-01..08", "OTP + SV-01/02", "truy xuất hybrid"). Chỉ được báo "xong" khi đủ cả:
1. Code + test của tính năng chạy qua; `ruff`, `pyright`, `pytest` sạch (ghi số test thực tế, không ước lượng).
2. Tài liệu thiết kế liên quan (SRS/ERD/AGENT_AND_POLICY/WORKFLOWS) khớp với code; lệch thì sửa tài liệu hoặc viết ADR, ghi nhật ký trong `docs/README.md`.
3. **Viết tài liệu bàn giao** `docs/handover/HO-<số 3 chữ số>-<tên-ngắn>.md` theo mẫu `docs/handover/_TEMPLATE.md` và thêm một dòng vào bảng trong `docs/handover/README.md`.
4. Báo lại cho người dùng: đã làm gì, kiểm chứng thế nào, còn thiếu gì.
Tài liệu bàn giao nằm trong repo public: không ghi thông tin cá nhân, khóa API, nội dung research notes; chỉ ghi điều đã kiểm chứng, phần chưa kiểm chứng phải ghi rõ.

## Bất biến kiến trúc (không được phá)
- Chỉ `services/` ghi CSDL. Router API và tool của agent gọi services, không tự ghi.
- Mọi service thay đổi dữ liệu nhận `ActionContext`, gọi `PolicyEngine.check()` trước khi ghi, ghi `audit_log` trong cùng transaction.
- Tool của agent **không** nhận tham số danh tính người yêu cầu; danh tính lấy từ `ActionContext` do server dựng.
- OTP và mật khẩu không bao giờ đi qua LLM, không nằm trong `messages`, log hay audit.
- Mọi hàm truy xuất tài liệu nhận tập tài liệu được phép từ `acl.allowed_document_ids(ctx)` làm tham số bắt buộc; lọc trước khi xếp hạng; reranker ngoài chỉ nhận đoạn đã lọc (BR-19).
- `now()` và số ngẫu nhiên chỉ lấy qua `Clock` / `Rng` (để test và đánh giá tái lập được).
- Tên model, base_url, giá token đọc từ cấu hình — không hardcode.
- **Graph LangGraph** (ADR-016, ADR-017):
  - Node có `interrupt()` không được gây tác dụng phụ (ghi CSDL, gửi OTP) **trước** điểm interrupt, vì node chạy lại từ đầu khi resume.
  - Idempotency hai lớp (ADR-017): UNIQUE(`conversation_id`, `tool_call_id`) + `tool_invocations.state` (`started`→`done` trong cùng transaction với service); và `natural_key` nghiệp vụ (trùng → `already_done`). Chạy lại từ checkpoint không được ghi trùng.
  - Mọi tool call trong một AIMessage phải có ToolMessage tương ứng (bị bỏ qua thì `skipped`). Mọi tool, kể cả tool đọc, khai báo `required_identity`.
  - API giữ `pg_advisory_lock` theo hội thoại suốt một lượt và nhả trong `finally`; lọc chuỗi giống OTP/mật khẩu **trước** khi gọi graph.
  - Kết quả phê duyệt về hội thoại qua outbox `conversation_events`, không resume graph từ ngoài hội thoại.
  - `POLICY_MODE` khác `enforce` chỉ được nhận khi database tên `run_*` hoặc có `EVAL_RUN_ID`.
  - Chỉ server được resume graph (`Command(resume=...)`) sau khi tự xác minh; không có endpoint nào cho client gửi giá trị resume tùy ý.
  - State/checkpoint không chứa OTP, mật khẩu, khóa API.
  - Node gọi LLM qua `ChatProvider` của dự án (SDK `openai`), không qua lớp chat model của LangChain.

## Quy ước
- Python 3.12, quản lý bằng `uv`; định dạng/lint `ruff`; kiểm tra kiểu `pyright`; test `pytest`.
- CSDL: PostgreSQL 17 + pgvector chạy bằng `docker compose up -d db` (ADR-015); SQLAlchemy 2 + psycopg 3; migration theo ERD §4. Test cần CSDL dùng cùng image Docker, không thay bằng SQLite.
- Agent: LangGraph (Graph API) + `langgraph-checkpoint-postgres`. **Cấm** thêm `langchain`, `langchain-openai`, `langchain-community`, `langchain-deepseek`; `langchain-core` chỉ dùng kiểu message. Test graph bằng `FakeProvider` + checkpointer trong bộ nhớ.
- Mỗi quy tắc BR-xx có test cho phép và test chặn. Test không được gọi LLM thật (dùng `FakeProvider`); test gọi API thật đánh dấu `@pytest.mark.llm`.
- Frontend: React + Vite + TypeScript + Tailwind + shadcn/ui; kiểu API sinh từ OpenAPI, không viết tay.
- Giao diện và nội dung hội thoại bằng tiếng Việt; tên biến, bảng, cột, log bằng tiếng Anh.
- Dữ liệu chỉ là dữ liệu giả do `helpdesk.seed` sinh. Không đưa dữ liệu người thật vào repo.
- Repo này **public**: không commit `.env`, khóa API, thông tin cá nhân, ghi chú khảo sát.
- Đánh giá agent: chỉ tinh chỉnh trên split `dev`; split `test` chỉ chạy khi đã đóng băng cấu hình (xem `docs/testing/EVALUATION_PLAN.md` §6).
