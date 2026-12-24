# HO-040 — Adapter Keycloak cho khóa, mật khẩu và quyền

> Ngày: 2026-12-24 · Nhánh: `feat/identity-keycloak` · Mốc ROADMAP: M6 · Trạng thái: **Xong một phần**

## 1. Mục tiêu và truy vết
- Mở khóa, đặt lại mật khẩu, cấp, gỡ và thực thi phê duyệt quyền làm trên Keycloak thật qua khung hai bước ([HO-039](HO-039-thuc-thi-hai-buoc.md)). Mới dùng được qua dòng lệnh (`chat`) và worker.
- Truy vết: SV-01..08, FR-IDP-01, FR-IDP-02, FR-EXE-01..07, BR-03, tool `unlock_account`, `reset_password`, `request_access`, `get_my_account_status`, `list_my_access`, bảng `external_operations`; [đặc tả tích hợp](../requirements/INTEGRATION_SRS.md) mục 4, 5.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Adapter | `integrations/keycloak.py`, `keycloak_client.py` | Chỉ tài khoản khôi phục; 5 giây tổng cho một lời gọi interface; so lại username; nhóm phải đúng một; không có hàm xóa người dùng |
| Tự gỡ quyền hai bước (SV-05) | `services/requests/access.py`, `services/integration/identity_*.py`, migration `0006` | Membership được giữ tới khi đọc lại thấy đã gỡ; trong lúc chờ không cho xin lại quyền đó |
| API và giao diện gỡ quyền | `api/routers/access.py`, `MyAccessPage.tsx` | Trả `revoked`, `pending` hoặc `failed`; `ticket_number` có thể trống khi còn chờ |
| Đọc mới | `agent/tools/account.py`, `access.py` | Không đọc được thì nói không đọc được, không dùng bản sao |
| Lắp adapter | `server.py` (mới), `agent/bootstrap.py`, `cli.py` | uvicorn chạy `helpdesk.server:app`; chế độ `simulated` không tạo adapter |
| Preflight | `preflight.py` | Chế độ `keycloak`: API và cổng web không khởi động vì chưa có đăng nhập OIDC |
| Kiểm quyền | `integrations/keycloak_permissions.py`, lệnh `verify-keycloak-permissions` | Xem [INSTALL](../guides/INSTALL.md) mục 8 |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- `list_my_access` cũng đọc mới, không chỉ trạng thái tài khoản.
- Đổi test cũ: test "không khởi động vì chưa có adapter" được thay bằng hai test theo hành vi mới (`test_external_operations.py`); đối tượng cấu hình giả trong `test_startup_closing.py` thêm thuộc tính `identity_provider`, assert giữ nguyên.
- Giới hạn 5 giây áp bằng thời gian còn lại cho từng request và kiểm theo từng đoạn dữ liệu; một lần đọc chậm cuối cùng vẫn có thể vượt, nhiều nhất khoảng gấp đôi.
- ARCHITECTURE, ERD, INSTALL, TECH_STACK, INTEGRATION đã sửa theo code.

## 4. Cách chạy và kiểm chứng
```
uv run pytest tests/unit
uv run pytest tests/integration/api tests/integration/db tests/integration/seed
uv run pytest tests --ignore=tests/unit --ignore=tests/integration/api --ignore=tests/integration/db --ignore=tests/integration/seed
uv run ruff format --check . ../scripts && uv run ruff check . ../scripts && uv run pyright && uv run lint-imports
npm run test && npm run typecheck && npm run lint && npm run build
```
Kết quả trên mã cuối (ba nhóm theo thứ tự lệnh): `2162 passed, 1 skipped` (bỏ qua vì máy không cho tạo symlink), `694 passed`, `1525 passed, 11 deselected`. Giao diện: `1253 passed`. ruff, pyright sạch; lint-imports 7 hợp đồng đạt; typecheck, lint, build đạt.

Chạy thật với Keycloak 26.8.4, CSDL thử riêng, gọi Tool Gateway và endpoint bằng lệnh dựng sẵn (không gọi LLM):

| Nội dung | Kết quả |
|---|---|
| Mở khóa, đặt lại mật khẩu (mật khẩu cũ hỏng, phiên cũ hết hạn, bị bắt đổi), cấp, gỡ, phê duyệt, đọc mới, không kết nối được, treo, worker làm tiếp | 18/18 phép đạt |
| Vô hiệu hóa tài khoản xen giữa bước đọc và bước mở khóa, 20 lần | 20/20 tài khoản vẫn vô hiệu hóa, không lần nào báo thành công |
| Giết tiến trình giữa đặt lại mật khẩu, 20 lần ở 18 điểm | 20/20 làm xong đúng một lần |
| Giết tiến trình giữa cấp và gỡ quyền, 20 lần | 20/20 làm xong đúng một lần |
| Quét 35 bảng và log ở mức DEBUG tìm 51 mật khẩu tạm và bí mật | Mật khẩu tạm chỉ ở `device_messages`; log không có |
| `verify-keycloak-permissions` | 35/35 phép đạt |

Thời gian thêm so với chế độ tại chỗ (trung vị 20 lần, ms): mở khóa 362, đặt lại mật khẩu 527, đọc trạng thái 137, cấp 411, gỡ 400, thực thi phê duyệt 408.

Thử làm sai: 52 điều kiện ở backend và 3 ở giao diện; lượt đầu có 5 điều kiện vẫn xanh, đã thêm test, chạy lại đều đỏ.

**Chưa kiểm chứng:** LLM thật; cổng web và trình duyệt ở chế độ `keycloak`; đăng nhập OIDC; trang quyền truy cập mới chỉ kiểm bằng test giao diện; Keycloak phiên bản khác; tải đồng thời.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Chưa có: đăng nhập OIDC, vòng đời nhân viên (SV-09..11), khóa bảo mật vô hiệu hóa tài khoản, mở khóa từ cổng IT, đối soát, `switch-identity`. Muốn thử chế độ `keycloak` phải sửa `integration_state` bằng SQL trên CSDL riêng.
- Người đặc quyền (FR-IDP-14 chưa làm): tài khoản khôi phục không đọc được nên thao tác bị báo "không cho đọc", không có dòng audit từ chối theo quy tắc và không chuyển IT; gỡ quyền và xem quyền của họ cũng lỗi.
- Cấu hình vẫn bắt buộc hai biến của tài khoản vòng đời dù chưa dùng.
- Khi máy thử thiếu RAM (chạy song song hai nhóm test), hai lần đọc đầu tiên vượt giới hạn 5 giây và bị báo lỗi tạm thời; lúc máy rảnh mỗi request khoảng 0,1 đến 0,4 giây. Người dùng khi đó nhận câu "thử lại sau", không có gì thay đổi.
- Thư viện `httpx` ghi URL request (có username, không có bí mật) ở mức INFO.

## 6. Điểm cần chú ý cho người làm tiếp
- Danh sách người dùng của Keycloak lọc lỏng và mặc định trả 100 dòng: luôn so lại username và truyền `max`. Tài khoản ngoài phạm vi được thấy trả danh sách rỗng, không phân biệt được với không tồn tại.
- Lỗi của `httpx` giữ cả request (có mật khẩu, bí mật): giữ `raise ... from None`.
- `refresh_copy` không được xóa membership đang chờ gỡ, nếu không lần gỡ mất ticket và audit.
- Endpoint mới đọc trạng thái tài khoản phải đọc mới qua `IdentityOperations`, không đọc bản sao.

## 7. Bước tiếp theo đề xuất
- Đăng nhập OIDC, rồi bỏ chặn cổng web; sau đó vòng đời nhân viên và `switch-identity`.
