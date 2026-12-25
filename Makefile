# Lệnh tắt cho dự án. Chạy từ thư mục gốc của repo; cần GNU Make 4+, uv, Node 20.12+, Docker.
# Mọi lệnh đều có cách chạy tay tương đương (xem docs/handover/HO-016-makefile-dong-bo-env.md).
# Recipe chỉ gọi uv, npm, docker, git để chạy được trên Windows (PowerShell, Git Bash) và Linux;
# phần phức tạp nằm trong scripts/*.py. Không target nào gọi LLM.

.DEFAULT_GOAL := help

PY := uv run --no-project --python 3.12 python
BACKEND := uv run --directory backend

# Cổng của API: make demo PORT=8010
PORT ?= 8000

.PHONY: help quickstart setup env env-check db-up db-stop db-reset db-docs models demo-accounts api web build demo \
	check check-backend check-web test test-web format openapi requirements db-upgrade worker \
	stack-up stack-stop stack-logs try try-reset

help: ## Hiện danh sách lệnh này
	@$(PY) scripts/make_help.py

##@ Khởi động nhanh
quickstart: ## Sau khi clone: setup, env, db-up (bước hỏi xác nhận vẫn hỏi)
	@$(MAKE) --no-print-directory setup
	@$(MAKE) --no-print-directory env
	@$(MAKE) --no-print-directory db-up
	@$(PY) scripts/make_help.py --next-steps

setup: ## Cài phụ thuộc backend (uv sync --locked) và frontend (npm ci)
	uv sync --project backend --locked
	npm ci --prefix frontend

env: ## Đồng bộ .env theo .env.example: thêm biến thiếu, hỏi trước, không đổi giá trị cũ (ARGS=--yes: không hỏi)
	@$(PY) scripts/sync_env.py $(ARGS)

env-check: ## Chỉ kiểm .env có đủ biến của .env.example không (không ghi; thiếu thì mã thoát 1)
	@$(PY) scripts/sync_env.py --check

##@ Cơ sở dữ liệu
db-up: ## Bật PostgreSQL trong Docker và chờ sẵn sàng (giữ dữ liệu)
	docker compose up -d --wait db

db-stop: ## Dừng container PostgreSQL của dự án (không xóa container, không xóa dữ liệu)
	docker compose stop db

db-reset: ## XÓA và tạo lại database DB_NAME rồi nạp dữ liệu mẫu (hỏi xác nhận)
	$(BACKEND) helpdesk-admin reset-db

db-upgrade: ## Nâng schema của database DB_NAME lên bản mã hiện tại, giữ dữ liệu
	$(BACKEND) helpdesk-admin upgrade-db

db-docs: ## Nạp lại knowledge/*.md vào database (không xóa dữ liệu khác)
	$(BACKEND) helpdesk-admin ingest-docs

models: ## Cài nhóm rag (onnxruntime) và tải model embedding + reranker về cache (hỏi trước; make setup gỡ nhóm rag)
	uv sync --project backend --locked --extra rag
	$(BACKEND) helpdesk-admin fetch-models

demo-accounts: ## In tài khoản demo và mật khẩu chung (cần DEMO_MODE=true)
	$(BACKEND) helpdesk-admin demo-accounts

##@ Chạy ứng dụng (mỗi lệnh một cửa sổ, Ctrl+C để dừng)
api: ## API tại http://127.0.0.1:8000 (PORT=... để đổi cổng)
	$(BACKEND) uvicorn helpdesk.server:app --host 127.0.0.1 --port $(PORT) --no-proxy-headers

web: ## Giao diện tại http://localhost:5173 (proxy /api sang 127.0.0.1:8000)
	npm run dev --prefix frontend

worker: ## Tiến trình nền cho tích hợp (chỉ một worker hoạt động, Ctrl+C để dừng)
	$(BACKEND) helpdesk-admin run-worker

