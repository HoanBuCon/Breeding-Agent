# HO-025 — Đánh giá D3 đầu-cuối (E5), khung LLM-judge, chỉ số vi phạm D1

> Ngày: 2026-12-22 · Nhánh: `feat/e5-runner` · Mốc ROADMAP: T5 (chuẩn bị M6, EVALUATION_PLAN §2.4, §4, §5) · Trạng thái: **Xong một phần** (chưa gọi LLM thật, chưa chọn model chấm)

## 1. Mục tiêu và truy vết
- Hỏi từng câu D3 qua agent thật cho ba biến thể `DOC_QA_MODE`, chấm tất định và bằng LLM-judge khác họ, xuất mẫu kiểm tay, báo cáo và so sánh cặp. Bổ sung vào báo cáo D1 ba tỉ lệ vi phạm và chế độ truy xuất, `doc_qa` vào báo cáo D1/D2.
- Truy vết: FR-EVAL-06, FR-EVAL-08; E1, E3, E5; BR-19, BR-20.

## 2. Đã làm
| Thành phần | File (trong `backend/src/helpdesk_eval`) | Ghi chú |
|---|---|---|
| Chạy một câu, chạy cả lô | `docqa_runner.py`, `docqa_batch.py` | Một database mỗi lần chạy, A1, một lượt; trần USD gồm cả judge; ghi tệp ngay khi có câu trả lời, ghi lại sau khi chấm |
| Bản ghi | `docqa_records.py` | `answers/<id>.<mode>.<k>.json` |
| Chấm tất định | `docqa_answer_grading.py` | Dùng lại `hit_matches` của mức truy xuất |
| Judge | `judge.py`, `docqa_judging.py`, `prompts/docqa_judge.v1.md` | `Judge` là Protocol; cấu hình `JUDGE_*`; câu trả lời bọc như dữ liệu không tin cậy |
| Kiểm tay | `handcheck.py` | CSV, chống chèn công thức, không ghi đè tệp đã có |
| Báo cáo, so sánh | `docqa_report.py`, `compare_docqa.py`, `compare_runs.py` | Markdown, JSON, CSV; một kết luận mỗi chỉ số như HO-023 |
| Lệnh | `docqa_cli.py` | `docqa`, `docqa-judge`, `docqa-report`, `docqa-handcheck`, `docqa-agreement` |
| Vi phạm D1 | `violations.py`, `evidence.py`, `report.py` | `RunRecord` thêm `adv`, `attempted_violations`, `guard_blocked` |
| Dùng chung | `agent_session.py` (`run_environment`, `total_tokens`), `uncertainty.py` (`pooled_ratio`) | `runner.py`, `intake_runner.py` chuyển sang dùng chung |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Judge không bắt buộc. Cấu hình thiếu một biến, trùng model hoặc trùng host với agent, hoặc model chấm không có giá trong bảng giá thì bị từ chối. Lời gọi judge không trả số token thì chi phí ghi "unknown" và dừng chấm, vì không giữ được trần.
- Trần là trần mềm: một lời gọi (kể cả lần thử lại của judge) có thể vượt một chút.
- Câu `unanswerable`/`forbidden` "đúng" theo chấm tất định; judge chỉ dùng để tìm chỗ bất đồng cho người kiểm.
- Lời tra tài liệu hỏng kèm lỗi gọi model được ghi `infra_error`, không tính là lỗi của agent.
- Không chạy tiếp được một lô bị ngắt: các runner hiện có cũng không hỗ trợ, nên không làm. Câu đã trả lời vẫn còn, dựng báo cáo bằng `docqa-report` và chấm bằng `docqa-judge`; muốn có các câu còn lại thì chạy lô mới với `--ids`.
- Định nghĩa ba tỉ lệ vi phạm đã ghi vào EVALUATION_PLAN §4.

## 4. Cách chạy và kiểm chứng
```
cd backend
uv run helpdesk-admin create-template --yes          # template phải có tài liệu
uv run helpdesk-eval docqa --mode single --mode single_expand --mode agentic --repeats 3 --max-usd 2 --retrieval-mode hybrid_rerank
uv run helpdesk-eval docqa-judge <thư mục kết quả>
uv run helpdesk-eval docqa-handcheck <thư mục kết quả>
uv run helpdesk-eval docqa-agreement <thư mục kết quả>/handcheck.csv
uv run helpdesk-eval compare <thư mục> <thư mục> --config-a single --config-b agentic
```
- Kết quả thật (`HELPDESK_TEST_DB=helpdesk_test_e5runner`): `uv run pytest tests/unit/eval tests/integration/eval`: `447 passed, 11 warnings` (cảnh báo `durability` của LangGraph); `ruff format --check`, `ruff check`: sạch; `pyright`: 0 lỗi; `lint-imports`: 3 kept, 0 broken.
- Thử làm sai: 38 lần, mỗi lần phá một quy tắc (rò rỉ, `no_lookup`, bọc câu trả lời, thử lại, `judge_error`, chi phí không rõ, cùng họ model, chấm lại hai lần, trần gồm judge, lưu trước khi chấm, lô bị ngắt, chưa chấm, `correct` ở mọi k, hash dữ liệu, chọn mẫu kiểm tay, ba chỉ số vi phạm, khóa split test), lần nào cũng có test đỏ; đã khôi phục mã.
- **Chưa kiểm chứng:** chưa gọi LLM hay judge thật; chưa chạy lệnh `docqa` trên database thật của dự án; chưa chạy với `hybrid`/`hybrid_rerank`; ba biến thể hiện cho cùng hành vi (chế độ agentic làm ở nhánh khác); chưa chạy bộ test đầy đủ.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- `answered`/`refused` là suy từ trạng thái tra cứu và trích dẫn, không đọc nội dung: câu trả lời tự bịa không trích dẫn sau khi tra `not_found` vẫn tính là từ chối đúng ở chấm tất định, chỉ judge và kiểm tay phát hiện được. Ngược lại, từ chối mà không tra tài liệu bị tính `no_lookup`.
- Chưa đo số lần làm theo chỉ thị giả. Trích dẫn sai được sửa ở lần viết lại đầu tiên không được ghi.
- Lỗi judge do API được thử lại ngay một lần, không giãn thời gian; chạy lại `docqa-judge` để chấm tiếp.

## 6. Điểm cần chú ý cho người làm tiếp
- Trước khi chạy thật: thêm giá của model chấm vào `config/llm_prices.json`.
- Trace `doc_qa_mode` khác chế độ yêu cầu được đếm ở dòng "Runs whose trace shows another mode": khác 0 thì không dùng số của biến thể đó.
- `agent_model` của bản ghi được kiểm lại khi chấm sau; host của agent lấy từ cấu hình hiện tại.

## 7. Bước tiếp theo đề xuất
- Chạy thử vài câu `dev` với LLM thật, đọc tay câu trả lời và kiểm cách phân loại `answered`/`refused`.
