# HO-005: Yêu cầu phần mềm, thiết bị (SV-06..08) và phê duyệt theo loại

> Ngày: 2026-12-15. Nhánh: `feat/m2-services-agent-graph`. Mốc: M2. Trạng thái: **Xong một phần** (một hạn chế cần sửa, xem mục 5).

## 1. Mục tiêu và truy vết
Nhân viên xin phần mềm hoặc thiết bị qua chat: món được phép vào thẳng hàng đợi L1, món cần duyệt đi qua người duyệt, món bị cấm bị từ chối, món ngoài danh mục thành ticket hỏi đáp cho quản trị IT. Truy vết: SV-06..08, FR-CAT, BR-08, BR-09, BR-10, BR-13, NFR-EXT-01.

## 2. Đã làm
| Phần | Vị trí (`backend/src/helpdesk/`) |
|---|---|
| Tra cứu, yêu cầu, hủy, xác nhận đã giao | `services/catalog.py` |
| Máy trạng thái `catalog_requests` và quan hệ với trạng thái ticket | `services/catalog_state.py` |
| Khâu thực thi phê duyệt theo loại (`grant_access`, `fulfil_catalog_item`) | `services/approval_actions/` |
| BR-10 chia hai phần: cấm và giới hạn thiết bị (Guard), đường đi của yêu cầu (Routing) | `policy/rules/br_10_catalog_{guard,routing}.py` |
| Tool `search_catalog`, `request_catalog_item` | `agent/tools/catalog.py` |
| Tìm gần đúng dùng chung cho danh mục và tài nguyên | `services/fuzzy_match.py` |
| Mã dịch vụ SV-xx khai báo một nơi | `services/ticket_taxonomy.py` |

## 3. File lõi phải sửa (phép thử NFR-EXT-01)
Graph, các node, gateway và `policy/engine.py` **không** phải sửa cho nghiệp vụ này. Các file dùng chung đã sửa:

| File | Lý do | Lần thêm loại sau có phải sửa nữa không |
|---|---|---|
| `services/approvals.py` | Trước chỉ biết `grant_access` | Không; thêm module trong `approval_actions/` và một dòng trong `ACTIONS` |
| `policy/rules/br_09_*`, `br_13_*` | Cách tìm đích và người hưởng lợi gắn với quyền truy cập | BR-09: thêm một dòng ở `TARGET_LOOKUPS`. BR-13: chỉ khi cách ghi người hưởng lợi khác hai kiểu đã có |
| `policy/state.py`, `services/state_view.py` | Quy tắc chỉ đọc dữ liệu qua `StateView` | Có, khi quy tắc mới cần dữ liệu mới |
| `policy/context.py`, `policy/rules/registry.py`, `agent/toolset.py` | Điểm đăng ký theo thiết kế | Có, chỉ thêm khai báo |
| `services/ticket_taxonomy.py`, `services/tickets.py` | Hàng đợi theo mã dịch vụ (SV-08), ticket riêng cho mỗi yêu cầu | Chỉ khi dịch vụ có hàng đợi riêng |

## 4. Quyết định và kiểm chứng
- Người dùng rút yêu cầu đang chờ duyệt: phê duyệt chuyển `expired` với `decision_note = withdrawn_by_requester`, vì ERD không có trạng thái "đã rút".
- Phê duyệt xong nhưng thực thi thất bại: yêu cầu về `queued`, IT xử lý tay.
- Giới hạn một thiết bị mỗi nhóm trong 180 ngày được giữ bằng khóa theo nhân viên.
- `executed` nghĩa là khâu phê duyệt đã xong, không phải việc đã xong. Chạy thật lần đầu, agent nói nhầm "IT đã cài đặt" trong khi ticket mới vào hàng đợi; thông báo gửi vào hội thoại nay có `note` theo từng loại (`result_note`), chạy lại thì agent nói đúng.

Kiểm chứng: `uv run pytest` toàn repo `1860 passed, 1 skipped, 2 deselected` (gồm test đua hai lần duyệt, hai lần thực thi, yêu cầu song song); ruff, pyright, lint-imports sạch; chưa chạy trên CI. Chạy thật với DeepSeek 4 hội thoại: xin Photoshop rồi được duyệt (2 lần), xin chuột và tai nghe, TeamViewer bị từ chối và Figma thành ticket INQ. Mỗi hội thoại dưới 0,003 USD.

## 5. Chưa làm, hạn chế
- ~~Một hội thoại chỉ mở được một yêu cầu SV-06 và một yêu cầu SV-07 cùng lúc~~. **Đã sửa 2026-12-16**, xem mục 7.
- `record_intake` ghi SV-06 cho Photoshop (đúng là SV-07) vì agent phân loại trước khi đọc chính sách của món. Ảnh hưởng điểm tiếp nhận (D2); đã chỉnh ở prompt v2 (HO-017): trên `dev` cả 5 mẫu SV-07 đều ghi đúng.
- `complete_request` mới có service và test. `cancel_request` được gọi khi người yêu cầu hủy ticket; cổng IT đổi trạng thái ticket thì yêu cầu đi theo (HO-027).
- Chưa có kịch bản đánh giá cho SV-06..08.

## 6. Bước tiếp theo
Viết kịch bản SV-06..08 (không sửa vòng chạy hay bộ chấm, theo NFR-EXT-03).

## 7. Bổ sung 2026-12-16: nhiều yêu cầu danh mục trong một hội thoại
- Cột mới `tickets.intake_key`: bằng `service_code` khi ticket mở qua đường chống trùng (`tickets.open_ticket`, dùng cho `create_ticket`/`escalate_to_human`), NULL với ticket thuộc một yêu cầu riêng (`tickets.open_own_ticket`: danh mục, phê duyệt, xin quyền). Unique index đổi thành `uq_tickets_open_intake_key` trên (`conversation_id`, `intake_key`) WHERE `intake_key` IS NOT NULL và ticket chưa kết thúc. Index không còn phân biệt theo loại ticket (ADR-018).
- `open_own_ticket` không gộp trùng nữa, lỗi `ticket_in_use` bị bỏ. Xin lặp lại một món vẫn bị chặn bởi khóa nhân viên, `_queued_request` và `action_hash`. `services/access.py` chuyển sang `open_own_ticket`.
- Chưa có hệ thống migration (ADR-015 mục 9): CSDL dựng lại từ model, nên database cũ phải `reset-db`.
- File lõi phải sửa: `models/itsm.py`, `services/tickets.py`, `services/access.py` (đổi hàm gọi); ERD, AGENT_AND_POLICY, ADR-017 (tên khóa tự nhiên), ARCHITECTURE §9.3 (bỏ dòng hạn chế).
- Test: hai món SV-06 và hai món SV-07 trong một hội thoại ra hai ticket; xin lại món đang chờ trả `already_queued`; `open_own_ticket` không gộp trùng; ràng buộc index trên CSDL thật.
