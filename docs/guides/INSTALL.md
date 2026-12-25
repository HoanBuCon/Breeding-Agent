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

### Dùng thử trên database riêng

```
make try          # chạy tại http://127.0.0.1:8000 trên database helpdesk_demo
make try-reset    # đưa helpdesk_demo về dữ liệu ban đầu (hỏi xác nhận, gõ y)
```

`make try` bật PostgreSQL, build giao diện, tự tạo `helpdesk_demo` ở lần đầu và giữ những gì bạn đã thao tác ở các lần sau. Ngoài người và danh mục mẫu, database này có sẵn ticket ở mọi trạng thái, phê duyệt đang chờ, món đang chờ giao. Khi đang chạy, nút **Đặt lại dữ liệu demo** ở trang đăng nhập làm cùng việc với `make try-reset`, không phải dừng máy chủ (khoảng một phút, mọi người bị đăng xuất). Hai lệnh luôn dùng `helpdesk_demo` với ticket nội bộ và danh tính mô phỏng, không đụng tới `DB_NAME` trong `.env`. Muốn chat với agent vẫn cần khóa LLM trong `.env`.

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
uv run --directory backend uvicorn helpdesk.server:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Trong shell Linux, thay dòng tạo `.env` bằng `cp -n .env.example .env`.

## 4. Cấu hình `.env`

`.env` không được đưa lên git. `make env` chỉ thêm biến còn thiếu, không đổi giá trị đã có.

| Biến | Cần làm gì |
|---|---|
| `LLM_API_KEY` | Khóa thật của nhà cung cấp theo `LLM_BASE_URL`, cần để trợ lý trả lời. Để rỗng thì ứng dụng vẫn chạy (xem dưới bảng) |
| `LLM_BASE_URL`, `LLM_MODEL` | Mặc định DeepSeek; đổi được sang API tương thích OpenAI |
| `LLM_DAILY_BUDGET_USD` | Trần chi phí mỗi ngày |
| `LLM_CONVERSATION_TOKEN_BUDGET` | Số token vào tối đa của một hội thoại (mặc định 600000). Hết thì lượt mới được chuyển cho kỹ thuật viên; 0 là không cho gọi model |
| `DB_ADMIN_PASSWORD`, `DB_OWNER_PASSWORD`, `DB_APP_PASSWORD` | Đổi khỏi giá trị mẫu **trước khi** tạo container lần đầu |
| `APP_SECRET_KEY` | Đổi thành chuỗi ngẫu nhiên: `uv run --no-project python -c "import secrets; print(secrets.token_hex(32))"` |
| `DB_PORT`, `DB_NAME` | Đổi khi cổng 15432 bận hoặc muốn database riêng |
| `COMPOSE_PROJECT_NAME` | Mặc định `helpdesk-agent`. Máy đã có một bản clone khác đang dùng container này thì đặt tên khác (kèm `DB_PORT` khác) để có container và dữ liệu riêng |
| `TICKET_DESK`, `IDENTITY_PROVIDER` | Để mặc định `core`, `simulated`: không cần hệ thống nào khác. Đổi giá trị ở đây không chuyển dữ liệu; CSDL ghi lại cặp đang dùng và ứng dụng không khởi động khi hai bên khác nhau |
| `DEMO_MODE` | `true` để có nút đăng nhập nhanh, trang điện thoại mô phỏng và nút Demo (điện thoại, tài liệu, quyền của cả công ty, xem được khi chưa đăng nhập). Không bật khi có người dùng thật |

Đặt API sau reverse proxy thì khai báo địa chỉ của proxy trong `API_TRUSTED_PROXIES` (danh sách JSON gồm IP hoặc mạng, ví dụ `["127.0.0.1"]`), giữ `--no-proxy-headers` ở lệnh uvicorn, và để proxy nối địa chỉ client (không kèm cổng) vào `X-Forwarded-For`. Hạn mức theo nguồn khi đó tính theo địa chỉ client. Không khai báo thì mọi yêu cầu có header này bị tính chung một nguồn, và log có một dòng cảnh báo.

Bản Docker Compose (mục 9): mọi kết nối từ máy chủ vào `core` mang địa chỉ gateway của mạng Docker, nên người dùng qua một proxy chạy trên máy chủ sẽ chung một hạn mức cho tới khi khai báo gateway đó. Xem địa chỉ bằng `docker network inspect helpdesk-agent_default`, rồi đặt vào `API_TRUSTED_PROXIES`.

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
3. Điền các biến `GLPI_*` trong `.env`, giữ `TICKET_DESK=core`, rồi dừng API và worker. `GLPI_BASE_URL` là địa chỉ máy chủ gọi API; nếu trình duyệt phải dùng địa chỉ khác để mở ticket thì đặt thêm `GLPI_PUBLIC_URL`.
4. Trong `backend/`: `uv run helpdesk-admin switch-desk --to glpi`. Lệnh kiểm kết nối, đẩy các ticket đang mở, đối chiếu rồi mới chuyển. Có ticket lệch thì giữ nguyên chế độ cũ và liệt kê ticket đó. `--include-closed` đẩy cả ticket đã đóng.
5. Đặt `TICKET_DESK=glpi`, kiểm bằng `uv run helpdesk-admin integration-check`, chạy lại API và mở thêm cửa sổ cho `make worker`. Worker dừng thì hai bên ngừng đồng bộ, phần còn lại vẫn chạy.

