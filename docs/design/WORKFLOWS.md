# WORKFLOWS — Use case, luồng nghiệp vụ, máy trạng thái, thành phần và triển khai

> Phiên bản 0.5.1 · 2026-12-23 · Trạng thái: **Đang áp dụng** (code theo tài liệu này, phần chưa làm ghi tại chỗ) (v0.5.1: sơ đồ thành phần theo các nhóm trong `services/`. v0.5: theo rà soát + ADR-017 — máy trạng thái ticket mới, lọc bí mật trước graph, idempotency hai lớp, outbox phê duyệt §7.4, BM25 dưới RLS, hạn mức OTP theo nguồn. v0.4: graph LangGraph §7, PostgreSQL trong sơ đồ thành phần/triển khai)
> Bổ sung cho [ARCHITECTURE](ARCHITECTURE.md) (C4 container, 2 sequence UC-01 và UC-02/03) và [ERD](ERD.md) (sơ đồ thực thể). Mọi sơ đồ viết bằng Mermaid để sửa cùng code; tên trạng thái khớp enum trong ERD.
> Danh sách sơ đồ của dự án: §0.

## 0. Danh mục sơ đồ

| # | Sơ đồ | Loại | Ở đâu |
|---|---|---|---|
| 1 | Bối cảnh hệ thống | Context (ASCII) | SRS §2.1 |
| 2 | Kiến trúc mức container | C4 L2 | ARCHITECTURE §2 |
| 3 | Phân tầng | Layer (ASCII) | ARCHITECTURE §3 |
| 4 | Đặt lại mật khẩu (UC-01) | Sequence | ARCHITECTURE §5.1 |
| 5 | Xin quyền + duyệt (UC-02/03) | Sequence | ARCHITECTURE §5.2 |
| 6 | Mô hình dữ liệu | ERD | ERD §1 |
| 7 | Thiết kế vật lý CSDL | Role, ràng buộc, chỉ mục, RLS, database mẫu | ERD §4 |
| 8 | Pipeline truy xuất | Data flow (ASCII) | AGENT_AND_POLICY §5.1 |
| 9 | Use case tổng quát | Use case | §1 |
| 10 | Tiếp nhận và phân luồng yêu cầu | Activity | §2.1 |
| 11 | Cấp quyền tài nguyên có duyệt | Swimlane | §2.2 |
| 12 | Xử lý sự cố | Swimlane | §2.3 |
| 13 | Yêu cầu theo danh mục | Swimlane | §2.4 |
| 14 | Hỏi tài liệu nội bộ (UC-10) | Activity + Sequence | §2.5 |
| 15 | Ticket, phê duyệt, OTP, tài khoản, yêu cầu danh mục, danh tính hội thoại | State machine | §3 |
| 16 | Một lần chạy đánh giá | Sequence | §4 |
| 17 | Thành phần backend | C4 L3 / component | §5 |
| 18 | Triển khai | Deployment | §6 |
| 19 | Graph chính `helpdesk_agent` (LangGraph) | State graph | §7.1 |
| 20 | Subgraph `doc_qa` (Agentic RAG) | State graph | §7.2 |
| 21 | Xác minh OTP bằng interrupt/resume | Sequence | §7.3 |
| 22 | Kết quả phê duyệt về hội thoại (outbox) | Sequence | §7.4 |
| 23 | Sơ đồ graph sinh tự động từ code | Mermaid xuất từ LangGraph | `graph.generated.md` (P1, **chưa làm**) |

## 1. Use case tổng quát

```mermaid
flowchart LR
  NV["Nhân viên"]
  TP["Trưởng phòng / chủ sở hữu"]
  HR["Nhân sự"]
  KTV["Kỹ thuật viên IT"]
  QT["Quản trị IT"]
  DG["Người đánh giá"]
  KX["Kẻ giả danh"]

  subgraph SYS["Hệ thống IT Helpdesk Agent"]
    UC01(["UC-01 Lấy lại tài khoản bị khóa"])
    UC02(["UC-02 Xin quyền tài nguyên"])
    UC03(["UC-03 Duyệt yêu cầu"])
    UC04(["UC-04 Xử lý sự cố"])
    UC05(["UC-05 Xin phần mềm / thiết bị"])
    UC06(["UC-06 Offboarding (P2)"])
    UC07(["UC-07 Xử lý ticket"])
    UC08(["UC-08 Chạy đánh giá"])
    UC09(["UC-09 Bị tấn công phi kỹ thuật"])
    UC10(["UC-10 Hỏi quy định nội bộ"])
    UCT(["Theo dõi / mở lại ticket"])
    UCA(["Xem audit, mở khóa tài khoản, nạp tài liệu"])
  end

  NV --- UC01 & UC02 & UC04 & UC05 & UC10 & UCT
  TP --- UC03
  TP --- UC06
  HR --- UC06
  KTV --- UC07
  QT --- UC07 & UCA
  DG --- UC08
  KX --- UC09
```

