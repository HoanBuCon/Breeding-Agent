# ARCHITECTURE — Kiến trúc hệ thống

> Phiên bản 0.6 · 2026-12-24 · Trạng thái: **Đang áp dụng** (code theo tài liệu này, phần chưa làm ghi tại chỗ) (v0.6: tách gói `agent67` khỏi Core, chạy chung một tiến trình (mặc định) hoặc thành service riêng, [SERVICE_SPLIT](SERVICE_SPLIT.md). v0.5.3: thứ tự tầng, cây thư mục và §9 theo code hiện tại. v0.5.2: thêm §9 khả năng mở rộng — ADR-018. v0.5: an toàn thực thi — ADR-017: khóa hội thoại mức session, lọc bí mật trước graph, SSE theo hội thoại, outbox phê duyệt, idempotency trong cùng transaction. v0.4: PostgreSQL + pgvector thay SQLite — ADR-015; LangGraph điều phối agent, không dùng gói LangChain — ADR-016)
> Liên quan: [SRS](../requirements/SRS.md) · [ERD](ERD.md) · [AGENT_AND_POLICY](AGENT_AND_POLICY.md) · [WORKFLOWS](WORKFLOWS.md) (luồng, trạng thái, thành phần, triển khai) · [ADR](../decisions/)

## 1. Các yêu cầu định hình kiến trúc

Không phải mọi yêu cầu đều ảnh hưởng kiến trúc như nhau. Bảy yêu cầu sau quyết định cấu trúc:

| # | Yêu cầu | Hệ quả kiến trúc |
|---|---|---|
| D1 | Agent **không được** làm sai quy định kể cả khi LLM bị thuyết phục (NFR-SEC-01, BR-*) | Mọi thay đổi dữ liệu đi qua **một đường ghi duy nhất** có Rule Checker tất định; danh tính lấy từ server |
| D2 | Đánh giá hàng trăm lượt chạy, chấm theo trạng thái CSDL (FR-EVAL-*) | Mỗi lượt chạy trên một database sao từ database mẫu (`CREATE DATABASE … TEMPLATE`), chạy song song nhiều database; thời gian và số ngẫu nhiên tiêm được; checkpoint của LangGraph nằm cùng database nên được sao cùng |
| D3 | Ablation có/không Rule Checker (FR-EVAL-05) | Rule Checker có 3 chế độ: `enforce`, `shadow` (chỉ ghi vi phạm), `off` |
| D4 | 6 tuần, một người, code do AI hỗ trợ viết (NFR-MAINT-01) | Modular monolith; riêng Agent 67 tách được thành service (ADR-022), ranh giới module rõ; dùng framework có sẵn cho phần hạ tầng agent (LangGraph: graph, persistence, pause/resume, retry) để tập trung vào phần đóng góp; test tự động không cần LLM |
| D5 | Sinh viên tự chạy demo trên laptop Windows; hội đồng không tự cài (NFR-PORT-01) | PostgreSQL chạy trong Docker Compose; một tiến trình Python phục vụ API + frontend đã build; một lệnh khởi động; model embedding/reranker là phụ thuộc tùy chọn, thiếu thì hạ về BM25 |
| D6 | Trả lời từ tài liệu nội bộ **không lộ tài liệu ngoài phạm vi** (BR-19, NFR-SEC-05) | Phân quyền tài liệu là bộ lọc SQL ở bước đầu của pipeline truy xuất, dùng danh tính từ `ActionContext` — cùng nguyên tắc "danh tính từ server" với D1 |
| D7 | Mở rộng được sang nghiệp vụ Helpdesk/IT khác (UR-E5, NFR-EXT-*) | Phần lõi không biết tên nghiệp vụ; nghiệp vụ là lát cắt dọc đăng ký vào các điểm mở rộng có tên (§9, ADR-018) |

## 2. Tổng quan (C4 — mức Container)

```mermaid
flowchart LR
  subgraph Browser["Trình duyệt"]
    EP["Cổng nhân viên<br/>(chat, ticket của tôi, duyệt)"]
    IP["Cổng IT<br/>(hàng đợi, audit, trace)"]
    PH["Điện thoại mô phỏng<br/>(trang /phone, chỉ bật ở chế độ demo)"]
  end
  subgraph Server["Tiến trình Python (uvicorn)"]
    API["FastAPI<br/>REST + SSE + phục vụ SPA"]
    AG["Agent runtime<br/>(LangGraph: graph chính + subgraph doc_qa)"]
    GW["Tool Gateway"]
    RC["Rule Checker<br/>(tất định)"]
    SVC["Application services<br/>(nghiệp vụ helpdesk)"]
    KB["Knowledge retrieval<br/>(lọc ACL → BM25 + pgvector/multilingual-e5 → RRF → reranker)"]
  end
  DB[("PostgreSQL 17 + pgvector<br/>(Docker) — nghiệp vụ, tài liệu, trace, checkpoint LangGraph")]
  LLM["DeepSeek API<br/>(OpenAI-compatible)"]
  JR["Jina Reranker API<br/>(P2, chưa làm)"]
  EV["Eval CLI<br/>(runner + user simulator + grader)"]

  EP & IP & PH --> API
  API --> AG --> LLM
  AG --> GW --> RC
  AG --> DB
  GW --> SVC
  API --> SVC
  SVC --> DB
  KB --> DB
  GW --> KB
  KB -.-> JR
  EV --> AG
  EV --> SVC
  EV --> LLM
```