Quay về: dừng API và worker, `uv run helpdesk-admin switch-desk --to core`, đặt lại `TICKET_DESK=core`. Bình luận nội bộ ở GLPI không mang về. Không sửa `TICKET_DESK` bằng tay mà bỏ qua lệnh: ứng dụng sẽ không khởi động.

## 8. Dùng Keycloak làm hệ thống tài khoản

Mặc định không cần phần này. Đã thử với Keycloak 26.8.4 ở chế độ `start-dev` trên một máy; bản khác, HTTPS và chế độ chạy thật chưa thử.

1. Trong Keycloak: tạo nhóm cấp cao nhất trùng mã nhóm ở đây, thuộc tính người dùng `employeeCode`, nhóm `agent67-managed`, nhóm `privileged` cho người đặc quyền và ba tài khoản dịch vụ với quyền theo [đặc tả](../requirements/INTEGRATION_SRS.md) mục 4.3. Chỉ tài khoản chỉ đọc (`svc-readonly`) được gán hai vai trò `view-users` và `view-clients` của `realm-management` (gán cho service account và thêm vào scope của client, vì Full scope allowed đã tắt); không tài khoản nào được gán `manage-users` hay `realm-admin`.
2. Điền các biến `KEYCLOAK_*` trong `.env`, gồm cả ba cặp client.
3. Trong `backend/`: `uv run helpdesk-admin integration-check` đọc thử bằng từng tài khoản.
4. Kiểm quyền bằng một người dùng thử (trong `agent67-managed`) và một người đặc quyền thử:

```
uv run helpdesk-admin verify-keycloak-permissions --user <tên đăng nhập> --privileged-id <id trong Keycloak> --privileged-group <mã nhóm người đó đang ở>
```

Lệnh kiểm tài khoản khôi phục, việc tài khoản vòng đời không đọc được người đặc quyền, và việc tài khoản chỉ đọc thấy người đặc quyền nhưng mọi lệnh ghi bị từ chối. Nó chỉ gửi những yêu cầu mà nếu lỡ được chấp nhận cũng không đổi gì đáng kể, trừ việc ngắt phiên và xóa bộ đếm khóa của hai người thử. `--managed-group-id` và `--privileged-group-id` thêm hai phép thử tự đưa người vào nhóm. Mã thoát khác 0 khi có phép trượt.

5. Chuyển tài khoản sang Keycloak: dừng API và worker, sao lưu CSDL, rồi chạy

```
uv run helpdesk-admin switch-identity --to keycloak
```

Lệnh tạo hoặc chỉnh người và nhóm ở Keycloak, đọc lại từng người và chỉ ghi chuyển khi khớp hết; chạy lại được. Tài khoản đặc quyền không được ghi: hãy tự tạo ở Keycloak (đúng nhóm, đúng trạng thái bật), lệnh đối chiếu chúng bằng tài khoản chỉ đọc và đặt mật khẩu của chúng là việc của quản trị. Mật khẩu không chuyển được: ai có thiết bị đã đăng ký nhận mật khẩu tạm, người còn lại được liệt kê (dữ liệu demo: `--demo-password` đặt mật khẩu demo chung, cần `DEMO_MODE`). Sau đó đặt `IDENTITY_PROVIDER=keycloak`.

6. Quay lại: dừng API và worker, chạy `uv run helpdesk-admin switch-identity --to simulated`, đặt `IDENTITY_PROVIDER=simulated`. Trạng thái và nhóm được đọc từ Keycloak; người đã nghỉ việc mà còn bật hoặc còn nhóm ở đó làm lệnh dừng lại. Mọi người nhận mật khẩu mới ở đây, ai không có thiết bị thì chưa đăng nhập được.

### Đăng nhập cổng web

Tạo thêm một client cho cổng trong realm:

- Client bí mật (Client authentication bật), chỉ bật **Standard flow**; tắt Direct access grants, Implicit flow, Service accounts và Full scope allowed.
- PKCE bắt buộc `S256`.
- Valid redirect URIs: đúng một địa chỉ, `<PORTAL_PUBLIC_URL>/api/auth/oidc/callback`.
- Bỏ mọi optional client scope (không cấp `offline_access`).

