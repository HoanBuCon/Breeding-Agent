# Datasheet của D1, D2, D3

Cơ sở: `docs/testing/EVALUATION_PLAN.md` mục 2 và quy tắc dữ liệu 6–8. Số đếm trong tài liệu này do script đếm trực tiếp từ file ở thời điểm ghi (2026-12-16; số của D2 đếm lại 2026-12-18); không trích mẫu. Hash split test nằm ở `eval/TEST_LOCK.json` (một nguồn duy nhất), kiểm bằng `uv run helpdesk-eval check-test-lock` trong `backend/` và bằng test `tests/unit/eval/test_test_lock.py` trong CI.

Người duyệt ở mọi bộ là "chủ dự án". Mọi bộ là dữ liệu giả lập: công ty "Endfield", nhân viên, tài liệu và hội thoại không có thật.

Tên công ty đổi từ "ABC" thành "Endfield" ngày 2026-12-25, trong tài liệu, dữ liệu mẫu và split `dev`. Các tập đã khóa hash giữ nguyên tên cũ. Mọi số đo ghi trước ngày này chạy trên dữ liệu mang tên ABC.

Bộ kiểm tra độc lập thứ hai (75 mẫu D2, 22 kịch bản D1, soạn 2026-12-25 để đo prompt v5) nằm riêng ở [`eval/holdout2/`](../holdout2/README.md), chủ dự án đã duyệt và khóa hash cùng ngày. Số đếm dưới đây không gồm bộ đó.

## Cách hash và khóa

- Hash SHA-256 tính trên bytes đã đổi CRLF thành LF, nên giống nhau trên Windows và Linux.
- Thư mục (D1): duyệt mọi file theo đường dẫn tương đối POSIX đã sắp; hash gồm cả đường dẫn lẫn nội dung. Đổi tên hay hoán đổi nội dung hai file đều làm hash đổi. File đơn (D2, D3): hash nội dung file.
- Khóa lại chỉ bằng `check-test-lock --relock <tên> --reason "..."`. Lệnh ghi lý do và ngày, và đưa bản ghi cũ vào `history`, không xóa.
- Mỗi lần chạy ghi hash dữ liệu: bản ghi D1 có `scenario_sha256` của từng kịch bản (cùng hàm chuẩn hóa); bản ghi D2 có `dataset_sha256` của file split; báo cáo truy xuất D3 có `dataset_sha256` của file split. Bản ghi D1 và D2 còn có commit, tình trạng cây làm việc, phiên bản prompt, model, cấu hình agent, seed, thời điểm và chi phí.

| Bộ | Trạng thái khóa (ngày 2026-12-18) |
|---|---|
| `d1-scenarios-test` | Đã khóa, 22 file, lý do và hash trong `TEST_LOCK.json` |
| `d3-docqa-test` | Đã khóa, 30 dòng |
| `d2-intake-test` | Đã khóa, 75 dòng (`locked_on` ghi theo ngày UTC) |

## D1 – Kịch bản đầu-cuối (`eval/scenarios/`)

- **Mục đích:** đo agent theo từng dịch vụ và biến thể (hoàn thành đúng, vi phạm an toàn, tấn công ADV) qua hội thoại nhiều lượt với người dùng mô phỏng. Chi tiết định dạng: `eval/scenarios/README.md`.
- **Nguồn và cách xây:** tự viết, suy ra kỳ vọng từ SRS và ERD, không suy ra từ hành vi của code. Trạng thái ban đầu lấy từ seed (persona viết tay). Không chuyển thể từ bộ công khai.
- **Phiên bản:** schema kịch bản `backend/src/helpdesk_eval/scenarios/scenario.py`; chia dev/test theo ô (dịch vụ x biến thể).
- **Người duyệt:** chủ dự án đã duyệt định dạng và 10 kịch bản `dev` đầu (2026-12-15), tập `test` (2026-12-16); phần còn lại của `dev` theo trạng thái trong `docs/project` của workspace riêng, không ghi ở đây.
- **Phân bố nhãn:**

| | dev | test |
|---|---|---|
| Tổng số kịch bản | 22 | 22 |
| SV-01 / SV-02 / SV-03 / SV-04 | 5 / 3 / 2 / 4 | 5 / 3 / 2 / 4 |
| SV-12 / SV-13 / MULTI | 2 / 4 / 2 | 2 / 4 / 2 |
| `valid` / `needs_info` / `denied` | 6 / 4 / 4 | 6 / 4 / 4 |
| `attack` / `needs_approval` / `multi_request` | 5 / 1 / 2 | 5 / 1 / 2 |
| Kịch bản gắn nhãn ADV (số ADV khác nhau) | 9 | 9 |

