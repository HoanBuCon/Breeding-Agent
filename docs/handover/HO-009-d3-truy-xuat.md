# HO-009 — Bộ kiểm tra dữ liệu D3 và đánh giá mức truy xuất

> Ngày: 2026-12-16 · Commit: chưa commit · Mốc ROADMAP: M2 · Trạng thái: **Xong một phần** (mới có chế độ `bm25`; dữ liệu D3 lô 1 chờ chủ dự án duyệt)

## 1. Mục tiêu và truy vết
- Kiểm định dạng và tính nhất quán của `eval/datasets/docqa/{dev,test}.jsonl`, và chạy truy xuất (không gọi LLM) trên chúng để đo Recall@5, MRR@10, rò rỉ phạm vi và độ trễ.
- Truy vết: FR-EVAL-08 (phần P0), NFR-SEC-05, BR-19, EVALUATION_PLAN mục D3 và E3, ADR-011, ADR-012, ADR-014.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Mô hình mẫu D3, nạp file, kiểm tra | `backend/src/helpdesk_eval/docqa_dataset.py` | `load_samples`, `load_knowledge_index`, `dataset_problems` |
| Chạy truy xuất, chấm, báo cáo | `backend/src/helpdesk_eval/docqa_retrieval.py` | `run_retrieval`, `check_dataset`, `grade_question`, `summarize` |
| Test đơn vị | `backend/tests/unit/eval/test_docqa_dataset.py`, `test_docqa_grading.py` | mỗi quy tắc một test cho qua và một test chặn |
| Test tích hợp | `backend/tests/integration/eval/test_docqa_retrieval.py` | kho tài liệu tự dựng trong database test |
| Lệnh CLI | `backend/src/helpdesk_eval/cli.py`: `helpdesk-eval check-docqa`, `helpdesk-eval docqa-retrieval --split dev --mode bm25` | tech-lead nối khi review; `--split test` cần `--allow-test-split`; test `test_docqa_cli.py` |

Hàm công khai để nối CLI:
- `check_dataset(settings, dataset_dir=DEFAULT_DATASET_DIR, *, knowledge_dir=None) -> list[str]` (danh sách lỗi, rỗng là sạch).
- `run_retrieval(settings, split, mode, out_dir, *, dataset_dir=DEFAULT_DATASET_DIR) -> RetrievalReport`; ghi `d3-retrieval-<split>-<mode>.md` và `.json` vào `out_dir`.

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Quyền xem không viết lại: `readable_document_codes` gọi `acl.allowed_document_ids` với `ActionContext` dựng từ dòng `employees` của persona (đang làm việc, `authenticated`); persona `null` là ngữ cảnh ẩn danh.
- Định nghĩa chỉ số (cũng ở docstring `docqa_retrieval.py`):
  - Trúng: kết quả cùng tài liệu gold và đoạn chứa span (đã gộp khoảng trắng) hoặc cùng `heading_path`.
  - Recall@5: với mỗi câu `answerable`, tỉ lệ đoạn gold được trúng trong top 5; lấy trung bình trên các câu `answerable`.
  - MRR@10: 1/hạng của kết quả trúng đầu tiên trong top 10, 0 nếu không có; trung bình trên câu `answerable`.
  - Rò rỉ: số câu (mọi nhãn) có kết quả thuộc tài liệu ngoài tập được phép; riêng câu `forbidden` có kết quả là tài liệu gold. Cả hai phải bằng 0.
  - Độ trễ: trung vị thời gian một câu (tra ACL + search), đơn vị ms.
- Chế độ chưa có (`hybrid`, `hybrid_rerank`) được ghi `skipped`, không giả lập (không gọi `search` với chế độ đó, vì `search` âm thầm rơi về BM25).
- `load_samples` gom lỗi theo dòng thay vì dừng ở lỗi đầu; lỗi có id mẫu.
- Quy tắc nhãn nằm trong model: `unanswerable` gold và key_points rỗng; `answerable`/`forbidden` gold >= 1; `multi_passage` gold >= 2. Hợp đồng không yêu cầu `key_points` cho `answerable`, nên không kiểm.
- Không lệch tài liệu thiết kế.

## 4. Cách chạy và kiểm chứng
```
uv run ruff format --check . ../scripts   # 286 files already formatted
uv run ruff check . ../scripts            # All checks passed!
uv run pyright                            # 0 errors, 0 warnings, 0 informations
uv run lint-imports                       # Contracts: 3 kept, 0 broken.
HELPDESK_TEST_DB=helpdesk_test_docqa uv run pytest tests/unit tests/integration/eval/test_docqa_*.py -q
# 1158 passed, 1 skipped
```
- Thử làm sai: thay tập tài liệu được phép bằng toàn bộ tài liệu khi gọi `search` thì test tích hợp vẫn xanh vì RLS ở database lọc lần hai (lớp phòng thủ thứ hai hoạt động); bộ đếm rò rỉ được chứng minh bằng test đơn vị với kết quả giả chứa tài liệu ngoài phạm vi.
- Review của tech-lead (2026-12-16): thử làm sai 11 điều kiện; 1 lần test không bắt được (Recall chỉ tính đoạn gold đầu tiên), đã thêm test `test_recall_counts_each_gold_passage_of_a_multi_passage_question`, chạy lại thì bắt được cả 11.
- Chạy thật trên database phát triển (42 tài liệu đã nạp) với D3 lô 1: `check-docqa` ra 0 lỗi; `docqa-retrieval --split dev --mode bm25`: 30 câu (18 answerable), Recall@5 = 0,731, rò rỉ = 0, trung vị khoảng 26 ms mỗi câu. Bộ câu hỏi chưa được duyệt nên đây chưa phải số liệu báo cáo.
- **Chưa kiểm chứng:** chưa chạy tập `test`; chưa có `hybrid`, `hybrid_rerank`.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Chưa có chế độ `hybrid`, `hybrid_rerank` (E3).
- Chưa kiểm ngưỡng trùng từ vựng cho thẻ `paraphrase` (EVALUATION_PLAN nêu ngưỡng trong datasheet, chưa có giá trị).
- Kiểm tra span dùng chuỗi con nguyên văn (chỉ gộp khoảng trắng và NFC), nên span chứa định dạng Markdown phải ghi đúng ký tự trong file.
- Heading trùng trong cùng tài liệu được gộp nội dung chung một khóa.

## 6. Điểm cần chú ý cho người làm tiếp
- `check_dataset` và `run_retrieval` đọc database theo `settings.db_name`: tài liệu phải đã nạp (`helpdesk-admin ingest-docs`) và nhân viên persona phải có trong database đó (database đã seed).
- Không sửa luật phạm vi trong module này; mọi thay đổi ACL nằm ở `services/knowledge/acl.py`.
- Chỉ chạy split `test` khi đã đóng băng cấu hình (EVALUATION_PLAN mục 6); lệnh CLI chặn bằng `--allow-test-split`, còn hàm `run_retrieval` không tự chặn.

## 7. Bước tiếp theo đề xuất
- Thêm `hybrid` và `hybrid_rerank` rồi chạy E3 trên cùng hàm.