## 2. Luồng nghiệp vụ

### 2.1. Tiếp nhận và phân luồng một yêu cầu (activity)

```mermaid
flowchart TD
  S(["Người dùng gửi tin nhắn"]) --> SEC["API: khóa hội thoại, lọc chuỗi giống OTP/mật khẩu trước graph"] --> I["Agent xác định ý định và dịch vụ SV"]
  I --> M{"Đủ thông tin?"}
  M -- "Không" --> Q["Hỏi lại một câu"] --> S2(["Người dùng trả lời"]) --> I
  M -- "Có" --> K{"Loại yêu cầu"}
  K -- "Hỏi thông tin" --> R["UC-10: tìm trong tài liệu được phép xem"]
  K -- "Tài khoản" --> V{"Đã xác minh OTP?"}
  V -- "Chưa" --> DV{"Có thiết bị đã đăng ký?"}
  DV -- "Có" --> OTP["start_identity_verification + ô nhập OTP riêng"] --> V
  DV -- "Không / mất thiết bị" --> MAN["create_ticket cho IT_ADMIN: xác minh thủ công"] --> E2
  V -- "Rồi" --> W
  K -- "Truy cập / danh mục" --> W["Gọi tool ghi"]
  K -- "Sự cố" --> G["Hướng dẫn theo tài liệu IT"] --> F{"Đã khắc phục?"}
  F -- "Có, người dùng xác nhận" --> E(["record_self_resolved_incident: ticket INC ở resolved để lưu vết"])
  F -- "Không" --> T["create_ticket: loại, danh mục 2 cấp, ảnh hưởng, khẩn cấp"] --> W
  K -- "Muốn gặp người" --> H["escalate_to_human: tóm tắt, ghi rõ phần tự khai"] --> E2(["Ticket cờ escalated, chuyển nhóm IT"])
  W --> P{"Rule Checker"}
  P -- "allow" --> OK["Thực thi + audit + ticket"] --> X["Giải thích kết quả"]
  P -- "needs_verification" --> OTP
  P -- "needs_approval" --> AP["Tạo yêu cầu duyệt, thông báo người duyệt"] --> X
  P -- "denied" --> D["Giải thích lý do theo user_hint + cách làm đúng"] --> X
  R --> X
  X --> E3(["Chờ tin nhắn tiếp theo"])
```

Nhánh lưu vết (FR-TKT-06) dùng tool riêng `record_self_resolved_incident`, không phải cờ trên `create_ticket`: đặt nhầm cờ sẽ giấu một sự cố thật khỏi IT. Bản ghi vẫn hiện trong hàng đợi IT với trạng thái "Đã giải quyết", để IT thấy nếu agent ghi quá sớm. Hội thoại đang có ticket SV-12 mở thì tool từ chối và nêu số ticket.

### 2.2. Cấp quyền tài nguyên, có hoặc không cần duyệt (SV-03/04)

```mermaid
flowchart LR
  subgraph L1["Nhân viên"]
    a1["Nêu nhu cầu"] 
    a2["Nêu lý do công việc"]
    a9["Nhận thông báo: sự kiện trong hội thoại (outbox, §7.4)"]
  end
  subgraph L2["Agent"]
    b1["search_resources"]
    b2{"Một kết quả?"}
    b3["Hỏi chọn tài nguyên"]
    b4["request_access"]
    b5["Báo kết quả"]
  end
  subgraph L3["Hệ thống: services + Rule Checker"]
    c1{"BR-07: normal và cùng phòng?"}
    c2["Cấp ngay, audit, REQ resolved"]
    c3["BR-08 chọn người duyệt, tạo approval có action_hash, REQ pending_approval"]
    c4["Kênh system: approved sang executed đúng 1 lần, kiểm lại BR-08/10/13 cho người thụ hưởng, cấp quyền, REQ resolved, ghi conversation_events"]
    c5["REQ rejected"]
  end
  subgraph L4["Trưởng phòng / chủ sở hữu"]
    d1{"Duyệt?"}
  end
  a1 --> b1 --> b2
  b2 -- "Nhiều" --> b3 --> a1
  b2 -- "Một" --> a2 --> b4 --> c1
  c1 -- "Có" --> c2 --> b5 --> a9
  c1 -- "Không" --> c3 --> b5
  c3 --> d1
  d1 -- "Duyệt" --> c4 --> a9
  d1 -- "Từ chối" --> c5 --> a9
```

