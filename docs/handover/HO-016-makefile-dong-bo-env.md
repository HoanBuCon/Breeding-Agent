# HO-016 — Makefile và đồng bộ `.env`

> Ngày: 2026-12-19 · Commit: nhánh `feat/makefile` · Mốc ROADMAP: không thuộc mốc (yêu cầu bổ sung của chủ dự án) · Trạng thái: **Xong, đã review (tech-lead)**

## 1. Mục tiêu và truy vết
Khởi động nhanh sau khi clone và gom các lệnh tiện ích vào một chỗ; đồng bộ `.env` theo `.env.example` mà không làm mất hay lộ giá trị nào. Yêu cầu của chủ dự án: dùng Makefile cho khởi động nhanh và script tiện ích (nếu thực sự tiện), đồng bộ env example sang env một cách an toàn, cho phép bổ sung biến thiếu, hỏi trước khi thực hiện.
- Truy vết: NFR-PORT-02, NFR-MAINT-02 (mới), NFR-SEC-02, NFR-PORT-01; TECH_STACK mục 7 và phần "GNU Make".

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Makefile | `Makefile`, `.gitattributes` (`Makefile text eol=lf`) | 19 target, bảng ở mục 2.1 |
| Danh sách lệnh tiếng Việt | `scripts/make_help.py` | In bằng Python vì `echo` trong recipe làm hỏng dấu trên console Windows chưa đặt UTF-8 |
| Đồng bộ `.env` | `scripts/sync_env.py` | Chỉ thư viện chuẩn; cách xử lý ở mục 2.2 |
| Test | `backend/tests/unit/tools/test_sync_env.py` (47), `test_makefile.py` (8) | Không cần database, không đọc `.env` thật; CI chạy cùng pytest |
| Tài liệu | SRS (NFR-PORT-02, NFR-MAINT-02), TECH_STACK, `docs/README.md` (v0.5.7), `README.md` (mục "Khởi động nhanh"), `CLAUDE.md` (một dòng) | |

### 2.1 Target và lý do
Lệnh gốc tương ứng có thể in bằng `make -n <target>`; không cần Make để chạy dự án (CI cũng gọi lệnh gốc).

| Target | Lệnh gốc | Vì sao có |
|---|---|---|
| `help` (mặc định) | `python scripts/make_help.py` | Một nơi liệt kê lệnh |
| `quickstart` | `setup` + `env` + `db-up`, rồi in bước tiếp theo | Một lệnh sau khi clone. Cố ý **không** gồm `db-reset` (không ngầm xóa) và không bật `api`/`web` cùng lúc (xem mục 5) |
| `setup` | `uv sync --project backend --locked`; `npm ci --prefix frontend` | Cài phụ thuộc giống CI |
| `env`, `env-check` | `python scripts/sync_env.py [--check]`; `ARGS=--yes` để không hỏi | Yêu cầu chủ dự án |
| `db-up` | `docker compose up -d --wait db` | Bật và chờ healthcheck (cần Compose 2.1+) |
| `db-stop` | `docker compose stop db` | Chỉ dừng service `db` của dự án; không xóa container, không xóa volume. Tên `db-stop` thay vì `db-down` để không bị hiểu là `compose down` |
| `db-reset` | `helpdesk-admin reset-db` (không `--yes`) | Xóa và tạo lại database `DB_NAME` rồi nạp dữ liệu mẫu và tài liệu. Hỏi xác nhận (mặc định Không), là target duy nhất được phép xóa database (test chặn) |
| `db-docs` | `helpdesk-admin ingest-docs` | Nạp lại `knowledge/*.md` sau khi sửa tài liệu, không cần reset |
| `demo-accounts` | `helpdesk-admin demo-accounts` | Xem tài khoản demo, cần `DEMO_MODE=true` |
| `api` | `uvicorn helpdesk.api.app:app --host 127.0.0.1 --port 8000` | Chạy API |
| `web` | `npm run dev --prefix frontend` | Chạy giao diện (proxy `/api` sang cổng 8000) |
| `check-backend` | `uv sync --locked`, `ruff format --check . ../scripts`, `ruff check . ../scripts`, `pyright`, `lint-imports`, `pytest` | Giống job `backend` của CI (thêm `../scripts` theo `CLAUDE.md`) |
| `check-web` | `npm run api:sync`, `git diff --exit-code` hai file sinh, `typecheck`, `lint`, `test`, `build` | Giống job `frontend` của CI; cần `make setup` trước |
| `check` | `check-backend` rồi `check-web` | Chạy trước khi tạo PR |
| `test`, `test-web` | `pytest`; `npm test` | Chạy riêng từng phần |
| `format` | `ruff format . ../scripts` | Sửa file, nên tách khỏi `check` |
| `openapi` | `npm run api:sync --prefix frontend` | Nhắc việc phải làm khi đổi API (CI bắt lệch) |

