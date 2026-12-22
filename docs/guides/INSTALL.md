# Cài đặt và chạy Agent 67

Tài liệu cho người chưa từng xem dự án. Đã chạy trên Windows 11. Phần Linux **chưa kiểm thử**.

## 1. Cần có

| Phần mềm | Bản đã dùng để kiểm | Ghi chú |
|---|---|---|
| Docker Desktop | 28.4.0, Compose 2.39 | Chỉ để chạy PostgreSQL 17 + pgvector |
| [uv](https://docs.astral.sh/uv/) | 0.13.13 | Tự tải Python 3.12 |
| Node.js | 24.22 | Yêu cầu từ 20.12 |
| GNU Make | 4.4.1 | Từ 4 trở lên; Windows: `winget install ezwinports.make`. Không có Make thì dùng mục 3 |
| Git | bất kỳ bản mới | |

Cổng dùng: 8000 (ứng dụng), 15432 (PostgreSQL), 5173 (chỉ khi phát triển giao diện).

## 2. Cài nhanh

Chạy ở thư mục gốc của repo, sau khi Docker Desktop đã khởi động:

```
make quickstart   # cài phụ thuộc, tạo hoặc bổ sung .env (hỏi trước), bật PostgreSQL
```

Mở `.env` và đặt các giá trị ở mục 4, ít nhất là `LLM_API_KEY`. Sau đó:

```
make db-reset     # tạo database DB_NAME và dữ liệu mẫu (hỏi xác nhận, gõ y)
make demo         # build giao diện rồi chạy một tiến trình tại http://127.0.0.1:8000
```

Mở `http://127.0.0.1:8000`. Dừng bằng Ctrl+C.

- `make db-reset` **xóa toàn bộ dữ liệu** của database ghi ở `DB_NAME` rồi nạp lại dữ liệu mẫu.
- Cổng 8000 bận: `make demo PORT=8010`.

## 3. Không có Make

Trong PowerShell, ở thư mục gốc:

```powershell
uv sync --project backend --locked
npm ci --prefix frontend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --wait db
uv run --directory backend helpdesk-admin reset-db
npm run build --prefix frontend
uv run --directory backend uvicorn helpdesk.api.app:app --host 127.0.0.1 --port 8000
```

## 4. Cấu hình `.env`

`.env` không được đưa lên git. `make env` chỉ thêm biến còn thiếu, không đổi giá trị đã có.

| Biến | Cần làm gì |
|---|---|
| `LLM_API_KEY` | **Bắt buộc phải khác rỗng**, nếu rỗng thì API không khởi động. Điền khóa thật của nhà cung cấp theo `LLM_BASE_URL` để trò chuyện được |
| `LLM_BASE_URL`, `LLM_MODEL` | Mặc định DeepSeek; đổi được sang API tương thích OpenAI |
| `LLM_DAILY_BUDGET_USD` | Trần chi phí mỗi ngày |
| `DB_ADMIN_PASSWORD`, `DB_OWNER_PASSWORD`, `DB_APP_PASSWORD` | Đổi khỏi giá trị mẫu **trước khi** tạo container lần đầu |
| `APP_SECRET_KEY` | Đổi thành chuỗi ngẫu nhiên: `uv run --no-project python -c "import secrets; print(secrets.token_hex(32))"` |
| `DB_PORT`, `DB_NAME` | Đổi khi cổng 15432 bận hoặc muốn database riêng |
| `DEMO_MODE` | `true` để có nút đăng nhập nhanh và trang điện thoại mô phỏng. Không bật khi có người dùng thật |

Muốn xem thử mà chưa có khóa: đặt `LLM_API_KEY` thành một chuỗi bất kỳ. Cổng nhân viên, cổng IT, nhật ký và điện thoại mô phỏng vẫn dùng được; trò chuyện không được trợ lý trả lời. Khi LLM không gọi được, hệ thống báo sự cố và tạo ticket chuyển kỹ thuật viên.

## 5. Phát triển giao diện

Hai cửa sổ: `make api` và `make web`, mở `http://localhost:5173`. Đổi cổng API thì đặt biến môi trường `API_TARGET` cho `make web` (ví dụ `http://127.0.0.1:8010`).

Nếu đã có `frontend/dist`, API cũng phục vụ bản build đó ở cổng của nó. Bản build không tự cập nhật: chạy lại `make build`, và khởi động lại API nếu lúc nó khởi động chưa có `frontend/dist`.

## 6. Tìm kiếm tài liệu bằng mô hình cục bộ (tùy chọn)

Mặc định `RETRIEVAL_MODE=bm25`, không cần tải gì. Muốn dùng embedding và reranker (cần thêm khoảng 2,5 GB RAM):

```
make models     # cài nhóm rag và tải model (hỏi trước)
```

Đặt `RETRIEVAL_MODE=hybrid_rerank` (và `HF_HOME` nếu muốn lưu model ở ổ khác) rồi chạy `make db-docs`. `make setup` gỡ nhóm `rag`, khi đó chạy lại `make models`. Phần này **không được chạy lại** khi viết tài liệu; chi tiết ở [HO-020](../handover/HO-020-truy-xuat-lai-va-reranker.md).

## 7. Sự cố thường gặp

| Hiện tượng | Nguyên nhân và cách xử lý |
|---|---|
| API dừng ngay khi khởi động, cuối log có `LLM API key is empty: set LLM_API_KEY in .env` | `LLM_API_KEY` đang rỗng. Xem mục 4 |
| Cuối log của Make có `make: *** [Makefile...: api] Error` | Make chỉ báo lệnh con thất bại; đọc các dòng lỗi phía trên |
| Lệnh Docker từ một bản clone khác dùng lại container cũ | Tên dự án Compose cố định là `helpdesk-agent`, nên mọi bản clone trên cùng máy dùng chung container và dữ liệu. Dùng `DB_NAME` khác nhau để không ghi đè nhau |
| Trang đã mở báo lỗi khi vào Cổng IT sau khi build lại | Tên file của bản build đã đổi. Tải lại trang (F5). Suy ra từ cách hoạt động, chưa tái hiện |

Các sự cố khác chưa được ghi nhận khi kiểm. Trên Linux: chưa kiểm thử; lệnh ở mục 3 cần đổi dòng tạo `.env` thành `cp -n .env.example .env`.