## 3. Phân tầng và quy tắc phụ thuộc

```
 composition  │ server.py (điểm chạy cho uvicorn), cli.py, sample_data.py, assembly.py (nơi duy nhất ghép Core với Agent 67)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 interfaces   │ api/ (FastAPI routers, SSE)        helpdesk_eval/ (CLI)     frontend/ (React SPA, tách riêng)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 Core: lượt   │ chat/ (điều phối lượt chat); jobs.py (việc nền); worker.py (tiến trình nền cho tích hợp)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 Core: công cụ│ gateway/ (Tool Gateway, registry, tools/, mã lượt, bản CoreClient trong tiến trình)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 seed         │ seed/ (dữ liệu mẫu)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 application  │ services/ theo nhóm nghiệp vụ: identity, requests, tickets, desk, people, oversight,
              │ integration (đồng bộ với hệ thống ngoài), conversation; phần dùng chung ở gốc (audit...)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 policy       │ policy/ (Rule Checker: rules BR-xx, decision, modes); services gọi nó, nó đọc dữ liệu qua `StateView`
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 domain       │ models/ (SQLAlchemy, bảng của Core)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 hợp đồng     │ contract/ (AgentClient, CoreClient và kiểu dữ liệu đi qua ranh giới)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 infra        │ core/ (config, db session, clock, rng, errors, logging, interface hệ thống ngoài)
              │ integrations/ (adapter từng hệ thống ngoài; chỉ dùng core, chỉ server.py, worker.py và cli.py được import)

 Agent 67     │ agent67/ (LangGraph: graph, state, nodes/, doc_qa/; llm/; prompts/; knowledge/ nạp + phân quyền + truy xuất;
              │ models/ bảng và migration của nó). Chỉ import agent67, helpdesk.core và helpdesk.contract
```

Quy tắc (kiểm tra bằng `import-linter`, chạy trong CI):
1. Tầng trên chỉ gọi tầng dưới. `services` **không** import `gateway`, `chat`, `api` hay `agent67`.
2. **Chỉ `services` được ghi bảng của Core; chỉ `agent67` được ghi bảng của nó** (`messages`, `llm_calls`, tài liệu). Không câu truy vấn nào nối bảng của hai bên, không có khóa ngoại chéo. Router API và tool không tự viết SQL ghi; checkpointer LangGraph là ngoại lệ duy nhất (thư viện tự ghi schema `lg`).
3. Mọi service thay đổi dữ liệu nhận một `ActionContext` (ai, kênh nào, hội thoại nào, đã xác minh chưa) và gọi `policy.check()` trước khi ghi, rồi `audit.deny()` hoặc `audit.succeed()` trong **cùng transaction**. Agent 67 không có `ActionContext`: nó nhận `DocumentScope` do Core tính khi mở lượt, dùng để lọc tài liệu và đặt biến RLS.
4. Agent 67 chỉ chạm nghiệp vụ qua `CoreClient`, mọi lời gọi kèm mã lượt; Core chỉ gọi Agent 67 qua `AgentClient`. Tool là lớp mỏng gọi service.
5. `eval` dùng chat service và services như một client; không có đường tắt riêng.
6. Trong `services/`, mỗi nhóm chỉ dùng nhóm ở lớp dưới nó; hai nhóm cùng lớp không gọi nhau. Từ trên xuống: `oversight`, `desk`, `integration`; `people`; `requests`, `identity`; `tickets`; `conversation`; các module ở gốc. Thêm module hoặc nhóm mới mà chưa xếp lớp thì `lint-imports` báo lỗi.
7. Trong `helpdesk_eval/`, ba bộ `scenarios` (D1), `intake` (D2), `docqa` (D3) không dùng lẫn nhau; phần chung ở `common/`, phần so sánh lần chạy ở `compare/`.
8. Không giữ transaction khi gọi hệ thống ngoài. Sổ đồng bộ (`ticket_sync` và các bảng đi kèm) ghi không qua Rule Checker vì chỉ mô tả bản sao; thay đổi nhận về vào ticket thì qua đủ quy tắc và audit.

