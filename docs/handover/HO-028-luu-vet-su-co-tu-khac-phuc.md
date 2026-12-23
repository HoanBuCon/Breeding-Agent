# HO-028 — Agent lưu vết sự cố người dùng tự khắc phục

> Ngày: 2026-12-22 · PR #30 · Mốc ROADMAP: M6 · Trạng thái: **Xong**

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
- LLM thật (2026-12-22, `dev`): SV12-a-03 đạt 6/6 lượt; tool không bị gọi ở kịch bản D1 hay mẫu D2 nào khác. So với v3 (đổi cả prompt và chế độ truy xuất): D2 đúng mọi trường 60/75 và 57/75 (p = 0,55); D1 trên 22 kịch bản chung 60/66 và 59/66. Chưa kết luận được là khác nhau.
- **Chưa kiểm chứng:** người dùng trả lời lấp lửng hoặc mới hết lỗi một phần; tập test không có kịch bản cho FR-TKT-06; chưa xem trên trình duyệt (không đổi frontend).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Không có ràng buộc ở code bảo đảm người dùng đã xác nhận; điều kiện này nằm ở prompt và mô tả tool.
- Bản ghi tính vào hạn mức 3 ticket mỗi giờ của người ẩn danh.

## 6. Điểm cần chú ý cho người làm tiếp
- Kết quả tập test với prompt v4: `docs/testing/EVALUATION_RESULTS.md`.

## 7. Bước tiếp theo đề xuất
- Thêm kịch bản người dùng xác nhận không rõ ràng.
