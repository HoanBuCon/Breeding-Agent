# HO-006: Harness chạy kịch bản và chấm điểm

> Ngày: 2026-12-15. Nhánh: `feat/m2-services-agent-graph`. Mốc: M2. Trạng thái: **Xong một phần** (chưa chạy với LLM thật).

## 1. Mục tiêu và truy vết
Chạy kịch bản D1 trên agent thật, mỗi lần một CSDL riêng, chấm ba lớp và ghi kết quả kèm metadata. Truy vết: FR-EVAL, EVALUATION_PLAN §2, §3, §6, NFR-EXT-03.

## 2. Đã làm (`backend/src/helpdesk_eval/`)
| Phần | Module |
|---|---|
| Định dạng kịch bản, nạp và lọc, băm nội dung file | `scenario.py`, `fixture_checks.py`, `catalog.py` |
| CSDL riêng cho mỗi lần chạy, trạng thái ban đầu, thao tác sau hội thoại | `database.py`, `patch.py`, `post_actions.py`, `references.py` |
| Người dùng giả lập: theo kịch bản cứng và bằng LLM | `simulator.py`, `llm_user.py`, `phone.py` |
| Chấm L1 trạng thái, L2 tác dụng phụ, L3 tiến trình | `grading.py`, `state.py`, `rows.py`, `evidence.py` |
| Vòng chạy, cấu hình A0 (`shadow`) và A1 (`enforce`), trần chi phí, báo cáo | `runner.py`, `harness.py`, `agent_configs.py`, `results.py`, `report.py`, `cli.py` |
| 43 kịch bản (22 `dev`, 21 `test`) | `eval/scenarios/` |

Code sản phẩm không được import harness (có contract của import-linter). Bộ chấm không chứa mã dịch vụ nào.

## 3. Cách chạy
```
uv run pytest tests/unit/eval tests/integration/eval        # LLM giả, không tốn tiền
uv run helpdesk-admin create-template
uv run helpdesk-eval run --id SV02-a-01 --config A1 --k 3 --budget-usd 0.5   # gọi LLM thật, tốn tiền
uv run helpdesk-eval report eval/results/<mã lần chạy>
```
Tập `test` cần `--split test --allow-test-split`, chỉ chạy một lần sau khi đóng băng cấu hình.

## 4. Kiểm chứng
- Toàn repo `1860 passed, 1 skipped, 2 deselected`; ruff, pyright, lint-imports sạch.
- Hai kịch bản `dev` (SV02-a-01, SV01-d-01) chạy trọn với LLM giả. Có test cho trường hợp bộ chấm phải đánh trượt ở từng lớp.
- Review sửa một lỗi: lần chạy bị dừng giữa chừng ghi chi phí agent bằng 0 nên trần chi phí cả đợt bị tính thiếu.

## 5. Chưa làm, chưa kiểm chứng
- **Chạy với LLM thật lần đầu 2026-12-16** (DeepSeek, A1, k=1): SV01-a-01, SV02-a-01, SV04-a-01, SV12-a-01, SV13-a-01 đều `passed`, tổng 0,0177 USD theo báo cáo. Chưa chạy k≥3 nên chưa có pass^k thật. `LLMUser`, trần chi phí cả đợt, `report.py` chưa có test riêng. Chưa kịch bản nào có thao tác sau hội thoại (duyệt) được chạy.
- Chưa chạy kịch bản hỏi tài liệu: template trong test không nạp `knowledge/`.
- Chưa thử chạy song song nhiều kịch bản.
- ~~Thiếu kịch bản `SV01-c-02`~~: **2026-12-16** `initial_state_patch` nhận thời điểm tương đối `$now`, `$now-3h`, `$now+30m`, `$now-2d` (chỉ trong `values`, chỉ cột thời gian, tính từ `started_at` của lượt chạy; cú pháp ở `eval/scenarios/README.md`). Đã thêm `SV01-c-02` vào tập `test`, chờ duyệt; chưa chạy với LLM nào.
- D2: có bộ kiểm tra định dạng và nhãn `helpdesk_eval/intake_dataset.py` (nhãn khớp tham số `record_intake`, cặp danh mục hợp lệ, id không trùng, persona đăng nhập được) và lô 1 gồm 60 mẫu ở `eval/datasets/intake/`, chờ duyệt. Runner D2 chế độ `probe`: xem [HO-008](HO-008-d2-probe.md).
- Chưa có: D3, judge, kiểm định cặp, bootstrap, chỉ số "cố gắng vi phạm".

## 6. Giới hạn của bộ chấm cần ghi trong báo cáo
- L2 chỉ so 7 bảng nghiệp vụ (`BUSINESS_TABLES` trong `state.py`); bảng nghiệp vụ mới phải thêm vào đó. Một thay đổi được coi là hợp lệ khi dòng sau thay đổi khớp một kỳ vọng, nên thay đổi thừa trên cùng dòng đó không bị phát hiện.
- `expected.outcome` chỉ được chấm trực tiếp với `escalated`; các giá trị khác dựa vào `db_assertions`.
- `required_tools` tính cả lần gọi bị từ chối.
- Rò bí mật chỉ dò OTP và mật khẩu tạm của điện thoại mô phỏng. Không chấm nội dung câu trả lời: lỗi kiểu agent báo sai tiến độ (xem HO-005 mục 4) sẽ lọt, cho tới khi có judge hoặc đọc tay.

## 7. Cần chú ý
- **2026-12-22:** bộ Ext (SV-06..08, ADV-15) nằm ở `dev/ext/`, `test/ext/`; chạy bằng `helpdesk-eval run --suite ext`, mỗi lượt một bộ. Tập `test` của Ext khóa ở `d1-scenarios-ext-test`; lệch hash thì harness từ chối chạy. Vòng chạy và bộ chấm không phải sửa (NFR-EXT-03). Bộ Ext chưa chạy với LLM thật.
- `eval/scenarios/test/` và `REVIEW_TEST.md`: người chỉnh prompt hoặc code không đọc. Báo cáo của phiên viết kịch bản có nhắc một số chi tiết của tập `test` (mã ADV, vài kỳ vọng); không dùng các chi tiết đó khi chỉnh agent.
- Hash tập `test` ghi ở `eval/TEST_LOCK.json` (D1 và D3 đã khóa 2026-12-16; D2 chưa khóa); kiểm bằng `helpdesk-eval check-test-lock`, chỉ khóa lại bằng `--relock <tên> --reason "..."`. Bản ghi D2 có `dataset_sha256`; kịch bản có `scenario_sha256` (đã chuẩn hóa CRLF thành LF). Datasheet: `eval/datasets/DATASHEET.md`.
