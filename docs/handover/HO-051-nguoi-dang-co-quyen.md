# HO-051 — Chủ sở hữu tài nguyên xem ai đang có quyền

> Ngày: 2027-01-01 · nhánh `feat/resource-access-holders` · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Người sở hữu tài nguyên thấy ai đang có quyền vào tài nguyên của mình, cấp từ đâu, ngày cấp và hạn. Chỉ để xem.
- Truy vết: UR-B3, FR-ACCESS-06. Bảng đọc: `resources`, `group_memberships`, `accounts`, `employees`, `departments`. Không đổi lược đồ, không đổi agent hay prompt.

## 2. Đã làm
| Thành phần | File | Ghi chú |
|---|---|---|
| Service | `services/requests/access_holders.py` | Chỉ đọc. Mọi câu truy vấn lọc theo `resources.owner_employee_id` của người đăng nhập |
| API | `GET /api/access/owned`, `GET /api/access/holders?resource=&limit=&offset=`; `UserOut.owns_resources` | Cờ quyết định có hiện tab hay không; API tự lọc, không dựa vào cờ |
| Giao diện | `features/approvals/AccessHolders.tsx` | Tab **Người đang có quyền** ở trang Phê duyệt, lọc theo tài nguyên; dùng lại `ListBody`, `Table`, `RowList`, `TabList`, `Select` |

## 3. Quyết định
- Chỉ chủ sở hữu xem được, theo đúng UR-B3. Trưởng phòng không sở hữu tài nguyên thì không thấy, kể cả tài nguyên của phòng mình.
- Hỏi tài nguyên của người khác nhận danh sách rỗng, giống mã không tồn tại, nên không dò được mã.
- Không có nút gỡ quyền của người khác: việc đó cần một quy tắc nghiệp vụ mới.
- Đặt ở trang Phê duyệt vì người duyệt quyền thường chính là chủ sở hữu (BR-07), không thêm mục vào thanh bên.

## 4. Kiểm chứng
- `tests/integration/api/test_access_holders.py`, `test_department_requests.py`, `test_people_and_access.py`: 16 passed. `frontend/src/test/access-holders.test.tsx` và hai file test trang Phê duyệt: 10 passed. ruff, pyright, `lint-imports`, typecheck, lint, build sạch.
- Bỏ điều kiện chủ sở hữu ở từng hàm trong ba hàm của service: lần nào cũng có test đỏ.
- Xem trên trình duyệt với bản sao dữ liệu demo, tài khoản quản trị IT (3 tài nguyên, 76 dòng), 1366 px và 375 px, chế độ tối. Lộ hai lỗi trình bày (cột phòng ban bị ép nhiều dòng, nhãn bộ lọc gãy dòng), đã sửa.
- Cả bộ test chạy ở CI của PR, không chạy trên máy.
- **Chưa kiểm:** chế độ sáng, danh sách với Keycloak thật.

## 5. Hạn chế
- Với `IDENTITY_PROVIDER=keycloak`, danh sách là bản sao trong CSDL, đúng tới lần đối soát gần nhất.
- Chưa có sắp xếp theo cột, tìm theo tên người, hay xuất CSV.