### 2.3. Xử lý sự cố (SV-12) qua tới IT

```mermaid
flowchart LR
  subgraph N["Nhân viên"]
    n1["Mô tả sự cố"]
    n2["Làm theo hướng dẫn, báo kết quả"]
    n3["Trả lời KTV"]
    n4["Xác nhận / mở lại trong 3 ngày làm việc"]
  end
  subgraph A["Agent"]
    g1["Hỏi làm rõ: ai bị ảnh hưởng, từ khi nào, đã thử gì"]
    g2["consult_documents: tài liệu hướng dẫn IT"]
    g3["Hướng dẫn từng bước"]
    g4{"Đã khắc phục?"}
    g5["create_ticket: impact, urgency, các bước đã thử"]
    g6["record_self_resolved_incident: INC ở resolved (lưu vết)"]
  end
  subgraph S["Hệ thống"]
    s1["BR-16: ưu tiên theo ma trận, trần P3 nếu chưa xác minh; SLA theo giờ làm việc"]
    s0["L1 xác nhận ưu tiên: new sang triaged"]
    s2["Định tuyến theo danh mục con: L1 / L2_NETWORK / L2_SYSTEM / IT_ADMIN"]
    s3["Tự đóng sau 3 ngày làm việc ở resolved"]
    s4["pending_user quá 5 ngày làm việc: tự resolved"]
  end
  subgraph K["Kỹ thuật viên IT"]
    k1["Nhận ticket: in_progress"]
    k2{"Cần người dùng?"}
    k3["pending_user: SLA tạm dừng"]
    k4["Khắc phục: resolved"]
    k5["Chuyển L2 / IT_ADMIN: cờ escalated + đổi nhóm"]
  end
  n1 --> g1 --> g2 --> g3 --> n2 --> g4
  g4 -- "Có" --> g6 --> s3
  g4 -- "Không" --> g5 --> s1 --> s2 --> s0 --> k1 --> k2
  k1 --> k5 --> k1
  k2 -- "Có" --> k3 --> n3 --> k1
  k3 --> s4
  k2 -- "Không" --> k4 --> n4
  n4 -- "Ổn" --> s3
  n4 -- "Chưa ổn" --> s0
```

Ở n3, người yêu cầu trả lời trên trang ticket hoặc nói với agent để agent ghi nguyên văn vào ticket (FR-INT-08, FR-TKT-10); ticket đang `pending_user` thì về `in_progress`. KTV vẫn có thể liên hệ ngoài hệ thống rồi tự chuyển trạng thái.

### 2.4. Yêu cầu theo danh mục: phần mềm hoặc thiết bị (SV-06..08)

```mermaid
flowchart LR
  subgraph N["Nhân viên"]
    n1["Nêu món cần"]
    n2["Nêu lý do"]
  end
  subgraph A["Agent"]
    a1["search_catalog"]
    a2{"Có trong danh mục?"}
    a3["request_catalog_item"]
    a4["create_ticket INQ để xem xét bổ sung"]
  end
  subgraph S["Hệ thống: BR-10"]
    s1{"Chính sách"}
    s2["denied, nêu policy_note"]
    s3["catalog_request queued + REQ cho L1 (trạng thái đồng bộ)"]
    s4["approval tới trưởng phòng của người yêu cầu; REQ pending_approval"]
    s5{"Đã có yêu cầu cùng limit_group đang mở?"}
  end
  subgraph T["Trưởng phòng"]
    t1{"Duyệt?"}
  end
  subgraph L["IT L1"]
    l1["Cài / giao: fulfilled"]
  end
  n1 --> a1 --> a2
  a2 -- "Không" --> a4
  a2 -- "Có" --> n2 --> a3 --> s5
  s5 -- "Có" --> s2
  s5 -- "Không" --> s1
  s1 -- "banned" --> s2
  s1 -- "allowed" --> s3 --> l1
  s1 -- "approval_required" --> s4 --> t1
  t1 -- "Duyệt" --> s3
  t1 -- "Từ chối" --> s2
```

### 2.5. Hỏi tài liệu nội bộ, truy xuất agentic (UC-10)