Cấu hình realm:

- Tắt **Forgot password** và **User registration** (Realm settings, Login). Tài khoản dịch vụ không đọc được hai cờ này nên hệ thống **không tự kiểm**; phải kiểm bằng tay (FR-IDP-11).
- User Profile: `employeeCode` chỉ `admin` được xem và sửa. Nếu người dùng sửa được mã của mình thì lần đăng nhập đầu có thể bị gắn nhầm.
- Phiên SSO nghỉ nên từ 30 phút trở lên; không bật xoay vòng refresh token (chưa thử).

Điền `KEYCLOAK_PORTAL_CLIENT_ID`, `KEYCLOAK_PORTAL_CLIENT_SECRET`, `PORTAL_PUBLIC_URL` trong `.env`. `PORTAL_PUBLIC_URL` là đúng địa chỉ gõ trên trình duyệt (`127.0.0.1` và `localhost` là hai địa chỉ khác nhau). `KEYCLOAK_BASE_URL` phải là địa chỉ mà cả trình duyệt và máy chủ cùng dùng, vì ID token ghi địa chỉ đó. Cổng chạy bằng `uvicorn helpdesk.server:app --no-proxy-headers`, **một tiến trình**.

Khi chạy ở chế độ này:

- Cổng không còn form mật khẩu, đăng nhập nhanh hay trang đổi mật khẩu; Keycloak hỏi mật khẩu ở mỗi lần đăng nhập và tự bắt đổi mật khẩu tạm.
- Lần đăng nhập đầu gắn tài khoản Keycloak với nhân viên theo `employeeCode`; sau đó phải khớp cả mã lẫn `sub`. Tên đăng nhập ở Keycloak phải trùng tên đăng nhập ở đây (không phân biệt hoa thường), vì thao tác tài khoản đi theo tên đăng nhập. Quản trị xóa rồi tạo lại tài khoản ở Keycloak thì chạy `uv run helpdesk-admin unlink-identity <mã nhân viên>` để lần đăng nhập sau gắn lại.
- Vô hiệu hóa, ngắt phiên hoặc đổi mật khẩu ở Keycloak làm phiên cổng hết trong tối đa 5 phút. Keycloak không trả lời quá 5 phút thì phiên cũng hết.
- Khởi động lại API thì mọi người đăng nhập lại.
- Worker gỡ quyền nhạy cảm đã hết hạn trên Keycloak, 10 phút một lần. Không gỡ được thì có một ticket cho nhóm IT_ADMIN.
- Worker đối soát mỗi 10 phút. Ai có nhóm quyền ở Keycloak mà ở đây không có căn cứ được ghi một dòng nhật ký kiểm toán `integration.access_unexplained` (trang Nhật ký, chỉ `it_admin`); hết thì ghi `integration.access_explained`. Hệ thống không tự gỡ gì. Người có vai trò quản trị Keycloak, kể cả qua nhóm, mà không thuộc `privileged` cũng được báo theo cách này. Thiếu quyền `view-clients` thì `integration-check` và việc đối soát báo lỗi.

Cả hai chiều đều từ chối khi còn thao tác tài khoản đang chờ worker, hoặc việc làm tay mà ticket chưa bị hủy hay từ chối.

Việc làm tay cho người đặc quyền: thao tác cấp, gỡ quyền đã duyệt và mở khóa trên cổng IT tạo một ticket cho IT_ADMIN. Làm ở Keycloak xong, IT_ADMIN chuyển ticket sang đã giải quyết; hệ thống đọc lại bằng tài khoản chỉ đọc và chỉ chấp nhận khi thấy đúng, nếu không thì báo còn thiếu gì. Khi ticket được đóng ở hệ thống ticket ngoài, worker làm việc đọc lại này và ghi phần còn thiếu vào lịch sử ticket ở đây.

### Đăng nhập GLPI bằng Keycloak (tùy chọn)

Dùng plugin cộng đồng samlSSO, đã thử bản **1.4.0** với GLPI 12.0.3 và Keycloak 26.8.4. Không dùng bản `rc` hay `bugfix`. Không cài thì nhân viên IT dùng tài khoản riêng của GLPI.

