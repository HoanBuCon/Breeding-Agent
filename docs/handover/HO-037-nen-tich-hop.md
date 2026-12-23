# HO-037 — Nền tích hợp: Alembic, cấu hình chọn hệ thống, worker

> Ngày: 2026-12-23 · Nhánh: `feat/integration-foundation` · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Giai đoạn 0 của [đặc tả tích hợp](../requirements/INTEGRATION_SRS.md): FR-PLT-01 đến FR-PLT-05.
- Bảng `integration_state`, `alembic_version`. Hành vi ở cấu hình mặc định không đổi.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Migration | `models/migrations/`, `models/upgrade.py` | `0001` là schema v0.3.0, `0002` thêm `integration_state`. Nâng cấp trong một transaction bằng role owner |
| Lệnh nâng cấp | `helpdesk-admin upgrade-db`, `make db-upgrade` | Chỉ nhận CSDL đúng bảng và cột của v0.3.0 hoặc ở revision đã biết |
| Cấu hình | `core/config.py` | `TICKET_DESK`, `IDENTITY_PROVIDER` và biến của từng hệ thống; thiếu thì lỗi nêu tên biến, không in giá trị |
| Kiểm trước khi chạy | `preflight.py` | API, chat, worker từ chối khởi động khi schema cũ hoặc CSDL ghi cặp hệ thống khác cấu hình |
| Worker | `worker.py`, `core/db.py` (`WorkerLock`) | Chưa có việc nào ở cặp mặc định. Khóa PostgreSQL theo phiên, xác nhận lại trước từng việc |
| Kiểm tra | `helpdesk-admin integration-check` | Chỉ đọc, mã thoát 1 khi có mục hỏng |

## 3. Quyết định trong lúc làm
- `reset-db` vẫn dựng bảng từ models rồi đánh dấu revision mới nhất. Test so từng cột, ràng buộc, chỉ mục, quyền và policy giữa hai cách dựng để chúng không lệch nhau.
- Role ứng dụng chỉ đọc `integration_state`: việc chuyển hệ thống là lệnh quản trị, không phải thao tác của ứng dụng.
- Bộ đánh giá luôn dùng cặp mặc định, không theo `.env`.

## 4. Kiểm chứng
- Chạy lại toàn bộ test backend theo ba nhóm: 3712 passed, 1 skipped (symlink trên Windows). `ruff`, `pyright`, `lint-imports` sạch.
- Thử làm sai code: 32 chỗ, 30 đỏ, 2 chỗ còn lại cho hành vi tương đương (Alembic ghi lại đúng revision cũ). Bốn chỗ quan trọng nhất được thử lại độc lập khi review, đều đỏ.
- Chạy thật trên bản sao của một CSDL v0.3.0 đang có dữ liệu: `upgrade-db` giữ nguyên số dòng của sáu bảng được đếm (ticket, sự kiện, tài khoản, audit, tin nhắn, checkpoint); chạy lần hai không đổi gì.
- Chạy thật: worker thứ hai bị từ chối; API thoát ngay khi CSDL ghi hệ thống khác cấu hình.
- **Chưa kiểm:** Ctrl+C bằng tín hiệu thật (test chỉ giả lập), Linux ngoài CI, `make worker` chạy qua Make.

## 5. Hạn chế
- Cập nhật mã nguồn mà chưa chạy `upgrade-db` thì ứng dụng không khởi động. Đây là chủ đích.
- Chưa có lệnh chuyển hệ thống; đổi `.env` bằng tay sẽ bị từ chối.
- Worker đang chờ thử lấy khóa mỗi 30 giây, nên tiếp quản chậm tối đa 30 giây.
- Phần khung của lỗi cấu hình là tiếng Anh (của Pydantic).

## 6. Điểm cần chú ý cho người làm tiếp
- Đổi schema phải sửa cả model lẫn migration mới. Không sửa migration đã phát hành, không sửa `schema_v0_3_0.py`.
- Bảng mới cần quyền cho role ứng dụng ở cả hai chỗ: `models/schema.py` và migration.
- Test dọn dữ liệu bằng TRUNCATE phải chèn lại dòng của `integration_state`.

## 7. Bước tiếp theo
- Giai đoạn 1: đẩy ticket sang GLPI.