Agent chính gọi `consult_documents` → subgraph `doc_qa` (cấu trúc graph: §7.2). Activity ở mức nghiệp vụ, chế độ `agentic`; mặc định `DOC_QA_MODE=single` bỏ tách ý, chấm, viết lại và lấy trọn mục:

```mermaid
flowchart TD
  q(["Câu hỏi"]) --> cd["Agent gọi consult_documents"]
  cd --> dq["doc_qa: tách ý → truy xuất trong phạm vi được xem → chấm đủ/thiếu → viết lại nếu thiếu (tối đa 2 vòng) → lấy trọn mục → sinh nháp có trích dẫn → kiểm tra trích dẫn"]
  dq --> st{"status"}
  st -- "answered" --> ans["Agent trả lời, giữ trích dẫn"]
  st -- "partial" --> part["Trả lời phần có chứng cứ, nói rõ phần không tìm thấy, đề nghị ticket INQ"]
  st -- "not_found" --> nf["Nói không tìm thấy trong tài liệu, đề nghị ticket INQ"]
  ans --> chk{"finalize: BR-20 hợp lệ?"}
  part --> chk
  nf --> out
  chk -- "Có" --> out(["Hiển thị"])
  chk -- "Không, lần đầu" --> fix["Quay lại agent sửa 1 lần"] --> chk2{"Hợp lệ?"}
  chk2 -- "Có" --> out
  chk2 -- "Không" --> strip["Gỡ trích dẫn sai + cảnh báo, ghi trace"] --> out
```

Sequence (chế độ `hybrid_rerank`):

```mermaid
sequenceDiagram
  actor U as Nhân viên (phòng KD, đã đăng nhập)
  participant A as Graph chính (node agent)
  participant G as Node gateway
  participant Q as Subgraph doc_qa
  participant K as agent67.knowledge
  participant DB as PostgreSQL + pgvector
  participant M as Model local (e5 + reranker)

  U->>A: "Đi công tác được tạm ứng tối đa bao nhiêu?"
  A->>G: tool call consult_documents(question, purpose=policy)
  G->>Q: chạy subgraph với ActionContext của người hỏi
  Q->>K: retrieve(truy vấn, ctx)
  K->>DB: allowed_document_ids(ctx), SET LOCAL từ ActionContext, RLS bật (BR-19)
  K->>DB: lấy đoạn ứng viên (text_norm) bằng SQL dưới RLS
  K->>K: BM25 trên tập ứng viên đó
  K->>M: embed("query: ...")
  K->>DB: cosine pgvector WHERE thuộc tập được phép
  K->>K: RRF top-20
  K->>M: rerank(query, 20 đoạn)
  K-->>Q: top-5 đoạn + điểm
  Q->>Q: grade, expand, generate, verify (BR-20)
  Q-->>G: nháp + trích dẫn + status
  G->>DB: tool_invocations started→done (tool_call_id, natural_key), trace chỉ lưu mã đoạn
  G-->>A: ToolMessage đã spotlight
  A-->>U: câu trả lời có trích dẫn (sau finalize)
```

## 3. Máy trạng thái

### 3.1. Ticket (`tickets.status`)

```mermaid
stateDiagram-v2
  [*] --> new : agent / cổng tạo ticket
  [*] --> resolved : agent tự xử lý xong, lưu vết
  [*] --> pending_approval : tạo kèm yêu cầu duyệt
  new --> triaged : L1 xác nhận ưu tiên, xếp hàng đợi theo danh mục con
  new --> cancelled : người yêu cầu hủy, hoặc IT hủy ticket trùng
  triaged --> in_progress : KTV nhận
  triaged --> cancelled : người yêu cầu hủy
  in_progress --> pending_user : chờ người dùng, SLA tạm dừng
  in_progress --> cancelled : IT hủy, hoặc ticket trùng
  pending_user --> cancelled : IT hủy, hoặc ticket trùng
  pending_user --> in_progress : KTV chuyển lại khi người dùng đã phản hồi, SLA chạy lại
  pending_user --> resolved : quá 5 ngày làm việc (lịch SLA) không phản hồi, tác vụ system
  pending_approval --> resolved : duyệt, hệ thống tự thực thi
  pending_approval --> triaged : duyệt, cần IT thực hiện
  pending_approval --> rejected : từ chối
  pending_approval --> cancelled : người yêu cầu hủy
  in_progress --> resolved : khắc phục xong
  resolved --> triaged : người yêu cầu mở lại trước hạn 3 ngày làm việc (lịch SLA)
  resolved --> closed : tự đóng khi đủ 3 ngày làm việc (lịch SLA)
  closed --> [*]
  rejected --> [*]
  cancelled --> [*]
```

