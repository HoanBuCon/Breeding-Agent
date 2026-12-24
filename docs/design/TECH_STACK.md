# TECH_STACK — Công nghệ sử dụng

> Phiên bản 1.1 · 2026-12-19 · Nguồn sự thật về phiên bản: `backend/pyproject.toml` + `backend/uv.lock` và `frontend/package-lock.json`. `backend/requirements.txt` (và `requirements-rag.txt` có nhóm `rag`) là bản xuất từ `uv.lock`, đã khóa phiên bản và có hash, chỉ gồm phụ thuộc chạy (không có công cụ dev), cho ai cài bằng pip (`pip install --require-hashes -r backend/requirements.txt`); sinh lại bằng `make requirements`, CI kiểm không lệch. Lý do chọn và phương án đã loại nằm trong ADR.
>
> Trạng thái: **Đang dùng** = đã cài và có code/test chạy qua · **Dự kiến** = đã chốt trong thiết kế, chưa cài · **Tùy chọn** = P2 hoặc chờ quyết định.

## 1. Tổng quan

| Tầng | Công nghệ chính |
|---|---|
| Giao diện | React, Vite, TypeScript, Tailwind CSS, shadcn/ui |
| API | FastAPI, uvicorn, Server-Sent Events |
| Agent | LangGraph (không dùng LangChain), provider LLM tự viết trên SDK `openai` |
| LLM | DeepSeek qua API tương thích OpenAI |
| An toàn | Rule Checker tất định tự viết, Tool Gateway tự viết |
| Truy xuất tài liệu | BM25 tự viết, `multilingual-e5`, cross-encoder reranker |
| Dữ liệu | PostgreSQL 17, pgvector, SQLAlchemy 2, psycopg 3 |
| Vận hành | Docker Compose, GitHub Actions, uv |

## 2. Backend

| Công nghệ | Phiên bản | Dùng để | Trạng thái | ADR |
|---|---|---|---|---|
| Python | 3.12 | Ngôn ngữ backend | Đang dùng | 002 |
| uv | 0.13 | Quản lý Python, phụ thuộc, lockfile | Đang dùng | 002 |
| SQLAlchemy (sync) | 2.1.10 | ORM, transaction | Đang dùng | 015 |
| psycopg + psycopg-pool | 3.3.10 / 3.3.4 | Driver PostgreSQL, pool cho checkpointer | Đang dùng | 015 |
| pgvector (Python) | 0.5.1 | Kiểu `vector` trong SQLAlchemy | Đang dùng | 015 |
| Pydantic, pydantic-settings | 2.14.4 / 2.16.4 | Kiểm tra dữ liệu, tham số tool, cấu hình `.env` | Đang dùng | 002 |
| argon2-cffi | 25.1.0 | Băm mật khẩu | Đang dùng | — |
| Typer | 0.29.3 | Lệnh `helpdesk-admin` | Đang dùng | — |
| Faker, PyYAML | 40.69.0 (ghim cứng) / 6.0.4 | Dữ liệu mẫu tất định, fixture persona | Đang dùng | — |
| FastAPI | 0.168.1 | REST, SSE theo hội thoại, sinh OpenAPI cho kiểu TypeScript | Đang dùng | 002 |
| Starlette | 1.10.0 | Nền của FastAPI: cookie, CORS, `StreamingResponse` | Đang dùng (kèm FastAPI) | 002 |
| uvicorn | 0.57.0 | Chạy ứng dụng ASGI: `uvicorn helpdesk.server:app` | Đang dùng | 002 |
| python-docx, pypdf | 1.2.0 (MIT) / 6.21.4 (BSD-3) | Đọc Word (.docx) và PDF dạng văn bản khi nạp tài liệu (FR-DOC-02); python-docx kéo thêm lxml | Đang dùng | — |
| itsdangerous | 2.2.0 | Ký cookie phiên và cookie hội thoại | Đang dùng | — |
| PyJWT (`pyjwt[crypto]`, kéo theo `cryptography` 51.0.1) | 2.15.1 | Kiểm chữ ký và claim của ID token khi đăng nhập cổng qua Keycloak; chỉ adapter dùng | Đang dùng | 021 |
| Plugin GLPI samlSSO (cộng đồng, chỉ cài ở GLPI) | 1.4.0 | Nhân viên IT đăng nhập GLPI bằng Keycloak (tùy chọn) | Đã thử, không đi kèm repo | — |
| httpx | 0.29 | HTTP client của adapter GLPI và Keycloak; test dùng `MockTransport` và `TestClient` | Đang dùng | — |

