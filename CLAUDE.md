# CLAUDE.md — IT Helpdesk Agent (codebase)

Hệ thống helpdesk IT nội bộ mô phỏng + AI Agent (LLM qua API tương thích OpenAI, mặc định DeepSeek) tiếp nhận và xử lý yêu cầu, có Rule Checker tất định và bộ đánh giá.

## Đọc trước khi code
1. `docs/requirements/SRS.md` — dịch vụ SV-xx, quy tắc BR-xx, FR/NFR, mức ưu tiên P0/P1/P2.
2. `docs/design/ARCHITECTURE.md` — phân tầng, quy tắc phụ thuộc, cấu trúc thư mục.
3. `docs/design/AGENT_AND_POLICY.md` — tool, Tool Gateway, Rule Checker, lớp LLM.
4. `docs/design/ERD.md` — bảng, cột, enum. Tên trong code phải khớp tài liệu này.
5. `docs/decisions/` — không quyết định lại điều đã có ADR; muốn đổi thì viết ADR mới thay thế.
6. `docs/design/TECH_STACK.md` — công nghệ, phiên bản, vai trò; thêm thư viện phải cập nhật tại đây.
7. `docs/design/WORKFLOWS.md` — use case, luồng nghiệp vụ, máy trạng thái, sơ đồ thành phần/triển khai.
8. `docs/handover/README.md` — danh sách tài liệu bàn giao; **đọc bản bàn giao gần nhất của module sắp sửa** trước khi code.
9. `docs/design/INTEGRATION.md` — **bắt buộc đọc trước mọi việc liên quan đến tích hợp** hệ thống ngoài; yêu cầu và kế hoạch GLPI, Keycloak, tách service ở `docs/requirements/INTEGRATION_SRS.md`.

## Tích hợp hệ thống ngoài (bắt buộc, chủ dự án yêu cầu 2026-12-23)
- Hệ thống ngoài được coi là cố định: lỗi khi tích hợp thì **sửa phía Agent 67, trong adapter**; không sửa, vá hay fork mã nguồn của họ. Phía họ chỉ đổi bằng cấu hình hoặc plugin chính thức.
- Không đổi graph, prompt, Rule Checker hay nới quy tắc an toàn để chiều một hệ thống cụ thể.
- Quy ước đầy đủ TH-01..11, bảng "lỗi ở đâu sửa ở đó" và danh sách phải thử: `docs/design/INTEGRATION.md`. Ngoại lệ cần chủ dự án đồng ý và một ADR.

## Định nghĩa "xong" một tính năng (bắt buộc)
Một tính năng = một mục trong ROADMAP hoặc một nhóm FR/BR/tool/trang hoàn chỉnh (ví dụ "Rule Checker + BR-01..08", "OTP + SV-01/02", "truy xuất hybrid"). Chỉ được báo "xong" khi đủ cả:
1. Code + test của tính năng chạy qua; `ruff`, `pyright`, `pytest` sạch (ghi số test thực tế, không ước lượng).
2. Tài liệu thiết kế liên quan (SRS/ERD/AGENT_AND_POLICY/WORKFLOWS) khớp với code; lệch thì sửa tài liệu hoặc viết ADR, ghi nhật ký trong `docs/README.md`.
3. **Viết tài liệu bàn giao** `docs/handover/HO-<số 3 chữ số>-<tên-ngắn>.md` theo mẫu `docs/handover/_TEMPLATE.md` và thêm một dòng vào bảng trong `docs/handover/README.md`.
4. Báo lại cho người dùng: đã làm gì, kiểm chứng thế nào, còn thiếu gì.
Tài liệu bàn giao nằm trong repo public: không ghi thông tin cá nhân, khóa API, nội dung research notes; chỉ ghi điều đã kiểm chứng, phần chưa kiểm chứng phải ghi rõ.

