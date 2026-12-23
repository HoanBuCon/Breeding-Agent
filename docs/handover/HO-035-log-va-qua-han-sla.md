# HO-035 — Log có mã yêu cầu và đánh dấu ticket quá hạn SLA

> Ngày: 2026-12-23 · Nhánh: `fix/logging-and-sla-sweep` · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Lần theo được một yêu cầu trong log; ticket quá hạn mà không ai chạm vào vẫn được cảnh báo.
- Truy vết: NFR-OBS-01, FR-TKT-07, NFR-EXT-02.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Bật log | `core/logging.py`, `api/app.py` | Gọi khi API khởi động. Gồm log của uvicorn; tắt access log của uvicorn và dòng INFO của `httpx` và `httpx2` (tên logger của thư viện mà client LLM đang dùng) |
| Mã yêu cầu | `api/security.py` (`RequestIdMiddleware`), `api/errors.py` | Mỗi yêu cầu một dòng: method, mẫu route, mã HTTP, thời gian. Phản hồi 500 nay cũng có `X-Request-ID` |
| Mã hội thoại | `agent/runtime.py` (`_lock`) | Gắn trong lúc giữ khóa hội thoại; lượt bỏ dở vì lỗi LLM ghi `turn given up`, chỉ kèm loại lỗi |
| Quá hạn SLA | `services/ticket_lifecycle.py`, `services/tickets.py` (`is_breached`), `services/ticket_portal.py` | Tác vụ vòng đời ghi cờ và sự kiện; cổng tính lúc đọc nên không phải chờ tác vụ |
| Test chặn | `tests/unit/policy/test_engine.py`, `tests/unit/agent/test_llm_contract.py` | Thao tác không có quy tắc phải khai lý do; prompt và schema tool phải giống bản đã đo |
| CI | `.github/workflows/ci.yml` | `ruff` kiểm cả `scripts/`, như `make check` |

## 3. Quyết định trong lúc làm
- Log theo mẫu route (`/phone/{token}`), vì đường dẫn thật chứa token trang điện thoại và query chứa từ khóa tìm. Trước đây access log của uvicorn in cả hai.
- JSON chỉ dùng ASCII (chữ có dấu thành `\uXXXX`): stderr chuyển hướng ra file trên Windows không phải UTF-8.
- CLI (`helpdesk-admin`) không bật log JSON, vì người đọc trực tiếp.
- `mark_overdue_tickets` trả danh sách số ticket thay vì số lượng, để CLI in ra.

## 4. Cách chạy và kiểm chứng
```
uv run pytest -q
uv run helpdesk-admin close-resolved-tickets
```
- Backend chạy ba phần song song: 2509 + 971 + 48 test đạt, 1 bỏ qua (symlink trên Windows). Sau đó thêm một test cho dòng `turn given up`; lượt đủ trên bản cuối là CI. `ruff`, `pyright`, `lint-imports` sạch.
- Thử làm sai 19 điều kiện: đều đỏ.
- Chạy uvicorn thật, không có khóa LLM: mã trong log trùng `X-Request-ID`, không có token hay query; một ticket chỉnh cho quá hạn được đánh dấu ở lần khởi động sau, kèm một sự kiện.
- Chạy với LLM thật (2026-12-23, kịch bản demo): dòng log trong lượt chat có `conversation_id`.
- **Chưa kiểm chứng:** Linux.

## 5. Hạn chế
- Không có bộ lập lịch: cờ và sự kiện trong CSDL chỉ được ghi khi API khởi động, khi chạy lệnh, hoặc khi ticket đổi trạng thái. Thời điểm sự kiện là lúc ghi, không phải lúc quá hạn.
- Hai dòng đầu của uvicorn in trước khi log được bật nên vẫn là chữ thường.

## 6. Điểm cần chú ý cho người làm tiếp
- Đổi prompt hoặc mô tả tool thì `test_llm_contract` đỏ. Đo lại trên tập `dev` trước, rồi mới cập nhật `llm_contract.json` (lệnh ở đầu file test).
- Không đưa nội dung người dùng vào log; `extra=` được in nguyên.
