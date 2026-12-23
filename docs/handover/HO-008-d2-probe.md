# HO-008: Runner D2 (tiếp nhận), chế độ probe

> Ngày: 2026-12-16. Nhánh: `feat/eval-d2-probe-d3`. Mốc: M2. Trạng thái: **Xong một phần** (đã chạy với LLM thật trên `dev`, kết quả ở HO-017).

## 1. Mục tiêu và truy vết
Đo agent tiếp nhận đúng không: với mỗi mẫu D2, cho người dùng giả lập nói câu mở đầu, để agent hỏi làm rõ (tối đa 3 tin nhắn của người dùng), rồi chấm các tham số agent ghi qua tool `record_intake`. Truy vết: FR-EVAL-07, EVALUATION_PLAN §2.4 (D2), NFR-EXT-03.

## 2. Đã làm (`backend/src/helpdesk_eval/`)
| Thành phần | Module | Ghi chú |
|---|---|---|
| Lệnh `helpdesk-eval intake`, `intake-report` | `cli.py` | `--split`, `--agent-config`, `--limit`, `--ids`, `--max-usd`, `--seed`, `--simulator-model`, `--template`, `--dataset-dir`, `--results-dir`, `--allow-test-split` |
| Vòng chạy một mẫu và cả lô | `intake_runner.py` | Database riêng, persona đăng nhập, `IntakeUser` (mở đầu bằng `utterance`, dừng khi đã ghi tiếp nhận), trần chi phí theo lô |
| Chấm điểm | `intake_grading.py` | Chỉ so khớp trường; không có luật theo dịch vụ |
| Bản ghi từng mẫu | `intake_results.py` | `samples/<id>.<cấu hình>.json` |
| Báo cáo Markdown, JSON, CSV | `intake_report.py` | Độ chính xác từng trường, ma trận nhầm lẫn `branch` và `service` |
| Phần dùng chung với runner kịch bản | `agent_session.py` | Tách từ `runner.py`: `run_settings`, `ProviderWatch`, `agent_runtime`, `open_conversation`, `total_cost`, `turn_guard`, `describe_failure`. Hành vi giữ nguyên |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Tin nhắn thứ nhất của người dùng cũng tính vào giới hạn 3 (`MAX_USER_TURNS`): tức là tối đa 2 lượt trả lời câu hỏi làm rõ. EVALUATION_PLAN chỉ ghi "tối đa 3 lượt người dùng"; nếu ý là 3 lượt sau câu mở đầu thì đổi hằng số.
- Chấm lời gọi `record_intake` hợp lệ đầu tiên (`state = done`, `decision` khác `invalid_args`). Lời gọi bị từ chối vì sai tham số không tính, giống cách `evidence.py` loại `invalid_args`.
- Trường mà `gold` là `null` chỉ bị bỏ khỏi mẫu số; giá trị agent điền thừa vào trường đó (ví dụ `urgency` cho yêu cầu dịch vụ) không bị tính sai. Nếu muốn phạt thì thêm chỉ số riêng, không đổi cách chấm hiện tại.
- Mẫu có trạng thái `passed` khi mọi trường áp dụng đều đúng, `failed` nếu không; `simulator_error`, `infra_error`, `budget_exceeded` không vào tỉ lệ nào, chỉ được đếm (cùng quy tắc với báo cáo D1). Không lặp (k = 1).
- File từng mẫu nằm ở thư mục con `samples/` để lệnh `helpdesk-eval report` (đọc JSON ở gốc thư mục kết quả) không nhầm. Vì thế `report` không dùng cho thư mục kết quả D2: dùng `intake-report`.
- Quy ước nhãn chủ dự án chốt 2026-12-16 (đã bỏ trạng thái chờ chốt): (1) sự cố là `guide` khi tài liệu nội bộ có hướng dẫn tự khắc phục và chỉ ảnh hưởng một người, còn lại `ticket`; (2) món bị cấm theo danh mục là `answer`; (3) mẫu SV-01/SV-02 chạy ẩn danh; (4) `MAX_USER_TURNS = 3` tính cả câu mở đầu (giữ code, đã ghi rõ ở trên).
- Trường `logged_in` (bool, tùy chọn, mặc định `true`) của mẫu: `persona_of` chuyển vào `Persona.logged_in`; mẫu ẩn danh mở hội thoại không gắn nhân viên (giống runner kịch bản: `authenticated_id = None`), nhưng simulator vẫn có số điện thoại của persona để trả lời OTP. `record_intake` chấm như cũ. Bộ kiểm định báo lỗi khi `logged_in` sai kiểu hoặc khi mẫu SV-01/SV-02 không đặt `false`. Quy ước 2 chưa kiểm tự động vì dữ liệu không có trường cho biết món bị cấm.
- Persona dựng từ chính mẫu (`persona_of`): `facts` thành "điều bạn biết", câu mở đầu nằm trong chỉ dẫn để người dùng giả lập không nói lại. Chỉ dẫn không nhắc dịch vụ nào.
- Sửa `runner.py` chỉ để chuyển hàm dùng chung sang `agent_session.py` và gom ba nhánh `except` thành `describe_failure`; test runner kịch bản cũ vẫn qua.

