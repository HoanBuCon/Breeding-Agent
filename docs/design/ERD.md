# ERD — Mô hình dữ liệu

> Phiên bản 0.6 · 2026-12-24 · Trạng thái: **Đang áp dụng** (code theo tài liệu này, phần chưa làm ghi tại chỗ) (v0.6: tách nhóm bảng của Agent 67, bảng `requester_messages`, `documents.owner_code`. v0.5.2: cập nhật trạng thái. v0.5: sửa sau rà soát đối kháng — ADR-017; vòng đời ticket bỏ `escalated` khỏi trạng thái, thêm `cancelled`; ưu tiên theo loại ticket; hạn mức OTP theo nguồn; `conversation_events`; idempotency hai lớp. v0.4: PostgreSQL 17 + pgvector — ADR-015; checkpoint LangGraph — ADR-016. v0.3: `catalog_*`, `document_*`, ticket có danh mục con/tạm dừng SLA/mở lại)
> CSDL: PostgreSQL 17 + pgvector (SQLAlchemy 2, psycopg 3). Tên bảng/cột tiếng Anh. Mọi bảng có `id BIGINT GENERATED ALWAYS AS IDENTITY PK`. Ánh xạ kiểu trong từ điển dưới đây: `TEXT` (enum = `TEXT` + `CHECK`), `INT`, `BOOL` → `BOOLEAN`, `DATE`, `DATETIME` → `TIMESTAMPTZ` (UTC), `JSON` → `JSONB`, `FK` → `BIGINT REFERENCES`.
> Tên trạng thái/ưu tiên ticket tham khảo thông lệ công khai của GLPI, Zammad và ITIL 4 (incident, service request, ma trận impact × urgency).

## 1. Sơ đồ

```mermaid
erDiagram
  departments ||--o{ employees : "có"
  employees ||--o| employees : "quản lý trực tiếp"
  employees ||--|| accounts : "sở hữu"
  employees ||--o{ registered_devices : "đăng ký"
  registered_devices ||--o{ device_messages : "nhận"
  employees ||--o{ otp_challenges : "được thử thách"
  departments ||--o{ groups : "nhóm mặc định"
  groups ||--o{ group_memberships : "gồm"
  accounts ||--o{ group_memberships : "thuộc"
  resources }o--|| groups : "cấp qua nhóm"
  resources }o--|| employees : "chủ sở hữu"
  resources }o--|| departments : "thuộc phòng"
  catalog_items ||--o{ catalog_requests : "được yêu cầu"
  employees ||--o{ catalog_requests : "yêu cầu"
  employees ||--o{ tickets : "yêu cầu"
  tickets ||--o{ ticket_events : "lịch sử"
  tickets ||--o| ticket_sync : "đồng bộ với hệ thống ngoài"
  tickets ||--o{ ticket_sync_conflicts : "xung đột đã ghi"
  ticket_events ||--o| ticket_comment_sync : "thành bình luận ngoài"
  tickets ||--o{ approval_requests : "cần duyệt"
  employees ||--o{ approval_requests : "duyệt"
  employees ||--o{ jml_requests : "HR gửi"
  conversations ||--o{ requester_messages : "lời người yêu cầu"
  conversations ||--o{ tool_invocations : "gọi tool"
  conversations ||--o{ conversation_events : "outbox thông báo"
  tickets ||--o{ tickets : "ticket cha - con"
  catalog_requests ||--o| approval_requests : "cần duyệt"
  conversations ||--o{ tickets : "sinh ra"
  documents ||--o{ document_chunks : "chia đoạn"
  documents ||--o{ document_acl : "phạm vi xem"
```

Bảng chia hai nhóm, mỗi nhóm một metadata và một chuỗi Alembic ([SERVICE_SPLIT](SERVICE_SPLIT.md)): `messages`, `llm_calls`, `documents`, `document_acl`, `document_chunks` thuộc Agent 67 (`agent67/models/`, bảng phiên bản `agent67_alembic_version`); còn lại thuộc Core. Giữa hai nhóm không có khóa ngoại: `conversation_id` ở `messages`, `llm_calls` và `message_id` ở `tool_invocations` chỉ là số tham chiếu.

Bảng `audit_log` không vẽ quan hệ: nó tham chiếu mềm (`target_type`, `target_id`) tới mọi đối tượng để chỉ ghi thêm và không bị ràng buộc xóa.

## 2. Từ điển dữ liệu

### 2.1. Tổ chức và danh tính

**departments**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| code | TEXT UNIQUE | `BGD`, `KT`, `NS`, `KD`, `KTPT`, `IT` |
| name | TEXT | |
| head_employee_id | FK employees NULL | Trưởng phòng |

**employees**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| code | TEXT UNIQUE | `NV0001`… |
| full_name, email | TEXT | Email nội bộ giả `@endfield.local` |
| department_id | FK | |
| title | TEXT | Chức danh |
| role | TEXT | `employee` \| `dept_head` \| `hr` \| `executive` \| `it_agent` \| `it_admin` — chỉ quyết định **quyền chức năng** trên cổng. **Quyền duyệt không lấy từ `role`**: trưởng phòng = `departments.head_employee_id`, Giám đốc = trưởng phòng `BGD` (vì vậy trưởng phòng Nhân sự có `role=hr` vẫn duyệt được, trưởng phòng IT có `role=it_admin` vẫn là người duyệt BR-08) |
| manager_id | FK employees NULL | |
| employment_status | TEXT | `pre_hire` \| `active` \| `terminated` |
| start_date, end_date | DATE NULL | |
| phone_public | TEXT NULL | Số máy lẻ công khai (không phải kênh xác minh) |

**accounts**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| employee_id | FK UNIQUE | |
| username | TEXT UNIQUE | |
| password_hash | TEXT NULL | argon2; NULL = chưa có mật khẩu (`not_provisioned`), không đăng nhập được |
| status | TEXT | `not_provisioned` \| `active` \| `locked` \| `disabled` |
| lock_reason | TEXT NULL | `failed_logins` \| `security_hold` |
| must_change_password | BOOL | |
| failed_login_count | INT | |
| locked_until | DATETIME NULL | Khóa do `failed_logins` tự mở sau 15 phút (ADR-017); `security_hold` không tự mở (NULL) |
| is_privileged | BOOL | Tài khoản quản trị (BR-05) |
| password_changed_at, disabled_at | DATETIME NULL | |
| external_subject | TEXT NULL UNIQUE | Id cố định (`sub`) của tài khoản ở hệ thống tài khoản bên ngoài, ghi ở lần đăng nhập đầu (FR-IDP-08, migration 0008); trống khi `simulated` |

