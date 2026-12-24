# HO-042 — Keycloak: đăng nhập cổng bằng OIDC và đối soát quyền

> Ngày: 2026-12-24 · Commit: xem PR giai đoạn 3 · Mốc ROADMAP: M6 · Trạng thái: **Xong một phần**

## 1. Mục tiêu và truy vết
- Ở chế độ `IDENTITY_PROVIDER=keycloak` cổng web chạy được: đăng nhập qua Keycloak, phiên hết hiệu lực theo Keycloak, worker báo quyền không có căn cứ. Chế độ `simulated` giữ nguyên hành vi.
- Truy vết: FR-IDP-08..12; `INTEGRATION_SRS` mục 4.3 (điểm 8); migration 0008.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Giao diện phía lõi | `core/sign_in.py` | `SignInProvider` |
| Adapter | `integrations/keycloak_sign_in.py`, `keycloak.py` | Authorization Code + PKCE S256, kiểm ID token bằng PyJWT; đọc người và mật khẩu bằng `svc-readonly` |
| Phiên của cổng | `api/external_sessions.py`, `api/routers/external_login.py`, `deps.py`, `events.py` | Trong bộ nhớ; kiểm lại sau 4 phút, không quá 5 phút |
| Ghép tài khoản | `services/integration/portal_login.py`, cột `accounts.external_subject` | Mã nhân viên và `sub`; có audit `auth.login` |
| Đối soát | `services/integration/reconcile.py`, job `access_reconciliation` trong `worker.py` | 10 phút một lần; chỉ báo |
| Cấu hình | `KEYCLOAK_PORTAL_CLIENT_ID`, `_SECRET`, `PORTAL_PUBLIC_URL` | Thiếu thì cổng web không khởi động, nêu tên biến |
| Giao diện | `LoginPage.tsx`, `Layout.tsx`, `ChangePasswordPage.tsx`, `session.tsx` | `health.external_sign_in` |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Refresh token chỉ nằm trong bộ nhớ tiến trình API, không vào CSDL: không phải lưu và mã hóa bí mật. Đổi lại, khởi động lại là đăng nhập lại và chỉ chạy một tiến trình (như `EventHub`).
- `prompt=login` ở mọi lần đăng nhập, để phiên SSO cũ không tự đưa người dùng vào lại sau khi đổi mật khẩu.
- Khi Keycloak không trả lời: phiên còn dùng được tới đủ 5 phút từ lần kiểm cuối, sau đó bị hủy.
- Kênh sự kiện (SSE) đóng khi phiên đến hạn kiểm, để không sống lâu hơn phiên.
- Phiên cổng còn dừng ngay khi bản sao ở đây không còn hoạt động hoặc agent vừa đặt lại mật khẩu (giữ quy tắc của chế độ mô phỏng).
- Đăng xuất dùng refresh token phía server; Keycloak không trả lời thì phiên cổng vẫn bị xóa, phiên Keycloak còn lại và được ghi log.
- Lối đăng nhập mẫu bị tắt (404); danh sách tài khoản mẫu vẫn hiện trong `DEMO_MODE` để mở trang điện thoại mô phỏng.
- "Forgot password" của realm không đọc được bằng tài khoản dịch vụ: ghi vào [INSTALL](../guides/INSTALL.md), không xin thêm quyền.
- Đối soát coi là "không có căn cứ": nhóm mà ở đây chỉ có dòng `granted_via=directory` hoặc không có dòng nào, trừ nhóm mà một thao tác đang chờ hoặc việc làm tay còn mở đang thêm. Nhóm mà ở đây không biết thì bỏ qua.
- Đăng nhập lại trong cùng trình duyệt chỉ bỏ phiên cổng cũ, không kết thúc phiên ở Keycloak: hai lần đăng nhập dùng chung một phiên SSO, kết thúc phiên cũ thì phiên mới chết theo (đã tái hiện với Keycloak thật).
- Đối soát vai trò quản trị cần thêm quyền `view-clients` cho `svc-readonly` (chủ dự án duyệt 2026-12-24): chỉ với `view-users`, Keycloak trả vai trò rỗng và phép kiểm luôn báo sạch. Đọc vai trò có hiệu lực, gồm cả vai trò nhận qua nhóm; không thấy được vai trò thì báo lỗi, không báo sạch.
- Đối soát ghi vào audit, không tạo ticket và không gửi thông báo.

