# ADR-002: Tech stack — Python/FastAPI/SQLite + React/Vite

## Status
Superseded một phần by ADR-015 (CSDL: PostgreSQL thay SQLite, 2026-12-07). Phần frontend và các thư viện backend còn lại giữ nguyên. Bảng công nghệ đầy đủ và phiên bản hiện hành: `docs/design/TECH_STACK.md`.

## Date
2026-12-06

## Context
Cần backend cho nghiệp vụ + agent + API, frontend cho hai cổng (nhân viên, IT) và điện thoại mô phỏng, chạy trên Windows, code chủ yếu do công cụ AI hỗ trợ viết, người cài chỉ cần Python.

## Decision
- **Backend**: Python 3.12, quản lý bằng `uv`; FastAPI; SQLAlchemy 2.x (ORM, typed); Pydantic v2 + pydantic-settings; SQLite (WAL); `openai` SDK cho LLM; pytest, ruff, pyright.
- **Frontend**: React + Vite + TypeScript + Tailwind CSS + shadcn/ui; TanStack Query; kiểu API sinh từ OpenAPI (`openapi-typescript`); chat qua SSE. Build tĩnh, FastAPI phục vụ `web/dist`.
- **Migration**: chưa dùng Alembic ở giai đoạn đầu — CSDL được tạo lại từ models + seed. Thêm Alembic khi cần giữ dữ liệu giữa các phiên bản (P2; đã thêm 2026-12-23, HO-037).

## Alternatives Considered
### FastAPI + Jinja2/HTMX
- Pros: một ngôn ngữ, không có bước build Node.
- Cons: chat stream + nhiều trạng thái giao diện khó làm mượt; giao diện kém "sản phẩm thật".
- Rejected cho phương án chính; giữ làm phương án dự phòng nếu tuần 3 trễ.
### Streamlit / Gradio / Chainlit
- Rejected: trông như demo, khó làm hai cổng có phân quyền; repo Chainlit được GitHub API báo `archived: true` (push cuối 2026-09-18, tra ngày 2026-12-06).
### Django + admin
- Rejected: admin trông không giống helpdesk, trùng chức năng với FastAPI.
### PostgreSQL
- Rejected ở giai đoạn này: cần server; SQLAlchemy giữ đường chuyển đổi.

## Consequences
- Hai ngôn ngữ (Python, TypeScript) → cần quy ước rõ trong CLAUDE.md, và kiểu API sinh tự động để tránh lệch.
- Người cài không cần Node nếu dùng bản `web/dist` đã build (đính kèm khi nộp).
- Python 3.12 cài qua `uv` (máy hiện có 3.11.9) — không ảnh hưởng Python hệ thống.
