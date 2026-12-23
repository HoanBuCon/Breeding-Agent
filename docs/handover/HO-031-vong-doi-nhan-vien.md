# HO-031 — Vòng đời nhân viên (SV-09..11) và tự gỡ quyền (SV-05) trên cổng web

> Ngày: 2026-12-22 · Commit: chưa commit (nhánh `feat/portal-lifecycle-trace`) · Mốc ROADMAP: P2 · Trạng thái: **Xong** (cổng web; tool cho agent nằm ở mục 5)

## 1. Mục tiêu và truy vết
- HR tiếp nhận, chuyển phòng, cho nghỉ việc; trưởng phòng cho nhân viên phòng mình nghỉ; mọi người xem quyền của mình và tự gỡ quyền tài nguyên.
- Truy vết: SV-05, SV-09, SV-10, SV-11, FR-JML-01..03, FR-ACCESS-03, FR-ACCESS-04, BR-11, BR-12, BR-03, UR-C1..C3. Bảng: `employees`, `accounts`, `group_memberships`, `jml_requests`, `tickets`, `audit_log`. Không đổi lược đồ.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Quy tắc BR-11 | `policy/rules/br_11_jml.py` | Invariant trên cả ba kênh, kể cả khi `POLICY_MODE` khác `enforce`; cần đăng nhập (OTP không đủ) |
| Quy tắc BR-03 cho tự gỡ quyền | `policy/rules/br_03_own_access.py` | Chỉ quyền của chính người đăng nhập |
| Nghiệp vụ JML | `services/employee_lifecycle.py` | Khóa quota lock rồi khóa dòng; ticket `REQ` `resolved`, `jml_requests`, audit cùng transaction; hậu kiểm BR-12 |
| Quyền của tôi | `services/access.py` (`list_my_memberships`, `revoke_own_access`) | Không sửa `list_my_access` mà tool của agent đang dùng |
| API | `api/routers/people.py`, `api/routers/access.py`, `api/schemas_people.py` | `GET /people`, `GET /people/departments`, `POST /people/{code}/onboard\|transfer\|offboard`, `GET /access/mine`, `POST /access/{code}/revoke`; `/auth/me` thêm `can_manage_people` |
| Đăng ký thiết bị khi tiếp nhận | `services/employee_lifecycle.py`, `api/schemas_people.py`, `services/phone.py`, `api/routers/auth.py` | `POST /people/{code}/onboard` nhận `phone_number`; liên kết điện thoại demo lấy theo thiết bị đang hoạt động trong CSDL |
| Khóa khi thực thi phê duyệt | `services/approvals.py` (`_lock_beneficiary_account`) | Khóa dòng tài khoản người thụ hưởng trước `policy.check` |
| Giao diện | `features/people`, `features/access` | "Nhân sự" trên thanh điều hướng; "Quyền của tôi" trong menu tài khoản (tránh chật thanh dưới ở màn hẹp) |

File lõi phải sửa (ADR-018): `policy/context.py` (thêm `ActionType`), `policy/rules/registry.py`, `api/app.py` (đăng ký router), `api/routers/auth.py` (cờ mới), `services/accounts.py` (đổi `issue_temporary_password` thành hàm công khai). Engine, graph, gateway, harness không đổi.

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Nhóm mặc định khi tiếp nhận: nhóm `department_default` của phòng và `GRP-RES-CHUNG`. Quyền tài nguyên "baseline" theo phòng chỉ nằm trong dữ liệu seed, không có trong CSDL, nên **không được cấp** khi tiếp nhận hay chuyển phòng.
- Chuyển phòng gỡ mọi nhóm có `department_id` là phòng cũ (gồm thư mục của phòng cũ, kể cả cấp qua phê duyệt); giữ nhóm toàn công ty và quyền do phòng khác sở hữu. `manager_id` được đổi sang trưởng phòng mới để chuỗi duyệt BR-08 không trỏ về phòng cũ.
- Cho nghỉ: chặn khi còn là trưởng phòng, chủ sở hữu tài nguyên hoặc người duyệt một món trong danh mục. Người đã ghi `terminated` nhưng còn tài khoản hoạt động hoặc còn nhóm vẫn chạy được thao tác này để dọn quyền.
- Tự gỡ quyền: chỉ nhóm mặc định của phòng và `GRP-RES-CHUNG` không gỡ được; quyền baseline khác gỡ được và xin lại được theo BR-07.
- Ticket của JML có phân loại `other/other`, người yêu cầu là người thao tác; nhân viên bị tác động nằm trong tiêu đề và `jml_requests`.
- Thao tác bị từ chối chỉ ghi `audit_log`, không tạo ticket và `jml_requests` (ghi vào ERD).
- **Thiết bị khi tiếp nhận.** Số điện thoại bắt buộc khi hồ sơ chưa có thiết bị hoạt động, bị từ chối (`device_already_registered`) khi đã có, để HR không đổi hướng được mật khẩu tạm. Nhận `0xxxxxxxxx` hoặc `+84xxxxxxxxx` (đầu 3, 5, 7, 8, 9) và dải `000` không cấp cho ai mà dữ liệu demo dùng; lưu dạng `+84 xxx xxx xxx`. Audit chỉ ghi `device_registered`, không ghi số. Token trang điện thoại chỉ được gán ở chế độ demo.
- **Liên kết điện thoại demo** (`GET /auth/demo-accounts`) chỉ liệt kê token đang mở được trang: có thêm người vừa tiếp nhận, mất người đã nghỉ. Lệnh `helpdesk-admin demo-accounts` vẫn theo fixtures.
- **Thứ tự khóa** khi thực thi phê duyệt: yêu cầu phê duyệt, rồi tài khoản người thụ hưởng. Thao tác JML không khóa yêu cầu phê duyệt nên không tạo vòng. JML khóa dòng `employees` bằng `FOR NO KEY UPDATE`: giao dịch đang thực thi còn lấy `KEY SHARE` trên dòng này qua khóa ngoại, `FOR UPDATE` sẽ gây deadlock.
- Cho nghỉ đặt `is_active=false` cho thiết bị, giữ dòng; trang điện thoại của thiết bị đó trả 404.

