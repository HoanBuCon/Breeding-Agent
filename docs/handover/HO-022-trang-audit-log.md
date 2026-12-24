# HO-022 — Trang nhật ký kiểm toán trên cổng IT (FR-AUD-03)

> Ngày: 2026-12-21 · Nhánh `feat/audit-log-page` · Mốc ROADMAP: T5 (M5) · Trạng thái: **Xong** (phần bảng + lọc + xuất CSV; trace theo hội thoại UR-E2 là P2, chưa làm)

## 1. Mục tiêu và truy vết
Cổng IT có trang `/desk/audit` để quản trị IT đọc bảng `audit_log` (chỉ ghi thêm): mọi thay đổi dữ liệu và mọi lần bị từ chối, kể cả do agent thực hiện. Có lọc, sắp theo thời gian, phân trang và tải CSV.
- Truy vết: FR-AUD-03 (P1), FR-AUD-01, UR-E1, BR-15, NFR-SEC-03, ERD §2.6 (`audit_log`), UI_DESIGN §7.2.
- Không thuộc phạm vi: trace theo hội thoại (UR-E2, FR-AUD-03 phần P2).

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Service đọc | `backend/src/helpdesk/services/audit_viewer.py` | `list_entries`, `export_entries`, `AuditFilter`. Chỉ đọc; tự kiểm vai trò `it_admin` (`ForbiddenError("admin_only")`) |
| Dựng CSV | `backend/src/helpdesk/services/audit_csv.py` | Cột cố định `COLUMNS`, BOM UTF-8, chống CSV injection (`safe_cell`) |
| API | `backend/src/helpdesk/api/routers/audit.py`, `deps.py` (`Admin`), `schemas.py` (`AuditEntryOut`, `AuditPage`) | `GET /api/desk/audit`, `GET /api/desk/audit/export.csv` |
| Kiểu API cho web | `frontend/openapi.json`, `frontend/src/api/schema.d.ts` | Sinh bằng `npm run api:sync` |
| Trang | `frontend/src/features/audit/` (`AuditLogPage`, `AuditFilterBar`, `AuditTable`, `filters.ts`, `labels.ts`) | Bộ lọc nằm trong URL; dòng mở rộng hiện `details` dạng khóa/giá trị |
| Điều hướng, quyền | `App.tsx`, `components/Sidebar.tsx`, `features/auth/session.tsx` (`RequireItAdmin`), `lib/breadcrumb.ts` | Mục "Nhật ký kiểm toán" chỉ hiện với `it_admin` |
| Test | `backend/tests/integration/api/test_audit_log.py`, `frontend/src/test/audit.test.tsx` | Xem mục 4 |

