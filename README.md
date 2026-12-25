# Agent 67

![47](assets/47.png)

Hệ thống AI Agent hỗ trợ tiếp nhận và xử lý yêu cầu IT helpdesk trong doanh nghiệp

Tài liệu kỹ thuật: [docs/](docs/README.md).

## Khởi động nhanh
Cần Docker Desktop, [uv](https://docs.astral.sh/uv/), Node 20.12 trở lên và GNU Make 4 trở lên (Windows: `winget install ezwinports.make`).
Hướng dẫn đầy đủ: [cài đặt](docs/guides/INSTALL.md), [sử dụng](docs/guides/USER_GUIDE.md), [kịch bản demo](docs/guides/DEMO.md).

```
make quickstart   # cài phụ thuộc, đồng bộ .env (hỏi trước khi ghi), bật PostgreSQL
make db-reset     # tạo database và dữ liệu mẫu (hỏi xác nhận trước khi xóa)
make demo         # build rồi chạy tất cả tại http://127.0.0.1:8000
make try          # hoặc: dùng thử trên database riêng đã có sẵn ticket, phê duyệt
```

Chạy Core, Agent 67, worker và PostgreSQL thành các service riêng bằng Docker: [INSTALL mục 9](docs/guides/INSTALL.md).

Khi sửa code: `make api` và `make web` ở hai cửa sổ, giao diện tại `http://localhost:5173`.

- `make` không tham số liệt kê mọi lệnh; `make -n <lệnh>` in ra lệnh gốc tương ứng nên không có Make vẫn chạy được (xem [HO-016](docs/handover/HO-016-makefile-dong-bo-env.md)).
- `make env` chỉ thêm biến còn thiếu vào `.env`, không đổi giá trị đã có, và luôn hỏi trước.
- Không có `LLM_API_KEY` thì ứng dụng vẫn chạy, nhưng trợ lý không trả lời: mỗi lượt chat được chuyển cho kỹ thuật viên.