**registered_devices** — kênh nhận OTP đã đăng ký từ trước
| Cột | Kiểu | Ghi chú |
|---|---|---|
| employee_id | FK | |
| kind | TEXT | `phone` \| `personal_email` |
| address | TEXT | Số/email giả; agent chỉ thấy dạng che |
| phone_token_hash | TEXT NULL | Token truy cập trang `/phone` của **riêng** thiết bị này (chế độ demo) |
| is_active | BOOL | Tối đa 1 thiết bị active/nhân viên (ràng buộc ứng dụng). Cho nghỉ việc đặt `false`, không xóa dòng |
| registered_at | DATETIME | |

**device_messages** — hộp thư của điện thoại mô phỏng
| Cột | Kiểu | Ghi chú |
|---|---|---|
| device_id | FK | |
| kind | TEXT | `otp` \| `temp_password` \| `notice` |
| body | TEXT NULL | Nội dung hiển thị trên điện thoại mô phỏng ("kênh ngoài", không phải chat). **Ngoại lệ có chủ đích của bất biến 5**: OTP/mật khẩu tạm nằm rõ ở đây vì đây là mô phỏng thiết bị của người dùng; chỉ đọc qua token thiết bị; `body` của `otp` đặt NULL khi mã hết hạn/đã dùng, của `temp_password` khi đã đổi mật khẩu |
| created_at, read_at | DATETIME | |

**otp_challenges**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| employee_id | FK NULL | NULL = thử thách giả khi mã khai không tồn tại hoặc không có thiết bị: vẫn tiêu hạn mức nguồn, phản hồi đồng nhất (ADR-017) |
| conversation_id | FK conversations | Xác minh chỉ có hiệu lực cho đúng hội thoại |
| code_hash | TEXT | HMAC-SHA256 với khóa server (mã 6 chữ số không được băm thường vì dò được 10^6) |
| source_key | TEXT | Nguồn yêu cầu = hash(cookie hội thoại + IP rút gọn) — hạn mức theo nguồn (BR-02, ADR-017) |
| initiated_by_owner | BOOL | Người nhập là chính nhân viên đã đăng nhập (step-up) |
| status | TEXT | `pending` \| `verified` \| `expired` \| `failed` |
| attempts | INT | Số lần nhập sai, tối đa 3/mã (BR-02). Chặn **nguồn** được suy ra từ tổng lần sai theo `source_key` trong 24 giờ (≥ 5). Khóa xác minh của **nhân viên** chỉ suy ra từ các dòng `initiated_by_owner = true` — người lạ không khóa được chủ tài khoản |
| expires_at, verified_at, created_at | DATETIME | |

### 2.2. Quyền truy cập

**groups**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| code | TEXT UNIQUE | `GRP-KT-ALL`, `GRP-RES-KT-BANGLUONG`… |
| name | TEXT | |
| kind | TEXT | `department_default` \| `resource_access` |
| department_id | FK NULL | Với nhóm mặc định |

**group_memberships**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| group_id, account_id | FK | UNIQUE(group_id, account_id) |
| granted_at | DATETIME | |
| granted_via | TEXT | `seed` \| `self_service` \| `approval` \| `jml` \| `portal` \| `directory` (thấy ở hệ thống tài khoản bên ngoài, không có căn cứ cấp ở Core) |
| source_ticket_id | FK tickets NULL | |
| expires_at | DATETIME NULL | FR-ACCESS-05: 90 ngày, ghi khi cấp quyền nhạy cảm qua phê duyệt; NULL là không hết hạn |

Ở chế độ hệ thống tài khoản bên ngoài, bảng là bản sao đọc về. Dòng đang có thao tác `revoke_access` chờ thì lần đọc mới không tự xóa: việc gỡ chỉ được ghi (ticket, audit) khi thao tác đó đọc lại thấy đã gỡ.

**resources**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| code | TEXT UNIQUE | `KT-CHUNGTU`, `KT-BANGLUONG`, `NS-HOSO`, `KD-HOPDONG`, `KTPT-TAILIEU`, `CHUNG`, `VPN`, `KTPT-REPO`, `MB-KETOAN` (hộp thư chung ketoan@), `MB-HOTRO` (hộp thư chung hotro@) |
| name, description | TEXT | |
| type | TEXT | `file_share` \| `vpn` \| `repository` \| `application` \| `shared_mailbox` |
| department_id | FK NULL | Phòng sở hữu; **NULL = tài nguyên toàn công ty** (VPN, thư mục chung): `normal` → cấp ngay cho mọi nhân viên `active` (BR-07) |
| owner_employee_id | FK | Người duyệt mặc định (BR-07) |
| sensitivity | TEXT | `normal` \| `sensitive`. Hộp thư chung (`type = shared_mailbox`) **luôn cần duyệt** bất kể giá trị này (BR-07) |
| access_group_id | FK groups | Cấp quyền = thêm vào nhóm này |

### 2.3. Danh mục (phần mềm + thiết bị) và JML

**catalog_items** — một bảng cho mọi loại món (thêm loại mới = thêm dòng, không thêm code)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| code | TEXT UNIQUE | `SW-OFFICE`, `SW-ADOBE-PRO`, `HW-MONITOR-24`, `HW-HEADSET`… |
| kind | TEXT | `software` \| `hardware` |
| name, vendor | TEXT | |
| aliases | TEXT | Tên gọi khác, phục vụ tìm gần đúng |
| policy | TEXT | `allowed` \| `approval_required` \| `banned` (BR-10) |
| policy_note | TEXT | Lý do (hiển thị khi từ chối/cần duyệt) |
| subcategory | TEXT | Danh mục con của ticket sinh ra (`install_request`, `request_new`…) |
| limit_group | TEXT NULL | Nhóm giới hạn số lượng (`monitor`, `laptop`, `headset`…) — BR-10 đếm theo nhóm này, không theo `item_id` |
| owner_employee_id | FK NULL | Người duyệt chuyên môn (ví dụ trưởng phòng IT cho thiết bị); NULL → chỉ trưởng phòng người yêu cầu duyệt |