Bộ lọc (query của `GET /desk/audit`, cùng bộ cho CSV): `from`, `to` (thời gian; không múi giờ thì hiểu là giờ Việt Nam; `from` gồm đầu mút, `to` loại đầu mút), `actor_type` (`agent|employee|system`), `actor` (mã nhân viên), `channel`, `action` (tiền tố mã hành động, vd `ticket.`), `outcome`, `rule_id`, `ticket` (số ticket), `conversation` (public id). Mã không tồn tại cho kết quả rỗng, không báo lỗi. `order` (`desc` mặc định, `asc`), `limit` 1–100 (mặc định 50), `offset` 0–10^6, theo `services/paging.py` như các danh sách khác. Thứ tự phụ theo `id` để các trang không chồng hay sót khi nhiều dòng cùng thời điểm.

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- **Ai được đọc: chỉ `it_admin`.** Nguồn: SRS §2.2, dòng `it_admin`: "xem audit/trace" (`it_agent` không có quyền này). FR-AUD-03 chỉ nói "Cổng IT"; chọn cách hiểu hẹp theo bảng vai trò. Chặn ở hai lớp: dependency `Admin` ở router và `_require_admin` trong service (kiểm riêng bằng test gọi thẳng service). `it_agent` nhận 403; người chưa đăng nhập 401. Nếu chủ dự án muốn cho cả `it_agent` đọc thì sửa SRS §2.2 trước rồi đổi hai chỗ này.
- Đọc nhật ký không tự ghi audit (BR-15 chỉ yêu cầu thay đổi dữ liệu và lần bị chặn). Việc xuất CSV có thể đáng ghi lại; chưa làm, xem mục 7.
- Không trả id nội bộ: dòng trả `actor_code`/`actor_name`, `target_ref` (số ticket, mã nhân viên, số phê duyệt, mã tài nguyên, mã hạng mục, public id hội thoại; `catalog_request` hiện số ticket của yêu cầu), `ticket_number`, `conversation_public_id`. `id` trong dòng là số thứ tự của chính bảng log. Khóa có đuôi `_id` trong `details` (vd `challenge_id`, `employee_id` do `identity` và `security_alerts` ghi) bị bỏ ở mọi cấp khi trả ra, vì id nội bộ vô nghĩa với người đọc.
- Tên và mã được tra bằng một câu lệnh cho mỗi loại đối tượng cả trang, nên số câu lệnh không tăng theo số dòng (có test).
- Xuất CSV: trần `MAX_EXPORT_ROWS = 10_000` (hằng ở `audit_viewer.py`; web ghi lại số này ở `EXPORT_ROW_CAP`, phải đổi cả hai nếu đổi trần). Vượt trần thì cắt và trả header `X-Export-Truncated: 1`. Ô bắt đầu bằng `=`, `+`, `-`, `@`, tab, CR được thêm dấu `'` phía trước. File có BOM UTF-8 để Excel đọc đúng tiếng Việt. Thời gian trong CSV và trong tên file là giờ Việt Nam.
- Giao diện: ngày lọc gửi dạng `yyyy-MM-ddT00:00:00` (giờ Việt Nam), "đến ngày" cộng một ngày để gồm trọn ngày cuối. Ô mã (nhân viên, quy tắc, ticket, hội thoại) áp dụng khi Enter hoặc rời ô, kiểm ký tự trước khi gửi (khớp `^[A-Za-z0-9._-]+$` của server). Giá trị sai trong URL tự gõ bị bỏ qua, không báo lỗi. Trên màn hình hẹp (<768 px) các ô lọc gói trong mục "Bộ lọc" thu gọn.
- `details` luôn hiển thị là văn bản (không `innerHTML`, không markdown).
- Lệch tài liệu: không có lệch cần sửa SRS/ERD. `docs/design/ARCHITECTURE.md` dòng 107 vẫn ghi "Chưa có: audit, directory, admin" cho cây thư mục; không sửa vì dòng đó nói về module ghi audit, không về trang xem (xem lại khi cập nhật ARCHITECTURE). Không sửa `docs/README.md` và `docs/handover/README.md` theo yêu cầu của người giao việc; cần thêm dòng HO-022 vào bảng ở README khi gộp.

