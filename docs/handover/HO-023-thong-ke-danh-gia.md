# HO-023 — Khoảng tin cậy và so sánh cặp cho đánh giá D1, D2, D3

> Ngày: 2026-12-21 · Nhánh: `feat/eval-statistics` · Mốc ROADMAP: T5 (chuẩn bị đánh giá M6, EVALUATION_PLAN §4) · Trạng thái: **Xong** (chưa gồm LLM-as-judge, chủ dự án chưa chọn model chấm)

## 1. Mục tiêu và truy vết
- Báo cáo đánh giá kèm khoảng tin cậy vì n nhỏ, và có lệnh so sánh cặp hai lần chạy trên cùng kịch bản/mẫu/câu hỏi, với quy tắc lời kết luận "không kết luận được" khi khoảng tin cậy của chênh lệch chứa 0.
- Truy vết: EVALUATION_PLAN §4 (cuối mục) và §5 (E1, E3, E5); FR-EVAL-06; HO-006, HO-008, HO-009, HO-017, HO-020.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Thống kê thuần (chỉ thư viện chuẩn) | `helpdesk_eval/uncertainty.py` | `bootstrap_interval`, `paired_difference_interval`, `mcnemar_table`, `mcnemar_exact_p`, `pair_units`; `random.Random(seed)` cục bộ |
| Vỏ chung và lời kết luận | `helpdesk_eval/comparison.py` | `Comparison`, `difference_verdict`, `mcnemar_verdict`, `overall_verdict`, `markdown_comparison`, `ComparisonRefused` |
| So sánh D1 | `helpdesk_eval/compare_scenarios.py` | pass@1, hoàn thành không vi phạm, pass^k; McNemar trên "đạt cả k lần" |
| So sánh D2 | `helpdesk_eval/compare_intake.py` | Từng trường và mọi trường |
| So sánh D3 | `helpdesk_eval/compare_retrieval.py` | Recall@5, MRR@10; McNemar trên "mọi đoạn vàng trong top 5" |
| Đọc hai vị trí kết quả | `helpdesk_eval/compare_runs.py` | Tự nhận loại (thư mục chạy kịch bản, thư mục có `samples/`, tệp hoặc thư mục `d3-retrieval-*.json`) |
| Lệnh | `helpdesk-eval compare <a> <b> [--config-a --config-b --seed --resamples --output]` | Không gọi LLM; thoát mã 2 và nêu lý do khi từ chối |
| Khoảng tin cậy trong báo cáo | `report.py` (`ScenarioTally`), `intake_report.py` (`Rate.interval`), `docqa_retrieval.py` (`recall_at_5_interval`, `mrr_at_10_interval`) | Chỉ thêm trường; CSV không đổi, JSON chỉ thêm khóa `interval` |
| Phương pháp ghi vào kế hoạch | `docs/testing/EVALUATION_PLAN.md` §4 | Mục "Phương pháp cụ thể" |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Percentile bootstrap 95%, 10 000 lần, seed mặc định 20261221 (hằng `DEFAULT_*` trong `uncertainty.py`); seed và số lần nằm trong từng `Interval` và trong chữ báo cáo, nên chạy lại ra đúng số.
- Đơn vị lấy mẫu lại là kịch bản (giữ k lần chạy cùng nhau), mẫu, câu hỏi. pass@1 và "hoàn thành không vi phạm" tính theo tỉ số tổng như `summarize` cũ; pass^k chỉ lấy lại mẫu trong các kịch bản đủ k lần chấm.
- McNemar chính xác hai phía: p = min(1, 2 P(X <= min(b, c))), X ~ Bin(b + c, 1/2) bằng `math.comb`. Không có cặp bất đồng thì p = 1 và lời kết luận nói rõ "không có cặp bất đồng" (không phải bằng chứng hai bên bằng nhau).
- Lời kết luận có một câu cho mỗi chỉ số, không để hai bảng nói trái nhau (lỗi review: D2 `category` từng ghi "cao hơn" ở bảng bootstrap nhưng p = 0,125 ở bảng McNemar). Chỉ số có McNemar (pass^k; từng trường và mọi trường D2; Recall@5 qua "mọi đoạn vàng trong top 5") chỉ được "cao hơn" khi khoảng không chứa 0, p < 0,05 và hai kiểm định cùng phía; MRR@10, pass@1 và hoàn thành không vi phạm chỉ theo khoảng tin cậy. Bảng McNemar chỉ có số đếm và p (p nhỏ hơn 0,0001 in là "< 0.0001"). Luật thêm: một đơn vị ghép cặp luôn "không kết luận được" (bootstrap một đơn vị có độ rộng 0, trông như chắc chắn).
- Từ chối so sánh khi: khác split; khác hash tập dữ liệu (D2, D3; thiếu hash ở bản ghi cũ thì chỉ ghi chú); không có đơn vị chung; báo cáo D3 ở trạng thái `skipped`; hai bên khác loại; thư mục có nhiều cấu hình mà không chọn `--config-*`. Đơn vị bị loại (không chấm được ở một bên, tệp kịch bản đổi hash, nhãn vàng D2 đổi, chỉ có ở một bên) được liệt kê kèm lý do, không loại âm thầm.
- k khác nhau giữa hai bên: bỏ so sánh pass^k và nói rõ trong ghi chú.
- Báo cáo so sánh ghi thêm các thiết lập khác nhau giữa hai bên (prompt, model, commit, chế độ truy xuất...) để không gán nhầm nguyên nhân.
- Câu chữ kết luận bằng tiếng Việt, phần còn lại của báo cáo tiếng Anh như các báo cáo hiện có. Lệnh `compare` tự đặt đầu ra stdout sang UTF-8 vì console Windows mặc định không in được.
- Đặt tên `uncertainty.py` thay vì `statistics.py` để không trùng thư viện chuẩn.
- Thay đổi hai test cũ của `test_intake_report.py` (khớp chuỗi đúng từng ký tự) cho khớp thêm khoảng tin cậy; không đổi hành vi nào khác.

