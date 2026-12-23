# Cài đặt và chạy Agent 67

Tài liệu cho người chưa từng xem dự án. Đã chạy từ bản clone sạch trên Windows 11 (2026-12-22). Trên Linux mới chạy trong container Debian bookworm (Make 4.3, Node 24.24, uv 0.13.13) nối tới PostgreSQL bên ngoài: cài phụ thuộc, `.env`, `make db-reset`, `make demo` chạy được; **chưa kiểm** phần Docker (`make db-up`) và giao diện trên trình duyệt.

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
make setup        # cài phụ thuộc
make env          # tạo hoặc bổ sung .env (hỏi trước, gõ y)
```

Mở `.env` và đặt các giá trị ở mục 4. Làm **trước** bước sau, vì mật khẩu database được ghi vào dữ liệu PostgreSQL ở lần tạo container đầu tiên. Sau đó:

```
make db-up        # bật PostgreSQL
make db-reset     # tạo database DB_NAME và dữ liệu mẫu (hỏi xác nhận, gõ y)
make demo         # build giao diện rồi chạy một tiến trình tại http://127.0.0.1:8000
```

Mở `http://127.0.0.1:8000`. Dừng bằng Ctrl+C.

- `make quickstart` gộp `setup`, `env`, `db-up`, nên container được tạo ngay với mật khẩu mẫu. Chỉ dùng khi chấp nhận mật khẩu mẫu hoặc đã có `.env`.
- Không có terminal tương tác (script, CI) thì `make env` không ghi gì và báo lỗi; dùng `make env ARGS=--yes`.
- `make db-reset` **xóa toàn bộ dữ liệu** của database ghi ở `DB_NAME` rồi nạp lại dữ liệu mẫu.
- Cổng 8000 bận: `make demo PORT=8010`.

### Nâng cấp từ bản trước
Cập nhật mã nguồn, `make setup`, rồi `make db-upgrade` (`helpdesk-admin upgrade-db`). Lệnh giữ nguyên dữ liệu, chạy lại không đổi gì, và từ chối CSDL không đúng schema của v0.3.0 hoặc của một phiên bản nó biết. Nên sao lưu trước. API, chat và worker không khởi động khi CSDL chưa nâng cấp.

## 3. Không có Make

Trong PowerShell, ở thư mục gốc:

```powershell
uv sync --project backend --locked
npm ci --prefix frontend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Sửa .env theo mục 4 rồi mới chạy tiếp
docker compose up -d --wait db
uv run --directory backend helpdesk-admin reset-db
npm run build --prefix frontend
uv run --directory backend uvicorn helpdesk.server:app --host 127.0.0.1 --port 8000
```

Trong shell Linux, thay dòng tạo `.env` bằng `cp -n .env.example .env`.

## 4. Cấu hình `.env`

`.env` không được đưa lên git. `make env` chỉ thêm biến còn thiếu, không đổi giá trị đã có.

| Biến | Cần làm gì |
|---|---|
| `LLM_API_KEY` | Khóa thật của nhà cung cấp theo `LLM_BASE_URL`, cần để trợ lý trả lời. Để rỗng thì ứng dụng vẫn chạy (xem dưới bảng) |
| `LLM_BASE_URL`, `LLM_MODEL` | Mặc định DeepSeek; đổi được sang API tương thích OpenAI |
| `LLM_DAILY_BUDGET_USD` | Trần chi phí mỗi ngày |
| `DB_ADMIN_PASSWORD`, `DB_OWNER_PASSWORD`, `DB_APP_PASSWORD` | Đổi khỏi giá trị mẫu **trước khi** tạo container lần đầu |
| `APP_SECRET_KEY` | Đổi thành chuỗi ngẫu nhiên: `uv run --no-project python -c "import secrets; print(secrets.token_hex(32))"` |
| `DB_PORT`, `DB_NAME` | Đổi khi cổng 15432 bận hoặc muốn database riêng |
| `COMPOSE_PROJECT_NAME` | Mặc định `helpdesk-agent`. Máy đã có một bản clone khác đang dùng container này thì đặt tên khác (kèm `DB_PORT` khác) để có container và dữ liệu riêng |
| `TICKET_DESK`, `IDENTITY_PROVIDER` | Để mặc định `core`, `simulated`: không cần hệ thống nào khác. Đổi giá trị ở đây không chuyển dữ liệu; CSDL ghi lại cặp đang dùng và ứng dụng không khởi động khi hai bên khác nhau |
| `DEMO_MODE` | `true` để có nút đăng nhập nhanh và trang điện thoại mô phỏng. Không bật khi có người dùng thật |

