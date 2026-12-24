# HO-041 — Keycloak: vòng đời nhân viên, mở khóa trên cổng IT, việc làm tay, `switch-identity`

> Ngày: 2026-12-24 · Commit: chưa commit · Mốc ROADMAP: M6 · Trạng thái: **Xong một phần**

## 1. Mục tiêu và truy vết
- Ở chế độ `IDENTITY_PROVIDER=keycloak`, các thao tác vòng đời (SV-09..11) và mở khóa của IT thực hiện ở Keycloak; thay đổi trên tài khoản đặc quyền do IT_ADMIN làm tay và được xác nhận bằng cách đọc lại; có lệnh chuyển hai chiều. Chế độ `simulated` giữ nguyên hành vi.
- Truy vết: FR-IDP-06, 07, 13, 14; SV-09..11; BR-04, 11, 12; bảng `external_operations` (migration 0007).

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Lệnh ghi của tài khoản vòng đời, tài khoản chỉ đọc | `integrations/keycloak.py`, `core/directory.py` | Tạo người lặp lại được, ghép theo mã nhân viên; vô hiệu hóa kèm ngắt phiên; `KeycloakReader` chỉ gửi GET |
| Bước thực thi theo loại thao tác | `services/integration/identity_steps.py`, `identity_operations.py` | Thêm `onboard`, `transfer`, `offboard`, `admin_unlock`; trạng thái `manual` |
| Vòng đời và mở khóa đi hai bước | `services/people/employee_lifecycle.py`, `services/identity/accounts.py`, `api/external_changes.py` | API thêm `status` `done` / `pending` / `failed` / `manual` |
| Xác nhận việc làm tay | `api/routers/desk.py`, `IdentityOperations.confirm_manual`, `check_manual_due` | Chỉ IT_ADMIN; hỏi lại Rule Checker trước khi ghi |
| Chuyển nơi giữ tài khoản | `services/integration/identity_switch.py`, lệnh `switch-identity` | Ghi chuyển chỉ khi không còn lệch |
| Cấu hình, kiểm quyền | `KEYCLOAK_READONLY_CLIENT_ID`, `_SECRET`; `verify-keycloak-permissions` | Kiểm cả ba tài khoản |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Người đặc quyền được biết theo hai nguồn: cờ `accounts.is_privileged` ở đây và thành viên nhóm `privileged` đọc bằng tài khoản chỉ đọc.
- Việc làm tay được xác nhận khi IT_ADMIN chuyển ticket sang đã giải quyết trên cổng IT. Khi ticket đóng ở hệ thống ticket ngoài, worker đọc lại, chỉ ghi khi thấy đúng, nếu không thì ghi phần còn thiếu vào lịch sử ticket ở đây.
- Thứ tự lớp đổi: `integration` đứng trên `people` (đã sửa ARCHITECTURE).
- INT-05 đăng ký thêm thao tác hệ thống `integration.switch_identity`; không đổi quy tắc nào khác.
- Phản hồi API của mở khóa, vòng đời, gỡ quyền, phê duyệt có thêm trường ở cả chế độ mô phỏng (chỉ thêm, không đổi trường cũ).

## 4. Cách chạy và kiểm chứng
```
uv run --no-sync pytest tests/unit -q
uv run --no-sync pytest tests/integration/api tests/integration/db tests/integration/seed -q
uv run --no-sync pytest tests/integration -q --ignore=tests/integration/api --ignore=tests/integration/db --ignore=tests/integration/seed
uv run --no-sync pytest tests/integration/services/test_external_*.py tests/integration/services/test_identity_switch.py tests/unit/integrations -q
npx vitest run <các file test giao diện liên quan>
```
- Cả bộ backend, chạy trước khi gọn test và trước lần sửa cuối (xóa trường cá nhân khi thao tác thất bại): unit `2189 passed, 1 skipped`; api, db, seed `692 passed, 2 failed` (hai test của `test_db_admin.py` dùng tên CSDL cố định và bị một lượt chạy song song chiếm; chạy lại riêng file: `22 passed`); phần còn lại `1853 passed, 11 deselected`.
- Sau khi gọn test cụm Keycloak (734 còn 306 trường hợp, 171 còn 136 hàm test): các file `test_external_*`, `test_identity_switch.py`, `tests/unit/integrations` `346 passed`; ruff, pyright, lint-imports (7 hợp đồng) sạch.
- Giao diện: chỉ chạy test liên quan, 12 file, `247 passed`.
- Thử làm sai 6 điều kiện an toàn (chỉ IT_ADMIN xác nhận, phải thấy đủ mới ghi, hỏi lại quy tắc, người đặc quyền làm tay, xóa trường cá nhân, không ghi người đặc quyền khi chuyển): test đều đỏ. Chạy lại sau lần sửa cuối: unit `2167 passed, 1 skipped`.
- Chạy thật với Keycloak 26.8.4 (realm thử, CSDL riêng, không gọi LLM), đạt: `verify-keycloak-permissions` 46 phép, 0 hỏng; tiếp nhận, chuyển phòng, nghỉ việc 12/12; mở khóa 4/4; việc làm tay (mở khóa, cấp quyền, cổng IT và worker) 7/7; chuyển sang Keycloak đối chiếu 54 tài khoản (1 đặc quyền chỉ đối chiếu, 1 chưa có thiết bị) và chuyển về đối chiếu 55 tài khoản. Các hàm được gọi trực tiếp vì cổng web chưa chạy ở chế độ này.
- Thêm **sau** lần chạy thật, mới kiểm bằng bản giả: lệnh chuyển dừng khi người đã nghỉ việc còn đăng nhập được hoặc khi còn việc làm tay; xóa số điện thoại khi thao tác thất bại.
- **Chưa kiểm chứng:** cổng web và giao diện ở chế độ `keycloak` (chưa đăng nhập được); xác nhận việc làm tay khi ticket ở GLPI thật; tải lớn.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Chưa làm: đăng nhập OIDC, FR-IDP-08..12.
- Không có thao tác nào trong hệ thống **đặt** khóa bảo mật; mới có đọc và mở.
- BR-11 cấm tiếp nhận, chuyển phòng, nghỉ việc trên tài khoản đặc quyền và nhân viên IT, nên đường làm tay chỉ gặp ở cấp, gỡ quyền và mở khóa.
- Thuộc tính `departmentCode` ở Keycloak chưa được ghi.
- Danh sách tài khoản đang khóa trên cổng IT đọc từ bản sao ở đây.
- Ghi chú phần còn thiếu nằm ở lịch sử ticket trong Core, chưa đẩy sang GLPI một cách được kiểm.
- Ticket làm tay bị hủy hoặc từ chối: dòng thao tác vẫn ở `manual`, được coi là bỏ.

## 6. Điểm cần chú ý cho người làm tiếp
- Tài khoản ghi không thấy người đặc quyền (tìm kiếm trả rỗng), nên "không tìm thấy" phải được đối chiếu với tài khoản chỉ đọc trước khi kết luận.
- Tài khoản chỉ đọc không được có hàm ghi.

## 7. Bước tiếp theo đề xuất
- Giai đoạn 3b phần 3: đăng nhập OIDC và đối soát, rồi thử các luồng này trên cổng web.