## 4. Cách chạy và kiểm chứng
```
cd backend
uv run helpdesk-eval compare <thư mục A> <thư mục B>          # D1 hoặc D2; --config-a/--config-b nếu thư mục có A0 và A1
uv run helpdesk-eval compare <d3 A>/d3-retrieval-dev-bm25.json <d3 B>/d3-retrieval-dev-hybrid.json
uv run helpdesk-eval report <thư mục>                         # báo cáo D1 có khoảng tin cậy
```
- Kết quả thật (máy tác giả, `HELPDESK_TEST_DB=helpdesk_test_stats`): `uv run pytest`: `2875 passed, 5 skipped, 11 deselected`; `ruff format --check`: 378 tệp đã đúng định dạng; `ruff check`: sạch; `pyright`: 0 lỗi; `lint-imports`: 3 hợp đồng giữ nguyên. Bộ mới: 7 tệp test mới trong `tests/unit/eval/` (thư mục này từ 301 lên 338 test) (`test_uncertainty`, `test_comparison_verdicts`, `test_compare_scenarios`, `test_compare_intake`, `test_compare_retrieval`, `test_compare_cli`, `test_report_intervals`; chỉnh thêm `test_intake_report`).
- Giá trị tay trong test: McNemar (5,0) = 2/32, (0,6) = 2/64, (3,1) = 10/16, (2,2) = 1, (8,2) = 112/1024; ca D1, D2, D3 có số tính tay trong docstring; khoảng tin cậy của hằng số là hằng số; hai đơn vị 0 và 1 cho [0, 1]; hai cận là phân vị 2,5 và 97,5 (đếm bằng thống kê giả); cùng seed cùng kết quả, khác seed khác kết quả; generator toàn cục không bị đụng.
- Thử làm sai: bỏ hệ số 2 hoặc bỏ cận 1 của p, lệch chỉ số phân vị trên, bỏ seed, đổi điều kiện "chứa 0", ngưỡng p, nhánh không có cặp bất đồng, luật một đơn vị, bỏ lọc k đủ ở pass^k, bỏ kiểm nhãn vàng D2, bỏ kiểm hash D3, bỏ kiểm split D1: đều có test đỏ.
- Chạy trên kết quả dev có sẵn (chỉ đọc): D2 prompt v1 so v2 (75 mẫu), D1 v1 so v2 (13 kịch bản chung). Chỉ là tập chỉnh, **không dùng làm số báo cáo**.
- **Chưa kiểm chứng:** chưa chạy trên kết quả D3 thật (máy này không có thư mục `docqa-*` cũ; D3 chỉ được kiểm bằng bản ghi dựng tay); chưa có số liệu so sánh trên split test; chưa kiểm độ phủ (coverage) của khoảng tin cậy bằng mô phỏng.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Không có LLM-as-judge (chờ chủ dự án chọn model); khi có, thêm một loại so sánh tương tự dùng cùng `uncertainty.py`.
- Percentile bootstrap thiên thấp khi n rất nhỏ (cỡ vài đơn vị) và khi tỉ lệ sát 0 hoặc 1 (khoảng có thể hẹp quá mức). Luôn đọc cùng p của McNemar và số đơn vị ghép cặp; n D1 ở dev chỉ 13 đến 22 kịch bản.
- Chưa hiệu chỉnh nhiều phép so sánh: D2 so sánh 8 chỉ số cùng lúc, mỗi cái ở mức 0,05; báo cáo nên nêu rõ chỉ số chính đã định trước.
- Các chỉ số D2 so sánh theo từng mẫu độc lập; chưa xét phụ thuộc giữa các mẫu cùng nguồn.
- Chưa có chỉ số thống kê cho tỉ lệ vi phạm thành công/cố gắng (EVALUATION_PLAN §4); thêm khi có số liệu A0 so A1.
- Chưa so sánh E5 theo k >= 3 trên D3 đầu-cuối (chưa có runner đầu-cuối).

## 6. Điểm cần chú ý cho người làm tiếp
- Thêm loại đánh giá mới: viết hàm `compare_*` trả `Comparison` và thêm một nhánh ở `compare_runs._kind_of`; không rẽ nhánh theo mã dịch vụ.
- `Interval` là dataclass cố định; `RetrievalReport` đọc được cả tệp JSON cũ (thiếu trường khoảng tin cậy thì là `None`).

## 7. Bước tiếp theo đề xuất
- Khi có kết quả test split đóng băng: chạy `compare` đúng một lần cho E1 (A0 so A1), E3 (ba chế độ) và ghi nguyên văn vào báo cáo.
- Định trước chỉ số chính của mỗi thí nghiệm (pass^k cho D1, all fields cho D2, Recall@5 cho D3) để tránh chọn sau khi xem kết quả.
