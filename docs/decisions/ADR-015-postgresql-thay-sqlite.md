# ADR-015: PostgreSQL (+ pgvector) thay SQLite làm CSDL chính

## Status
Accepted (chủ dự án xác nhận 2026-12-23) — thay thế phần CSDL của ADR-002 và phần SQLite FTS5 của ADR-008/ADR-012

## Date
2026-12-07

## Context
- Chủ dự án ưu tiên PostgreSQL vì gần môi trường thật; hội đồng **không tự cài đặt** hệ thống (xem demo do sinh viên chạy), nên lý do "người chấm chỉ cần Python" của ADR-002 không còn đúng.
- Hệ quả cần giải quyết của việc bỏ SQLite: (1) harness đánh giá cần CSDL sạch cho mỗi lượt chạy và chạy song song; (2) phần tìm kiếm FTS5 phải viết lại; (3) môi trường Windows.
- Đã kiểm tra trên máy phát triển (2026-12-07): Docker Desktop đã cài (WSL2, đang dừng); chưa có PostgreSQL cài trực tiếp. PyPI: `psycopg` 3.3.x, `pgvector` (Python) 0.5.x, `langgraph-checkpoint-postgres` 3.2.x (phụ thuộc `psycopg` ≥ 3.2, `psycopg-pool`).

## Decision
1. **PostgreSQL 17 + extension `pgvector`**, chạy bằng Docker Compose (image `pgvector/pgvector:pg17`) cho phát triển, demo và CI (service container của GitHub Actions dùng cùng image). Không cài PostgreSQL trực tiếp trên Windows (cài `pgvector` trên Windows phải tự build).
2. Truy cập: SQLAlchemy 2 (sync) + driver `psycopg` 3. Checkpointer của LangGraph (ADR-016) dùng **cùng database** (schema riêng `lg`) để một lần sao chép CSDL là sao chép trọn trạng thái hệ thống.
3. Kiểu dữ liệu: `JSONB` cho JSON, `TIMESTAMPTZ` cho thời gian, `BOOLEAN`, enum lưu `TEXT` + `CHECK`; vector đoạn tài liệu là cột `vector` của pgvector.
4. **Tìm kiếm**:
   - Tầng từ khóa: **BM25 tính bằng Python** trên tập đoạn đã lọc quyền (chỉ mục đảo trong bộ nhớ dựng từ `document_chunks.text_norm` khi khởi động; kho vài nghìn đoạn). Không dùng `ts_rank` của PostgreSQL vì đó không phải BM25 — tránh gọi sai tên phương pháp trong báo cáo.
   - Tầng vector: pgvector, toán tử cosine, **quét chính xác có mệnh đề WHERE theo quyền** — cố ý không dùng chỉ mục ANN (HNSW) vì với bộ lọc, chỉ mục ANN có thể trả thiếu kết quả và kho nhỏ không cần.
5. **Phân quyền tài liệu hai lớp**: lớp ứng dụng `acl.allowed_document_ids(ctx)` (P0, như ADR-011) + **Row-Level Security** của PostgreSQL trên `documents`/`document_chunks` (P1): ứng dụng kết nối bằng role không sở hữu bảng (`helpdesk_app`), mỗi transaction đặt `SET LOCAL app.*` từ `ActionContext`; lệnh nạp tài liệu dùng role sở hữu. Test khẳng định hai lớp cho cùng kết quả.
6. **Khóa theo hội thoại** bằng advisory lock của PostgreSQL (`pg_advisory_xact_lock(conversation_id)`) thay khóa trong tiến trình. *(Sửa bởi ADR-017: dùng `pg_advisory_lock` mức session giữ suốt một lượt graph, nhả trong `finally`; khóa mức transaction chỉ dùng cho hạn mức theo nhân viên.)*
7. **Đánh giá**: seed một lần vào database mẫu `helpdesk_seed`; mỗi lượt chạy tạo `CREATE DATABASE run_<id> TEMPLATE helpdesk_seed`, chạy, chấm, xóa. Chạy song song = nhiều database. Tốc độ sao chép **chưa đo** — đo trong spike tuần 1; nếu quá chậm, phương án dự phòng là xóa dữ liệu nghiệp vụ và nạp lại từ bản dump nhỏ.
8. Test: unit test chạy trong transaction rollback trên database test; test cần commit thật (eval, checkpointer) dùng database sao từ template.
9. Chưa dùng Alembic: CSDL tạo lại từ models + DDL bổ sung (extension, RLS, role) + seed + nạp tài liệu. Alembic là P2. *Cập nhật 2026-12-23:* đã thêm Alembic vì phải giữ liên kết sang hệ thống ngoài (HO-037).

## Alternatives Considered
### Giữ SQLite (ADR-002 cũ)
- Pros: reset tức thì bằng chép file, không cần server.
- Cons: không phản ánh triển khai thật; không có RLS, pgvector; chủ dự án ưu tiên PostgreSQL.
- Rejected.
### SQLite cho đánh giá + PostgreSQL cho demo
- Cons: hai dialect phải test song song, dễ lệch hành vi (khóa, kiểu, tìm kiếm) — kết quả đánh giá không còn đại diện cho hệ thống demo.
- Rejected.
### PostgreSQL cài trực tiếp trên Windows
- Cons: `pgvector` trên Windows phải build bằng công cụ C++; khó tái lập.
- Rejected; Docker đã có sẵn trên máy.
### Xếp hạng từ khóa bằng `ts_rank_cd` hoặc extension BM25 (ví dụ ParadeDB)
- `ts_rank_cd` không phải BM25; extension BM25 thêm image/phụ thuộc lạ.
- Rejected.

## Consequences
- Môi trường phát triển cần Docker Desktop chạy (WSL2). Ổ đĩa ảo của Docker mặc định nằm trên ổ C — nên chuyển sang ổ D trong cài đặt Docker Desktop.
- Thêm khoảng 1,5–2 ngày công (compose, role/RLS, test fixture, cơ chế database mẫu cho eval) so với SQLite.
- Đổi tên/kiểu cột trong ERD (v0.4); bỏ bảng ảo FTS5.
- Đánh đổi được ghi trong báo cáo: reset chậm hơn SQLite nhưng hệ thống đánh giá = hệ thống demo.

## Kết quả spike (2026-12-13)
Chạy thật bằng `scripts/spikes/langgraph_pg_spike.py` (PostgreSQL 17.12 trong Docker trên Windows, database mẫu 17 MB, 31 bảng, khoảng 11 nghìn dòng):
- `CREATE DATABASE … TEMPLATE`: trung vị 55 ms, tối đa 70 ms (10 lần, chiến lược mặc định `WAL_LOG`); `FILE_COPY` 135 ms. `DROP` trung vị 23 ms. Bốn bản sao song song xong trong khoảng 0,4 giây. → Giữ phương án database mẫu, **không cần** phương án dự phòng ở mục 7. Kho tài liệu thật có thể lớn hơn, đo lại khi nạp xong.
- Database mẫu đang có kết nối thì sao chép báo lỗi → `create-template` khóa kết nối vào database mẫu sau khi dựng xong.
- Checkpointer nằm được trong schema `lg` qua tùy chọn kết nối `-c search_path=lg`. **Không** dùng `lg,public`: thiếu schema `lg` thì bảng âm thầm rơi vào `public`.
- `setup()` chỉ chạy bằng `helpdesk_owner`, kết nối phải `autocommit`. `helpdesk_app` chỉ cần `SELECT/INSERT/UPDATE` trên `lg`, không cấp `DELETE`.
