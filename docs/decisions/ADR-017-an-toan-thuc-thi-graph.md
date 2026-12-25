# ADR-017: An toàn thực thi của graph agent (sau rà soát đối kháng v0.4)

## Status
Accepted (chủ dự án xác nhận 2026-12-23) — bổ sung cho ADR-005, ADR-006, ADR-015, ADR-016; không thay thế quyết định nào, sửa **cách thực hiện**.

Phạm vi đã cài đặt: mục 10 có đủ trần theo lượt, trần theo **hội thoại** (`LLM_CONVERSATION_TOKEN_BUDGET`, mặc định 600.000 token vào, kiểm trước khi bắt đầu lượt, làm ngày 2026-12-24), trần USD theo ngày và giới hạn số lượt của hội thoại ẩn danh.

## Date
2026-12-07

## Context
Rà soát đối kháng bản v0.4 (ba reviewer độc lập) chỉ ra các chỗ thiết kế v0.4 khẳng định "an toàn do cấu trúc" nhưng không đúng:
1. Giới hạn OTP tính theo **nhân viên bị khai** → người lạ nhập sai 5 lần qua 2 hội thoại là khóa được xác minh của chủ thật 24 giờ; ba mã/ngày cũng bị đốt hết.
2. Idempotency chỉ theo `tool_call_id` (do LLM sinh): chạy lại node `agent` (crash, retry) ra id mới → tool ghi chạy lần hai; trace và thay đổi nghiệp vụ không cùng transaction; UNIQUE toàn cục có thể trả kết quả của hội thoại khác.
3. Tin nhắn assistant có `tool_calls` mà thiếu `ToolMessage` (vượt ngân sách, dừng giữa lô để chờ OTP, vượt `recursion_limit`) → API Chat Completions từ chối mọi lượt sau.
4. `pg_advisory_xact_lock` nhả ngay khi transaction đầu tiên commit → không khóa được cả lượt graph; hạn mức theo nhân viên có TOCTOU qua nhiều hội thoại song song.
5. Tin nhắn người dùng đi vào input của graph trước khi node `prepare` lọc bí mật → OTP có thể nằm trong checkpoint (hành vi lưu input của LangGraph chưa tự kiểm, nhưng không nên phụ thuộc vào nó).
6. Tool chỉ đọc không bị giới hạn theo trạng thái danh tính → người chưa đăng nhập tra được danh bạ, tài nguyên nhạy cảm (do thám cho social engineering).
7. Văn bản do LLM viết (`agent_summary`, `justification`, mô tả ticket) được người thật đọc như sự thật → kênh social engineering nhắm vào kỹ thuật viên và người duyệt.
8. RLS không bao tầng BM25 vì chỉ mục BM25 dựng sẵn cho mọi người; IDF tính trên toàn kho để lộ thống kê tài liệu restricted.
9. Thông báo phê duyệt bằng cách chèn message vào state của thread đang dừng: có thể bị giả mạo bằng chuỗi đánh dấu trong tài liệu/ticket, và `update_state` có thể phá interrupt đang chờ.
10. Ngân sách chỉ đếm bước của agent chính; lời gọi LLM trong `doc_qa` và hội thoại ẩn danh không có trần chi phí.
11. Trace lưu nguyên văn đoạn tài liệu restricted, cổng IT xem được → đi vòng qua BR-19. `POLICY_MODE=shadow` là cấu hình toàn cục, để nhầm khi demo là mất an toàn.

Yêu cầu của chủ dự án: **giữ đủ tính năng** (RLS, `Send`, thông báo phê duyệt vào hội thoại, streaming), sửa cho đúng thay vì cắt.

