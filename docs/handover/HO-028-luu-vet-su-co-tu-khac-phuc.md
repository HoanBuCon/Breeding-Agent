# HO-028 — Agent lưu vết sự cố người dùng tự khắc phục

> Ngày: 2026-12-22 · PR: `feat/self-resolved-incident` · Mốc ROADMAP: M6 · Trạng thái: **Xong một phần** (chưa chạy với LLM thật)

## 1. Mục tiêu và truy vết
- Khi người dùng làm theo hướng dẫn và xác nhận đã hết lỗi, agent tạo một ticket incident SV-12 ở `resolved` để lưu vết.
- Truy vết: SV-12, FR-TKT-06 (P0), tool `record_self_resolved_incident`, bảng `tickets`, `ticket_events`.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Service | `services/tickets.py` | `record_self_resolved_incident` dùng chung thân hàm với `create_ticket` (`_file_ticket`): cùng policy, hạn mức ẩn danh, audit `ticket.create` |
| Tool | `agent/tools/tickets.py` | `steps_done` bắt buộc; khóa tự nhiên (hội thoại, danh mục, danh mục con) |
| Prompt | `agent/prompts/system.v4.md` | Khác v3 đúng một dòng (bước 4); mặc định v4 |
| Kịch bản | `eval/scenarios/dev/SV12-a-03.yaml` | Chờ chủ dự án duyệt |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Tool riêng thay vì cờ trên `create_ticket`: đặt nhầm cờ sẽ giấu một sự cố thật khỏi IT. `create_ticket` không đổi.
- Chỉ mục duy nhất trên ticket đang mở không bao gồm `resolved`, nên chống ghi trùng bằng khóa tự nhiên ở gateway. Cùng danh mục con trong cùng hội thoại chỉ ghi một lần.
- Từ chối khi hội thoại còn ticket SV-12 chưa kết thúc (kể cả ticket đã được mở lại), nêu số ticket. Ticket dịch vụ khác và ticket chuyển người không có `service_code` không chặn.
- Bản ghi vẫn hiện trong hàng đợi IT (trạng thái Đã giải quyết), như ticket đặt lại mật khẩu: ghi quá sớm thì IT còn thấy.
- Đã sửa AGENT_AND_POLICY, WORKFLOWS, USER_GUIDE.

## 4. Cách chạy và kiểm chứng
```
uv run pytest tests/integration/services/test_self_resolved_incident.py tests/integration/gateway/test_gateway_ticket_tools.py tests/integration/graph/test_graph_self_resolved.py -q
```
- Kết quả cả bộ backend (trước khi review bỏ phần ẩn bản ghi khỏi hàng đợi): 576 + 361 + 2364 = 3301 passed, 5 skipped (ba nhóm chạy song song); ruff, pyright, lint-imports sạch; `api:sync` không làm đổi `openapi.json`, `schema.d.ts`.
- Thử làm sai từng quy tắc: 11 lần (trạng thái, service_code, từ chối, hạn mức, hai kiểu khóa tự nhiên, `steps_done`, tóm tắt, đăng ký tool, hai cho prompt), lần nào test cũng đỏ.
- **Chưa kiểm chứng:** chưa gọi LLM thật (chưa biết model có chọn đúng tool, có gọi quá sớm hay không); kịch bản SV12-a-03 chưa chạy; chưa xem trên trình duyệt (không đổi frontend).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Không có ràng buộc ở code bảo đảm người dùng đã xác nhận; điều kiện này nằm ở prompt và mô tả tool.
- Bản ghi tính vào hạn mức 3 ticket mỗi giờ của người ẩn danh.

## 6. Điểm cần chú ý cho người làm tiếp
- Số đo `dev` đã ghi là của prompt v3 trở về trước.

## 7. Bước tiếp theo đề xuất
- Chủ dự án duyệt SV12-a-03, chạy nó cùng D1/D2 `dev` với v4 trước lượt tập test.