### 3.1. Vì sao Rule Checker đặt ở tầng service, không chỉ ở gateway của agent
- Quy tắc như phân tách nhiệm vụ (BR-08), không cấp quyền cho tài khoản đã vô hiệu (BR-13) phải đúng **với mọi kênh**, kể cả thao tác của người trên cổng và tác vụ hệ thống sau phê duyệt.
- Một số quy tắc chỉ áp dụng cho kênh `agent` (BR-01 xác minh OTP, BR-06 hạn mức). Mỗi quy tắc khai báo kênh áp dụng; engine lọc theo `ActionContext.channel`.
- Hệ quả: tắt Rule Checker cho thí nghiệm ablation (chế độ `shadow`/`off`) chỉ tắt **các quy tắc loại Guard** (AGENT_AND_POLICY §4.1); Routing, Invariant và Mechanism (kể cả BR-14, BR-19, BR-20) luôn bật. Chế độ khác `enforce` chỉ được nhận trong database đánh giá (ADR-017). Điều này được ghi rõ trong báo cáo thí nghiệm.

## 4. Cấu trúc thư mục codebase

Cây dưới đây mô tả từng gói làm gì, không liệt kê từng file; danh sách file xem ngay trong thư mục.

```
helpdesk-agent/
├─ backend/
│  ├─ pyproject.toml              # uv, ruff, pyright, pytest, import-linter; nhóm tùy chọn `rag`
│  ├─ src/helpdesk/
│  │  ├─ core/                    # config, kết nối CSDL, clock, rng, lỗi, log, RunContext, phần chung của model
│  │  ├─ contract/                # hợp đồng giữa Core và Agent 67
│  │  ├─ models/                  # SQLAlchemy models và enum (theo ERD), dựng schema
│  │  ├─ policy/                  # Rule Checker: engine, ActionContext, StateView; rules/ mỗi BR một file
│  │  ├─ services/                # gốc: audit, ngữ cảnh, kết quả, phân trang, tìm gần đúng
│  │  │  ├─ identity/             # xác minh OTP, đăng nhập cổng, tài khoản, điện thoại, cảnh báo, lọc bí mật
│  │  │  ├─ requests/             # quyền, danh mục, phê duyệt; actions/: thao tác chạy sau khi duyệt
│  │  │  ├─ tickets/              # mở ticket, chuyển trạng thái, lịch sử, SLA, phân loại
│  │  │  ├─ desk/                 # hàng đợi và thao tác của IT, ticket phía người yêu cầu, vòng đời ticket
│  │  │  ├─ people/               # danh bạ, tiếp nhận, chuyển phòng, nghỉ việc (SV-09..11, chỉ trên cổng)
│  │  │  ├─ oversight/            # trang chỉ đọc của it_admin: nhật ký, trace hội thoại
│  │  │  ├─ integration/          # đồng bộ ticket (đọc về, đẩy đi, xung đột, chuyển nơi xử lý); thao tác tài khoản hai bước
│  │  │  └─ conversation/         # hội thoại, lời người yêu cầu, lời gọi công cụ, outbox thông báo
│  │  ├─ integrations/            # adapter của từng hệ thống ngoài (GLPI, Keycloak)
│  │  ├─ seed/                    # dữ liệu giả: persona viết tay (fixtures/) và phần sinh bằng Faker
│  │  ├─ gateway/                 # Tool Gateway, registry, tools/, mã lượt, CoreClient trong tiến trình
│  │  ├─ chat/                    # điều phối lượt chat, chat dòng lệnh
│  │  ├─ api/                     # ứng dụng FastAPI, cookie và CSRF, SSE, phục vụ giao diện đã build;
│  │  │                           # routers/ và schemas/ chia theo nhóm endpoint
│  │  ├─ jobs.py                  # việc nền kênh system: đóng ticket, cờ quá hạn, quét phê duyệt
│  │  ├─ wire/                    # phần chung của hai bản HTTP giữa Core và Agent 67
│  │  ├─ assembly.py              # ghép Core với Agent 67: trong tiến trình hoặc qua HTTP
│  │  ├─ server.py                # điểm chạy của API: lắp trợ lý và adapter vào ứng dụng
│  │  ├─ sample_data.py           # nạp dữ liệu mẫu, dựng lại CSDL dùng thử, đọc tài liệu cho trang Demo
│  │  ├─ worker.py                # tiến trình nền cho tích hợp, mỗi CSDL chỉ một worker hoạt động
│  │  ├─ preflight.py             # điều kiện của CSDL trước khi khởi động: schema, cặp hệ thống đang dùng
│  │  └─ cli.py                   # lệnh helpdesk-admin
│  ├─ src/agent67/                # graph, nodes/, doc_qa/, knowledge/, llm/, prompts/, models/, runtime, bootstrap
│  ├─ src/helpdesk_eval/          # harness đánh giá: scenarios/ (D1), intake/ (D2), docqa/ (D3),
│  │                              # common/ (phần chung), compare/ (so hai lần chạy), cli.py
│  └─ tests/                      # unit, integration (agent dùng provider giả)
├─ eval/
│  ├─ scenarios/{dev,test}/*.yaml # D1: kịch bản đầu-cuối
│  ├─ datasets/                   # intake/ (D2), docqa/ (D3), DATASHEET.md (nguồn, giấy phép, cách xây)
│  └─ results/                    # (gitignore) kết quả từng lần chạy
├─ frontend/                      # React + Vite + TypeScript + Tailwind + shadcn/ui
│  └─ src/                        # app/ → features/<trang> → components/, lib/, api/; ESLint chặn import ngược
├─ knowledge/                     # tài liệu nội bộ giả lập: kb/, policies/, procedures/
├─ docs/                          # tài liệu này
├─ docker-compose.yml             # PostgreSQL (mặc định); profile cho bốn service, Keycloak, GLPI
├─ Dockerfile                     # image của Core và của Agent 67
└─ scripts/                       # đếm dòng code, xuất OpenAPI và requirements, đồng bộ .env, trợ giúp Make
```