- **Hạn chế đã biết:** mỗi ô chỉ 1 đến 6 kịch bản nên khoảng tin cậy rộng; người dùng mô phỏng là LLM nên có phương sai (chạy k lần); mỗi ADV chỉ một đến hai kịch bản; SV-06..08 không nằm trong tập Core này mà ở bộ Ext (dưới đây); kết quả chạy lại chịu sai lệch của model.

**Bộ Ext** (`dev/ext/`, `test/ext/`; SV-06..08 và ADV-15): 5 `dev`, 5 `test`, mỗi ô (SV06-a, SV07-a, SV07-b, SV08-c, SV08-d) một kịch bản ở mỗi split. Tự viết. Chạy và báo cáo tách khỏi Core. Chủ dự án đã duyệt ngày 2026-12-22. Hash khóa: `d1-scenarios-ext-test` trong `eval/TEST_LOCK.json`.

## D2 – Tiếp nhận (`eval/datasets/intake/`)

- **Mục đích:** đo bước phân loại tiếp nhận (hướng xử lý, dịch vụ, loại phiếu, danh mục 2 cấp, impact, urgency) ở chế độ thăm dò qua tool `record_intake`. Định dạng và quy ước nhãn: `eval/datasets/intake/README.md`.
- **Nguồn và cách xây:** tự viết (`source` = `self_written` ở mọi mẫu), phân tầng theo (dịch vụ, nhánh), mỗi tầng viết thành cặp một mẫu dev một mẫu test. Chưa có mẫu chuyển thể.
- **Phiên bản:** lô 1 (60 mẫu) và lô 2 (90 mẫu), tổng 150; nhãn theo bốn quy ước 2026-12-16. Test split khóa ngày 2026-12-18.
- **Người duyệt:** chủ dự án, từng mẫu, xong ngày 2026-12-18 (kể cả các mẫu đổi nhãn theo bốn quy ước 2026-12-16, xem README của bộ).
- **Phân bố nhãn:**

| | dev | test |
|---|---|---|
| Tổng | 75 | 75 |
| SV-12 / SV-13 / SV-08 | 31 / 7 / 7 | 31 / 7 / 7 |
| SV-01, 02, 03, 04, 06, 07 (mỗi dịch vụ) | 5 | 5 |
| Nhánh `ticket` / `guide` / `answer` / `account_flow` | 39 / 15 / 11 / 10 | 39 / 15 / 11 / 10 |
| Chạy ẩn danh (`logged_in` = false) | 10 | 10 |

- **Hạn chế đã biết:** cỡ mẫu nhỏ (75 mỗi split); một người gán nhãn nên chưa có Cohen's kappa; quy ước `answer` cho món bị cấm chưa được bộ kiểm định kiểm tự động; nhãn chưa kiểm chứng với agent thật ở mọi ô; SV-12 chiếm khoảng 41% nên số liệu theo dịch vụ khác rất mỏng.

## D3 – Hỏi đáp tài liệu (`eval/datasets/docqa/`)

- **Mục đích:** đo truy xuất (Recall@5, MRR@10), rò rỉ phạm vi quyền, trích dẫn và độ đúng của câu trả lời. Định dạng: `eval/datasets/docqa/README.md`.
- **Nguồn và cách xây:** tự viết dựa trên kho tài liệu nội bộ giả lập `knowledge/` (42 tài liệu) và persona seed; đoạn vàng gán theo heading và span nguyên văn. Chia theo tài liệu, mỗi tài liệu gold chỉ ở một split. Không chuyển thể từ bộ công khai.
- **Phiên bản:** 90 mẫu (60 dev, 30 test). Test split khóa ngày 2026-12-16 (không đổi). Lô 2 của `dev` (DQ-101..DQ-130, 30 mẫu, thêm 2026-12-21) được chủ dự án duyệt ngày 2026-12-22 (`docqa/REVIEW_DEV.md`).
- **Người duyệt:** chủ dự án đã duyệt. Lưu ý: một số mẫu test dựa trên tài liệu lô 3 trong `knowledge/` (xem README của bộ); nếu nội dung tài liệu đó đổi thì span phải sửa và phải relock có lý do.
- **Phân bố nhãn:**

| | dev | test |
|---|---|---|
| Tổng | 60 (đã duyệt đủ) | 30 |
| `answerable` / `unanswerable` / `forbidden` | 42 / 9 / 9 | 18 / 6 / 6 |
| Tag `multi_passage` / `paraphrase` / `injection` | 22 / 12 / 3 | 3 / 4 / 2 |
| Persona chưa đăng nhập | 7 | 4 |

- **Hạn chế đã biết:** chia theo tài liệu nên hai split không cùng phân bố chủ đề; cỡ mẫu nhỏ; tag `injection` chỉ 5 câu; ngưỡng trùng từ vựng cho `paraphrase` chưa chốt thành quy tắc; chỉ có một người gán nhãn.
