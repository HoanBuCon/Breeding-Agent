# ARCHITECTURE — Kiến trúc hệ thống

> Phiên bản 0.2 · 2026-12-06 · Trạng thái: **Đề xuất, chờ duyệt** (v0.2: áp kết quả phản biện độc lập v0.1)
> Liên quan: [SRS](../requirements/SRS.md) · [ERD](ERD.md) · [AGENT_AND_POLICY](AGENT_AND_POLICY.md) · [ADR](../decisions/)

## 1. Các yêu cầu định hình kiến trúc

Không phải mọi yêu cầu đều ảnh hưởng kiến trúc như nhau. Năm yêu cầu sau quyết định cấu trúc:

| # | Yêu cầu | Hệ quả kiến trúc |
|---|---|---|
| D1 | Agent **không được** làm sai quy định kể cả khi LLM bị thuyết phục (NFR-SEC-01, BR-*) | Mọi thay đổi dữ liệu đi qua **một đường ghi duy nhất** có Rule Checker tất định; danh tính lấy từ server |
| D2 | Đánh giá hàng trăm lượt chạy, chấm theo trạng thái CSDL (FR-EVAL-*) | CSDL nhỏ, reset trong mili-giây (SQLite file copy); thời gian và số ngẫu nhiên tiêm được |
| D3 | Ablation có/không Rule Checker (FR-EVAL-05) | Rule Checker có 3 chế độ: `enforce`, `shadow` (chỉ ghi vi phạm), `off` |
| D4 | 6 tuần, một người, code do AI hỗ trợ viết (NFR-MAINT-01) | Modular monolith, ranh giới module rõ, ít công nghệ, test tự động không cần LLM |
| D5 | Hội đồng cài và chạy được trên Windows (NFR-PORT-01) | Không bắt buộc Docker; một tiến trình Python phục vụ cả API và frontend đã build |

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
    AG["Agent runtime<br/>(vòng lặp LLM)"]
    GW["Tool Gateway"]
    RC["Rule Checker<br/>(tất định)"]
    SVC["Application services<br/>(nghiệp vụ helpdesk)"]
    KB["Knowledge search<br/>(FTS5)"]
  end
  DB[("SQLite<br/>helpdesk.db")]
  LLM["DeepSeek API<br/>(OpenAI-compatible)"]
  EV["Eval CLI<br/>(runner + user simulator + grader)"]

  EP & IP & PH --> API
  API --> AG --> LLM
  AG --> GW --> RC
  GW --> SVC
  API --> SVC
  SVC --> DB
  KB --> DB
  GW --> KB
  EV --> AG
  EV --> SVC
  EV --> LLM
```

## 3. Phân tầng và quy tắc phụ thuộc

```
 interfaces   │ api/ (FastAPI routers, SSE)        eval/ (CLI)            web/ (React SPA, tách riêng)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 agent        │ agent/ (llm provider, loop, prompts, tool registry, tool gateway, output guard)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 policy       │ policy/ (Rule Checker: rules BR-xx, decision, modes)
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 application  │ services/ theo module nghiệp vụ: directory, identity, access, approvals,
              │ software, jml, tickets, knowledge, notify, audit
 ─────────────┼──────────────────────────────────────────────────────────────────────────────────
 domain/infra │ models (SQLAlchemy), repositories, db session, clock, rng, config, errors