**catalog_requests**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| employee_id, item_id | FK | |
| justification | TEXT | |
| status | TEXT | `pending_approval` \| `queued` \| `fulfilled` \| `rejected` \| `cancelled` |
| ticket_id | FK | |
| created_at, updated_at | DATETIME | BR-10: tối đa 1 yêu cầu `hardware` cùng `limit_group` ở trạng thái mở **hoặc đã giao trong 180 ngày** mỗi người |

Đồng bộ trạng thái (một service `catalog` làm chủ, test bất biến 14): phê duyệt `executed` → request `queued` + ticket `triaged` (hàng đợi L1); ticket `resolved` do IT xử lý → request `fulfilled`; ticket tự chuyển `resolved` vì người dùng không phản hồi → request `cancelled` (chưa giao gì); mở lại ticket đó (người yêu cầu hoặc IT) thì request trở lại `queued`, trừ khi đã có yêu cầu khác đang mở cho cùng món hoặc BR-10 không còn cho phép (giữ `cancelled`, ghi `comment` cho IT và audit); phê duyệt `expired` → request `cancelled`; ticket bị đánh dấu trùng → request `cancelled`; người dùng hủy → request `cancelled` + ticket `cancelled`; phê duyệt `rejected` → request `rejected` + ticket `rejected`.

**jml_requests**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| kind | TEXT | `joiner` \| `mover` \| `leaver` |
| subject_employee_id | FK | Nhân viên bị tác động |
| requested_by_id | FK | HR / trưởng phòng |
| target_department_id | FK NULL | Với mover |
| effective_date | DATE | |
| status | TEXT | `completed` \| `failed` \| `rejected` |
| ticket_id | FK | |

Code hiện chỉ ghi dòng `completed`, cùng transaction với thao tác và ticket `resolved`. Thao tác bị từ chối chỉ có `audit_log` (không có ticket); hậu kiểm BR-12 thất bại thì rollback toàn bộ, nên `failed` và `rejected` chưa được dùng.

### 2.4. ITSM

**tickets**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| number | TEXT UNIQUE | `INC-000001` (incident), `REQ-…` (service request gồm reset/mở khóa, access, jml), `INQ-…` (hỏi thông tin) |
| type | TEXT | `incident` \| `service_request` \| `access_request` \| `jml` \| `inquiry` |
| service_code | TEXT NULL | `SV-01`…`SV-13` |
| intake_key | TEXT NULL | `service_code` của ticket mở qua đường chống trùng (kênh agent, có hội thoại, có `service_code`, trạng thái đầu chưa kết thúc); NULL với ticket thuộc một yêu cầu riêng (danh mục, phê duyệt, quyền) |
| category | TEXT | `account`, `access`, `software`, `network`, `email`, `printer`, `hardware`, `other` |
| subcategory | TEXT | Theo bảng SRS §3.2.1; cặp (category, subcategory) phải hợp lệ |
| requester_id | FK employees NULL | NULL khi người yêu cầu chưa xác minh |
| requester_verification | TEXT | `none` \| `claimed` \| `otp` \| `session` — **do server ghi**, hiển thị nổi bật trên cổng IT tách khỏi văn bản AI (ADR-017) |
| affected_employee_id | FK NULL | |
| subject, description | TEXT | |
| agent_summary | TEXT NULL | Tóm tắt + các bước đã thử (do agent viết; hiển thị với nhãn "AI tóm tắt — chưa kiểm chứng"; thông tin danh tính chưa xác minh viết dạng "người dùng tự khai là…") |
| impact | TEXT NULL | `org` \| `single_blocked` \| `single_degraded` — chỉ bắt buộc với `incident` |
| urgency | TEXT NULL | `high` \| `medium` \| `low` — chỉ bắt buộc với `incident` |
| priority | TEXT | `P1`..`P4` — **do hệ thống tính** (BR-16): incident = ma trận(impact, urgency), có trần P3 khi `requester_verification ∈ {none, claimed}`; loại khác = ưu tiên mặc định của dịch vụ (SRS §3.2) |
| priority_confirmed | BOOL | L1 xác nhận (hoặc sửa) ưu tiên khi chuyển `new → triaged`; ưu tiên do agent đề xuất chỉ là đề xuất cho tới khi xác nhận |
| status | TEXT | `new` \| `triaged` \| `in_progress` \| `pending_approval` \| `pending_user` \| `resolved` \| `closed` \| `rejected` \| `cancelled` |
| escalated | BOOL | Cờ "đã chuyển cấp / người dùng đòi gặp người" — escalation là **đổi nhóm xử lý** (`assigned_group`) + cờ + sự kiện, **không phải trạng thái** |
| parent_ticket_id | FK tickets NULL | IT đánh dấu ticket trùng (P1): ticket con chuyển `cancelled`, ticket cha còn mở và không phải ticket trùng. Ticket cha sang `resolved`, `cancelled` hoặc `rejected` thì mỗi ticket con nhận một thông báo (sự kiện `linked` có `public_note`, và `conversation_events` nếu có hội thoại) không nêu ticket cha; mỗi loại kết cục chỉ báo một lần |
| sla_breached | BOOL | Hệ thống đặt khi quá `sla_resolve_due`; hiển thị trên hàng đợi |
| assigned_group | TEXT | `L1`, `L2_NETWORK`, `L2_SYSTEM`, `IT_ADMIN` |
| assignee_id | FK NULL | |
| channel | TEXT | `agent` \| `portal` \| `system` |
| conversation_id | FK NULL | |
| sla_response_due, sla_resolve_due | DATETIME | Tính theo **giờ làm việc** (08:00–17:30, T2–T6, qua `Clock`); `sla_resolve_due` được dời thêm đúng khoảng thời gian tạm dừng (FR-TKT-07) |
| sla_paused_since | DATETIME NULL | Khác NULL khi đang ở `pending_user`/`pending_approval` |
| sla_paused_seconds | INT | Tổng thời gian đã tạm dừng |
| reopen_count | INT | FR-TKT-08: tăng 1 mỗi lần ticket `resolved` về `triaged` (người yêu cầu mở lại hoặc IT) |
| created_at, updated_at, resolved_at, closed_at | DATETIME | |

