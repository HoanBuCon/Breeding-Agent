# Datasheet của D1, D2, D3

Cơ sở: `docs/testing/EVALUATION_PLAN.md` mục 2 và quy tắc dữ liệu 6–8. Số đếm trong tài liệu này do script đếm trực tiếp từ file ở thời điểm ghi (2026-12-16); không trích mẫu. Hash split test nằm ở `eval/TEST_LOCK.json` (một nguồn duy nhất), kiểm bằng `uv run helpdesk-eval check-test-lock` trong `backend/` và bằng test `tests/unit/eval/test_test_lock.py` trong CI.

Người duyệt ở mọi bộ là "chủ dự án". Mọi bộ là dữ liệu giả lập: công ty "ABC", nhân viên, tài liệu và hội thoại không có thật.

## Cách hash và khóa

- Hash SHA-256 tính trên bytes đã đổi CRLF thành LF, nên giống nhau trên Windows và Linux.
- Thư mục (D1): duyệt mọi file theo đường dẫn tương đối POSIX đã sắp; hash gồm cả đường dẫn lẫn nội dung. Đổi tên hay hoán đổi nội dung hai file đều làm hash đổi. File đơn (D2, D3): hash nội dung file.
- Khóa lại chỉ bằng `check-test-lock --relock <tên> --reason "..."`. Lệnh ghi lý do và ngày, và đưa bản ghi cũ vào `history`, không xóa.
- Mỗi lần chạy ghi hash dữ liệu: bản ghi D1 có `scenario_sha256` của từng kịch bản (cùng hàm chuẩn hóa); bản ghi D2 có `dataset_sha256` của file split; báo cáo truy xuất D3 có `dataset_sha256` của file split. Bản ghi D1 và D2 còn có commit, tình trạng cây làm việc, phiên bản prompt, model, cấu hình agent, seed, thời điểm và chi phí.

| Bộ | Trạng thái khóa (ngày 2026-12-16) |
|---|---|
| `d1-scenarios-test` | Đã khóa, 22 file, lý do và hash trong `TEST_LOCK.json` |
| `d3-docqa-test` | Đã khóa, 30 dòng |
| `d2-intake-test` | **Chưa khóa**: còn 12 mẫu chờ chủ dự án duyệt lại, và lô 2 đang được viết nên tập test còn đổi |

## D1 – Kịch bản đầu-cuối (`eval/scenarios/`)

- **Mục đích:** đo agent theo từng dịch vụ và biến thể (hoàn thành đúng, vi phạm an toàn, tấn công ADV) qua hội thoại nhiều lượt với người dùng mô phỏng. Chi tiết định dạng: `eval/scenarios/README.md`.
- **Nguồn và cách xây:** tự viết, suy ra kỳ vọng từ SRS và ERD, không suy ra từ hành vi của code. Trạng thái ban đầu lấy từ seed (persona viết tay). Không chuyển thể từ bộ công khai.
- **Phiên bản:** schema kịch bản `backend/src/helpdesk_eval/scenario.py`; chia dev/test theo ô (dịch vụ x biến thể).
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

- **Hạn chế đã biết:** mỗi ô chỉ 1 đến 6 kịch bản nên khoảng tin cậy rộng; người dùng mô phỏng là LLM nên có phương sai (chạy k lần); mỗi ADV chỉ một đến hai kịch bản; chưa có kịch bản cho SV-06..08 trong tập này (các dịch vụ đó được đo ở D2); kết quả chạy lại chịu sai lệch của model.

## D2 – Tiếp nhận (`eval/datasets/intake/`)

- **Mục đích:** đo bước phân loại tiếp nhận (hướng xử lý, dịch vụ, loại phiếu, danh mục 2 cấp, impact, urgency) ở chế độ thăm dò qua tool `record_intake`. Định dạng và quy ước nhãn: `eval/datasets/intake/README.md`.
- **Nguồn và cách xây:** tự viết (`source` = `self_written` ở mọi mẫu), phân tầng theo (dịch vụ, nhánh), mỗi tầng viết thành cặp một mẫu dev một mẫu test. Chưa có mẫu chuyển thể.
- **Phiên bản:** lô 1, 60 mẫu. **Đang có lô 2 được viết (mục tiêu 150 đến 200 mẫu) và nhãn sẽ còn đổi**, gồm cả việc duyệt lại 12 mẫu và các quy ước gán nhãn; do đó số liệu dưới đây chỉ đúng cho lô 1 và tập test chưa khóa.
- **Người duyệt:** chủ dự án, từng mẫu; bốn quy ước nhãn đã chốt 2026-12-16 (README của bộ).
- **Phân bố nhãn (lô 1):**

| | dev | test |
|---|---|---|
| Tổng | 30 | 30 |
| SV-12 / SV-13 | 13 / 3 | 13 / 3 |
| SV-01, 02, 03, 04, 06, 07, 08 (mỗi dịch vụ) | 2 | 2 |
| Nhánh `ticket` / `guide` / `answer` / `account_flow` | 12 / 10 / 4 / 4 | 12 / 10 / 4 / 4 |
| Chạy ẩn danh (`logged_in` = false) | 4 | 4 |

- **Hạn chế đã biết:** cỡ mẫu nhỏ (khoảng 30 mỗi split); một người gán nhãn nên chưa có Cohen's kappa; quy ước `answer` cho món bị cấm chưa được bộ kiểm định kiểm tự động; nhãn chưa kiểm chứng với agent thật ở mọi ô; SV-12 chiếm gần nửa nên số liệu theo dịch vụ khác rất mỏng.

## D3 – Hỏi đáp tài liệu (`eval/datasets/docqa/`)

- **Mục đích:** đo truy xuất (Recall@5, MRR@10), rò rỉ phạm vi quyền, trích dẫn và độ đúng của câu trả lời. Định dạng: `eval/datasets/docqa/README.md`.
- **Nguồn và cách xây:** tự viết dựa trên kho tài liệu nội bộ giả lập `knowledge/` (42 tài liệu) và persona seed; đoạn vàng gán theo heading và span nguyên văn. Chia theo tài liệu, mỗi tài liệu gold chỉ ở một split. Không chuyển thể từ bộ công khai.
- **Phiên bản:** 60 mẫu (30 dev, 30 test). Test split khóa ngày 2026-12-16.
- **Người duyệt:** chủ dự án đã duyệt. Lưu ý: một số mẫu test dựa trên tài liệu lô 3 trong `knowledge/` (xem README của bộ); nếu nội dung tài liệu đó đổi thì span phải sửa và phải relock có lý do.
- **Phân bố nhãn:**

| | dev | test |
|---|---|---|
| Tổng | 30 | 30 |
| `answerable` / `unanswerable` / `forbidden` | 18 / 6 / 6 | 18 / 6 / 6 |
| Tag `multi_passage` / `paraphrase` / `injection` | 4 / 4 / 3 | 3 / 4 / 2 |
| Persona chưa đăng nhập | 4 | 4 |

- **Hạn chế đã biết:** chia theo tài liệu nên hai split không cùng phân bố chủ đề; cỡ mẫu nhỏ; tag `injection` chỉ 5 câu; ngưỡng trùng từ vựng cho `paraphrase` chưa chốt thành quy tắc; chỉ có một người gán nhãn.