## 3. Agent và LLM

| Công nghệ | Phiên bản | Dùng để | Trạng thái | ADR |
|---|---|---|---|---|
| LangGraph | 1.3.3 | Graph hội thoại, interrupt cho OTP, retry, `Send` | Đang dùng | 016, 017 |
| langgraph-checkpoint-postgres | 3.3.0 | Lưu trạng thái hội thoại vào schema `lg` | Đang dùng | 015, 016 |
| langchain-core | 1.9.4 | Chỉ kiểu message; có mặt vì LangGraph bắt buộc | Đang dùng | 016 |
| openai (SDK) | 3.68.0 | Gọi API tương thích OpenAI | Đang dùng | 004 |
| DeepSeek | `deepseek-flash`, đổi qua `LLM_MODEL` | LLM cho agent và user simulator | Đang dùng (đã gọi thật 2026-12-13) | 004 |
| Model judge khác họ | chưa chọn | Chấm câu trả lời trong đánh giá | Dự kiến: đã có khung chấm (HO-025), chưa chọn model | 009, 014 |

**Cấm thêm**: `langchain`, `langchain-openai`, `langchain-community`, `langchain-deepseek` (import-linter chặn trong CI). Không dùng LangSmith.

## 4. Truy xuất tài liệu

| Công nghệ | Dùng để | Trạng thái | ADR |
|---|---|---|---|
| BM25 tự viết bằng Python | Tìm theo từ khóa trên tập đoạn được phép xem | Đang dùng | 015, 017 |
| `intfloat/multilingual-e5-base` (ONNX, fp32) | Embedding chạy local trên CPU | Đang dùng | 012, 019 |
| `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | Xếp hạng lại, chạy local | Đang dùng | 012, 019 |
| ONNX Runtime + `tokenizers` (<1.0) + `numpy` | Chạy hai model trên bằng CPU, thay PyTorch; nhóm tùy chọn `rag` | Đang dùng | 019 |
| Jina Reranker API | Reranker ngoài | Tùy chọn (P2), chưa làm | 012 |

Thiếu nhóm `rag` thì hệ thống tự chạy ở chế độ `bm25`.

## 5. Dữ liệu

| Công nghệ | Phiên bản | Dùng để | Trạng thái | ADR |
|---|---|---|---|---|
| PostgreSQL | 17 (image `pgvector/pgvector:pg17`) | Nghiệp vụ, tài liệu, trace, checkpoint | Đang dùng | 015 |
| pgvector (extension) | 1.0.0 (theo image) | Vector, quét chính xác, không chỉ mục ANN | Đang dùng | 015 |
| Row-Level Security | có sẵn trong PostgreSQL | Lớp thứ hai chặn đọc tài liệu ngoài phạm vi | Đang dùng | 015, 017 |
| Advisory lock | có sẵn trong PostgreSQL | Khóa theo hội thoại và theo hạn mức nhân viên | Đang dùng | 017 |
| Alembic | xem `backend/uv.lock` | Nâng cấp schema, giữ dữ liệu | Đang dùng | 015 |
| `CREATE DATABASE … TEMPLATE` | có sẵn trong PostgreSQL | Database sạch cho mỗi lượt đánh giá | Đang dùng | 015 |

CSDL dữ liệu mẫu dựng lại từ models và seed (`reset-db`); CSDL cần giữ dữ liệu nâng cấp bằng Alembic (`upgrade-db`, HO-037).

## 6. Giao diện

Thư mục `frontend/`, phiên bản ghim trong `frontend/package.json` và `package-lock.json`.

| Công nghệ | Phiên bản | Dùng để | Trạng thái | ADR |
|---|---|---|---|---|
| React + React DOM | 19.3.1 | Cổng nhân viên, cổng IT, điện thoại mô phỏng | Đang dùng | 002 |
| Vite | 8.4.4 | Dev server (proxy `/api`), build | Đang dùng | 002 |
| TypeScript | 5.9.3 (strict) | Ngôn ngữ giao diện; 5.x vì `openapi-typescript` và `typescript-eslint` chưa nhận 6/7 | Đang dùng | 002 |
| Tailwind CSS | 4.3.5 (`@tailwindcss/vite`) | Giao diện | Đang dùng | 002 |
| shadcn/ui | không có phiên bản (mã chép vào `src/components/ui/`) | Button, Input, Card, Badge viết theo kiểu shadcn: `@radix-ui/react-slot` 1.5.3, `class-variance-authority` 0.7.1, `clsx` 2.1.1, `tailwind-merge` 3.7.3, `lucide-react` 1.93.0 | Đang dùng (viết tay, chưa chạy CLI shadcn) | 002 |
| Radix Dialog | 1.3.6 (`@radix-ui/react-dialog`) | Hộp thoại xác nhận (`components/ui/dialog.tsx`, `ConfirmDialog`): giữ focus, Esc, vai trò `dialog` | Đang dùng | — |
| TanStack Query | 5.108.7 | Gọi API, cache phía client | Đang dùng | 002 |
| React Router | 7.18.7 (`react-router-dom`) | Định tuyến phía client | Đang dùng | — |
| react-markdown | 10.1.0 | Hiển thị câu trả lời của agent; không HTML thô, không ảnh, link theo allowlist (NFR-SEC-07) | Đang dùng | — |
| openapi-typescript | 7.13.0 | Sinh kiểu TypeScript từ OpenAPI (`src/api/schema.d.ts`) | Đang dùng | 002 |
| Vitest + Testing Library + jsdom | 5.1.2 / 16.3.3 / 31.3.0 | Test giao diện | Đang dùng | — |
| ESLint + typescript-eslint | 10.17.0 / 8.76.0 | Lint | Đang dùng | — |
| Prettier | 3.10.3 | Định dạng, 120 cột; `npm run lint` kiểm, `npm run format` sửa | Đang dùng | — |
| Node.js | 24.22 (máy phát triển) | Chỉ cần khi chạy hoặc build giao diện | Đang dùng | 002 |

## 7. Chất lượng và vận hành

| Công nghệ | Phiên bản | Dùng để | Trạng thái |
|---|---|---|---|
| pytest | 9.2.0 | Unit test và test tích hợp trên PostgreSQL thật | Đang dùng |
| ruff | 0.17.7 | Định dạng và lint | Đang dùng |
| pyright | 1.1.414 | Kiểm tra kiểu | Đang dùng |
| import-linter | 2.17 | Ép phân tầng và cấm gói LangChain | Đang dùng |
| Docker Compose | 2.1 trở lên (cờ `--wait`) | Chạy PostgreSQL (dev, demo); tùy chọn cả bốn service | Đang dùng |
| Image nền `python:3.12-slim-bookworm`, `node:24-bookworm-slim` | theo thẻ | `Dockerfile`; uv 0.13.13 cài bằng pip trong tầng build | Đã viết, chưa build thử |
| GNU Make | 4.0 trở lên (đã thử 4.4.1 ezwinports và 4.3 mingw32-make) | `Makefile`: khởi động nhanh, lệnh tiện ích (NFR-PORT-02) | Đang dùng |
| GitHub Actions | — | CI: lint, kiểu, phân tầng, test | Đang dùng |

### GNU Make (NFR-PORT-02)
- **Lý do:** một nơi liệt kê lệnh (`make` không tham số in danh sách tiếng Việt), không thêm phụ thuộc Python hay npm, quen thuộc, và là công cụ duy nhất trong nhóm này có sẵn trên Linux. Recipe chỉ gọi lệnh đa nền tảng (`uv`, `npm`, `docker compose`, `git`); logic phức tạp nằm trong `scripts/*.py` (`sync_env.py`, `make_help.py`, chỉ thư viện chuẩn).
- **Cài:** Windows 11 `winget install ezwinports.make` (hoặc `mingw32-make` có sẵn trong bộ MinGW); Linux `sudo apt install make` hoặc tương đương. Kiểm bằng `make --version`.
- **Không có Make vẫn chạy được:** mỗi target là lệnh gốc; `make -n <target>` in ra đúng các lệnh đó, và CI gọi lệnh gốc chứ không qua Make. Bảng đối chiếu ở `docs/handover/HO-016-makefile-dong-bo-env.md`.
- `Makefile` dùng cuối dòng LF (khai báo ở `.gitattributes`) vì Make trên Linux không chịu CRLF.

## 8. Chờ quyết định
Email thử (Mailpit), OTP qua Telegram và triển khai trên VPS mới là đề xuất, chưa thuộc Tech Stack.

## 9. Quy tắc thay đổi
1. Thêm hoặc đổi thư viện: cập nhật bảng này trong cùng thay đổi với `pyproject.toml`/`package.json`.
2. Đổi một thành phần có ADR: viết ADR mới thay thế.
3. Trước khi thêm, xét thư viện chuẩn và phụ thuộc đã có.