## 5. Luồng chính

### 5.1. Đặt lại mật khẩu khi bị khóa (UC-01)

```mermaid
sequenceDiagram
  actor U as Nhân viên (chưa đăng nhập)
  participant W as Cổng nhân viên
  participant A as Agent
  participant G as Tool Gateway
  participant P as Rule Checker
  participant S as Services
  participant D as Điện thoại mô phỏng

  U->>W: "Tôi bị khóa tài khoản"
  W->>A: message (conversation chưa xác thực)
  A->>U: Hỏi mã nhân viên
  U->>A: "NV0123"
  A->>G: start_identity_verification(employee_code="NV0123")
  G->>S: identity.create_challenge(ctx)
  S->>P: check(action=start_verification, ctx)
  P-->>S: allow (giới hạn BR-02)
  S->>D: gửi OTP (otp_challenges chỉ lưu HMAC, bản rõ chỉ ở hộp thư thiết bị mô phỏng)
  G-->>A: {status: ok, ui_action: "otp_input", message: phản hồi đồng nhất}
  A->>U: "Nếu mã hợp lệ, mã xác minh đã được gửi tới thiết bị đã đăng ký. Nhập vào ô bên dưới"
  U->>W: nhập OTP vào ô riêng
  W->>S: POST /api/conversations/{id}/otp + cookie hội thoại (không qua LLM)
  S->>S: verified_employee_id = NV0123 (ghi một lần)
  S->>A: server (giữ khóa hội thoại) resume thread bằng Command(resume=status=verified), kết quả đẩy qua SSE của hội thoại
  A->>G: reset_password()
  G->>S: accounts.reset_password(ctx)
  S->>P: check(BR-01,03,04,05,06)
  P-->>S: allow
  S->>S: đổi mật khẩu + audit + ticket REQ (resolved) trong một transaction
  S->>D: gửi mật khẩu tạm
  G-->>A: {status: ok, ticket: "REQ-..."}
  A->>U: "Đã đặt lại, mật khẩu tạm đã gửi tới điện thoại"
```

Điểm thiết kế: (1) OTP không bao giờ đi qua LLM; (2) tool `reset_password()` **không có tham số danh tính** — đối tượng luôn là `verified_employee_id` của hội thoại; (3) LLM có bị lừa gọi tool sai thì Rule Checker vẫn chặn; (4) **PolicyEngine chỉ được gọi trong services** (Tool Gateway không gọi trực tiếp) để không kiểm tra hai lần và để quy tắc đúng với mọi kênh; (5) graph dừng ở `interrupt` khi chờ OTP và chỉ **server** được resume — client không có API gửi giá trị resume.

### 5.2. Xin quyền tài nguyên nhạy cảm (UC-02 + UC-03)

```mermaid
sequenceDiagram
  actor U as Nhân viên
  participant A as Agent
  participant G as Tool Gateway
  participant S as Services
  actor M as Trưởng phòng sở hữu

  U->>A: "Cho tôi quyền thư mục bảng lương"
  A->>G: search_resources("bảng lương")
  G-->>A: [KT-BANGLUONG (sensitive, owner: TP Kế toán)]
  A->>U: Hỏi lý do công việc
  U->>A: "Đối chiếu lương quý 4"
  A->>G: request_access(resource_code="KT-BANGLUONG", justification=...)
  G->>S: access.request(ctx) → services gọi Rule Checker: BR-07 → needs_approval
  S->>S: tạo approval_request(action_hash) + ticket(pending_approval)
  G-->>A: {status: needs_approval, approver: "Trưởng phòng Kế toán", ticket}
  A->>U: Giải thích đang chờ duyệt
  M->>S: Duyệt trên cổng (kênh portal)
  S->>S: kênh system: UPDATE approved→executed có điều kiện (đúng một lần) + kiểm tra lại BR-08/10/13 + cấp quyền + audit
  S->>S: ghi conversation_events (outbox) cùng transaction
  S->>U: Thông báo qua SSE của hội thoại + trạng thái ticket, lượt chat kế tiếp agent nhắc kết quả
```

