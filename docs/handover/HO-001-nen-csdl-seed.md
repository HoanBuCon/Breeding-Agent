# HO-001 — Nền CSDL, dữ liệu mẫu, lệnh quản trị

> Ngày: 2026-12-13 · Commit: `834ffe0` · Mốc ROADMAP: M1 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
PostgreSQL chạy bằng Docker, đủ bảng theo ERD, phân quyền theo vai trò CSDL, RLS cho tài liệu, dữ liệu mẫu tất định và lệnh dựng lại CSDL. Truy vết: ADR-015, ADR-017, ERD §4, FR-ADM-01.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Hạ tầng | `docker-compose.yml`, `.env.example` | Cổng máy chủ 15432 (cổng 54329 ban đầu bị Windows giữ) |
| Lõi | `core/` | `Settings`, `Clock`, `Rng`, `RunContext`, engine, advisory lock, biến RLS, log JSON, băm mật khẩu và mã |
| Bảng | `models/` | Ràng buộc, unique index từng phần, cấp quyền, RLS nằm ở `models/schema.py` |
| Dữ liệu mẫu | `seed/`, `seed/fixtures/*.yaml` | 31 persona viết tay (NV0001 đến NV0031), 24 người sinh bằng Faker, 6 phòng, 10 tài nguyên, 21 món danh mục |
| Checkpointer | `agent/checkpoint.py` | Bảng LangGraph trong schema `lg` |
| Lệnh | `cli.py` | `reset-db`, `create-template`, `demo-accounts` |
| CI | `.github/workflows/ci.yml` | Lint, kiểu, phân tầng, test với PostgreSQL thật |

## 3. Quyết định và chỗ lệch tài liệu
- Chưa dùng Alembic: CSDL dựng lại từ models.
- Các cột cho phép NULL khác bản ERD v0.5 đã ghi lại trong ERD v0.5.1 và ADR-017.
- `helpdesk_app` không có quyền DELETE trên `lg`.

## 4. Cách chạy và kiểm chứng
```
docker compose up -d db
cd backend
uv sync
uv run helpdesk-admin reset-db --yes
uv run helpdesk-admin create-template --yes
uv run helpdesk-admin demo-accounts
uv run pytest
```
- Kết quả toàn repo ngày 2026-12-13: `638 passed`; ruff, pyright, import-linter sạch.
- CI trên GitHub đã chạy qua (PostgreSQL 17 trong service container).
- `reset-db` chạy hai lần liên tiếp ra cùng số dòng; test tất định so toàn bộ bảng.
- **Chưa kiểm chứng**: sao chép từ database mẫu đã có dữ liệu thật (spike đo trên dữ liệu giả lập cùng cỡ).

## 5. Chưa làm, hạn chế
- Chưa có ticket, phê duyệt, yêu cầu JML hay tài liệu nội bộ mẫu.
- Mật khẩu demo dùng chung và công khai trong mã nguồn. **Không đưa dữ liệu mẫu này lên máy chủ mở ra Internet** khi chưa đổi cơ chế mật khẩu.
- `create-template` lấy giờ hệ thống làm mốc. Lượt đánh giá dùng đồng hồ cố định phải đặt đồng hồ khớp mốc này, hoặc thêm tùy chọn mốc giờ cho lệnh (làm ở T4).
- `verify_password` trả về ngay khi tài khoản không có mật khẩu; chức năng đăng nhập phải chạy một phép băm giả để thời gian phản hồi không lộ tài khoản.

## 6. Điểm cần chú ý
- Mã persona cố định vì kịch bản đánh giá tham chiếu tới. Cần trạng thái mới thì thêm persona, không sửa persona cũ. Thêm persona mới làm dịch mã của nhóm Faker.
- Chạy nhiều lượt test song song phải đặt `HELPDESK_TEST_DB` khác nhau, tên bắt đầu bằng `helpdesk_test`.
- Thiếu PostgreSQL: test CSDL tự bỏ qua trên máy phát triển, nhưng báo lỗi trong CI.

## 7. Bước tiếp theo
Đăng nhập, OTP, ticket và phê duyệt (T2).