1. Tải `samlsso.zip` từ trang phát hành của plugin (`DonutsNL/samlsso`), so SHA-256 với mã ghi trên trang đó (bản 1.4.0: `ebed3929773c877c22644bdac367fbe9caba2ce6eba1a5f21c449c0dc416ea15`), giải nén vào thư mục `marketplace` của GLPI, cài và bật.
2. Trong GLPI, đặt **URL of the application** đúng địa chỉ trên trình duyệt.
3. Trong Keycloak, tạo client SAML: Client ID là địa chỉ đó kèm dấu `/` cuối; redirect URI và ACS là `<địa chỉ GLPI>/plugins/samlsso/front/acs/1`; ký cả tài liệu và assertion; Name ID là `username` và bật Force; thêm mapper email với tên `http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress` (thiếu thì plugin từ chối mọi người).
4. Trong plugin: điền entity ID, địa chỉ SSO và chứng chỉ của realm; bật Strict, bắt buộc ký tài liệu và assertion, kiểm XML và kiểm địa chỉ đích; **tắt** tự tạo người dùng (JIT), đồng bộ khi đăng nhập và SCIM.
5. Trong GLPI, tắt tác vụ tự động `updateGeoIP` của plugin nếu không muốn máy chủ tự tải dữ liệu vị trí IP từ `download.db-ip.com`.
6. Tạo tài khoản GLPI cho từng nhân viên IT với kiểu xác thực **External**, tên đăng nhập trùng Keycloak, và gán profile. Tài khoản có mật khẩu nội bộ của GLPI (kể cả tài khoản dịch vụ của hệ thống này) không vào được bằng SAML; hãy giữ ít nhất một quản trị nội bộ làm đường lùi.

## 9. Chạy bốn service bằng Docker (tùy chọn)

Core (cổng web), Agent 67, worker và PostgreSQL chạy riêng, mỗi bên một CSDL ([SERVICE_SPLIT](../design/SERVICE_SPLIT.md)). Cách chạy một tiến trình ở trên không đổi. Bản này dùng hai CSDL mới (`helpdesk_stack`, `helpdesk_agent`), không đụng `DB_NAME`.

Thêm vào `.env`, ngoài các biến ở mục 4:

| Biến | Giá trị |
|---|---|
| `INTERNAL_API_KEY` | Chuỗi ngẫu nhiên từ 32 ký tự, tạo như `APP_SECRET_KEY` |
| `AGENT_DB_OWNER_PASSWORD`, `AGENT_DB_APP_PASSWORD` | Mật khẩu của hai role CSDL của Agent 67 |
| `HF_HOME` hoặc `STACK_HF_CACHE` | Thư mục model trên máy, gắn chỉ đọc; chỉ cần khi `RETRIEVAL_MODE` khác `bm25`. Tải model trước (mục 6) |

```
docker compose up -d --wait db
docker compose run --rm --build admin reset-db   # XÓA và tạo lại hai CSDL, nạp dữ liệu mẫu và tài liệu (hỏi xác nhận)
make stack-up      # build rồi bật db, core, agent67; giao diện tại http://127.0.0.1:8000
make stack-logs
make stack-stop    # giữ PostgreSQL
```

- Đổi cổng web bằng `STACK_PORT`, giới hạn bộ nhớ của Agent 67 bằng `STACK_AGENT_MEMORY` (mặc định 3g).
- Lệnh quản trị khác: `docker compose run --rm admin <lệnh>`, ví dụ `upgrade-db`, `ingest-docs`, `integration-check`. Chỉ container `admin` có mật khẩu quản trị và chủ sở hữu CSDL.
- Agent 67 tắt thì cổng web vẫn chạy, riêng chat và trang trace báo tạm ngừng.
- Worker chỉ cần khi dùng GLPI hoặc Keycloak: `docker compose up -d worker`.
- Keycloak và GLPI trong Compose (`docker compose up -d keycloak glpi`) cần `KEYCLOAK_ADMIN_USERNAME`, `KEYCLOAK_ADMIN_PASSWORD`, `GLPI_DB_PASSWORD`, rồi cấu hình như mục 7 và 8. Container gọi nhau bằng `http://glpi` và `http://keycloak.localhost:8081` (đổi bằng `STACK_GLPI_URL`, `STACK_KEYCLOAK_URL`). Đường dẫn ticket GLPI hiện trên cổng dùng `STACK_GLPI_PUBLIC_URL`, mặc định `http://127.0.0.1:<STACK_GLPI_PORT hoặc 8080>`; dùng GLPI ngoài Compose thì đặt biến này bằng địa chỉ trình duyệt mở được. Đường dẫn đã lưu từ trước chỉ đổi khi worker đọc được thay đổi của ticket đó ở GLPI.
- Bộ nhớ đo được với `hybrid_rerank`: Agent 67 khoảng 1,9 GB, Core 160 MB, PostgreSQL 400 MB, Keycloak 780 MB, GLPI và MySQL 760 MB. Chạy đủ cần Docker có ít nhất 5 GB.
- `switch-desk` và `switch-identity` chạy bằng `docker compose run --rm admin <lệnh>` sau khi dừng `core` và `worker`, rồi mới đổi `TICKET_DESK`, `IDENTITY_PROVIDER` trong `.env`.
- Đã chạy thật ngày 2026-12-24 trên Windows, cả khi Core và worker trong container nối với Keycloak và GLPI (HO-044).

## 10. Sự cố thường gặp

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