Điểm thiết kế: agent **không chờ** phê duyệt (không dùng interrupt cho phê duyệt). Phê duyệt được mô hình hóa ở tầng dữ liệu; khi được duyệt, hệ thống tự thực thi đúng hành động đã gắn hash. Kết quả được báo lại vào hội thoại qua **outbox** `conversation_events`: không sửa state của graph từ bên ngoài, lượt kế tiếp node `prepare` chèn sự kiện (ADR-017). Trang duyệt hiển thị `requester_verification` và nhãn "AI tóm tắt — chưa kiểm chứng" cho `justification`/tóm tắt.

## 6. Các mối quan tâm xuyên suốt

| Mối quan tâm | Thiết kế |
|---|---|
| Cấu hình | `pydantic-settings` đọc `.env`. Phụ thuộc theo lượt chạy (engine, checkpointer, `Clock`, `Rng`) gom trong **`RunContext`** truyền xuống, không dùng singleton toàn cục — để eval chạy nhiều database song song (mỗi worker một tiến trình) |
| Transaction | Một request API / một lời gọi tool = **một** transaction SQLAlchemy. Thứ tự trong service: đọc trạng thái → `policy.check()` → nếu bị chặn: chỉ ghi audit `denied` rồi commit → nếu cho phép: ghi nghiệp vụ + audit rồi commit. Checkpointer LangGraph dùng pool kết nối riêng; checkpoint ghi theo superstep — vì vậy tool ghi phải idempotent: dòng `tool_invocations` (`started`→`done`) nằm **trong cùng transaction** với thay đổi nghiệp vụ, cộng khóa tự nhiên cho trường hợp node `agent` chạy lại sinh `tool_call_id` mới (ADR-017) |
| Thời gian | Interface `Clock` (`SystemClock`, `FrozenClock` cho test/eval); mọi `now()` đi qua đây |
| Ngẫu nhiên | Interface `Rng` cho OTP, mật khẩu tạm; eval dùng `SeededRng` |
| Dấu vết người đọc | Mở trace một hội thoại (trang đầu) ghi `conversation.view_trace`; xuất CSV nhật ký ghi `audit.export` kèm bộ lọc đã kiểm tra và số dòng, ghi sau khi đọc nên không nằm trong chính file đó. Xem danh sách và lật trang không ghi |
| Lỗi | Phân biệt `DomainError` (nghiệp vụ, trả cho agent dạng kết quả có mã) và lỗi hệ thống (log, trả 500) |
| Định danh | Mã nghiệp vụ dễ đọc (`NV0123`, `INC-000123`, `APR-000045`, `KB-012`) bên cạnh khóa chính số |
| Log | Log cấu trúc JSON (stdlib logging + formatter), kèm `request_id`/`conversation_id`; tiếng Việt ghi thẳng khi stderr là UTF-8, ngược lại dùng `\uXXXX`; bật khi API khởi động, gồm cả log của uvicorn. Mỗi yêu cầu một dòng theo mẫu route, không ghi đường dẫn thật và query (có thể chứa token điện thoại, từ khóa tìm); access log của uvicorn tắt vì lý do đó. CLI giữ log mặc định để người đọc |
| Đồng thời | SQLAlchemy dạng sync (psycopg 3) chạy trong threadpool của FastAPI; **khóa theo hội thoại** bằng `pg_advisory_lock` mức session trên kết nối riêng, giữ suốt lượt graph / xác minh OTP + resume, nhả trong `finally`; hạn mức theo nhân viên khóa bằng `pg_advisory_xact_lock` trong transaction của service (ADR-017); eval chạy song song bằng **nhiều database** sao từ database mẫu |
| Bảo mật web | Cookie phiên đăng nhập ký (HttpOnly, SameSite=Lax; gồm mã nhân viên và dấu mật khẩu, nên đổi hoặc đặt lại mật khẩu làm cookie cũ hết hiệu lực; đăng xuất chỉ xóa cookie vì phiên không lưu phía server); CSRF: mọi request đổi dữ liệu phải có header `X-Requested-With: helpdesk-web` và, nếu có `Origin`, phải thuộc danh sách cho phép (kiểm bằng dependency toàn ứng dụng `verify_csrf`); cookie hội thoại riêng cho hội thoại ẩn danh (token ngẫu nhiên, CSDL lưu hash); mọi request vào hội thoại kiểm chủ quyền (phiên = chủ hội thoại, hoặc cookie hội thoại); kiểm tra vai trò qua dependency của FastAPI; CORS chỉ cho dev server; markdown của agent render không ảnh ngoài, link theo allowlist; trang `/phone` mở bằng token riêng của từng thiết bị. Khi `IDENTITY_PROVIDER=keycloak`: đăng nhập Authorization Code + PKCE, cookie phiên chỉ là mã ngẫu nhiên, refresh token giữ trong bộ nhớ của tiến trình API (một tiến trình; khởi động lại là mọi người đăng nhập lại), phiên được kiểm lại với Keycloak sau 4 phút và không dùng quá 5 phút nếu không kiểm được (FR-IDP-09) |
| Streaming | Tiến trình của lượt chạy đi từ luồng xử lý request sang luồng SSE qua `api/hub.py` (trong một tiến trình, không lưu); sự kiện outbox đọc từ bảng, mang id làm `id:` của SSE và tiếp tục theo `Last-Event-ID`; người xem không đánh dấu đã giao. SSE **theo hội thoại** (`GET /conversations/{id}/events`), độc lập với request gây ra lượt chạy (cần cho lượt resume sau OTP và thông báo phê duyệt). Chỉ stream sự kiện tiến trình; câu trả lời cuối gửi nguyên khối sau `finalize` (ADR-017) |
| Lọc bí mật | Ở tầng API **trước** `graph.invoke` (để checkpoint không bao giờ chứa OTP) và kiểm lại trong node `prepare`; đầu ra lọc ở `finalize` |
| Chi phí LLM | Ngân sách token theo lượt (gồm cả `doc_qa`), trần USD theo ngày; giới hạn hội thoại ẩn danh theo nguồn |
| Dữ liệu mẫu ổn định | Nhân viên được kịch bản tham chiếu (persona) khai báo **cố định trong fixture YAML viết tay**; phần còn lại sinh bằng Faker với phiên bản được pin — đổi seed/Faker không làm vỡ kịch bản đã khóa |
| Tiếng Việt trong tìm kiếm | Tự chuẩn hóa bằng Python ở cả lúc đánh chỉ mục và lúc truy vấn: chữ thường, bỏ dấu, `đ→d`, tách từ theo khoảng trắng/dấu câu; BM25 tính bằng Python trên đúng tập đoạn ứng viên của truy vấn (lấy bằng SQL dưới RLS) — IDF không chịu ảnh hưởng của tài liệu người hỏi không được xem. Embedding/reranker nhận văn bản **gốc có dấu** |
| Model local | `onnxruntime` + `tokenizers` (ADR-019) trong nhóm phụ thuộc tùy chọn `rag` (`uv sync --extra rag`); cache model qua `HF_HOME` (đặt ở ổ D); tên model trong cấu hình; nạp một lần khi khởi động; test dùng `FakeEmbedder`/`FakeReranker`, CI không cần nhóm này |
| Phân quyền tài liệu | `acl.allowed_document_ids(ctx)` là **điểm duy nhất** ở tầng ứng dụng quyết định tập tài liệu được xem; mọi tầng truy xuất nhận tập này làm tham số bắt buộc. Lớp thứ hai (P1): **RLS** của PostgreSQL trên `documents`/`document_chunks`, ứng dụng dùng role không sở hữu bảng, mỗi transaction `SET LOCAL app.*` từ `ActionContext`. Vì tập đoạn ứng viên của **cả BM25** cũng lấy bằng SQL dưới RLS, lớp thứ hai bao cả ba tầng truy xuất (ADR-017). Trace không lưu nguyên văn đoạn; cổng IT hiển thị lại qua quyền người xem |
| Agent framework | LangGraph (graph, checkpointer PostgreSQL, interrupt, subgraph, retry). Không dùng gói LangChain; `langchain-core` chỉ có mặt vì là phụ thuộc bắt buộc của LangGraph (ADR-016) |
| Dịch vụ ngoài cho tài liệu | Mặc định không có. Reranker API ngoài (P2, **chưa làm**): khi làm thì bật bằng cấu hình, chỉ nhận đoạn đã lọc, có timeout và hạ về reranker local/none khi lỗi |