Muốn xem thử mà chưa có khóa: để `LLM_API_KEY` rỗng. Lúc khởi động log có một dòng cảnh báo `LLM_API_KEY is empty`. Các trang của nhân viên và của IT, nhật ký và điện thoại mô phỏng vẫn dùng được; trò chuyện không được trợ lý trả lời: hệ thống xin lỗi và tạo ticket chuyển kỹ thuật viên, giống khi không gọi được LLM, và không gọi mạng. Các lệnh đánh giá (`helpdesk-eval`) cần gọi LLM thì vẫn dừng ngay với lỗi `LLM API key is empty`.

## 5. Phát triển giao diện

Hai cửa sổ: `make api` và `make web`, mở `http://localhost:5173`. Đổi cổng API thì đặt biến môi trường `API_TARGET` cho `make web` (ví dụ `http://127.0.0.1:8010`).

Nếu đã có `frontend/dist`, API cũng phục vụ bản build đó ở cổng của nó. Bản build không tự cập nhật: chạy lại `make build`, và khởi động lại API nếu lúc nó khởi động chưa có `frontend/dist`.

## 6. Tìm kiếm tài liệu bằng mô hình cục bộ (tùy chọn)

Mặc định `RETRIEVAL_MODE=bm25`, không cần tải gì. Muốn dùng embedding và reranker (cần thêm khoảng 2,5 GB RAM):

```
make models     # cài nhóm rag và tải model (hỏi trước)
```

Đặt `RETRIEVAL_MODE=hybrid_rerank` (và `HF_HOME` nếu muốn lưu model ở ổ khác) rồi chạy `make db-docs`. `make setup` gỡ nhóm `rag`, khi đó chạy lại `make models`. Phần này **không được chạy lại** khi viết tài liệu; chi tiết ở [HO-020](../handover/HO-020-truy-xuat-lai-va-reranker.md).

## 7. Dùng GLPI làm nơi xử lý ticket (tùy chọn)

Mặc định không cần phần này. Đã thử với GLPI 12.0.3; bản khác chưa thử. Sao lưu CSDL trước.

1. Trong GLPI: bật API v2, tạo OAuth client kiểu mật khẩu và một tài khoản dịch vụ riêng, không phải quản trị. Quyền cần có: xem mọi ticket, tạo, sửa, đổi ưu tiên, thêm bình luận trên mọi ticket, đọc bình luận nội bộ, đọc người dùng và danh mục. Không cấp quyền xóa, duyệt hay quản lý người dùng. Tắt tự đóng ticket của GLPI.
2. Tên đăng nhập ở GLPI phải trùng với tên đăng nhập ở đây thì người yêu cầu và người xử lý mới được gắn đúng.
3. Điền các biến `GLPI_*` trong `.env`, giữ `TICKET_DESK=core`, rồi dừng API và worker.
4. Trong `backend/`: `uv run helpdesk-admin switch-desk --to glpi`. Lệnh kiểm kết nối, đẩy các ticket đang mở, đối chiếu rồi mới chuyển. Có ticket lệch thì giữ nguyên chế độ cũ và liệt kê ticket đó. `--include-closed` đẩy cả ticket đã đóng.
5. Đặt `TICKET_DESK=glpi`, kiểm bằng `uv run helpdesk-admin integration-check`, chạy lại API và mở thêm cửa sổ cho `make worker`. Worker dừng thì hai bên ngừng đồng bộ, phần còn lại vẫn chạy.

Quay về: dừng API và worker, `uv run helpdesk-admin switch-desk --to core`, đặt lại `TICKET_DESK=core`. Bình luận nội bộ ở GLPI không mang về. Không sửa `TICKET_DESK` bằng tay mà bỏ qua lệnh: ứng dụng sẽ không khởi động.

