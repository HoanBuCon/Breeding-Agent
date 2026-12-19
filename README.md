# Agent 67

![47](assets/47.png)

Hệ thống AI Agent hỗ trợ tiếp nhận và xử lý yêu cầu IT helpdesk trong doanh nghiệp

Tài liệu kỹ thuật: [docs/](docs/README.md).

## Khởi động nhanh
Cần Docker Desktop, [uv](https://docs.astral.sh/uv/), Node 20.12 trở lên và GNU Make 4 trở lên (Windows: `winget install ezwinports.make`).

```
make quickstart   # cài phụ thuộc, đồng bộ .env (hỏi trước khi ghi), bật PostgreSQL
make db-reset     # tạo database và dữ liệu mẫu (hỏi xác nhận trước khi xóa)
make api          # cửa sổ 1: API tại http://127.0.0.1:8000
make web          # cửa sổ 2: giao diện tại http://localhost:5173
```

- `make` không tham số liệt kê mọi lệnh; `make -n <lệnh>` in ra lệnh gốc tương ứng nên không có Make vẫn chạy được (xem [HO-016](docs/handover/HO-016-makefile-dong-bo-env.md)).
- `make env` chỉ thêm biến còn thiếu vào `.env`, không đổi giá trị đã có, và luôn hỏi trước.
- Chat với agent bằng LLM thật cần điền `LLM_API_KEY` trong `.env`.