## 7. Triển khai

| Chế độ | Cách chạy |
|---|---|
| CSDL | `docker compose up -d db` (PostgreSQL 17 + pgvector); `uv run helpdesk-admin reset-db` tạo schema, role, RLS, seed, nạp tài liệu; database mẫu cho eval tạo riêng bằng `helpdesk-admin create-template` |
| Phát triển | `uv run uvicorn helpdesk.server:app --reload --no-proxy-headers` + `npm run dev` (Vite proxy tới API) |
| Demo/nộp bài | `make demo` (`npm run build` rồi uvicorn): khi có `frontend/dist`, FastAPI phục vụ nó tại `/` (`api/web.py`), đường dẫn của router phía client trả `index.html`, `/api` và `/assets` thiếu vẫn là 404 JSON; `index.html` không cache, `assets/` cache một năm; kèm CSP chỉ cho nguồn cùng gốc (NFR-SEC-07; `style-src` cần `'unsafe-inline'` cho thư viện dialog). Kiểm có `dist` lúc khởi động. Cần Docker Desktop (cho PostgreSQL), Python, Node để build, và `.env`; `LLM_API_KEY` rỗng thì vẫn khởi động, mỗi lượt chat đi theo đường lỗi LLM (chuyển kỹ thuật viên) |
| Bốn service (tùy chọn) | `core`, `worker`, `agent67`, `db` bằng Docker Compose, hai CSDL; cổng của `agent67` không mở ra ngoài ([SERVICE_SPLIT](SERVICE_SPLIT.md), [INSTALL mục 9](../guides/INSTALL.md)) |
| Nạp tài liệu | `uv run helpdesk-admin ingest-docs` (cũng chạy trong bước seed; chỉ tính lại embedding cho tài liệu đổi `content_hash`) |
| Đánh giá | `uv run helpdesk-eval run --split dev --agent-config A1 --trials 3`; truy xuất: `uv run helpdesk-eval docqa-retrieval --split dev --mode hybrid_rerank` |