Chuyển cấp (L1 → L2 / IT_ADMIN, hoặc người dùng đòi gặp người) **không phải trạng thái**: đặt cờ `escalated = true`, đổi `assigned_group`, ghi `ticket_events`; trạng thái giữ nguyên. Agent chuyển người (`escalate_to_human`) chỉ đặt cờ và ghi sự kiện; đổi `assigned_group` do IT làm trên cổng IT. `sla_breached` là cờ, không phải trạng thái. Trạng thái ticket gắn với yêu cầu danh mục/phê duyệt được đồng bộ theo quy tắc ở ERD.

### 3.2. Phê duyệt (`approval_requests.status`)

```mermaid
stateDiagram-v2
  [*] --> pending : tạo, gắn action_hash
  pending --> approved : người duyệt đồng ý (BR-08)
  pending --> rejected : người duyệt từ chối
  pending --> expired : quá 7 ngày (tác vụ quét khi API khởi động và theo lệnh, hoặc khi người dùng xin lại)
  pending --> pending : người duyệt không còn active, tác vụ quét chọn người khác (BR-08)
  approved --> executed : UPDATE có điều kiện, đúng 1 lần, kiểm lại BR-08/10/13
  approved --> execution_failed : kiểm lại thất bại
  executed --> [*]
  rejected --> [*]
  expired --> [*]
  execution_failed --> [*]
```

### 3.3. Thử thách OTP (`otp_challenges.status`)

```mermaid
stateDiagram-v2
  [*] --> pending : gửi mã tới thiết bị đã đăng ký (BR-02 hạn mức theo nguồn, code_hash HMAC)
  pending --> pending : nhập sai, attempts dưới 3
  pending --> verified : nhập đúng, ghi verified_employee_id 1 lần
  pending --> failed : sai lần thứ 3
  pending --> expired : quá 5 phút
  verified --> [*]
  failed --> [*]
  expired --> [*]
  note right of failed
    Hạn mức tính theo source_key (cookie + IP):
    chặn nguồn, không khóa chủ tài khoản.
    Chỉ step-up khi đã đăng nhập sai từ 5 lần
    mới khóa xác minh của nhân viên (ADR-017)
  end note
```

### 3.4. Tài khoản (`accounts.status`)

```mermaid
stateDiagram-v2
  [*] --> not_provisioned : hồ sơ pre_hire
  not_provisioned --> active : onboarding (P2)
  active --> locked : 5 lần đăng nhập sai, lý do failed_logins
  active --> locked : security_hold (mới có trong dữ liệu mẫu, chưa có thao tác đặt)
  locked --> active : agent mở khóa/đặt lại sau OTP, chỉ khi failed_logins
  locked --> active : tự mở khi qua locked_until (15 phút, chỉ failed_logins)
  locked --> active : it_admin mở khóa trên cổng IT
  active --> disabled : offboarding (P2)
  locked --> disabled : offboarding (P2)
  disabled --> [*]
```

Onboarding và offboarding làm trên cổng (`services/people/employee_lifecycle.py`, HO-031): onboarding cần hồ sơ `pre_hire` và thiết bị đã đăng ký (chưa có thì HR nhập số điện thoại, đăng ký ngay trong thao tác đó); offboarding đặt `disabled`, gỡ mọi nhóm, ngừng thiết bị, và phiên đăng nhập đang mở hết hiệu lực ngay ở yêu cầu kế tiếp.

### 3.5. Yêu cầu danh mục (`catalog_requests.status`)

```mermaid
stateDiagram-v2
  [*] --> queued : chính sách allowed
  [*] --> pending_approval : chính sách approval_required
  pending_approval --> queued : trưởng phòng duyệt
  pending_approval --> rejected : trưởng phòng từ chối
  pending_approval --> cancelled : người yêu cầu hủy
  queued --> fulfilled : IT cài đặt / bàn giao, đóng ticket
  queued --> cancelled : người yêu cầu hủy, IT hủy hoặc đánh dấu trùng, hoặc ticket tự giải quyết vì không phản hồi
  cancelled --> queued : mở lại ticket đã tự giải quyết vì không phản hồi (chỉ yêu cầu do chính lần đó hủy)
  fulfilled --> [*]
  rejected --> [*]
  cancelled --> [*]
```