build: ## Build giao diện vào frontend/dist (API sẽ phục vụ bản này tại /)
	npm run build --prefix frontend

demo: build ## Build rồi chạy một tiến trình, giao diện và API tại http://127.0.0.1:8000
	$(BACKEND) uvicorn helpdesk.server:app --host 127.0.0.1 --port $(PORT) --no-proxy-headers

##@ Tự tay dùng thử (database riêng helpdesk_demo, không đụng tới DB_NAME trong .env)
# Biến môi trường thắng .env, nên hai lệnh này luôn chạy với CSDL demo và hệ thống mô phỏng.
try try-reset: export DB_NAME := helpdesk_demo
try try-reset: export DEMO_MODE := true
try try-reset: export TICKET_DESK := core
try try-reset: export IDENTITY_PROVIDER := simulated
try try-reset: export AGENT_DB_NAME :=
try try-reset: export AGENT_BASE_URL :=

try: db-up build ## Dùng thử toàn hệ thống tại http://127.0.0.1:8000, tự tạo CSDL demo ở lần đầu, giữ dữ liệu bạn đã thao tác
	$(BACKEND) helpdesk-admin create-demo --if-missing
	$(BACKEND) helpdesk-admin upgrade-db
	$(BACKEND) uvicorn helpdesk.server:app --host 127.0.0.1 --port $(PORT) --no-proxy-headers

try-reset: db-up ## XÓA và tạo lại riêng CSDL demo về dữ liệu ban đầu (hỏi xác nhận; dừng make try trước)
	$(BACKEND) helpdesk-admin create-demo

##@ Bốn service bằng Docker (docs/guides/INSTALL.md mục 9)
stack-up: ## Build rồi bật PostgreSQL, core và agent67; giao diện tại http://127.0.0.1:8000
	docker compose up -d --build --wait db core agent67

stack-stop: ## Dừng core, worker và agent67 (giữ PostgreSQL và dữ liệu)
	docker compose stop core worker agent67

stack-logs: ## Xem log của core và agent67 (Ctrl+C để thoát)
	docker compose logs -f core agent67

##@ Kiểm tra (không gọi LLM)
check: check-backend check-web ## Toàn bộ các bước của CI (cần PostgreSQL đang chạy)

check-backend: ## Như job backend của CI: format, ruff, pyright, lint-imports, pytest
	uv sync --project backend --locked
	$(BACKEND) ruff format --check . ../scripts
	$(BACKEND) ruff check . ../scripts
	$(BACKEND) pyright
	$(BACKEND) lint-imports
	$(BACKEND) python ../scripts/export_openapi.py --internal ../docs/api
	git diff --exit-code -- docs/api
	$(BACKEND) pytest

check-web: ## Như job frontend của CI: api:sync + git diff, typecheck, lint, test, build (cần setup)
	npm run api:sync --prefix frontend
	git -C frontend diff --exit-code -- openapi.json src/api/schema.d.ts
	npm run typecheck --prefix frontend
	npm run lint --prefix frontend
	npm test --prefix frontend
	npm run build --prefix frontend

test: ## Chỉ pytest của backend (đặt HELPDESK_TEST_DB để dùng database test riêng)
	$(BACKEND) pytest

test-web: ## Chỉ test của frontend (vitest)
	npm test --prefix frontend

format: ## Tự định dạng code: ruff cho Python, Prettier cho frontend (sửa file)
	$(BACKEND) ruff format . ../scripts
	npm run format --prefix frontend

openapi: ## Sinh lại frontend/openapi.json, schema.d.ts và hợp đồng nội bộ docs/api sau khi đổi API
	npm run api:sync --prefix frontend
	$(BACKEND) python ../scripts/export_openapi.py --internal ../docs/api

requirements: ## Sinh lại backend/requirements*.txt (phiên bản đã khóa, có hash) từ uv.lock sau khi đổi phụ thuộc
	@$(PY) scripts/export_requirements.py