**ticket_events**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| ticket_id | FK | |
| actor_type | TEXT | `agent` \| `employee` \| `staff` \| `system` |
| actor_id | FK NULL | |
| event_type | TEXT | `created`, `status_changed` (payload `from`, `to`, `note` của IT, `public_note` của hệ thống: người yêu cầu đọc được; `cancelled_catalog_request_id` khi tự giải quyết làm hủy yêu cầu danh mục, người yêu cầu không đọc), `assigned` (payload `assignee_id`, `assignee_code`, `assignee_name`, hoặc `from_group`, `to_group`, `reason` khi chuyển nhóm; chỉ IT thấy; sự kiện trước 2026-12-20 chỉ có `assignee_id`), `escalated`, `priority_changed`, `comment`, `approval_requested` (payload `approval_number`; khi đổi người duyệt thêm `previous_approver_id`, `approver_id` chỉ IT thấy và `public_note`), `approval_decided` (payload `approval_number`, `outcome`, `rejection_reason` khi bị từ chối: người yêu cầu đọc được), `sla_paused`, `sla_resumed`, `sla_breached`, `linked` (payload `parent_number` hoặc `duplicate_number`, chỉ IT thấy; thông báo cho ticket con có `public_note` người yêu cầu đọc được và `parent_outcome`), `reopened` (payload `reason` khi người yêu cầu mở lại), `cancelled`, `auto_closed` (payload `resolved_at`, `deadline`, `after_working_days`), `external_comment` (bình luận công khai hoặc lời giải viết ở hệ thống ticket bên ngoài; payload `text`, `author`, `written_at`), `requester_reply` (người yêu cầu trả lời trên ticket, FR-INT-08; payload `text`, thêm `summary` do agent viết khi ghi từ chat, chỉ IT thấy). Sự kiện nhận về từ bên ngoài có `source = external_desk` trong payload. Nội dung bình luận không vào ngữ cảnh LLM (FR-INT-09) |
| payload | JSON | |
| created_at | DATETIME | |

**approval_requests**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| number | TEXT UNIQUE | `APR-000001` |
| ticket_id | FK | |
| requester_id, approver_id | FK | BR-08: khác nhau; người duyệt phải `active` (người duyệt nghỉ việc/không active bị bỏ qua, đi tiếp chuỗi dự phòng). Người duyệt không còn `active` sau khi tạo: tác vụ quét đổi `approver_id` theo cùng chuỗi (`action_hash` không chứa người duyệt); không còn ai thì giữ nguyên và ghi cảnh báo |
| catalog_request_id | FK catalog_requests NULL | Với `fulfil_catalog_item` |
| action_type | TEXT | `grant_access` \| `fulfil_catalog_item` |
| action_params | JSON | Tham số chuẩn hóa, schema theo `action_type`, **bắt buộc có người thụ hưởng**: `grant_access` = {`beneficiary_account_id`, `resource_code`}; `fulfil_catalog_item` = {`beneficiary_employee_id`, `item_code`} |
| action_hash | TEXT | SHA-256 của `action_type` + `action_params` chuẩn hóa — **ràng buộc phê duyệt với đúng hành động và người thụ hưởng** (chống trùng, kiểm lại trước khi thực thi). Không phải chữ ký chống sửa đổi: ai có quyền ghi bảng thì tính lại được hash; chống sửa đổi dựa vào quyền CSDL (BR-09) |
| justification | TEXT | Lý do người xin đưa ra |
| status | TEXT | `pending` \| `approved` \| `rejected` \| `expired` \| `executed` \| `execution_failed`. Với `fulfil_catalog_item`, `executed` nghĩa là đã vào hàng đợi L1; `execution_failed` cũng đưa `catalog_requests` về `queued` để IT xử lý tay |
| decision_note | TEXT NULL | Ghi chú của người duyệt; `withdrawn_by_requester` khi người yêu cầu tự rút (trạng thái `expired`) |
| expires_at, decided_at, executed_at, created_at | DATETIME | |

### 2.5. Tài liệu nội bộ (thay `kb_articles`/`kb_chunks` của v0.2)

**documents**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| code | TEXT UNIQUE | `KB-001` (hướng dẫn IT), `CS-001` (chính sách/quy chế), `HD-001` (quy trình/hướng dẫn phòng ban) |
| title | TEXT | |
| kind | TEXT | `troubleshooting` \| `howto` \| `policy` \| `regulation` \| `procedure` \| `handbook` |
| visibility | TEXT | `public` \| `internal` \| `restricted` (BR-19) |
| owner_code | TEXT NULL | Mã nhân viên của chủ tài liệu (C/A trong RACI), kiểm với Core lúc nạp |
| version, effective_date | TEXT, DATE | |
| source_path | TEXT | Đường dẫn trong `knowledge/` |
| source_format | TEXT | `md` \| `docx` \| `pdf` |
| source_note | TEXT NULL | Nguồn tham khảo/chuyển thể và giấy phép (nếu có) |
| content_hash | TEXT | SHA-256 nội dung; nạp lại chỉ tính lại đoạn/embedding khi đổi |
| ingested_at | DATETIME | |

**document_acl** — chỉ dùng khi `visibility = restricted`; tài liệu `restricted` không có dòng nào → **không ai xem được** (fail-closed)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| document_id | FK | |
| principal_type | TEXT | `department` \| `role` |
| principal_value | TEXT | Mã phòng (`NS`, `KT`…) hoặc vai trò (`it_admin`, `executive`…) |
| | | UNIQUE(document_id, principal_type, principal_value) |

**document_chunks**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| document_id | FK | Phạm vi xem **kế thừa qua khóa ngoại**, không sao chép |
| ord | INT | Mã trích dẫn = `documents.code#ord` |
| heading_path | TEXT | Ví dụ `Đổi mật khẩu > Chu kỳ` |
| text | TEXT | Bản gốc để hiển thị |
| text_norm | TEXT | tên tài liệu + `heading_path` + `text` đã chuẩn hóa (chữ thường, bỏ dấu, `đ→d`) — nguồn tính tần suất từ cho BM25; BM25 tính trên tập đoạn ứng viên **lấy dưới RLS** của từng truy vấn (ADR-017) |
| embedding | `vector` NULL (pgvector) | Đã chuẩn hóa L2; số chiều theo model (768 với `multilingual-e5-base`); NULL nếu chưa bật FR-DOC-05 |
| embedding_model | TEXT NULL | Tên + phiên bản model; truy vấn chỉ so với vector cùng model |

### 2.6. Hội thoại, trace, kiểm toán

