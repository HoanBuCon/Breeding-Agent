# HO-036 — Mở sớm khóa đăng nhập, trưởng phòng theo dõi yêu cầu quyền của phòng

> Ngày: 2026-12-23 · Nhánh: `feat/srs-gaps` · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Quản trị IT mở được tài khoản bị khóa do nhập sai mật khẩu mà không phải chờ 15 phút (FR-AUTH-02, BR-04).
- Trưởng phòng biết nhân viên của mình xin quyền vào tài nguyên do người khác duyệt (SV-04, FR-APR-05).
- Số phiên bản trong code khớp bản phát hành.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Mở khóa | `services/identity/accounts.py` (`admin_unlock`, `list_locked_accounts`), `policy/rules/br_04_release_hold.py` | Một luồng cho hai loại khóa; hành động ghi audit khác nhau theo lý do khóa |
| API khóa | `api/routers/desk.py` | `GET /desk/locked-accounts`, `POST /desk/locked-accounts/{mã}/unlock`; thay hai đường dẫn `security-holds` cũ |
| Yêu cầu của phòng | `services/requests/approval_views.py`, `api/routers/approvals.py` | `GET /approvals/department`; `department_pending` trong thông tin người đăng nhập, `null` nếu không đứng đầu phòng nào |
| Giao diện | `features/security/`, `features/approvals/DepartmentRequests.tsx`, `features/home/WorkSummary.tsx` | Cột "Lý do khóa"; tab "Của phòng tôi"; dòng nhắc ở trang chủ |
| Phiên bản | `api/app.py`, `backend/pyproject.toml`, `frontend/package.json` | API đọc số từ gói backend; có test so hai phía |

## 3. Quyết định trong lúc làm
- Mở khóa đăng nhập không buộc đổi mật khẩu và không ngắt phiên cũ, vì chính chủ gõ sai chứ mật khẩu chưa chắc lộ. Hộp thoại nêu rõ rủi ro và cho chọn đặt lại.
- Khóa đăng nhập đã hết giờ không nằm trong danh sách, dù bản ghi còn trạng thái `locked` tới lần đăng nhập sau.
- "Thông báo" cho trưởng phòng là danh sách và số đếm trên cổng, không gửi email hay tin nhắn.
- Trưởng phòng chỉ thấy ai xin gì, ai duyệt, trạng thái. Lý do xin, lời gốc và lý do từ chối không hiển thị.

## 4. Cách chạy và kiểm chứng
```
uv run pytest tests/integration/services/test_admin_unlock.py tests/integration/api/test_department_requests.py -q
npx vitest run src/test/locked-accounts.test.tsx src/test/department-requests.test.tsx
```
- Toàn bộ test trên máy: 1958 test đơn vị, 1206 test giao diện, các nhóm tích hợp đều đạt.
- Thử làm sai 15 điều kiện (11 backend, 4 frontend): đều đỏ.
- Chạy thật trên CSDL tạm, 1366 và 375 px: mở khóa NV0013 rồi đăng nhập bằng mật khẩu cũ được, không bị buộc đổi mật khẩu. Lộ bảng quá chật ở 375 px, đã chuyển sang dạng danh sách.
- Thời gian thao tác ghi (một người dùng, máy phát triển, đo qua HTTP): phân loại, nhận, ghi chú, đổi trạng thái ticket trung vị 16 đến 17 ms (20 lượt mỗi loại); duyệt và từ chối 45 và 29 ms (9 lượt mỗi loại); đăng nhập bằng mật khẩu 72 ms (13 lượt). Lớn nhất trong các thao tác ghi và đăng nhập là 78 ms, dưới ngưỡng 300 ms của NFR-PERF-01.
- **Chưa kiểm chứng:** nhiều người dùng đồng thời, Linux, trình duyệt ngoài nhân Chromium.

## 5. Hạn chế
- Trưởng phòng không nhận tin chủ động; phải mở cổng mới thấy.

## 6. Điểm cần chú ý cho người làm tiếp
- Route `/approvals/department` phải đứng trước `/approvals/{number}`.
- PR phát hành phải nâng số phiên bản ở cả backend và frontend; test `test_version.py` đỏ nếu lệch.