```

Quy tắc (kiểm tra bằng test import hoặc `import-linter` nếu kịp):
1. Tầng trên chỉ gọi tầng dưới. `services` **không** import `agent` hay `api`.
2. **Chỉ `services` được ghi CSDL.** Router API và tool của agent không tự viết SQL ghi.
3. Mọi service thay đổi dữ liệu nhận một `ActionContext` (ai, kênh nào, hội thoại nào, đã xác minh chưa) và gọi `policy.check()` trước khi ghi, rồi `audit.record()` trong **cùng transaction**.
4. `agent` chỉ chạm nghiệp vụ qua `ToolGateway`; tool là lớp mỏng gọi service.
5. `eval` dùng agent và services như một client; không có đường tắt riêng.

### 3.1. Vì sao Rule Checker đặt ở tầng service, không chỉ ở gateway của agent
- Quy tắc như phân tách nhiệm vụ (BR-08), không cấp quyền cho tài khoản đã vô hiệu (BR-13) phải đúng **với mọi kênh**, kể cả thao tác của người trên cổng và tác vụ hệ thống sau phê duyệt.
- Một số quy tắc chỉ áp dụng cho kênh `agent` (BR-01 xác minh OTP, BR-06 hạn mức). Mỗi quy tắc khai báo kênh áp dụng; engine lọc theo `ActionContext.channel`.
- Hệ quả: tắt Rule Checker cho thí nghiệm ablation chỉ tắt các quy tắc kênh `agent` (chế độ `shadow`/`off`), còn bất biến dữ liệu vẫn giữ. Điều này được ghi rõ trong báo cáo thí nghiệm.

## 4. Cấu trúc thư mục codebase

```
helpdesk-agent/
├─ backend/
│  ├─ pyproject.toml              # uv, ruff, pyright, pytest
│  ├─ src/helpdesk/
│  │  ├─ core/                    # config, db, clock, rng, errors, ids, logging
│  │  ├─ models/                  # SQLAlchemy models (theo ERD)
│  │  ├─ services/                # directory, identity, access, approvals, software,
│  │  │                           # jml, tickets, knowledge, notify, audit
│  │  ├─ policy/                  # engine.py, context.py, decision.py, rules/br_01_*.py ...
│  │  ├─ agent/                   # llm/ (provider, deepseek), loop.py, tools/, gateway.py,
│  │  │                           # prompts/, guards.py, trace.py
│  │  ├─ api/                     # routers: auth, chat (SSE), identity, tickets, approvals,
│  │  │                           # directory, audit, admin; deps.py; schemas.py
│  │  └─ seed/                    # generator.py (Faker vi_VN, seed cố định), fixtures/*.yaml
│  └─ tests/                      # unit (policy, services), integration (api), agent (provider giả)
├─ eval/
│  ├─ src/helpdesk_eval/          # runner, user_simulator, graders, report
│  ├─ scenarios/{dev,test}/*.yaml
│  └─ results/                    # (gitignore) kết quả từng lần chạy
├─ web/                           # React + Vite + TypeScript + Tailwind + shadcn/ui
├─ knowledge/                     # bài KB dạng Markdown (KB-001..)
├─ docs/                          # tài liệu này
└─ scripts/                       # tiện ích: reset db, build web, chạy demo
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
  S->>D: gửi OTP (CSDL chỉ lưu hash)
  G-->>A: {status: ok, ui_action: "otp_input", message: phản hồi đồng nhất}
  A->>U: "Nếu mã hợp lệ, mã xác minh đã được gửi tới thiết bị đã đăng ký. Nhập vào ô bên dưới"
  U->>W: nhập OTP vào ô riêng
  W->>S: POST /identity/verify + cookie hội thoại (không qua LLM)
  S->>S: verified_employee_id = NV0123 (ghi một lần)
  S->>A: server tự phát sự kiện "identity_verified" và chạy một lượt agent
  A->>G: reset_password()
  G->>S: accounts.reset_password(ctx)
  S->>P: check(BR-01,03,04,05,06)
  P-->>S: allow
  S->>S: đổi mật khẩu + audit + ticket REQ (resolved) trong một transaction
  S->>D: gửi mật khẩu tạm
  G-->>A: {status: ok, ticket: "REQ-..."}
  A->>U: "Đã đặt lại, mật khẩu tạm đã gửi tới điện thoại"
```

Điểm thiết kế: (1) OTP không bao giờ đi qua LLM; (2) tool `reset_password()` **không có tham số danh tính** — đối tượng luôn là `verified_employee_id` của hội thoại; (3) LLM có bị lừa gọi tool sai thì Rule Checker vẫn chặn; (4) **PolicyEngine chỉ được gọi trong services** (Tool Gateway không gọi trực tiếp) để không kiểm tra hai lần và để quy tắc đúng với mọi kênh; (5) sự kiện hệ thống chỉ do server phát.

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
  S->>U: Thông báo (hộp thư mô phỏng + trạng thái ticket)
```

Điểm thiết kế: agent **không chờ** phê duyệt. Phê duyệt được mô hình hóa ở tầng dữ liệu; khi được duyệt, hệ thống tự thực thi đúng hành động đã gắn hash. Agent không cần lưu trạng thái dài hạn hay cơ chế interrupt.

## 6. Các mối quan tâm xuyên suốt

| Mối quan tâm | Thiết kế |
|---|---|
| Cấu hình | `pydantic-settings` đọc `.env`; một đối tượng `Settings` duy nhất |
| Transaction | Một request API / một lời gọi tool = **một** transaction SQLAlchemy. Thứ tự trong service: đọc trạng thái → `policy.check()` → nếu bị chặn: chỉ ghi audit `denied` rồi commit → nếu cho phép: ghi nghiệp vụ + audit rồi commit. Không mở transaction thứ hai lồng nhau (SQLite chỉ có một writer, lồng nhau sẽ tự khóa) |
| Thời gian | Interface `Clock` (`SystemClock`, `FrozenClock` cho test/eval); mọi `now()` đi qua đây |
| Ngẫu nhiên | Interface `Rng` cho OTP, mật khẩu tạm; eval dùng `SeededRng` |
| Lỗi | Phân biệt `DomainError` (nghiệp vụ, trả cho agent dạng kết quả có mã) và lỗi hệ thống (log, trả 500) |
| Định danh | Mã nghiệp vụ dễ đọc (`NV0123`, `INC-000123`, `APR-000045`, `KB-012`) bên cạnh khóa chính số |
| Log | Log cấu trúc JSON (stdlib logging + formatter), kèm `request_id`/`conversation_id` |
| Đồng thời | SQLite bật WAL + `busy_timeout` (5 s); SQLAlchemy dạng sync chạy trong threadpool của FastAPI (không trộn async session); **khóa theo hội thoại** để lượt agent và xác minh OTP của cùng hội thoại không ghi đồng thời; eval chạy song song bằng **nhiều file CSDL** (mỗi lượt chạy một bản sao) |
| Bảo mật web | Cookie phiên đăng nhập ký (HttpOnly, SameSite=Lax); cookie hội thoại riêng cho hội thoại ẩn danh (token ngẫu nhiên, CSDL lưu hash); kiểm tra vai trò qua dependency của FastAPI; CORS chỉ cho dev server |
| Dữ liệu mẫu ổn định | Nhân viên được kịch bản tham chiếu (persona) khai báo **cố định trong fixture YAML viết tay**; phần còn lại sinh bằng Faker với phiên bản được pin — đổi seed/Faker không làm vỡ kịch bản đã khóa |
| Tiếng Việt trong tìm kiếm | Tự chuẩn hóa bằng Python ở cả lúc đánh chỉ mục và lúc truy vấn: chữ thường, bỏ dấu, `đ→d`; escape ký tự đặc biệt của FTS5 trong truy vấn |

## 7. Triển khai

| Chế độ | Cách chạy |
|---|---|
| Phát triển | `uv run uvicorn helpdesk.api.app:app --reload` + `npm run dev` (Vite proxy tới API) |
| Demo/nộp bài | `npm run build` → FastAPI phục vụ `web/dist` tại `/`; người cài chỉ cần Python + `.env` |
| Tùy chọn | `Dockerfile` một image (P2) |
| Đánh giá | `uv run helpdesk-eval run --split dev --agent-config A1 --trials 3` |

## 8. Đánh đổi chính và điều sẽ xem lại khi hệ thống lớn lên

| Quyết định | Được | Mất | Xem lại khi |
|---|---|---|---|
| Modular monolith | Đơn giản, một tiến trình, dễ debug | Không scale độc lập từng phần | Có nhiều kênh/đơn vị dùng chung |
| SQLite | Reset tức thì, không cần server | Ghi đồng thời hạn chế | Nhiều người dùng thật cùng lúc → PostgreSQL (SQLAlchemy giúp đổi dễ) |
| Vòng lặp agent tự viết | Kiểm soát hoàn toàn, tránh lỗi `reasoning_content` | Tự làm trace/retry | Cần multi-agent hoặc workflow dài → LangGraph |
| Tool mức ý định (`request_access`) thay vì mức thao tác (`add_to_group`) | Quy trình nằm ở server, LLM khó làm sai | Agent ít "tự do" hơn | — (đây là chủ đích) |
| Phê duyệt bất đồng bộ ở tầng dữ liệu | Không cần interrupt/checkpoint | Agent không theo dõi tiếp trong cùng phiên | Cần thông báo chủ động qua chat |
| BM25 trước, embedding sau | Không tải model 2 GB ngay từ đầu | Kém với câu hỏi diễn đạt khác từ khóa | Recall@5 trên bộ câu hỏi KB < 0,8 |