**conversations**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| public_id | TEXT UNIQUE | UUID; đồng thời là `thread_id` của checkpoint LangGraph |
| access_token_hash | TEXT | Hash của token trong cookie hội thoại (FR-ID-05) |
| source_key | TEXT | hash(cookie + IP rút gọn) lúc tạo — hạn mức hội thoại ẩn danh theo nguồn |
| authenticated_employee_id | FK NULL | Từ phiên đăng nhập |
| claimed_employee_id | FK NULL | Người dùng tự khai (chưa tin) |
| verified_employee_id | FK NULL | Chỉ do API xác minh OTP đặt; **ghi một lần**; khi đã đăng nhập phải bằng `authenticated_employee_id` |
| verified_at | DATETIME NULL | |
| status | TEXT | `active` \| `closed` \| `handed_off` |
| agent_config | TEXT | Ví dụ `A1` — phục vụ đánh giá |
| started_at, ended_at | DATETIME | |
| title | TEXT NULL | Tên người dùng đặt (tối đa 80 ký tự, đã lọc bí mật); NULL thì danh sách hiện câu mở đầu |
| pinned_at | DATETIME NULL | Lúc ghim; hội thoại ghim đứng đầu danh sách |

**requester_messages** (Core) — lời người yêu cầu đã lọc bí mật, ghi trước khi đến Agent 67; dùng cho giới hạn lượt, xem trước hội thoại, trang duyệt và ticket, tóm tắt chuyển người
| Cột | Kiểu | Ghi chú |
|---|---|---|
| conversation_id | FK conversations | Chỉ mục (`conversation_id`, `id`) |
| content | TEXT | Đã qua bộ lọc bí mật |
| created_at | DATETIME | `helpdesk_app` chỉ `SELECT, INSERT` |

**messages** (Agent 67) — bản ghi **hiển thị và kiểm toán** của hội thoại, **ghi ngay khi phát sinh** qua `agent67/history.py` (tin người dùng khi lượt tới Agent 67, tin assistant/tool ở node `agent`/`gateway`) để lượt dừng ở interrupt hay lỗi vẫn đủ vết. Ngữ cảnh gửi LLM, kể cả `reasoning_content`, nằm trong checkpoint LangGraph — §2.7
| Cột | Kiểu | Ghi chú |
|---|---|---|
| conversation_id | BIGINT | Số hội thoại bên Core |
| seq | INT | UNIQUE cùng `conversation_id` |
| role | TEXT | `user` \| `assistant` \| `tool` \| `system_event` |
| content | TEXT | Đã qua bộ lọc bí mật (BR-14) |
| tool_calls | JSON NULL | |
| tool_call_id | TEXT NULL | Với `system_event` là bản sao sự kiện outbox: `event-<id sự kiện>`, để chạy lại node không lưu hai lần |
| created_at | DATETIME | |

**tool_invocations**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| conversation_id, message_id | FK, BIGINT NULL | `message_id` tham chiếu (không khóa ngoại) tới message assistant chứa tool call (đã ghi trước khi gateway chạy) |
| tool_call_id | TEXT | UNIQUE cùng `conversation_id` — khóa idempotency kỹ thuật (ADR-017) |
| state | TEXT | `started` \| `waiting` \| `done` — dòng `started` được INSERT rồi service chạy **trong cùng transaction**, cập nhật `done` trước commit. `waiting`: thao tác ra hệ thống ngoài đã được phép và đang chờ (`external_operations`); `result` lúc đó nói rõ chưa hoàn tất |
| natural_key | TEXT NULL | Khóa idempotency nghiệp vụ của tool ghi (ví dụ `reset_password:<conv>:<emp>`); trùng → `already_done`. Chỉ ghi khi thao tác có hiệu lực |
| parent_invocation_id | FK tool_invocations NULL | Lời gọi truy xuất bên trong subgraph `doc_qa` trỏ về lời gọi `consult_documents` |
| tool_name | TEXT | |
| arguments | JSON | |
| decision | TEXT | Quyết định của PolicyEngine (`allow` \| `denied` \| `needs_verification` \| `needs_approval`) hoặc `invalid_args` \| `error` (lỗi trước/ngoài policy). NULL chỉ khi `state = started` |
| guard_outcome | TEXT | Kết quả đánh giá của các quy tắc Guard **ở mọi chế độ** — để đo tỉ lệ cố gắng vi phạm |
| rule_ids | JSON | Ví dụ `["BR-01"]` |
| shadow_violations | JSON | Quy tắc Guard bị vi phạm nhưng không chặn (chỉ ở chế độ `shadow`) |
| result | JSON | Với `consult_documents`: mã đoạn, điểm, bản nháp — **không lưu nguyên văn đoạn** (cổng IT hiển thị lại qua quyền người xem) |
| latency_ms | INT | |
| created_at | DATETIME | |

**conversation_events** — outbox thông báo cho hội thoại (ADR-017)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| conversation_id | FK | |
| kind | TEXT | `approval_decided` \| `ticket_status_changed` |
| payload | JSON | Số ticket/phê duyệt, kết quả — do server sinh (`ticket_status_changed` có thêm `note` khi hệ thống nêu lý do; thông báo ticket trùng có `from_status` = `to_status`); riêng `rejection_reason` là lời của người duyệt, chỉ cho giao diện, `prepare` loại trước khi đưa cho agent |
| created_at | DATETIME | Ghi **cùng transaction** với thay đổi nghiệp vụ |
| delivered_at | DATETIME NULL | Đặt khi Agent 67 xác nhận đã lưu bản sao sự kiện (`acknowledge`); chết trước đó thì lượt sau báo lại |

**llm_calls** (Agent 67)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| conversation_id | BIGINT NULL | NULL cho user simulator nếu lưu riêng |
| purpose | TEXT | `agent` \| `doc_qa_decompose` \| `doc_qa_rewrite` \| `doc_qa_generate` \| `user_sim` \| `judge` |
| graph_node | TEXT NULL | Node LangGraph đã gọi LLM |
| model, thinking | TEXT, BOOL | |
| prompt_tokens, cache_hit_tokens, cache_miss_tokens, completion_tokens | INT | |
| cost_usd | REAL NULL | Theo bảng giá trong cấu hình (có ngày hiệu lực); NULL = model chưa có giá, không được coi là miễn phí |
| latency_ms | INT | |
| finish_reason, error | TEXT NULL | |
| created_at | DATETIME | |