## 4. Cách chạy và kiểm chứng
```
cd backend
HELPDESK_TEST_DB=helpdesk_test_audit PYTHONUTF8=1 uv run pytest tests/integration/api/test_audit_log.py -q
cd ../frontend
npx vitest run src/test/audit.test.tsx
```
- Kết quả thật: backend `pytest` toàn bộ `2833 passed, 5 skipped, 11 deselected` (riêng `test_audit_log.py`: 45 passed); `ruff format --check`, `ruff check`, `pyright` (0 lỗi), `lint-imports` (3 hợp đồng giữ) sạch. Frontend: `typecheck`, `lint` sạch, `vitest` 932 passed (47 file; riêng `audit.test.tsx`: 31 passed), `build` thành công; `openapi.json` và `schema.d.ts` sinh lại bằng `npm run api:sync`.
- Test backend (`test_audit_log.py`): quyền theo vai trò (it_agent, nhân viên, trưởng phòng, người ngoài, chưa đăng nhập), service tự chặn khi bỏ qua router, từng bộ lọc, ranh giới thời gian, tiền tố hành động không là mẫu LIKE, chặn đầu vào sai (422), phân trang và tổng, thứ tự ổn định khi trùng thời điểm, tên/mã công khai cho từng loại đối tượng, không có id nội bộ, số câu lệnh không đổi khi tăng dòng (cả danh sách và CSV), CSV (tiêu đề, dòng, header, trần và ranh giới trần, 6 kiểu công thức), đọc không ghi gì (từ HO-045, xuất CSV có ghi một dòng audit).
- Thử làm sai (đã chạy, test đỏ như mong đợi): bỏ kiểm vai trò trong service; bỏ dấu `'` chống công thức; giữ khóa `_id` trong `details`; đổi `<` thành `<=` ở `to`; bỏ escape LIKE; đổi `>` thành `>=` ở điều kiện vượt trần. Đổi router từ `Admin` sang `Staff` thì test vẫn xanh vì service chặn lần hai (cố ý hai lớp).
- Test frontend (`audit.test.tsx`): hiển thị dòng với nhãn tiếng Việt, huy hiệu kết quả, quy tắc, liên kết ticket; hành động lạ hiện mã gốc; mở/đóng chi tiết và chuỗi có thẻ HTML chỉ là văn bản; đảo thứ tự; lọc cập nhật request và chip, xóa chip; đọc đủ bộ lọc từ URL; khoảng ngày; giá trị sai trong URL bị bỏ; ô mã áp dụng khi Enter/rời ô và báo ký tự sai; liên kết CSV mang bộ lọc nhưng không mang trang; trạng thái rỗng, không khớp, tải, lỗi và thử lại; it_agent và nhân viên bị chặn mà không gọi server; mục điều hướng và breadcrumb; axe (sáng và tối, có một dòng đang mở).
- Chạy thật trên trình duyệt (CSDL riêng `helpdesk_audit_demo`, đã xóa; 71 dòng log mẫu do script tạm tự thêm, API cổng 8013, vite cổng 5183, đã dừng): trang hiển thị ở 1366 px (bảng vừa khung, mở dòng chi tiết, chuỗi `<b>` hiện là văn bản) và 375 px (bộ lọc thu gọn, bảng cuộn ngang trong vùng của nó); `GET /desk/audit/export.csv?outcome=denied` trả 200, `text/csv`, tên file có mốc thời gian, header đúng.
- **Chưa kiểm chứng**: tải file CSV bằng nút "Tải CSV" và mở trong Excel (mới gọi bằng `fetch`); trình duyệt khác ngoài khung xem trước; số đo hiệu năng với bảng hàng trăm nghìn dòng (chỉ mục hiện có theo `ts`, `actor_id`, `conversation_id`; lọc theo `action`, `rule_ids`, `ticket_id` có thể quét tuần tự); trục thời gian hiển thị ở giờ máy khác múi giờ Việt Nam (luôn hiển thị giờ Việt Nam).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Trace theo hội thoại (UR-E2, FR-AUD-03 phần P2): chưa làm. Bộ lọc `conversation` đã sẵn cho nó.
- Phân trang bằng offset: đủ cho quy mô đồ án; với log rất lớn nên chuyển sang khóa (`ts`, `id`).
- Chưa có chỉ mục cho `ticket_id`, `action`, `outcome`; chưa đo cần hay không.
- Bố cục màn hình hẹp: `PageShell fill` cố định chiều cao bằng khung nhìn, nên khi khối lọc mở thì bảng bị ép và nội dung tràn xuống đè thanh điều hướng dưới. Trang này dùng `growOnNarrow` (dưới 768 px cao theo nội dung, cuộn bình thường). Lỗi chỉ kiểm được bằng chạy thật (jsdom không có bố cục); các trang `fill` khác (`/desk`, `/tickets`) chưa dùng cờ này, chưa kiểm với nhiều dòng ở 375 px.
- Sắp xếp chỉ theo thời gian; chưa có sắp theo cột khác.
- Danh sách nhóm hành động ở `features/audit/labels.ts` và nhãn từng hành động viết tay; hành động mới chưa có nhãn hiện mã gốc (đúng ý định), nhưng nhóm mới phải thêm tay vào `ACTION_GROUPS` mới lọc được từ danh sách chọn.
- Mục UI_DESIGN chưa đạt: không có mục "PHẢI" nào bị bỏ; hạn chế: ở 1366 px bộ lọc chiếm hai hàng nên bảng thấy được ít dòng hơn bảng hàng đợi; chưa đo tương phản màu trên máy thật (jsdom không có), chỉ dùng token chuẩn của dự án.

## 6. Điểm cần chú ý cho người làm tiếp
- Thêm hành động mới vào `ActionType` hoặc mã hành động ghi tay: thêm nhãn ở `labels.ts`, không thì bảng hiện mã gốc. Thêm loại `target_type` mới: thêm nhánh tra mã ở `_Names.target_ref` (`audit_viewer.py`), không thì `target_ref` là `null`.
- Không đưa id nội bộ vào `details` dưới khóa không có đuôi `_id` (bộ lọc chỉ bỏ khóa có đuôi đó). Khóa trông giống bí mật vẫn bị `assert_safe_json` chặn lúc ghi.
- Nếu đổi `MAX_EXPORT_ROWS`, đổi `EXPORT_ROW_CAP` trong `AuditLogPage.tsx`.
- Dòng log mới chỉ do service ghi qua `audit.record`; trang này không ghi gì và không được thêm đường ghi.

## 7. Bước tiếp theo đề xuất
- Quyết định có ghi audit cho việc xuất CSV (ai xuất, bộ lọc nào) hay không.
- Quyết định có cho `it_agent` đọc (xem mục 3) hay giữ quản trị IT.
- Trace theo hội thoại (UR-E2) khi tới P2: tái dùng bộ lọc `conversation` và các bảng hội thoại, `tool_invocations` (xem ERD).