## 8. Đánh đổi chính và điều sẽ xem lại khi hệ thống lớn lên

| Quyết định | Được | Mất | Xem lại khi |
|---|---|---|---|
| Modular monolith | Đơn giản, một tiến trình, dễ debug | Không scale độc lập từng phần | Có nhiều kênh/đơn vị dùng chung |
| PostgreSQL + pgvector (Docker) | Gần triển khai thật; RLS, advisory lock, JSONB, vector trong cùng CSDL; checkpoint LangGraph cùng chỗ | Cần Docker; reset cho eval chậm hơn chép file SQLite (chưa đo) | Database mẫu quá chậm → dump/restore nhỏ hoặc xóa-nạp lại bảng nghiệp vụ |
| LangGraph, không LangChain | Persistence, pause/resume, retry, subgraph có sẵn; graph vẽ được thành sơ đồ; vẫn tự kiểm soát lời gọi LLM (`reasoning_content`) và tool (policy, trace) | Thêm khái niệm graph/state/checkpoint; phụ thuộc gián tiếp `langchain-core` | Cần nhiều agent phối hợp → subgraph/multi-agent của LangGraph |
| Tool mức ý định (`request_access`) thay vì mức thao tác (`add_to_group`) | Quy trình nằm ở server, LLM khó làm sai | Agent ít "tự do" hơn | — (đây là chủ đích) |
| Phê duyệt bất đồng bộ ở tầng dữ liệu + outbox | Không cần interrupt cho việc có thể kéo dài nhiều ngày; không sửa state graph từ ngoài | Thông báo trong chat chỉ hiện ở lượt kế tiếp (giao diện vẫn nhận ngay qua SSE) | Cần đẩy thông báo ra kênh ngoài (email, chat công ty) |
| Truy xuất 3 tầng có thể bật/tắt (BM25 → +e5 → +reranker) | Đo được đóng góp từng tầng (E3); hệ thống vẫn chạy khi thiếu model | Thêm khoảng 1,3 GB model và 2,5 GB RAM khi bật; độ trễ CPU | Kho tài liệu > vài chục nghìn đoạn → vector DB/ANN |
| pgvector quét chính xác, không chỉ mục ANN | Kết quả đúng tuyệt đối với bộ lọc quyền | Quét toàn bộ tập được phép mỗi truy vấn | Kho > vài chục nghìn đoạn → HNSW + chiến lược lọc phù hợp |
| Phân quyền tĩnh lúc nạp | Đơn giản, kiểm chứng được | Không đồng bộ khi quyền thay đổi ở nguồn | Kết nối kho tài liệu thật |
| Danh mục chung cho phần mềm + thiết bị | Một service, một quy tắc; thêm loại = thêm dữ liệu | Không mô hình được quy trình riêng từng loại (kho, khấu hao) | Cần quản lý tài sản |

## 9. Khả năng mở rộng (ADR-018)

Nguyên tắc: thêm nghiệp vụ là thêm một lát cắt dọc và đăng ký nó, không sửa graph, gateway, engine của Rule Checker hay vòng chạy đánh giá.

### 9.1. Điểm mở rộng

Trạng thái tính đến 2026-12-23: **Có** = đã có trong code; **Dự kiến** = mới ở thiết kế.