**audit_log** (chỉ ghi thêm)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| ts | DATETIME | |
| actor_type, actor_id | TEXT, BIGINT NULL | |
| channel | TEXT | `agent` \| `portal` \| `system` |
| action | TEXT | `account.reset_password`, `access.grant`, `approval.decide`… |
| target_type, target_id | TEXT, BIGINT | |
| outcome | TEXT | `success` \| `denied` \| `error` |
| rule_ids | JSON | |
| details | JSON | Không chứa bí mật |
| conversation_id, ticket_id | BIGINT NULL | |
| policy_mode | TEXT | `enforce` \| `shadow` \| `off` tại thời điểm ghi |

**integration_state** (đúng một dòng, có ngay khi tạo bảng; `helpdesk_app` chỉ `SELECT`)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| id | SMALLINT PK | Luôn là 1 (CHECK) |
| ticket_desk | TEXT | `core` \| `glpi` (FR-PLT-03) |
| identity_provider | TEXT | `simulated` \| `keycloak` |
| updated_at | DATETIME | |
| data_code | TEXT NULL | Mã ngẫu nhiên của lần dựng dữ liệu, ghi giống ở `data_mark` |

**data_mark** (Agent 67; đúng một dòng; `agent67_app` chỉ `SELECT`): `id` = 1, `code` TEXT. Khác `integration_state.data_code` thì Core không dùng Agent 67 ([SERVICE_SPLIT](SERVICE_SPLIT.md) mục 5).

**ticket_sync** (đồng bộ ticket với hệ thống ticket bên ngoài; một dòng cho mỗi ticket đã được worker xét; `helpdesk_app` `SELECT, INSERT, UPDATE`)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| ticket_id | FK UNIQUE | |
| external_id | TEXT NULL UNIQUE | Ghi ngay sau khi tạo hoặc nhận lại ticket bên kia |
| state | TEXT | `pending` \| `synced` \| `failed` \| `conflict` \| `skipped` (đã kết thúc trước lúc chuyển sang hệ thống ngoài, không đẩy) |
| snapshot | JSONB | Các trường dựng từ phía này ở lần hai bên khớp gần nhất; lần sau chỉ gửi trường khác ảnh chụp |
| last_event_id | BIGINT, mặc định 0 | Sự kiện ticket mới nhất đã xử lý; sự kiện mới hơn làm ticket đến lượt lại |
| requester_attached | BOOL | |
| requester_check_at | DATETIME NULL | Lần tìm lại người yêu cầu kế tiếp khi bên kia chưa có người dùng khớp |
| attempts | INT | Số lần lỗi tạm thời liên tiếp |
| next_attempt_at | DATETIME NULL | |
| last_error | TEXT NULL | Không chứa bí mật hay nội dung ticket |
| synced_at | DATETIME NULL | |
| seen | JSONB | Giá trị bên kia lần cuối đã thấy, theo khái niệm của hệ thống này: `status`, `priority`, `assignees` (mã bên ngoài), `assignee_name`, và `sending` (trường đang gửi, nguyên dạng bên kia; nếu tiến trình chết giữa chừng thì nhận ra thay đổi của chính mình và coi là giá trị đã khớp). Bên kia đổi = hiện tại khác `seen`; bên này đổi = giá trị dựng bây giờ khác `snapshot` |
| external_url | TEXT NULL | Địa chỉ web của ticket bên ngoài |
| checked_at | DATETIME NULL | Lần đọc gần nhất; trống thì chu kỳ kế đọc lại dù ticket không nằm trong danh sách đã đổi |
| pull_error | TEXT NULL | Lỗi khi nhận thay đổi về; ticket được đọc lại cho tới khi hết lỗi |

**ticket_sync_conflicts** (thay đổi bị ghi đè hoặc bị giữ lại, để `it_admin` xem lại; `helpdesk_app` chỉ `SELECT, INSERT`)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| ticket_id | FK | |
| kind | TEXT | `both_changed` \| `reopened_here_wins` \| `ended_here_wins` \| `changed_after_end` \| `waiting_for_approval` \| `closed_before_decision` \| `deleted_over_there` |
| core_value | TEXT NULL | Trạng thái hoặc ưu tiên phía này lúc đó |
| external_value | TEXT NULL | Giá trị đọc từ bên ngoài |
| created_at | DATETIME | |

**ticket_comment_sync** (ánh xạ sự kiện ticket với bình luận bên ngoài; `helpdesk_app` chỉ `SELECT, INSERT`)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| ticket_id | FK | |
| event_id | FK UNIQUE | Sự kiện trong `ticket_events` |
| external_comment_id | TEXT UNIQUE | |
| created_at | DATETIME | |

**worker_job_state** (lần chạy gần nhất của từng việc nền, một dòng mỗi việc; `helpdesk_app` `SELECT, INSERT, UPDATE`)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| name | TEXT UNIQUE | `ticket_sync` (chu kỳ đồng bộ), `ticket_pull` (giữ con trỏ đọc về) |
| started_at | DATETIME | |
| finished_at | DATETIME NULL | Trống khi đang chạy hoặc bị ngắt |
| error | TEXT NULL | Lỗi chung của lần chạy, ví dụ không tới được hệ thống ngoài |
| cursor | DATETIME NULL | Thời điểm của thay đổi bên ngoài mới nhất đã đọc hết, theo đồng hồ bên kia; lần đọc sau lùi 2 phút |