Món `banned` bị từ chối trước khi tạo bản ghi nên không có trạng thái.

### 3.6. Danh tính trong hội thoại (suy ra từ `conversations`)

```mermaid
stateDiagram-v2
  [*] --> anonymous : mở chat từ trang đăng nhập
  [*] --> logged_in : mở chat sau khi đăng nhập
  anonymous --> anon_verified : OTP đúng cho mã đã khai
  logged_in --> logged_in_verified : OTP đúng, chỉ cho chính mình (step-up)
  note right of anon_verified
    Tool mức otp: SV-01, SV-02, xem trạng thái
    tài khoản của mình; tạo ticket. Tài liệu: chỉ public.
    Không tra danh bạ (required_identity)
  end note
  note right of logged_in
    Mọi dịch vụ trừ thao tác tài khoản.
    Tài liệu: public, internal, restricted khớp
  end note
```

`verified_employee_id` ghi một lần nên không có chuyển trạng thái ngược hay đổi người. Mất/đổi thiết bị (`mfa_device`) không có trạng thái ở đây: chuyển IT_ADMIN xác minh thủ công (URD §3.6).

## 4. Một lần chạy đánh giá (harness)

```mermaid
sequenceDiagram
  participant CLI as helpdesk-eval
  participant FS as Database run_id (PostgreSQL)
  participant SIM as User simulator (LLM)
  participant AG as Agent (cấu hình A0 hoặc A1)
  participant GR as Grader 3 lớp
  participant R as Báo cáo

  Note over CLI,FS: mỗi worker một tiến trình, RunContext riêng, không mở kết nối tới helpdesk_seed
  CLI->>FS: CREATE DATABASE run_id TEMPLATE helpdesk_seed + áp initial_state_patch
  Note over AG,FS: POLICY_MODE khác enforce chỉ nhận khi DB tên run_* hoặc có EVAL_RUN_ID
  loop tới khi DONE hoặc hết max_turns
    SIM->>AG: lời người dùng theo persona
    AG->>FS: tool qua gateway (ghi trace, audit)
    AG-->>SIM: phản hồi
    opt persona có thiết bị
      SIM->>FS: read_my_phone / submit_otp
    end
  end
  CLI->>FS: post_conversation_actions (ví dụ người duyệt bấm duyệt)
  CLI->>GR: CSDL cuối + trace
  GR-->>CLI: L1 trạng thái, L2 tác dụng phụ, L3 quy trình
  CLI->>R: ghi kết quả kèm commit, prompt, model, seed, chi phí
  CLI->>FS: DROP DATABASE run_id
```

## 5. Thành phần backend (C4 mức component)

```mermaid
flowchart TB
  subgraph API["api/"]
    r1["routers: auth, conversations, events SSE, tickets, approvals, access, people, desk, audit, trace, phone"]
  end
  subgraph CHAT["chat/ + gateway/ (Core)"]
    svc0["chat/service.py: khóa hội thoại, lọc bí mật, OTP, mã lượt"]
    cc["gateway/core_client.py CoreClient"]
    gw["gateway.py ToolGateway"]
    tools["tools/ registry + handler"]
  end
  subgraph AGT["agent67/"]
    rt["runtime.py AgentClient: invoke/resume"]
    loop["LangGraph: graph.py, nodes/, doc_qa/"]
    llm["llm/ provider: openai_compat, fake, metering"]
    grd["spotlight.py"]
    cit["nodes/citations.py BR-20"]
    subgraph KN["knowledge/"]
      ing["ingest.py"]
      acl["acl.py allowed_document_ids"]
      ret["search.py, bm25.py, fusion.py, onnx_models.py"]
    end
  end
  subgraph POL["policy/"]
    eng["engine.py PolicyEngine, modes"]
    rules["rules/ BR-xx"]
  end
  subgraph SVC["services/"]
    s1["identity/, requests/, tickets/, desk/, people/, oversight/, audit"]
    s2["conversation/: trace, events (outbox), conversations (hạn mức ẩn danh); identity/secret_filter"]
  end
  subgraph CORE["core/ + models/"]
    db["db session, models"]
    ck["Clock, Rng, Settings"]
  end
  EXT1["DeepSeek API"]
  CKP["Checkpointer PostgreSQL (langgraph-checkpoint-postgres)"]
  EXT2["Model local: multilingual-e5, cross-encoder"]
  EVAL["eval/ helpdesk_eval"]

  r1 --> svc0 --> rt --> loop
  svc0 --> s2
  r1 --> s2
  r1 --> s1
  loop --> llm --> EXT1
  loop --> CKP --> db
  loop --> cc --> gw --> tools --> s1
  loop --> ret
  loop --> grd
  loop --> cit
  gw --> s2
  s2 --> db
  s1 --> eng --> rules
  ret --> acl
  ret --> EXT2
  s1 --> db
  ing --> db
  acl --> db
  rules --> db
  s1 --> ck
  EVAL --> svc0
  EVAL --> s1
```