## Bất biến kiến trúc (không được phá)
- Ở Core chỉ `services/` ghi CSDL; router API và tool của agent gọi services, không tự ghi. Bảng của Agent 67 (tin nhắn, lời gọi LLM, tài liệu, checkpoint) chỉ gói `agent67` ghi. Không bên nào đọc hay ghi bảng của bên kia (ADR-022, `docs/design/SERVICE_SPLIT.md`).
- Mọi service thay đổi dữ liệu nhận `ActionContext`, gọi `PolicyEngine.check()` trước khi ghi, ghi `audit_log` trong cùng transaction.
- Tool của agent **không** nhận tham số danh tính người yêu cầu; danh tính lấy từ `ActionContext` do server dựng.
- OTP và mật khẩu không bao giờ đi qua LLM, không nằm trong `messages`, log hay audit.
- Mọi hàm truy xuất tài liệu nhận tập tài liệu được phép từ `acl.allowed_document_ids(session, scope)` (`agent67/knowledge/acl.py`; `DocumentScope` do Core quyết định) làm tham số bắt buộc; lọc trước khi xếp hạng; reranker ngoài chỉ nhận đoạn đã lọc (BR-19).
- `now()` và số ngẫu nhiên chỉ lấy qua `Clock` / `Rng` (để test và đánh giá tái lập được).
- Tên model, base_url, giá token đọc từ cấu hình — không hardcode.
- **Mở rộng được** (ADR-018): graph, gateway, engine và harness không rẽ nhánh theo mã dịch vụ hay tên nghiệp vụ; thêm nghiệp vụ theo các bước ở ARCHITECTURE §9. Không dựng lớp trừu tượng trước khi có trường hợp dùng thứ hai.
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

  - `doc_qa` biên dịch với `checkpointer=False`, nếu không nguyên văn tài liệu vào bảng checkpoint.
  - Mọi `invoke`/`stream`/resume của graph chính: `durability="sync"` (subgraph `doc_qa`: `"exit"`), `recursion_limit` tường minh, `context=GraphContext` (subgraph `doc_qa`: `AgentRunContext`); `config["configurable"]` chỉ chứa `thread_id`.
  - `RetryPolicy` luôn có `retry_on` lọc theo `LLMError.retryable`.
  - Trước khi gọi graph, kiểm `get_state(cfg).interrupts`: gửi input mới vào thread đang chờ OTP sẽ âm thầm hủy bước chờ.
- **Service**: bị luật từ chối thì trả về `ServiceResult`, không raise (raise sẽ mất dòng audit); lỗi nghiệp vụ thì raise `DomainError`. Mẫu: `services/identity/accounts.py`. Module mới đặt vào nhóm có sẵn trong `services/`; nhóm chỉ dùng nhóm ở lớp dưới (ARCHITECTURE mục 3, `lint-imports` kiểm).

## Lệnh thường dùng (chạy trong `backend/`)
- Từ gốc repo có `Makefile` (NFR-PORT-02): `make` liệt kê lệnh tắt (`quickstart`, `env`, `db-reset`, `api`, `web`, `check`...); `make env` đồng bộ `.env` theo `.env.example`, luôn hỏi trước.
- `docker compose up -d db` · `uv sync` · `uv run helpdesk-admin reset-db --yes` · `uv run helpdesk-admin demo-accounts`
- Đếm dòng code (loại thư viện, cấu hình, tài liệu): `uv run python ../scripts/count_loc.py` (tùy chọn `--by-dir`, `--top N`, `--json`, `--show-excluded`)
- Trước khi báo xong: `uv run ruff format --check . ../scripts`, `uv run ruff check . ../scripts`, `uv run pyright`, `uv run lint-imports`, `uv run pytest`

## Tiêu chuẩn code (bắt buộc, chủ dự án yêu cầu 2026-12-13)
- **Tên nói lên ý định**; hàm ngắn, một việc, đọc như một chuỗi bước có tên. Không viết tắt khó hiểu, không số/chuỗi "ma thuật" (đặt hằng có tên, kèm mã BR/ADR nếu có).
- **Không lặp, không thừa**: không code chết, không code comment lại, không lớp trừu tượng cho nhu cầu chưa có. Có sẵn hàm dùng được thì dùng lại.
- **Comment chỉ giải thích VÌ SAO** khi điều đó không tự thấy được từ code (ràng buộc, bẫy, lý do chọn). Không kể lại code làm gì, không kể quá trình sửa, không `TODO`/`FIXME` (việc còn lại ghi vào bàn giao hoặc PROGRESS).
- **Không ký tự trang trí** trong code, comment, log, output: không vạch kẻ (`# ---- x ----`, `# ====`), emoji, mũi tên, khung. Cần chia mục nghĩa là file đang gộp nhiều chủ đề: tách file.
- Docstring ngắn cho module và hàm công khai khi hợp đồng không hiện rõ qua chữ ký hàm (điều kiện gọi, transaction, lỗi trả về).
- Lỗi phải lộ ra: không `except` nuốt lỗi; thông điệp lỗi đủ để dò nguyên nhân nhưng không chứa bí mật hay nội dung hội thoại.
- Import ở đầu file; import trong hàm chỉ cho gói tùy chọn. Comment không ghi số thứ tự hay lịch sử công việc.
- Phần kiểm được bằng máy do `ruff`, Prettier (`npm run format`) và `backend/tests/unit/test_code_style.py` chặn; phần còn lại kiểm ở bước review.