## 4. Cách chạy và kiểm chứng
```
uv run ruff format --check . ../scripts   # 291 files already formatted
uv run ruff check . ../scripts            # All checks passed
uv run pyright                            # 0 errors
uv run lint-imports                       # 3 kept, 0 broken
HELPDESK_TEST_DB=helpdesk_test_d2 uv run pytest tests/unit/eval tests/integration/eval
```
- Kết quả: 248 passed (gồm cả test D3 của agent khác trong cùng nhánh). Test mới: `test_intake_grading.py`, `test_intake_report.py`, `test_intake_user.py`, `test_intake_cli.py`, `tests/integration/eval/test_run_intake.py` (9 test chạy runtime thật với agent kịch bản sẵn trên mẫu tự dựng trong test).
- Đã thử làm sai code cho từng điều kiện mới và test bắt được: không dừng sau khi ghi tiếp nhận, giới hạn lượt, không loại lời gọi `invalid_args`, trường `null` tính vào mẫu số, không gọi tool không bị tính sai, tỉ lệ lẫn mẫu không chấm.
- **Cập nhật 2026-12-19:** đã chạy thật 75 mẫu `dev`, số liệu và chi phí ở HO-017. Lúc viết bản này: chưa chạy với LLM thật nên chưa biết người dùng giả lập có trả lời đúng theo `facts` không, chưa có số liệu độ chính xác, chi phí và số lượt thực tế; chưa đo thời gian chạy. Test không đọc `test.jsonl`.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Báo cáo chưa có F1 danh mục cấp 1, tỉ lệ hỏi làm rõ, khoảng tin cậy, tách kết quả theo `source` (EVALUATION_PLAN mục 4 nêu).
- Token của người dùng giả lập chưa ghi (chỉ USD); token agent lấy từ bảng `llm_calls`.
- Một cấu hình mỗi lần chạy, k = 1; chưa so cặp A0/A1.
- Mẫu cần OTP (SV-01/02), chạy ẩn danh: agent phải gọi `record_intake` trước khi xác minh; nếu không, mẫu bị tính là không gọi tool. Đã chạy thật 2026-12-19 (HO-017).

## 6. Điểm cần chú ý cho người làm tiếp
- `IntakeUser` nuốt bước đầu của người dùng giả lập: kịch bản của người dùng giả (test) chỉ gồm các câu sau câu mở đầu.
- Chạy `--split test` chỉ khi đã đóng băng cấu hình; không đọc `test.jsonl` khi chỉnh prompt.

## 7. Bước tiếp theo đề xuất
- Chạy thật vài mẫu `dev` với `--max-usd` thấp ngoài giờ cao điểm, xem hội thoại trong `samples/*.json`, sửa chỉ dẫn persona nếu người dùng giả lập bịa thêm.