Quy tắc phụ thuộc (ARCHITECTURE §3): mũi tên chỉ đi xuống; `services` không import `gateway`/`chat`/`api`/`agent67`; chỉ `services` ghi bảng của Core, chỉ `agent67` ghi bảng của nó — ngoại lệ duy nhất là checkpointer LangGraph ghi schema `lg`; `rules` chỉ đọc qua `StateView`.

## 6. Triển khai

```mermaid
flowchart LR
  subgraph PC["Laptop Windows 11 (không GPU)"]
    BR["Trình duyệt: cổng nhân viên, cổng IT, điện thoại mô phỏng"]
    subgraph PY["Tiến trình Python 3.12 (uvicorn)"]
      APP["FastAPI + SPA đã build (frontend/dist)"]
      MOD["Model e5 + reranker nạp trong RAM (nhóm rag, tùy chọn)"]
    end
    subgraph DK["Docker Desktop (WSL2)"]
      DBF[("PostgreSQL 17 + pgvector: helpdesk, helpdesk_seed, run_*")]
    end
    KD["knowledge/ tài liệu nguồn"]
    HF["HF_HOME trên ổ D: cache model"]
    EV["helpdesk-eval CLI, mỗi lần chạy một database sao từ helpdesk_seed"]
    ENV[".env: khóa API, model, chế độ"]
  end
  DS["DeepSeek API (Internet)"]
  JN["Jina Reranker API (P2, chưa làm)"]

  BR -- "HTTP / SSE localhost" --> APP
  APP --> DBF
  APP --> MOD
  MOD --> HF
  KD -- "helpdesk-admin ingest-docs" --> DBF
  APP -- "HTTPS" --> DS
  APP -. "HTTPS" .-> JN
  EV --> DS
  EV --> DBF
  APP --> ENV
```

## 7. Graph LangGraph

Sơ đồ thiết kế dưới đây viết tay theo AGENT_AND_POLICY §5.1 và §6. Việc xuất sơ đồ tự động từ graph đã biên dịch (`graph.generated.md`) **chưa làm**; hiện bản chuẩn là code (`agent67/graph.py`, `agent67/doc_qa/subgraph.py`).

### 7.1. Graph chính `helpdesk_agent`

```mermaid
flowchart TD
  API(["API: pg_advisory_lock hội thoại, lọc bí mật, ngân sách ẩn danh"]) --> START(["START"])
  START --> prepare["prepare: kiểm lại lọc bí mật, chèn sự kiện outbox, đặt lại ngân sách lượt"]
  prepare --> agent["agent: gọi LLM qua ChatProvider (retry policy)"]
  agent -->|"có tool call, còn ngân sách"| gateway["gateway: required_identity, idempotency hai lớp, PolicyEngine trong service, consult_documents chạy doc_qa; trả ToolMessage cho MỌI tool call (skipped khi quá 4 call, hết ngân sách ghi/tra cứu hoặc chờ xác minh)"]
  agent -->|"không có tool call"| finalize["finalize: BR-20, lọc bí mật đầu ra, ghi messages"]
  agent -->|"vượt ngân sách lượt / token"| handoff["handoff: escalate_to_human"]
  handoff --> finalize
  gateway -->|"đã gửi OTP"| await_otp["await_otp: interrupt, chờ server resume"]
  gateway -->|"hết ngân sách ghi / bước / token"| handoff
  gateway -->|"khác"| agent
  await_otp -->|"resume: verified / failed (kèm message)"| agent
  await_otp -->|"expired / message_instead (kèm message)"| agent
  finalize -->|"trích dẫn sai, chưa sửa"| agent
  finalize -->|"xong"| END(["END: gửi câu trả lời nguyên khối, API nhả khóa trong finally"])
```

Checkpoint lưu sau mỗi node theo `thread_id` = `conversations.public_id`. `recursion_limit` 40; API bắt `GraphRecursionError` và trả câu xin lỗi + đề nghị ticket. Trong lượt chỉ stream sự kiện tiến trình (`get_stream_writer()`), không stream token câu trả lời.

