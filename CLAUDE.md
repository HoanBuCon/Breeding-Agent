# CLAUDE.md — IT Helpdesk Agent (codebase)

Hệ thống helpdesk IT nội bộ mô phỏng + AI Agent (LLM qua API tương thích OpenAI, mặc định DeepSeek) tiếp nhận và xử lý yêu cầu, có Rule Checker tất định và bộ đánh giá.

## Đọc trước khi code
1. `docs/requirements/SRS.md` — dịch vụ SV-xx, quy tắc BR-xx, FR/NFR, mức ưu tiên P0/P1/P2.
2. `docs/design/ARCHITECTURE.md` — phân tầng, quy tắc phụ thuộc, cấu trúc thư mục.
3. `docs/design/AGENT_AND_POLICY.md` — tool, Tool Gateway, Rule Checker, lớp LLM.
4. `docs/design/ERD.md` — bảng, cột, enum. Tên trong code phải khớp tài liệu này.
5. `docs/decisions/` — không quyết định lại điều đã có ADR; muốn đổi thì viết ADR mới thay thế.

## Bất biến kiến trúc (không được phá)
- Chỉ `services/` ghi CSDL. Router API và tool của agent gọi services, không tự ghi.
- Mọi service thay đổi dữ liệu nhận `ActionContext`, gọi `PolicyEngine.check()` trước khi ghi, ghi `audit_log` trong cùng transaction.
- Tool của agent **không** nhận tham số danh tính người yêu cầu; danh tính lấy từ `ActionContext` do server dựng.
- OTP và mật khẩu không bao giờ đi qua LLM, không nằm trong `messages`, log hay audit.
- `now()` và số ngẫu nhiên chỉ lấy qua `Clock` / `Rng` (để test và đánh giá tái lập được).
- Tên model, base_url, giá token đọc từ cấu hình — không hardcode.

## Quy ước
- Python 3.12, quản lý bằng `uv`; định dạng/lint `ruff`; kiểm tra kiểu `pyright`; test `pytest`.
- Mỗi quy tắc BR-xx có test cho phép và test chặn. Test không được gọi LLM thật (dùng `FakeProvider`); test gọi API thật đánh dấu `@pytest.mark.llm`.
- Frontend: React + Vite + TypeScript + Tailwind + shadcn/ui; kiểu API sinh từ OpenAPI, không viết tay.
- Giao diện và nội dung hội thoại bằng tiếng Việt; tên biến, bảng, cột, log bằng tiếng Anh.
- Dữ liệu chỉ là dữ liệu giả do `helpdesk.seed` sinh. Không đưa dữ liệu người thật vào repo.
- Repo này **public**: không commit `.env`, khóa API, thông tin cá nhân, ghi chú khảo sát.
- Đánh giá agent: chỉ tinh chỉnh trên split `dev`; split `test` chỉ chạy khi đã đóng băng cấu hình (xem `docs/testing/EVALUATION_PLAN.md` §6).