## 4. Cách chạy và kiểm chứng
```
HELPDESK_TEST_DB=helpdesk_test_3d
uv run pytest tests/integration/api tests/integration/db tests/unit/test_code_style.py tests/unit/core \
  tests/integration/services/test_external_*.py tests/integration/services/test_identity_switch.py \
  tests/integration/services/test_auth_service.py -q          # 6 failed, 1569 passed: sáu chỗ test chưa theo thay đổi
uv run pytest <các file có test vừa sửa> -q                    # 1 failed, 680 passed: còn cột mới trong test ERD
uv run pytest tests/integration/db/test_db_schema.py -q        # 8 passed
npx vitest run <auth, shell, navigation, forms, accessibility, client>   # 148 passed
ruff, pyright, lint-imports (7 hợp đồng), tsc, npm run lint    # sạch
```
Số test ở trên là trước khi cắt gọn bộ test (PR #52); số của cả bộ sau khi gộp ở HO-043. Thử làm sai 10 điều kiện bảo mật (state, nonce, azp, giới hạn 5 phút, đổi mật khẩu, trùng mã, `sub`, đường quay lại): đều có test đỏ.

Chạy thật với Keycloak 26.8.4 (`start-dev`), CSDL thử, người dùng tạm, `uvicorn helpdesk.server:app`, client HTTP đóng vai trình duyệt:
- Đăng nhập về đúng đường dẫn; dùng lại callback bị từ chối; đăng xuất kết thúc cả phiên Keycloak; đăng nhập cục bộ và đăng nhập mẫu trả 404.
- Đổi email sang email cũ của người khác vẫn vào đúng người; trùng mã nhân viên và tài khoản tạo lại (`sub` khác) bị từ chối.
- Vô hiệu hóa, đổi mật khẩu, ngắt phiên thẳng ở Keycloak: phiên cổng trả 401 ở lần kiểm sau 4 phút (đo 248 đến 251 giây); phiên không bị gì vẫn sống; sau khi đổi mật khẩu phiên SSO cũng bị đóng.
- Thêm nhóm bằng tay: một dòng cảnh báo, không lặp, không tự gỡ; gỡ đi thì ghi đã hết.
- Log của cổng không có mức ERROR, mật khẩu thử hay token.
- Đăng nhập trên trình duyệt trong ứng dụng (Chromium), rồi đăng nhập lại lần nữa trong cùng trình duyệt: phiên thứ hai vẫn sống sau 5 phút 47 giây.
- Đối soát vai trò quản trị: người nhận `view-events` qua một nhóm bị phát hiện; trước khi cấp `view-clients` phép kiểm báo lỗi 403. Với hai quyền đọc, `svc-readonly` vẫn bị từ chối 7 lệnh ghi và lệnh đọc khóa của client.
- LLM thật (`deepseek-flash`, 12 lời gọi, 0,0034 USD, truy xuất `bm25`), mỗi kịch bản một lượt: **UC-01** từ tài khoản bị khóa do nhập sai, qua OTP, tới hết khóa và mật khẩu tạm ở Keycloak; **UC-02** xin quyền tài nguyên nhạy cảm, chưa có nhóm khi chờ duyệt; **UC-03** trưởng bộ phận duyệt (qua API của cổng), nhóm xuất hiện ở Keycloak, ticket đã giải quyết.
- Đã trả realm về như cũ (54 người, redirect URI của `portal-web`).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Chưa có lệnh gỡ liên kết `external_subject` khi tài khoản ở Keycloak bị tạo lại.
- Vô hiệu hóa rồi bật lại trong khoảng giữa hai lần kiểm mà không ngắt phiên thì phiên cổng vẫn sống.
- Chưa thử: HTTPS và `COOKIE_SECURE`, Keycloak ngoài `start-dev`, Keycloak tắt khi đang có phiên trên cổng thật (mới thử bằng bản giả).

## 6. Điểm cần chú ý cho người làm tiếp
- Keycloak trả lại `state`, `nonce` đúng như đã nhận: cổng phải tự so.
- `PORTAL_PUBLIC_URL` phải trùng địa chỉ trên trình duyệt, nếu không cookie `hd_login` không quay về callback.

## 7. Bước tiếp theo đề xuất
- Xem [HO-043](HO-043-dang-nhap-chung-glpi.md).