## 8. Dùng Keycloak làm hệ thống tài khoản (đang làm dở)

Mặc định không cần phần này. Đã thử với Keycloak 26.8.4; bản khác chưa thử. Ở chế độ này **API và cổng web không khởi động** vì chưa có đăng nhập OIDC; chỉ `helpdesk-admin chat` và worker chạy được. Chưa có lệnh chuyển một CSDL đang dùng sang chế độ này, nên chỉ thử trên CSDL riêng.

1. Trong Keycloak: tạo nhóm cấp cao nhất trùng mã nhóm ở đây, người dùng trùng tên đăng nhập, và hai tài khoản dịch vụ với quyền theo [đặc tả](../requirements/INTEGRATION_SRS.md) mục 4.3. Không gán `manage-users`, `view-users` hay `realm-admin`.
2. Điền các biến `KEYCLOAK_*` trong `.env` và đặt `IDENTITY_PROVIDER=keycloak`. CSDL phải ghi cùng giá trị này; lệnh `switch-identity` chưa có, nên trên CSDL thử chạy bằng tài khoản `helpdesk_owner` câu `UPDATE integration_state SET identity_provider = 'keycloak';`.
3. Trong `backend/`: `uv run helpdesk-admin integration-check` đọc thử một người dùng và một nhóm.
4. Kiểm quyền bằng một người dùng thử (trong `agent67-managed`) và một người đặc quyền thử:

```
uv run helpdesk-admin verify-keycloak-permissions --user <tên đăng nhập> --privileged-id <id trong Keycloak> --privileged-group <mã nhóm người đó đang ở>
```

Lệnh chỉ gửi những yêu cầu mà nếu lỡ được chấp nhận cũng không đổi gì đáng kể, trừ việc ngắt phiên và xóa bộ đếm khóa của hai người thử. `--managed-group-id` và `--privileged-group-id` thêm hai phép thử tự đưa người vào nhóm. Mã thoát khác 0 khi có phép trượt.

## 9. Sự cố thường gặp

| Hiện tượng | Nguyên nhân và cách xử lý |
|---|---|
| Trợ lý chỉ xin lỗi và chuyển kỹ thuật viên | `LLM_API_KEY` rỗng (log khởi động có cảnh báo) hoặc không gọi được LLM. Sửa `.env` rồi khởi động lại |
| Không khởi động được, báo `not_ready`, "chưa ghi số phiên bản schema" hoặc "schema đã cũ" | Chạy `make db-upgrade`. Xem mọi điều kiện bằng `uv run --directory backend helpdesk-admin integration-check` |
| Ticket không sang GLPI hoặc không cập nhật | Quản trị IT mở trang **Đồng bộ**: xem lần chạy cuối và lỗi từng ticket. Lần chạy cuối quá cũ thì worker đã dừng |
| Trang báo lỗi, cần tìm nguyên nhân | Lấy `X-Request-ID` trong phản hồi (DevTools, tab Network) rồi tìm giá trị đó ở trường `request_id` trong log của API; mỗi dòng log là một JSON |
| Cuối log của Make có `make: *** [Makefile...: api] Error` | Make chỉ báo lệnh con thất bại; đọc các dòng lỗi phía trên |
| Lệnh Docker từ một bản clone khác tác động lên container cũ, hoặc đăng nhập database thất bại | Mọi bản clone dùng tên dự án Compose `helpdesk-agent` nên chung container và dữ liệu; mật khẩu trong dữ liệu là của lần tạo đầu (suy ra từ cách Compose hoạt động, chưa tái hiện). Đặt `COMPOSE_PROJECT_NAME` và `DB_PORT` riêng, hoặc dùng chung mật khẩu và chỉ khác `DB_NAME` |
| Trang đã mở báo lỗi khi vào Hàng đợi sau khi build lại | Tên file của bản build đã đổi. Tải lại trang (F5). Suy ra từ cách hoạt động, chưa tái hiện |

Các sự cố khác chưa được ghi nhận khi kiểm.