Không target nào gọi LLM (`chat`, `helpdesk-eval` không có trong Makefile; test chặn). Recipe không dùng `&&`, `export`, `rm`, `sleep`, `echo`, `cat`, `$(shell)` (test chặn) nên chạy được cả khi Make dùng `sh` lẫn `cmd.exe`.

### 2.2 `scripts/sync_env.py`: xử lý từng trường hợp
| Trường hợp | Hành vi |
|---|---|
| Biến có trong mẫu, thiếu trong `.env` | Thêm xuống cuối file, kèm comment liền trên trong mẫu và dòng trống ngăn nhóm; có dòng đầu "Added from .env.example" |
| Biến chỉ có trong `.env` | Chỉ báo tên, giữ nguyên |
| Biến tùy chọn (`# NAME=` trong mẫu) chưa có trong `.env` | Chỉ báo tên, không thêm |
| Giá trị khác mẫu | Không bao giờ ghi đè. Chỉ báo tên khi biến không phải bí mật. Bí mật là tên chứa PASSWORD, SECRET, TOKEN, KEY, CREDENTIAL |
| Bí mật còn bằng giá trị mẫu (khác rỗng) | Báo tên để đổi trước khi dùng thật |
| Giá trị rỗng trong `.env` nhưng mẫu có giá trị | Báo tên, giữ nguyên |
| Biến khai báo trùng; dòng không đọc được | Báo tên biến và **số dòng**, không in nội dung dòng; giá trị dòng cuối được dùng như dotenv |
| Dạng `export X=`, khoảng trắng quanh `=`, giá trị trong nháy | Đọc đúng; `export X=1` tính là có |
| `.env` chưa có | Tạo từ mẫu (sao nguyên byte), cũng hỏi trước |
| Hỏi xác nhận | Mặc định Không. Chấp nhận `y`, `yes`, `c`, `có`. Không phải terminal tương tác hoặc EOF: không ghi, thoát 1, in hướng dẫn. `--yes`: đồng ý trước. `--check`: không ghi, thoát 1 khi thiếu biến (chỉ báo thừa/khác mẫu thì thoát 0) |
| Nội dung cũ | Nguyên từng byte: BOM, CRLF/LF (phần thêm theo kiểu xuống dòng chiếm đa số), file không có dòng trống cuối, comment, thứ tự |
| Sao lưu | `.env.bak.<giờ UTC>` (thêm `-1`, `-2` nếu trùng, tạo bằng `O_EXCL` nên không ghi đè bản cũ). Kiểm bằng `git check-ignore` cho cả `.env` và tên sao lưu; thiếu thì bổ sung `.env` hoặc `.env.bak.*` vào `.gitignore` như một phần của kế hoạch đã hỏi. Ngoài repo git hoặc không có git: bỏ qua bước kiểm (kế hoạch không nói gì thêm) |
| Ghi | File tạm cùng thư mục (quyền 0600 trên POSIX, sao quyền của file cũ) rồi `os.replace`; lỗi thì xóa file tạm, file cũ còn nguyên |
| `.env` bị sửa trong lúc chờ trả lời | Không ghi gì, thoát 2 và bảo chạy lại (bản kế hoạch không có phần vừa sửa) |
| File bị khóa hoặc không có quyền | Báo lỗi một dòng, thoát 2 |
| Chạy lần hai | Không đổi gì, không tạo thêm bản sao lưu |
| In ra | Chỉ tên biến và số dòng; không bao giờ in giá trị của `.env`, kể cả khi lỗi (lỗi giải mã UTF-8 được thay bằng thông báo riêng). Mật khẩu mẫu của `.env.example` cũng không in |
| Thoát | 0 đã đủ hoặc đã ghi; 1 còn thay đổi chờ hoặc bị từ chối; 2 lỗi (thiếu `.env.example`, không phải UTF-8). Khi gọi qua Make, mã 1 và 2 đều thành mã 2 của Make |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Mã yêu cầu: NFR-PORT-02 và NFR-MAINT-02 (bảng NFR của SRS không có cột ưu tiên, nên ghi **(P1)** đầu câu). SRS lên 0.5.3, TECH_STACK lên 1.1, `docs/README.md` có v0.5.7. Không cần ADR: không đổi quyết định kiến trúc nào.
- Lệnh Python của Make là `uv run --no-project --python 3.12 python`: cần mỗi `uv`, không cần dựng venv của backend để chạy `help` hay `env`.
- `make env` truyền `$(ARGS)` để dùng `--yes` trong kịch bản; tiêu chí tiện hơn là thêm target riêng.
- `db-reset` không có `--yes` nên người dùng luôn thấy câu hỏi của `helpdesk-admin`; muốn bỏ hỏi phải chạy lệnh gốc.
- `quickstart` không chạy `db-reset`: sau clone phải tạo database một lần, nhưng nó xóa nên người dùng tự gõ.
- Không thêm `--yes` hay `-v` ở bất kỳ target nào; test `test_makefile.py` chặn các chuỗi `reset-db`, `down`, `-v`, `--yes`, `prune` ngoài `db-reset`.
- Script mới nằm trong `scripts/` nên bị `ruff` kiểm bởi `make check-backend` (theo `CLAUDE.md`) và bởi `test_code_style.py`; job CI hiện chỉ chạy `ruff` trên `backend/`.