## Decision
1. **Hạn mức xác minh theo nguồn** (BR-02 sửa): đếm số mã đã phát và số lần sai theo **nguồn** = (cookie hội thoại, IP rút gọn); khi nguồn vượt ngưỡng thì **chặn nguồn**, không khóa chủ tài khoản. Hạn mức theo nhân viên (3 mã/24h) giữ để chống OTP bombing nhưng **không tạo khóa**; chỉ khi chính chủ đã đăng nhập (step-up) nhập sai mới tính vào khóa của nhân viên. Mã nhân viên không tồn tại cũng tiêu hạn mức nguồn (phản hồi đồng nhất thật sự). Khóa đăng nhập sau 5 lần sai mật khẩu **tự mở sau 15 phút** (qua `Clock`), quản trị vẫn mở tay được.
2. **Idempotency hai lớp**:
   - Lớp kỹ thuật: khóa `(conversation_id, tool_call_id)`; gateway **INSERT dòng `tool_invocations` trạng thái `started` trước**, rồi service chạy **trong cùng transaction** và cập nhật dòng đó thành `done` + kết quả trước khi commit. Gặp dòng `done` → trả kết quả đã lưu; gặp `started` của transaction đã chết → không thể có (rollback cùng nhau). Riêng thao tác ra hệ thống ngoài ([ADR-021](ADR-021-keycloak-va-thuc-thi-hai-buoc.md)): transaction đầu commit dòng ở trạng thái `waiting` cùng thao tác chờ, kết quả cuối ghi ở transaction sau; gặp `waiting` → trả lại câu trả lời "chưa hoàn tất" đã lưu, không tạo thao tác mới.
   - Lớp nghiệp vụ (chống chạy lại node `agent` sinh id mới): mỗi tool ghi có **khóa tự nhiên** — `reset_password`/`unlock_account`: một lần cho mỗi `(conversation_id, verified_employee_id)`; `request_access`/`request_catalog_item`: `action_hash` gồm người thụ hưởng (đã có UNIQUE một phần); `create_ticket`/`escalate_to_human`: tối đa một ticket đang mở mỗi `(conversation_id, intake_key)` (`intake_key` = `service_code` của ticket mở qua đường chống trùng); `record_self_resolved_incident` (bổ sung 2026-12-22): một lần mỗi `(conversation_id, category, subcategory)`. Trùng → trả kết quả cũ kèm `status=already_done`.
