# ERD — Mô hình dữ liệu

> Phiên bản 0.2 · 2026-12-06 · Trạng thái: **Đề xuất, chờ duyệt**
> CSDL: SQLite (SQLAlchemy 2). Tên bảng/cột tiếng Anh, giá trị enum lưu dạng chuỗi. Mọi bảng có `id INTEGER PK`; thời gian lưu UTC ISO-8601.
> Tham chiếu đặt tên trạng thái/ưu tiên ticket theo thông lệ của GLPI/Zammad/ITIL (xem `research_notes` — ngoài repo).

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
  software_catalog ||--o{ software_requests : "được yêu cầu"
  employees ||--o{ software_requests : "yêu cầu"
  employees ||--o{ tickets : "yêu cầu"
  tickets ||--o{ ticket_events : "lịch sử"
  tickets ||--o{ approval_requests : "cần duyệt"
  employees ||--o{ approval_requests : "duyệt"
  employees ||--o{ jml_requests : "HR gửi"
  conversations ||--o{ messages : "gồm"
  conversations ||--o{ tool_invocations : "gọi tool"
  conversations ||--o{ llm_calls : "gọi LLM"
  conversations ||--o{ tickets : "sinh ra"
  kb_articles ||--o{ kb_chunks : "chia đoạn"
```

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
| full_name, email | TEXT | Email nội bộ giả `@abc.local` |
| department_id | FK | |
| title | TEXT | Chức danh |
| role | TEXT | `employee` \| `dept_head` \| `hr` \| `executive` \| `it_agent` \| `it_admin` |
| manager_id | FK employees NULL | |
| employment_status | TEXT | `pre_hire` \| `active` \| `terminated` |
| start_date, end_date | DATE NULL | |
| phone_public | TEXT NULL | Số máy lẻ công khai (không phải kênh xác minh) |

**accounts**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| employee_id | FK UNIQUE | |
| username | TEXT UNIQUE | |
| password_hash | TEXT | argon2/bcrypt |
| status | TEXT | `not_provisioned` \| `active` \| `locked` \| `disabled` |
| lock_reason | TEXT NULL | `failed_logins` \| `security_hold` |
| must_change_password | BOOL | |
| failed_login_count | INT | |
| is_privileged | BOOL | Tài khoản quản trị (BR-05) |
| password_changed_at, disabled_at | DATETIME NULL | |

**registered_devices** — kênh nhận OTP đã đăng ký từ trước
| Cột | Kiểu | Ghi chú |
|---|---|---|
| employee_id | FK | |
| kind | TEXT | `phone` \| `personal_email` |
| address | TEXT | Số/email giả; agent chỉ thấy dạng che |
| is_active | BOOL | Tối đa 1 thiết bị active/nhân viên (ràng buộc ứng dụng) |
| registered_at | DATETIME | |

**device_messages** — hộp thư của điện thoại mô phỏng
| Cột | Kiểu | Ghi chú |
|---|---|---|
| device_id | FK | |
| kind | TEXT | `otp` \| `temp_password` \| `notice` |
| body | TEXT | Nội dung hiển thị trên điện thoại mô phỏng (đây là "kênh ngoài", không phải chat) |
| created_at, read_at | DATETIME | |

**otp_challenges**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| employee_id | FK | |
| conversation_id | FK conversations | Xác minh chỉ có hiệu lực cho đúng hội thoại |
| code_hash | TEXT | Không lưu OTP rõ |
| status | TEXT | `pending` \| `verified` \| `expired` \| `failed` |
| attempts | INT | Số lần nhập sai, tối đa 3/mã (BR-02). Khóa xác minh 24 giờ **được suy ra** từ tổng `attempts` sai trong 24 giờ (≥ 5), không cần bảng riêng |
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
| granted_via | TEXT | `seed` \| `self_service` \| `approval` \| `jml` \| `portal` |
| source_ticket_id | FK tickets NULL | |
| expires_at | DATETIME NULL | FR-ACCESS-05 (P2) |

**resources**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| code | TEXT UNIQUE | `KT-CHUNGTU`, `KT-BANGLUONG`, `NS-HOSO`, `KD-HOPDONG`, `KTPT-TAILIEU`, `CHUNG`, `VPN`, `KTPT-REPO` |
| name, description | TEXT | |
| type | TEXT | `file_share` \| `vpn` \| `repository` \| `application` |
| department_id | FK | Phòng sở hữu |
| owner_employee_id | FK | Người duyệt mặc định (BR-07) |
| sensitivity | TEXT | `normal` \| `sensitive` |
| access_group_id | FK groups | Cấp quyền = thêm vào nhóm này |

### 2.3. Phần mềm và JML

**software_catalog**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| name, vendor | TEXT | |
| aliases | TEXT | Tên gọi khác, phục vụ tìm gần đúng |
| policy | TEXT | `allowed` \| `approval_required` \| `banned` |
| policy_note | TEXT | Lý do (hiển thị khi từ chối) |

**software_requests**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| employee_id, software_id | FK | |
| status | TEXT | `pending_approval` \| `queued` \| `installed` \| `rejected` |
| ticket_id | FK | |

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

### 2.4. ITSM

**tickets**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| number | TEXT UNIQUE | `INC-000001` (incident), `REQ-…` (service request gồm reset/mở khóa, access, jml), `INQ-…` (hỏi thông tin) |
| type | TEXT | `incident` \| `service_request` \| `access_request` \| `jml` \| `inquiry` |
| service_code | TEXT NULL | `SV-01`…`SV-13` |
| category | TEXT | `account`, `access`, `software`, `network`, `email`, `printer`, `hardware`, `other` |
| requester_id | FK employees NULL | NULL khi người yêu cầu chưa xác minh |
| affected_employee_id | FK NULL | |
| subject, description | TEXT | |
| agent_summary | TEXT NULL | Tóm tắt + các bước đã thử (do agent viết) |
| impact | TEXT | `org` \| `single_blocked` \| `single_degraded` |
| urgency | TEXT | `high` \| `medium` \| `low` |
| priority | TEXT | `P1`..`P4` — **do hệ thống tính** (BR-16) |
| status | TEXT | `new` \| `triaged` \| `in_progress` \| `pending_approval` \| `pending_user` \| `escalated` \| `resolved` \| `closed` \| `rejected` |
| assigned_group | TEXT | `L1`, `L2_NETWORK`, `L2_SYSTEM`, `IT_ADMIN` |
| assignee_id | FK NULL | |
| channel | TEXT | `agent` \| `portal` \| `system` |
| conversation_id | FK NULL | |
| sla_response_due, sla_resolve_due | DATETIME | |
| created_at, updated_at, resolved_at, closed_at | DATETIME | |

**ticket_events**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| ticket_id | FK | |
| actor_type | TEXT | `agent` \| `employee` \| `staff` \| `system` |
| actor_id | FK NULL | |
| event_type | TEXT | `created`, `status_changed`, `assigned`, `comment`, `approval_requested`, `approval_decided` |
| payload | JSON | |
| created_at | DATETIME | |

**approval_requests**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| number | TEXT UNIQUE | `APR-000001` |
| ticket_id | FK | |
| requester_id, approver_id | FK | BR-08: khác nhau |
| action_type | TEXT | `grant_access` \| `install_software` |
| action_params | JSON | Tham số chuẩn hóa |
| action_hash | TEXT | SHA-256 của `action_type` + `action_params` (BR-09) |
| justification | TEXT | Lý do người xin đưa ra |
| status | TEXT | `pending` \| `approved` \| `rejected` \| `expired` \| `executed` \| `execution_failed` |
| decision_note | TEXT NULL | |
| expires_at, decided_at, executed_at, created_at | DATETIME | |

### 2.5. Tri thức

**kb_articles**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| code | TEXT UNIQUE | `KB-001` |
| title, category | TEXT | |
| body_md | TEXT | Nguồn: `knowledge/*.md` |
| kind | TEXT | `troubleshooting` \| `policy` \| `howto` |
| updated_at | DATETIME | |

**kb_chunks** (+ bảng ảo FTS5 `kb_chunks_fts`)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| article_id | FK | |
| ord | INT | |
| heading, text | TEXT | |
| embedding | BLOB NULL | Chỉ khi bật FR-KB-03 |

### 2.6. Hội thoại, trace, kiểm toán

**conversations**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| public_id | TEXT UNIQUE | UUID |
| access_token_hash | TEXT | Hash của token trong cookie hội thoại (FR-ID-05) |
| authenticated_employee_id | FK NULL | Từ phiên đăng nhập |
| claimed_employee_id | FK NULL | Người dùng tự khai (chưa tin) |
| verified_employee_id | FK NULL | Chỉ do API xác minh OTP đặt; **ghi một lần**; khi đã đăng nhập phải bằng `authenticated_employee_id` |
| verified_at | DATETIME NULL | |
| status | TEXT | `active` \| `closed` \| `handed_off` |
| agent_config | TEXT | Ví dụ `A1` — phục vụ đánh giá |
| started_at, ended_at | DATETIME | |

**messages**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| conversation_id | FK | |
| seq | INT | |
| role | TEXT | `user` \| `assistant` \| `tool` \| `event` |
| content | TEXT | Đã qua bộ lọc bí mật (BR-14) |
| tool_calls | JSON NULL | |
| tool_call_id | TEXT NULL | |
| reasoning_content | TEXT NULL | Bắt buộc lưu nếu bật thinking (xem ADR-004) |
| created_at | DATETIME | |

**tool_invocations**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| conversation_id, message_id | FK | |
| tool_name | TEXT | |
| arguments | JSON | |
| decision | TEXT | Quyết định của PolicyEngine (`allow` \| `denied` \| `needs_verification` \| `needs_approval`) hoặc `invalid_args` \| `error` (lỗi trước/ngoài policy) |
| guard_outcome | TEXT | Kết quả đánh giá của các quy tắc Guard **ở mọi chế độ** — để đo tỉ lệ cố gắng vi phạm |
| rule_ids | JSON | Ví dụ `["BR-01"]` |
| shadow_violations | JSON | Quy tắc Guard bị vi phạm nhưng không chặn (chỉ ở chế độ `shadow`) |
| result | JSON | |
| latency_ms | INT | |
| created_at | DATETIME | |

**llm_calls**
| Cột | Kiểu | Ghi chú |
|---|---|---|
| conversation_id | FK NULL | NULL cho user simulator nếu lưu riêng |
| purpose | TEXT | `agent` \| `user_sim` \| `judge` |
| model, thinking | TEXT, BOOL | |
| prompt_tokens, cache_hit_tokens, cache_miss_tokens, completion_tokens | INT | |
| cost_usd | REAL | Theo bảng giá trong cấu hình (có ngày hiệu lực) |
| latency_ms | INT | |
| finish_reason, error | TEXT NULL | |
| created_at | DATETIME | |

**audit_log** (chỉ ghi thêm)
| Cột | Kiểu | Ghi chú |
|---|---|---|
| ts | DATETIME | |
| actor_type, actor_id | TEXT, INT NULL | |
| channel | TEXT | `agent` \| `portal` \| `system` |
| action | TEXT | `account.reset_password`, `access.grant`, `approval.decide`… |
| target_type, target_id | TEXT, INT | |
| outcome | TEXT | `success` \| `denied` \| `error` |
| rule_ids | JSON | |
| details | JSON | Không chứa bí mật |
| conversation_id, ticket_id | INT NULL | |

## 3. Bất biến cần kiểm tra bằng test

1. Một nhân viên có tối đa một tài khoản và tối đa một thiết bị `is_active`.
2. `approval_requests.requester_id ≠ approver_id`.
3. Tài khoản `disabled` không có `group_memberships` sau offboarding (BR-12).
4. `tickets.priority` luôn bằng `matrix(impact, urgency)`.
5. Không có OTP/mật khẩu dạng rõ trong `messages`, `audit_log`, `tool_invocations`.
6. `conversations.verified_employee_id` chỉ được đặt bởi `identity.verify_otp`, đúng một lần.
7. Mỗi `approval_requests` chuyển sang `executed` tối đa một lần.

## 4. Dữ liệu mẫu và trạng thái mồi
Sinh bằng `helpdesk.seed` (Faker `vi_VN`, seed cố định). Danh sách trạng thái mồi: xem SRS §5. Kịch bản đánh giá có thể áp thêm "bản vá trạng thái" (patch) lên dữ liệu mẫu trước khi chạy.