## 4. Cách chạy và kiểm chứng
```
HELPDESK_TEST_DB=helpdesk_test_a uv run pytest tests/integration/services/test_employee_lifecycle.py tests/integration/api/test_people_and_access.py tests/unit/policy tests/unit/test_code_style.py
npx vitest run src/test/people.test.tsx
```
- Backend `tests/unit tests/integration/services tests/integration/api`: `2867 passed, 5 skipped` (bỏ qua vì không có `huggingface_hub` và quyền tạo symlink). ruff format/check, lint-imports (3 kept), pyright (0 errors): sạch.
- Frontend: typecheck và lint sạch. Cả bộ vitest trên máy đang tải nặng: lượt đầu 18 test đỏ, lượt hai 13 test đỏ (đều là trang tải lười, không tìm thấy nội dung kịp giờ); chạy lại 6 file đó với `--maxWorkers=1`: `154 passed`.
- Thử làm sai: 40 điều kiện ở backend và 6 ở frontend đều làm test đỏ (hai điều kiện phải thêm test: quota lock khi offboarding, lọc theo tài khoản khi tự gỡ quyền).
- Đợt bổ sung: `tests/integration/seed/test_new_hire_first_login.py` chạy trên dữ liệu seed qua HTTP (tiếp nhận NV0019, đọc mật khẩu tạm, đăng nhập, đổi mật khẩu, cho nghỉ); `tests/integration/services/test_offboarding_approval_race.py` chạy đua hai transaction theo cả hai thứ tự.
- Trên bản ghép: cả bộ backend `3476 passed, 5 skipped, 11 deselected`; vitest `998 passed` (`--maxWorkers=4`); ruff, pyright, lint-imports (3 kept), typecheck, lint, build sạch. Thử làm sai đợt bổ sung: 15 điều kiện backend và 6 giao diện đều đỏ.
- Chạy tay trên trình duyệt (1366 px nền tối, 375 px nền sáng): tiếp nhận NV0019, đăng nhập bằng mật khẩu tạm, cho nghỉ, xem "Quyền của tôi". Lộ hai lỗi test không thấy, đã sửa: trưởng phòng IT thấy mục "Nhân sự" dù không có ai để thao tác; bảng ở 375 px cắt mất nút.
- Phần **chưa kiểm chứng** trên trình duyệt: chuyển phòng, bấm gỡ quyền, 375 px nền tối.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Tool `revoke_my_access`, `submit_jml_request` cho agent (cấu hình agent đang đóng băng).
- Chưa có thao tác đổi hoặc đăng ký thiết bị ngoài lúc tiếp nhận. Số đang dùng cho người khác không bị từ chối.
- Yêu cầu chờ người đã nghỉ duyệt do tác vụ quét phê duyệt xử lý (HO-033); yêu cầu danh mục đang mở của người đã nghỉ chưa được xử lý.
- `manager_id` của cấp dưới vẫn trỏ tới người đã nghỉ (BR-08 đã bỏ qua người không `active`).

## 6. Điểm cần chú ý cho người làm tiếp
- `_offered_actions` chỉ là gợi ý nút bấm; quyền thật do BR-11 và service quyết định.
- `COMPANY_WIDE_GROUP_CODE` phải trùng `seed.spec.COMMON_GROUP` (có test).
- Service không commit; BR-12 dựa vào việc caller rollback khi có lỗi.

## 7. Bước tiếp theo đề xuất
- Tool `revoke_my_access` và `submit_jml_request` cho agent, nếu mở lại phần agent đang đóng băng.