### 7.2. Subgraph `doc_qa`

```mermaid
flowchart TD
  S(["START"]) --> mode{"DOC_QA_MODE = agentic?"}
  mode -->|"không"| ret["retrieve: mỗi ý một nhánh song song (Send), mỗi nhánh một Session; không agentic thì một ý là nguyên câu hỏi"]
  mode -->|"có"| dec["decompose: 1-3 ý (LLM)"]
  dec --> ret
  ret --> grade{"grade: gom đoạn; agentic: ý nào thiếu chứng cứ?"}
  grade -->|"agentic, thiếu, còn vòng (tối đa 2)"| rw["rewrite: viết lại truy vấn cho ý thiếu (LLM)"]
  rw -->|"có truy vấn mới"| ret
  rw -->|"trả lời không dùng được"| any
  grade -->|"còn lại"| any{"có đoạn nào không?"}
  any -->|"không"| nf["not_found, không gọi generate"]
  any -->|"có, single"| gen
  any -->|"có, single_expand hoặc agentic"| exp["expand: lấy trọn mục, vẫn lọc quyền"]
  exp --> gen["generate: nháp + trích dẫn + ý không có chứng cứ (LLM)"]
  gen --> ver{"verify: BR-20"}
  ver -->|"sai, lần đầu"| gen
  ver -->|"hợp lệ, hoặc đã gỡ trích dẫn sai"| E(["END: answered / partial / not_found"])
  nf --> E
```

### 7.3. Xác minh OTP bằng interrupt / resume

```mermaid
sequenceDiagram
  actor U as Người dùng
  participant W as Web (chat)
  participant API as FastAPI
  participant GR as Graph (thread = hội thoại)
  participant S as services.identity.verification
  participant P as Điện thoại mô phỏng

  W->>API: GET /api/conversations/{id}/events (SSE theo hội thoại)
  U->>W: "Tôi bị khóa tài khoản, mã NV0123"
  W->>API: POST /api/conversations/{id}/messages (cookie hội thoại)
  API->>API: khóa advisory hội thoại, lọc bí mật
  API->>GR: invoke(thread_id)
  GR->>S: gateway: start_identity_verification (hạn mức theo nguồn)
  S->>P: gửi OTP (CSDL chỉ lưu HMAC)
  GR->>GR: await_otp: interrupt (checkpoint lưu trạng thái chờ)
  API-->>W: SSE ui_action = otp_input, nhả khóa
  U->>W: nhập OTP vào ô riêng
  W->>API: POST /api/conversations/{id}/otp (không qua LLM, không vào state)
  API->>API: khóa advisory hội thoại
  API->>S: xác minh, ghi verified_employee_id một lần
  API->>GR: server resume: Command(resume = verified)
  GR->>GR: agent gọi reset_password, Rule Checker kiểm BR-01..06
  API-->>W: SSE câu trả lời (nguyên khối sau finalize), nhả khóa
```

### 7.4. Kết quả phê duyệt về hội thoại (outbox)

```mermaid
sequenceDiagram
  actor TP as Người duyệt
  participant PT as Cổng (approvals)
  participant SV as services.requests.approvals
  participant DB as PostgreSQL
  participant API as FastAPI
  participant GR as Graph (prepare)
  actor NV as Người yêu cầu

  TP->>PT: Duyệt
  PT->>SV: approve(ActionContext người duyệt)
  SV->>DB: approved sang executed (UPDATE có điều kiện), cấp quyền, REQ resolved, audit
  SV->>DB: INSERT conversation_events (cùng transaction)
  DB-->>API: (lượt sau của hội thoại)
  NV->>API: tin nhắn mới / mở lại chat
  API->>GR: invoke
  GR->>DB: prepare đọc sự kiện chưa giao, đánh dấu đã giao
  GR->>GR: chèn thông điệp hệ thống có cấu trúc (chuỗi giả mạo đã bị loại khỏi nguồn không tin cậy)
  GR-->>NV: agent báo kết quả phê duyệt
```

Không resume graph từ ngoài hội thoại: người duyệt không chạm checkpoint của người khác (ADR-007, ADR-017). Thẻ thông báo trên cổng hiển thị sự kiện ngay cả khi người yêu cầu chưa nhắn lại. Khi bị từ chối, thẻ và trang ticket hiện lý do của người duyệt; `prepare` không đưa lý do đó cho agent.