## 4. Cách chạy và kiểm chứng
```
make                        # danh sách lệnh
make env-check              # kiểm .env, không ghi
make env                    # hỏi rồi mới ghi
make check-backend          # như CI backend
make -n <target>            # in lệnh gốc, không chạy
```
Không có Make: chạy các lệnh gốc ở cột giữa bảng 2.1.

Kết quả thật (2026-12-19, Windows 11, GNU Make 4.4.1 ezwinports và 4.3 mingw32-make, uv 0.13.13, Node 24.22):
- `uv run pytest tests/unit/tools/test_sync_env.py test_makefile.py`: 55 passed (47 + 8).
- `HELPDESK_TEST_DB=helpdesk_test_make make check-backend` (không có `.env` trong worktree nên test cần database bị skip): `ruff format --check`: 344 files already formatted; `ruff check`: All checks passed; `pyright`: 0 errors; `lint-imports`: 3 kept, 0 broken; `pytest`: 1406 passed, 1124 skipped, 2 failed. Hai test lỗi (`test_startup_closing.py::test_the_admin_command_refuses_a_database_that_is_not_managed`, `test_ingest_cli.py::test_ingest_docs_refuses_a_database_that_is_not_managed`) chỉ vì thiếu biến cấu hình (không có `.env`); chạy riêng với biến giả kiểu CI thì 2 passed. Chưa chạy toàn bộ pytest có database trong lần này.
- Chạy tay trong thư mục tạm có `.env.example` thật và `.env` giả (CRLF, thiếu 13 biến, một biến thừa, một biến khác mẫu, không có dòng trống cuối), cả **PowerShell** và **Git Bash**: `make` in danh sách đúng dấu; `make env-check` báo thiếu và thoát khác 0 mà không ghi; `make env ARGS=--yes` ghi, phần đầu file giữ nguyên từng byte, không có LF lẻ trong file CRLF, bản sao lưu bị git bỏ qua; chạy lần hai không đổi gì và không thêm bản sao lưu. `make env` không có `--yes` (stdin không trả lời được): không ghi, không tạo `.env`. `make SHELL=cmd.exe env-check` và `mingw32-make help` chạy được.
- `make -n` cho `quickstart`, `db-up`, `db-stop`, `db-reset`, `db-docs`, `demo-accounts`, `api`, `web`, `check-web`, `openapi`: lệnh in ra đúng như bảng 2.1.

### Thử làm sai code (mỗi quy tắc một lần, thấy test đỏ, rồi khôi phục)
| Quy tắc | Cách làm sai | Test đỏ |
|---|---|---|
| Không ghi đè giá trị đã có | cho biến khác mẫu vào danh sách "thiếu" | `test_missing_variables_are_appended_with_their_comments` |
| Không in giá trị | in `env.values` ở báo cáo khác mẫu | `test_values_are_never_printed` |
| Không in nội dung dòng lỗi | in `env.values` thay số dòng | `test_values_are_never_printed` |
| Mặc định Không | thêm chuỗi rỗng vào tập trả lời "có" | `test_anything_but_yes_declines[]` |
| Không có terminal thì không ghi | bỏ nhánh kiểm `_is_interactive` | `test_values_are_never_printed` (lỗi OSError khi gọi `input`) |
| Giữ CRLF | `_newline_of` luôn trả LF | `test_crlf_file_stays_crlf_and_old_bytes_are_untouched` |
| Giữ BOM | cắt BOM của bản gốc | `test_byte_order_mark_is_kept` |
| Không ghi đè bản sao lưu | bỏ vòng tìm tên chưa dùng | `test_an_existing_backup_is_never_overwritten` |
| Sao lưu vào tên bị git bỏ qua | bỏ bước bổ sung `.gitignore` | `test_gitignore_gets_the_missing_patterns_before_the_backup_is_written` |
| Ghi nguyên tử | ghi thẳng bằng `write_bytes` | `test_failed_replace_leaves_the_original_and_no_temp_file` |
| `--check` không ghi | bỏ nhánh `--check` | `test_check_never_writes_and_reports_by_exit_code` |
| Bí mật không đưa vào danh sách khác mẫu | `is_secret` luôn False | `test_differing_non_secret_names_are_listed_but_secret_ones_are_not` |
| Không ghi đè phần vừa sửa khi đang chờ; lỗi file báo gọn; `O_EXCL` | bỏ từng điều kiện | `test_edits_made_while_the_question_is_open_are_kept`, `test_failed_replace_...`, `test_a_backup_created_by_someone_else_...` (`O_EXCL` xanh lần đầu, đã thêm test) |
| Có sao lưu | bỏ lệnh ghi sao lưu | `test_backup_is_made_before_writing_and_is_git_ignored` |
| Giữ nội dung cũ | bỏ phần `original +` | `test_missing_variables_are_appended_with_their_comments` |
| Makefile: chỉ `db-reset` được xóa | thêm `--yes` vào `db-reset`; đổi `db-stop` thành `down -v`; thêm `&&`; gỡ `##` của target; đổi `ingest-docs` thành `chat` | `test_only_db_reset_can_drop_a_database`, `test_db_stop_only_stops_the_db_service`, `test_recipes_use_only_portable_commands`, `test_every_target_has_a_description_and_is_phony`, `test_no_target_calls_a_paid_llm` |