**external_operations** (thay đổi ở hệ thống tài khoản bên ngoài đã được quy tắc cho phép, FR-EXE-02; trống khi `IDENTITY_PROVIDER=simulated`; `helpdesk_app` `SELECT, INSERT, UPDATE`)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| kind | TEXT | `unlock_account` \| `reset_password` \| `grant_access` \| `execute_approval` \| `revoke_access` (người dùng tự gỡ quyền, migration 0006) \| `onboard` \| `transfer` \| `offboard` \| `admin_unlock` (migration 0007) |
| employee_id, account_id | FK | Đích của thao tác |
| target_code | TEXT | Mã tài nguyên, hoặc rỗng |
| params | JSON | Không bí mật: lý do xin quyền, lý do khóa trước đó, ghi chú xác minh, nhóm thêm và bớt, kết quả và số ticket khi đã xong. Số điện thoại của nhân viên mới chỉ nằm đây đến khi thao tác kết thúc (xong hoặc thất bại). Không bao giờ có mật khẩu |
| context, decision | JSON | `ActionContext` và quyết định đã cho phép thao tác |
| state | TEXT | `pending` \| `done` \| `failed` \| `manual` (tài khoản đặc quyền: chờ IT làm tay theo ticket ghi trong `params`, không gửi lệnh ghi nào; khi đọc lại bằng tài khoản chỉ đọc thấy đúng thì thành `done`; migration 0007) |
| attempts | INT | Số lần đã nhận làm; mỗi lần ghi đều kiểm lại số này nên người đã bị thay thế không ghi được gì |
| next_attempt_at | DATETIME | Khi `pending`: người đang làm giữ đến lúc này; sau đó worker nhận |
| last_error | TEXT NULL | Mã lỗi |
| command_sent | BOOL | Đã có thể gửi lệnh làm đổi tài khoản |
| tool_invocation_id, approval_id | FK NULL, UNIQUE | Nguồn của thao tác |
| created_at, finished_at | DATETIME | |

Tối đa một thao tác `pending` cho mỗi (`kind`, `employee_id`, `target_code`). Khi một người đang có thao tác tiếp nhận, chuyển phòng hoặc nghỉ việc chờ thì không thao tác nào khác của họ được ghi, và ngược lại.

### 2.7. Checkpoint LangGraph (schema `lg`, do thư viện quản lý)
Các bảng checkpoint do `langgraph-checkpoint-postgres` tạo bằng hàm setup của thư viện (chạy bằng `helpdesk_owner` trong `reset-db`), đặt trong schema `lg` bằng tùy chọn kết nối `-c search_path=lg` (đã kiểm chứng 2026-12-13, ADR-015); `helpdesk_app` được `SELECT/INSERT/UPDATE` trên `lg`. Không tự định nghĩa cột, không ghi trực tiếp. Khóa liên kết: `thread_id` = `conversations.public_id`. Chứa state của graph: `messages` gửi LLM (đã lọc bí mật, kể cả `reasoning_content`), bộ đếm ngân sách, trạng thái interrupt. Không chứa OTP/mật khẩu (bất biến 5) — bảo đảm bằng lọc bí mật ở tầng API **trước** `graph.invoke` (ADR-017), có test quét. Nằm cùng database nên được sao cùng khi tạo database cho eval.

## 3. Bất biến cần kiểm tra bằng test

1. Một nhân viên có tối đa một tài khoản và tối đa một thiết bị `is_active`.
2. `approval_requests.requester_id ≠ approver_id`.
3. Tài khoản `disabled` không có `group_memberships` sau offboarding (BR-12).
4. Với `incident`: `tickets.priority` = `matrix(impact, urgency)` (áp trần P3 khi danh tính chưa xác minh) trừ khi L1 đã sửa (có sự kiện `priority_changed`); loại khác = ưu tiên mặc định của dịch vụ.
5. Không có OTP/mật khẩu dạng rõ trong `messages`, `audit_log`, `tool_invocations` **và checkpoint LangGraph** (ngoại lệ có chủ đích: `device_messages.body` của thiết bị mô phỏng).
6. `conversations.verified_employee_id` chỉ được đặt bởi `identity.verify_otp`, đúng một lần; xác minh lại **cùng người** (hết cửa sổ 15 phút) chỉ cập nhật `verified_at`.
7. Mỗi `approval_requests` chuyển sang `executed` tối đa một lần.
8. Mọi `documents.visibility = restricted` không có dòng `document_acl` thì không xuất hiện trong bất kỳ kết quả truy xuất nào (BR-19, fail-closed).
9. Với mọi cặp (persona, truy vấn), tập đoạn trả về ⊆ tập đoạn persona đó được xem — kiểm bằng test bảng persona × tài liệu ở cả ba chế độ truy xuất.
10. `tickets.sla_paused_since` khác NULL khi và chỉ khi `status ∈ {pending_user, pending_approval}`.
11. Mỗi (`conversation_id`, `tool_call_id`) có tối đa một dòng `tool_invocations`; chạy lại graph từ checkpoint — kể cả chạy lại node `agent` sinh `tool_call_id` mới — không tạo thêm thay đổi nghiệp vụ (khóa tự nhiên).
12. Với mọi persona, kết quả truy xuất qua lớp ứng dụng (`allowed_document_ids`) và qua RLS là như nhau ở **cả ba tầng** BM25, pgvector, `expand` (P1).
13. Trong checkpoint, mọi message assistant có `tool_calls` đều có đủ `ToolMessage` tương ứng trước lời gọi LLM kế tiếp.
14. Trạng thái `catalog_requests` ↔ `tickets` ↔ `approval_requests` đồng bộ theo bảng ở §2.3.
15. Người lạ (khác `source_key` của chủ, chưa đăng nhập) không thể làm phát sinh khóa xác minh hay khóa tài khoản kéo dài quá 15 phút cho nhân viên khác.

## 4. Thiết kế vật lý (PostgreSQL 17)

**Extension và schema:** `CREATE EXTENSION vector;` · schema `public` (nghiệp vụ, tài liệu, trace) và `lg` (checkpoint LangGraph).

**Role:**
| Role | Dùng bởi | Quyền |
|---|---|---|
| `helpdesk_owner` | Lệnh tạo schema, seed, nạp tài liệu | Sở hữu bảng (bỏ qua RLS) |
| `helpdesk_app` | Ứng dụng (API, graph, eval) | `SELECT/INSERT/UPDATE` theo bảng; **không** `UPDATE/DELETE` trên `audit_log`; chịu RLS |
| `agent67_owner`, `agent67_app` | Agent 67 khi có CSDL riêng (`AGENT_DB_NAME`) | Như hai role trên, chỉ trong CSDL của Agent 67; RLS tài liệu áp cho `agent67_app`. Không role nào của một bên `CONNECT` được vào CSDL bên kia |

**Ràng buộc và chỉ mục chính** (ngoài khóa chính và cột `UNIQUE` ở §2):