## Nhánh và Pull Request (bắt buộc, chủ dự án yêu cầu 2026-12-14)
- `develop` là nhánh làm việc chính. **Không làm việc, không commit trực tiếp trên `main`**.
- Mỗi hạng mục làm trên nhánh phụ tách từ `develop`, tên `<loại>/<mô-tả-ngắn>` với loại là `feat`, `fix`, `refactor`, `docs`, `test`, `chore`; xong thì tạo PR vào `develop`.
- PR đã merge thì xóa nhánh phụ trên remote và local (gỡ worktree trước nếu có).
- Commit message, tiêu đề và mô tả PR, comment trên PR viết bằng **tiếng Việt** (thuật ngữ chuyên ngành giữ tiếng Anh); tên nhánh phụ viết bằng **tiếng Anh** (chủ dự án yêu cầu 2026-12-21). Không đưa thông tin cá nhân vào commit hay PR.
- PR phát hành `develop` vào `main` nâng số phiên bản ở `backend/pyproject.toml` (rồi `uv lock`), `frontend/package.json` và `package-lock.json`; API đọc số từ gói backend, có test giữ hai số bằng nhau.
- Hạn chế PR thừa: gom các việc liên quan hoặc cả một hạng mục lớn vào một PR; tài liệu và bàn giao của tính năng đi cùng PR của tính năng đó.

## Quy ước
- Python 3.12, quản lý bằng `uv`; định dạng/lint `ruff`; kiểm tra kiểu `pyright`; test `pytest`.
- CSDL: PostgreSQL 17 + pgvector chạy bằng `docker compose up -d db` (ADR-015); SQLAlchemy 2 + psycopg 3; đổi schema thì sửa model **và** thêm migration Alembic trong `backend/src/helpdesk/models/migrations/versions/`, có test so hai cách dựng (ERD §4). Test cần CSDL dùng cùng image Docker, không thay bằng SQLite.
- Agent: LangGraph (Graph API) + `langgraph-checkpoint-postgres`. **Cấm** thêm `langchain`, `langchain-openai`, `langchain-community`, `langchain-deepseek`; `langchain-core` chỉ dùng kiểu message. Test graph bằng `FakeProvider` + checkpointer trong bộ nhớ.
- Kiểm thử (chủ dự án duyệt 2026-12-24): mỗi hành vi chỉ kiểm ở một tầng, tầng thấp nhất thể hiện được nó; không viết test cho thư viện, công cụ phụ, câu chữ hay chi tiết cài đặt; bảng tham số chỉ giữ 2 đến 5 trường hợp đại diện. Khi đang làm chỉ chạy test liên quan, chạy cả bộ một lần trước khi mở PR.
- Mỗi quy tắc BR-xx có test cho phép và test chặn. Test không được gọi LLM thật (dùng `FakeProvider`); test gọi API thật đánh dấu `@pytest.mark.llm`.
- Frontend: React + Vite + TypeScript + Tailwind + shadcn/ui; kiểu API sinh từ OpenAPI, không viết tay.
- Giao diện và nội dung hội thoại bằng tiếng Việt; tên biến, bảng, cột, log bằng tiếng Anh.
- Dữ liệu chỉ là dữ liệu giả do `helpdesk.seed` sinh. Không đưa dữ liệu người thật vào repo.
- Repo này **public**: không commit `.env`, khóa API, thông tin cá nhân, ghi chú khảo sát.
- Đánh giá agent: chỉ tinh chỉnh trên split `dev`; split `test` chỉ chạy khi đã đóng băng cấu hình (xem `docs/testing/EVALUATION_PLAN.md` §6).