3. **Bất biến tool call khép kín**: mọi message assistant có `tool_calls` phải có đủ `ToolMessage` trước khi gọi LLM lần sau. Gateway tạo `{"status":"skipped","reason":"budget"|"awaiting_verification"}` cho call bị bỏ qua; khi một call cần chờ OTP, gateway vẫn trả lời đủ các call còn lại trong lô (đánh dấu `skipped`) rồi mới sang `await_otp`. `GraphRecursionError` và lỗi không phục hồi được bắt ở tầng API: đóng lượt bằng cách ghi state bổ sung `ToolMessage` thiếu + câu xin lỗi, tạo ticket chuyển người (idempotent theo khóa tự nhiên).
4. **Khóa theo hội thoại suốt lượt**: `pg_advisory_lock(ns_conversation, conversation_id)` mức **session** trên một kết nối riêng, giữ từ đầu đến hết lượt graph (kể cả resume), nhả trong `finally`. Hạn mức theo nhân viên dùng `pg_advisory_xact_lock(ns_employee_quota, employee_id)` **bên trong** transaction của service. Hai namespace cố định trong code.
5. **Lọc bí mật ở tầng API, trước `graph.invoke`**: tin nhắn người dùng được lọc (OTP/mật khẩu tạm đang hiệu lực của hội thoại, so khớp HMAC; cộng heuristic "mật khẩu là …/password:" để che và nhắc người dùng) **trước khi** trở thành input của graph. `prepare` chỉ kiểm lại (phòng thủ nhiều lớp). Test bắt buộc: sau một hội thoại có gõ OTP vào chat, quét bảng checkpoint không thấy chuỗi OTP.
6. **Quyền theo trạng thái danh tính cho mọi tool** (cả tool đọc): mỗi tool khai báo `required_identity` ∈ {`anonymous`, `verified`, `authenticated`}; gateway ép trước khi gọi handler. Ẩn danh chỉ được `consult_documents` (phạm vi `public`), `start_identity_verification`, `get_verification_status`, `create_ticket`, `record_self_resolved_incident`, `escalate_to_human`. Đã xác minh OTP (chưa đăng nhập) được thêm tool tài khoản SV-01/02. Giới hạn số tool call mỗi bước LLM (tối đa 4).
7. **Nội dung AI viết luôn bị gắn nhãn khi người thật đọc**: ticket có cột `requester_verification` (`none` \| `claimed` \| `otp` \| `session`) **do server ghi**; cổng IT và trang duyệt hiển thị cột này tách khỏi văn bản AI, kèm nhãn "AI tóm tắt — chưa kiểm chứng" và nguyên văn lời người dùng. Prompt tóm tắt bắt buộc viết "người dùng tự khai là …" cho mọi thông tin danh tính chưa xác minh. Ticket ẩn danh: tối đa 3 mỗi nguồn mỗi 24 giờ.
8. **BM25 theo phạm vi của từng truy vấn, RLS bao mọi đường**: tập đoạn ứng viên luôn lấy bằng **SQL chạy dưới RLS** với `document_id = ANY(allowed_ids)`; BM25 tính trên đúng tập đó (IDF, độ dài trung bình chỉ trên tập được phép). Bộ nhớ đệm chỉ giữ **tần suất từ của từng đoạn** (không mang quyết định truy cập). Nhờ vậy RLS là lớp thứ hai thật sự cho cả BM25, pgvector và `expand`; bất biến 12 kiểm bằng test so sánh hai lớp.
9. **Thông báo phê duyệt qua outbox, không sửa state thread đang chạy**: khi phê duyệt đổi trạng thái, service ghi một dòng `conversation_events` (cùng transaction với thay đổi phê duyệt). Ở lượt kế tiếp, node `prepare` đọc các sự kiện chưa báo và chèn một message có cấu trúc (vai `system`, hoặc `user` với khối sự kiện nếu DeepSeek không nhận `system` giữa hội thoại) rồi đánh dấu đã báo. Chuỗi đánh dấu `<<SỰ_KIỆN_HỆ_THỐNG` và `<<DỮ_LIỆU` bị loại khỏi **mọi** nguồn không tin cậy (tin người dùng, tài liệu, ticket, kết quả tool). Tính năng "agent báo kết quả phê duyệt" giữ nguyên.
10. **Ngân sách chi phí thống nhất**: mọi lời gọi LLM (agent chính và mọi node `doc_qa`) đếm vào ngân sách token theo lượt (mặc định 100k token vào; 60k trước 2026-12-25, chỉ đủ khoảng 5 trong 8 bước, xem HO-046) và theo hội thoại; trần chi phí ngày `LLM_DAILY_BUDGET_USD` trong cấu hình; hội thoại ẩn danh: tối đa 20 lượt mỗi hội thoại, 5 hội thoại mỗi nguồn mỗi giờ. `recursion_limit` đặt tường minh (graph chính 40, `doc_qa` 25).
11. **Trace không chứa nội dung tài liệu**: `tool_invocations.result` của `consult_documents` lưu mã đoạn, điểm, bản nháp; nội dung đoạn hiển thị lại trên cổng IT **qua `allowed_document_ids` của người xem**. `POLICY_MODE` khác `enforce` chỉ được nhận khi database có tên `run_*` hoặc biến `EVAL_RUN_ID` có mặt; ứng dụng từ chối khởi động nếu sai; mọi dòng `audit_log` ghi `policy_mode`.
12. **Streaming**: chỉ stream **sự kiện tiến trình** (đang tra tài liệu, đang gọi tool, yêu cầu nhập OTP) qua `get_stream_writer()`; câu trả lời cuối gửi nguyên khối sau `finalize` (đã qua BR-20 và bộ lọc đầu ra). Hiển thị kiểu "đang gõ" phía client. Kênh SSE gắn với hội thoại (`GET /conversations/{id}/events`), độc lập với request gây ra lượt chạy (cần cho lượt resume sau OTP).
13. **`Send` trong `doc_qa` giữ (P1) với ràng buộc**: mỗi nhánh mở Session CSDL riêng; kết quả gom bằng reducer rồi **sắp xếp theo (ý, mã đoạn)** để trace tất định; kênh kết quả được xóa đầu mỗi vòng `rewrite → retrieve`.