Chưa kiểm chứng:
- Chưa chạy thật `db-up`, `db-stop`, `db-reset`, `db-docs`, `demo-accounts`, `api`, `web`, `openapi`, `quickstart` (cố ý không đụng container đang dùng). `setup` và `check-web` đã chạy thật khi review: mã thoát 0, 607 test frontend, build thành công. Chỉ kiểm bằng `make -n`.
- Chưa thử trên Linux (CI không chạy Make). Chưa thử Ctrl+C khi `api`/`web` đang chạy.
- Câu hỏi xác nhận chưa gõ tay trong terminal thật: test thay `input` và `isatty` bằng bản giả; chạy qua công cụ của agent thì stdin báo là terminal nhưng đọc được EOF và script từ chối ghi đúng như thiết kế.
- Chưa kiểm khi `.env` là liên kết tượng trưng, tệp rất lớn, hay mã hóa không phải UTF-8 (script báo lỗi và thoát 2).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Không có target chạy `api` và `web` cùng lúc: dừng sạch tiến trình con khi Ctrl+C trên Windows chưa được kiểm, nên giữ hai target riêng, mỗi cái một cửa sổ.
- Biến đặt riêng cho môi trường dev (ví dụ `DB_NAME=helpdesk_web_dev`) vẫn phải đặt tay trong `.env` hoặc biến môi trường trước khi chạy `make api`.
- `check-web` chạy `api:sync` rồi `git diff`, tức là ghi lại hai file sinh nếu API đã đổi; đó là cách CI bắt lệch, nhưng cục bộ sẽ thấy file bị sửa.
- `make check` chạy toàn bộ pytest, cần PostgreSQL đang chạy và `.env` đúng; không có thì test cần database bị skip cục bộ (còn trên CI, biến `CI` biến việc đó thành lỗi).
- Phân loại "bí mật" theo tên biến (heuristic): tên lạ không chứa các từ trên sẽ bị coi là không bí mật và tên có thể xuất hiện ở danh sách "khác mẫu" (chỉ tên, không có giá trị).

## 6. Điểm cần chú ý cho người làm tiếp
- Thêm biến vào `.env.example` thì `make env` sẽ đề nghị thêm vào `.env` của mọi người; biến bí mật mới phải đặt giá trị mẫu rõ ràng là chỗ điền.
- Đừng thêm recipe có `&&`, `echo`, `rm` hay cú pháp riêng của shell: test chặn, và PowerShell/cmd/sh xử lý khác nhau. Logic nhiều bước thì đặt vào script Python trong `scripts/`, dùng `$(PY)`.
- `Makefile` phải giữ LF (`.gitattributes`); CRLF làm GNU Make trên Linux lỗi.
- Output tiếng Việt từ Make phải qua Python (`make_help.py`), không `echo`.
- Test của `sync_env.py` không bao giờ được mở `.env` thật của repo; luôn dùng `--root` với `tmp_path`.

## 7. Bước tiếp theo đề xuất
- Chạy `make quickstart` và `make db-reset` một lần trên máy sạch (hoặc Linux) để kiểm chuỗi khởi động đầy đủ.
- Nếu cần, thêm `make dev` chạy `api` và `web` cùng lúc sau khi kiểm việc dừng tiến trình con trên Windows.