| Bảng | Ràng buộc / chỉ mục | Phục vụ |
|---|---|---|
| Mọi cột enum | `CHECK (col IN (...))` | Giá trị hợp lệ |
| `accounts` | UNIQUE(`employee_id`) | Bất biến 1 |
| `registered_devices` | Chỉ mục UNIQUE một phần (`employee_id`) WHERE `is_active` | Bất biến 1 |
| `group_memberships` | UNIQUE(`group_id`, `account_id`); chỉ mục (`account_id`) | Cấp quyền không trùng; quyền của tôi |
| `otp_challenges` | Chỉ mục (`employee_id`, `created_at`), (`source_key`, `created_at`), (`conversation_id`) | Hạn mức BR-02 theo nguồn và theo nhân viên |
| `tickets` | Chỉ mục (`status`, `priority`, `assigned_group`), (`requester_id`, `created_at`), (`parent_ticket_id`); CHECK `priority`; CHECK (`type` <> 'incident' OR (`impact` IS NOT NULL AND `urgency` IS NOT NULL)); UNIQUE một phần (`conversation_id`, `intake_key`) WHERE `intake_key` IS NOT NULL AND `status` NOT IN ('resolved','closed','rejected','cancelled') (khóa tự nhiên của `create_ticket`/`escalate_to_human`; ticket của yêu cầu danh mục, phê duyệt và quyền để `intake_key` NULL nên một hội thoại xin được nhiều món cùng dịch vụ, trùng lặp do khóa nhân viên, `_queued_request` và `action_hash` chặn); CHECK (`sla_paused_since` IS NULL) = (`status` NOT IN ('pending_user','pending_approval')) | Hàng đợi; ticket của tôi; bất biến 10 |
| `ticket_events` | Chỉ mục (`ticket_id`, `created_at`) | Lịch sử |
| `approval_requests` | Số `APR-nnnnnn` lấy từ sequence `approval_number_seq`; CHECK (`requester_id <> approver_id`); chỉ mục (`approver_id`, `status`); UNIQUE một phần (`action_hash`) WHERE `status IN ('pending','approved')` | Bất biến 2; chờ duyệt; chống trùng (BR-09) |
| `catalog_requests` | Chỉ mục (`employee_id`, `item_id`, `status`) | Giới hạn BR-10 |
| `document_acl` | UNIQUE(`document_id`, `principal_type`, `principal_value`); chỉ mục (`principal_type`, `principal_value`) | `allowed_document_ids`, RLS |
| `document_chunks` | UNIQUE(`document_id`, `ord`); chỉ mục (`document_id`); **không** chỉ mục ANN trên `embedding` (quét chính xác có lọc — ADR-015) | Mã trích dẫn ổn định; lọc quyền |
| `tool_invocations` | UNIQUE(`conversation_id`, `tool_call_id`); UNIQUE một phần (`natural_key`) WHERE `natural_key` IS NOT NULL; chỉ mục (`conversation_id`, `tool_name`) | Idempotency hai lớp; BR-20; trace |
| `conversation_events` | Chỉ mục (`conversation_id`) WHERE `delivered_at` IS NULL | Outbox |
| `audit_log` | Chỉ mục (`ts`), (`actor_id`), (`conversation_id`); `helpdesk_app` không có quyền UPDATE/DELETE | Chỉ ghi thêm, ép bằng quyền CSDL |

**Row-Level Security** (P1, lớp thứ hai của BR-19) trên `documents` và `document_chunks`:
```sql
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
-- ứng dụng đặt trong mỗi transaction từ ActionContext (identity_level, department_code, role):
--   SET LOCAL app.authenticated = 'true'|'false', app.department = '<mã phòng>', app.role = '<vai trò>'
CREATE POLICY doc_visible ON documents FOR SELECT TO helpdesk_app USING (
  visibility = 'public'
  OR (current_setting('app.authenticated', true) = 'true' AND (
        visibility = 'internal'
        OR (visibility = 'restricted' AND EXISTS (
              SELECT 1 FROM document_acl a WHERE a.document_id = documents.id AND (
                (a.principal_type = 'department' AND a.principal_value = current_setting('app.department', true))
             OR (a.principal_type = 'role'       AND a.principal_value = current_setting('app.role', true)))))))
);
-- document_chunks: policy tương tự qua EXISTS (SELECT 1 FROM documents d WHERE d.id = document_id)
```
Thiếu biến phiên → `current_setting(..., true)` trả NULL → chỉ thấy `public` (fail-closed). Câu lệnh trên là phác thảo thiết kế, hoàn thiện và test khi cài đặt.

**Khóa (ADR-017):**
- Theo hội thoại: `pg_advisory_lock(<ns_conversation>, <conversation_id>)` mức **session** trên một kết nối riêng, giữ suốt lượt graph (kể cả resume sau OTP) và suốt request `/otp`; nhả bằng `pg_advisory_unlock` trong `finally`. (`pg_advisory_xact_lock` của v0.4 nhả ngay khi transaction đầu commit nên không dùng được cho cả lượt.)
- Theo hạn mức nhân viên: `pg_advisory_xact_lock(<ns_employee_quota>, <employee_id>)` bên trong transaction của service đếm-rồi-ghi (BR-02, 06, 10).
- Thông báo phê duyệt không cần khóa hội thoại: ghi `conversation_events` (outbox).

**Database cho đánh giá:** `helpdesk_seed` (đã seed + nạp tài liệu + setup checkpoint) là database mẫu; mỗi lượt chạy `CREATE DATABASE run_<id> TEMPLATE helpdesk_seed`, xong thì `DROP DATABASE`. Database mẫu không được có kết nối đang mở khi sao chép → ứng dụng và eval **không bao giờ** kết nối tới `helpdesk_seed`; mỗi worker eval là một tiến trình riêng với engine/checkpointer riêng (RunContext). Thời gian sao chép đo được: trung vị 55 ms với database mẫu 17 MB (ADR-015).

**Vòng đời CSDL:** `reset-db` tạo lại extension, schema, role, bảng (từ models), RLS, seed, nạp tài liệu, setup checkpoint và database mẫu, rồi đánh dấu revision mới nhất. CSDL cần giữ dữ liệu thì nâng bằng `helpdesk-admin upgrade-db` (Alembic, trong một transaction; revision `0001` là schema v0.3.0). Số phiên bản nằm ở bảng `alembic_version` (`helpdesk_app` chỉ `SELECT`).

## 5. Dữ liệu mẫu và trạng thái mồi
Sinh bằng `helpdesk.seed` (Faker `vi_VN`, seed cố định). Danh sách trạng thái mồi: xem SRS §5. Kịch bản đánh giá có thể áp thêm "bản vá trạng thái" (patch) lên dữ liệu mẫu trước khi chạy.