## Alternatives Considered
### Cắt RLS, `Send`, thông báo phê duyệt (đề xuất của rà soát)
- Pros: bớt 1–2 ngày công, ít cơ chế trùng lặp.
- Cons: chủ dự án muốn giữ tính năng; các lỗi chính nằm ở cách làm chứ không ở bản thân tính năng.
- Rejected.
### Khóa xác minh theo nhân viên như cũ, chấp nhận DoS
- Cons: trái với chính mục tiêu chống social engineering của đề tài; hội đồng dễ chỉ ra.
- Rejected.
### Stream token câu trả lời cuối rồi "rút lại" khi `finalize` sửa
- Cons: người dùng đã đọc nội dung sai/bí mật trước khi rút; phức tạp phía client.
- Rejected.

## Consequences
- ERD thêm: `conversation_events`, `verification_sources` (hoặc cột nguồn trong `otp_challenges`), `tickets.requester_verification`, `tool_invocations.state` + UNIQUE (`conversation_id`, `tool_call_id`), `audit_log.policy_mode`.
- Bất biến mới có test: tool call khép kín; checkpoint không chứa OTP; kết quả BR-19 qua lớp ứng dụng = qua RLS cho cả BM25.
- Thêm việc ước tính ~1,5 ngày công, phần lớn là test; bù bằng cách làm song song nội dung (ROADMAP v0.5), không cắt tính năng.
- Các nhận định về LangGraph (input lưu vào checkpoint, subgraph trong node, `recursion_limit` của subgraph, `get_stream_writer`) vẫn là **chưa kiểm chứng** — kiểm trong spike ngày 2; nếu khác, sửa ADR này.

## Kết quả spike (2026-12-13)
Bằng chứng: `scripts/spikes/langgraph_pg_spike.py`.
- **Mục 5 xác nhận**: input của graph nằm trong checkpoint kể cả khi node đầu lỗi hoặc thay nội dung. Lọc bí mật phải xảy ra trước `graph.invoke`.
- **Mục 3**: LangGraph không kiểm tra tool call thiếu kết quả; bất biến này hoàn toàn do mã dự án giữ. Đóng lượt sau `GraphRecursionError` bằng `update_state(cfg, {...}, as_node="finalize")`; thiếu `as_node` thì thread vẫn dở dang.
- **Mục 10**: giới hạn của graph chính và `doc_qa` đếm riêng, nhưng graph con **thừa hưởng** giới hạn của graph cha nếu không truyền `recursion_limit` tường minh.
- **Mục 11**: cần thêm `compile(checkpointer=False)` cho `doc_qa` (ADR-016). Câu trả lời nháp trả về cho agent vẫn nằm trong checkpoint của hội thoại vì nó là nội dung hội thoại.
- **Mục 12**: sự kiện phát từ trong `doc_qa` chỉ tới được luồng ngoài khi gọi `stream(..., stream_mode=["custom","updates"], subgraphs=True)`; mỗi phần tử là `(namespace, mode, data)`.
- **Mục 13**: xóa kênh kết quả giữa hai vòng bằng `Overwrite(value=[])`.

## Làm rõ khi cài đặt (2026-12-13)
- `otp_challenges.employee_id` cho phép NULL = thử thách **giả** cho mã nhân viên không tồn tại hoặc không có thiết bị. Nhờ vậy hạn mức nguồn vẫn bị tiêu và phản hồi đồng nhất (mục 1).
- `natural_key` chỉ được ghi khi thao tác **có hiệu lực** (`allow`/`needs_approval`). Lần bị từ chối không chiếm khóa, nếu không người dùng xác minh OTP xong sẽ không làm lại được.