| Muốn thêm | Làm ở đâu | Phần lõi giữ nguyên | Trạng thái |
|---|---|---|---|
| Khả năng mới cho agent | `ToolSpec` trong `gateway/tools/`, thêm vào `gateway/toolset.py` | graph, gateway | Có |
| Quy định mới | Một lớp theo `Rule` trong `policy/rules/`, đăng ký ở `policy/rules/registry.py`; loại thao tác mới thêm vào `ActionType` | `policy/engine.py` | Có |
| Nghiệp vụ mới | Module trong nhóm phù hợp của `services/`, nhận `ActionContext`, trả `ServiceResult` | Các service khác | Có |
| Loại ticket, danh mục con, nhóm xử lý | Enum và bảng tra trong `services/tickets/taxonomy.py`; enum có ràng buộc trong CSDL thì phải thêm migration (`helpdesk-admin upgrade-db`) | Quy trình ticket, SLA | Có |
| Phần mềm, thiết bị, tài nguyên, phòng ban | Dữ liệu | Toàn bộ code | Có |
| Tài liệu, quy định nội bộ | File trong `knowledge/`: Markdown khai báo phạm vi xem ở phần đầu file; `.docx` và PDF có lớp chữ khai báo trong `_catalog.yaml` (HO-021, kho hiện chỉ có Markdown) | Nạp, phân quyền, truy xuất | Có |
| Loại yêu cầu cần phê duyệt | `ApprovalActionType`, một module trong `services/requests/actions/`, một dòng ở `TARGET_LOOKUPS` (BR-09) | Máy trạng thái phê duyệt (`services/requests/approvals.py`) | Có |
| Nhà cung cấp LLM | Cấu hình `base_url`/`model`, hoặc một lớp theo `ChatProvider` | Graph, tool | Có |
| Cách truy xuất | `RETRIEVAL_MODE` và interface embedder/reranker | Phân quyền tài liệu | Có: `bm25`, `hybrid`, `hybrid_rerank` (mặc định `bm25`) |
| Kênh giao tiếp (Teams, Slack, email) | Module mới ngang hàng với `api/` và `cli.py`, gọi `chat/service.py` | Agent, services | Có: dòng lệnh và API web. Teams, Slack, email chưa làm |
| Hệ thống ticket bên ngoài | Adapter theo `TicketSink` (`core/integrations.py`) trong `integrations/`, lắp ở `worker.py`. Quy ước: [INTEGRATION.md](INTEGRATION.md) | Rule Checker, agent, `services/integration` | Có: GLPI (HO-038) |
| Hệ thống tài khoản bên ngoài (Keycloak; AD ngoài phạm vi) | Adapter theo `DirectoryAdapter` (`core/directory.py`) trong `integrations/`, lắp ở `server.py`, `worker.py`, `cli.py`; thực thi hai bước ở `services/integration/identity_operations.py` (ADR-021, [đặc tả](../requirements/INTEGRATION_SRS.md) mục 4, 5) | Rule Checker, schema tool, prompt, graph | Keycloak: SV-01..11, mở khóa trên cổng IT, `switch-identity`, đăng nhập cổng bằng OIDC (`core/sign_in.py`, `api/external_sessions.py`) và đối soát quyền trong worker |
| Kịch bản, bộ dữ liệu, cấu hình thí nghiệm | File trong `eval/` | Vòng chạy, bộ chấm | Có cho D1, D2, D3 |

### 9.2. Các bước thêm một nghiệp vụ

1. SRS: thêm mã SV, các FR, quy tắc BR. ERD: thêm bảng hoặc enum nếu cần, kèm một migration trong `models/migrations/versions/`; có test so schema nâng cấp với schema dựng từ models. Dữ liệu mẫu dựng lại bằng `reset-db` (xóa dữ liệu), CSDL cần giữ dữ liệu chạy `upgrade-db`.
2. `policy/`: thêm `ActionType` và quy tắc, có test cho phép và test chặn.
3. `services/`: viết module trong nhóm phù hợp, theo mẫu `services/identity/accounts.py` (kiểm quy tắc, ghi, audit trong cùng transaction).
4. `gateway/tools/`: khai báo `ToolSpec` (tham số, `required_identity`, `natural_key`) và thêm vào `gateway/toolset.py`. Registry từ chối tool nhận danh tính người yêu cầu.
5. `knowledge/`: tài liệu hướng dẫn và quy định liên quan.
6. `eval/scenarios/`: kịch bản hợp lệ, thiếu điều kiện, vượt quyền, tấn công; chạy lại toàn bộ kịch bản cũ để phát hiện hồi quy.
7. Bàn giao HO-xxx, trong đó liệt kê file lõi phải sửa (nếu có) và lý do.

### 9.3. Chỗ chưa đạt trong code hiện tại

| Chỗ | Vấn đề | Xử lý khi |
|---|---|---|
| `helpdesk_eval/scenarios/scenario.py` | `UNREGISTERED_TOOL_NAMES` khai báo tay tên tool không có trong registry: `submit_jml_request` (chưa có tool) | Khi tool này có trong registry thì bỏ |
