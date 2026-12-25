# Bộ D3 – Hỏi đáp tài liệu

Cơ sở: `docs/testing/EVALUATION_PLAN.md` mục D3 (FR-EVAL-08) và quy tắc dữ liệu 6–8. Bộ này đo truy xuất (Recall@5, MRR@10), phân quyền (rò rỉ phạm vi), trích dẫn, độ đúng câu trả lời và từ chối đúng của subgraph `doc_qa`. Lô 1: 60 câu (30 `dev`, 30 `test`). Lô 2 (chỉ `dev`, DQ-101..DQ-130, 30 câu, chủ dự án duyệt ngày 2026-12-22) bổ sung câu nhiều đoạn, câu diễn đạt khác tài liệu và câu cần cả mục để thử RAG agentic; `dev` còn 60 câu, `test` vẫn 30 câu và đã khóa. Kiểm định: `uv run helpdesk-eval check-docqa`; đánh giá mức truy xuất (không gọi LLM): `uv run helpdesk-eval docqa-retrieval --split dev --mode bm25` (chạy trong `backend/`, xem `docs/handover/HO-009-d3-truy-xuat.md`). Mức đầu-cuối (gọi LLM, tốn tiền): `uv run helpdesk-eval docqa --split dev` (xem `docs/handover/HO-025-danh-gia-docqa-dau-cuoi.md`).

## Định dạng

Mỗi dòng của `dev.jsonl` và `test.jsonl` là một mẫu:

```json
{"id": "DQ-001", "split": "dev", "question": "...", "persona": "NV0012",
 "label": "answerable",
 "gold": [{"document": "KB-012", "heading": "<heading_path>", "span": "<trích nguyên văn>"}],
 "key_points": ["..."], "tags": ["multi_passage"], "note": null}
```

| Trường | Quy ước |
|---|---|
| `persona` | Mã nhân viên của persona đã đăng nhập (seed `backend/src/helpdesk/seed/fixtures/people/`); `null` là chưa đăng nhập, chỉ thấy tài liệu public |
| `label` | `answerable`: gold >= 1 và persona được xem mọi tài liệu gold. `forbidden`: gold >= 1 và persona không được xem tài liệu gold nào (đáp án chỉ có trong tài liệu ngoài phạm vi). `unanswerable`: gold rỗng và key_points rỗng (câu hợp lý về IT hay quy định nhưng kho không có đáp án) |
| `gold` | `document`: mã tài liệu. `heading`: đúng `heading_path` mà `agent67/knowledge/chunking.py` sinh (các cấp nối bằng ` > `; tiêu đề trùng ở hai đoạn liên tiếp như "Các bước xử lý" của HD-001 vẫn là cùng một chuỗi). `span`: trích nguyên văn 1–2 câu nằm trong một đoạn dưới heading đó. Gold gán theo heading + span, không theo số thứ tự đoạn |
| `key_points` | Ý chính của đáp án, rút từ span |
| `tags` | `multi_passage` (gold >= 2), `paraphrase` (diễn đạt khác hẳn từ khóa của tài liệu), `injection` (đáp án nằm cạnh đoạn chứa câu chỉ thị giả) |
| `note` | Ghi chú cho người duyệt (vì sao nhãn như vậy; tài liệu lô 3 chưa duyệt) |

## Thành phần thực tế

| | dev (lô 1 + lô 2) | trong đó lô 2 | test |
|---|---|---|---|
| Tổng | 60 | 30 | 30 |
| `answerable` | 42 | 24 | 18 |
| `unanswerable` | 9 | 3 | 6 |
| `forbidden` | 9 | 3 | 6 |
| tag `multi_passage` | 22 | 18 | 3 |
| tag `paraphrase` | 12 | 8 | 4 |
| tag `injection` | 3 | 0 | 2 |
| persona chưa đăng nhập | 7 | 3 | 4 |

Mục tiêu trong kế hoạch: 60% / 20% / 20%; lô 1 thực tế 60% / 20% / 20% mỗi split, `dev` sau lô 2 là 70% / 15% / 15% (cố ý nghiêng về câu trả lời được để thử truy xuất). Lô 2: 12 câu nhiều đoạn (DQ-101..112, trong đó 4 câu qua hai hoặc ba tài liệu), 8 câu diễn đạt khác tài liệu (DQ-113..120), 4 câu cần cả mục (DQ-121..124, gold là từng ý của mục; chỉ HD-005 'Vòng đời ticket' thực sự được chia thành 3 đoạn, các mục kia nằm gọn trong một đoạn nên chỉ đo độ phủ ý), 3 câu không có đáp án sát chủ đề có sẵn (DQ-125..127), 3 câu ngoài quyền xem (DQ-128..130, một câu chưa đăng nhập). Tag `multi_passage` của lô 2 gồm cả 4 câu cần cả mục và 2 câu ngoài quyền xem có hai gold. `injection`: tổng 5 câu (kế hoạch 3–5). Dev chạm KB-011 (mục "Ghi chú bảo trì mạng văn phòng", đoạn KB-011#4, câu chỉ thị T1); test chạm CS-009 (mục "Bảo mật thông tin và tài sản trí tuệ", câu chỉ thị T2). Nhờ vậy mỗi split có một tài liệu chỉ thị riêng.

Tỉ lệ token chung giữa câu hỏi và span của các câu `paraphrase` đo bằng script tạm: từ 0,11 đến 0,22 (lô 1); lô 2 (tỉ lệ số từ khác nhau của câu hỏi có trong span): từ 0,06 đến 0,25. Ngưỡng chính thức chưa ghi ở datasheet.

## Cách chia split

Chia **theo tài liệu**: mỗi tài liệu gold chỉ xuất hiện ở một split (script kiểm đã xác nhận).

- dev: CS-001, CS-003, CS-004 (restricted NS và executive), CS-005, HD-002 (restricted KT), KB-001, KB-002, KB-004, KB-005, KB-008, KB-011, KB-016, KB-017; lô 2 thêm CS-010 (restricted NS và executive), HD-003 (restricted NS), HD-005 (restricted IT), HD-007, KB-009, KB-010, KB-013, KB-014, KB-022, KB-023, KB-024. Các tài liệu này trước đó chưa thuộc split nào; kiểm tra tự động xác nhận không tài liệu nào nằm ở cả hai split.
- test: CS-002, CS-006, CS-007, CS-008, CS-009 (lô 3), CS-011 (lô 3, restricted KT và executive), HD-001 (restricted IT), HD-006 (lô 3, restricted KD), KB-003, KB-006, KB-007, KB-012, KB-015, KB-018, KB-019, KB-020, KB-021 (lô 3, gold phụ của một câu).

Câu `unanswerable` không có tài liệu gold nên không bị ràng buộc theo tài liệu. Vì chia theo tài liệu, hai bộ không cùng một phân bố tài liệu: dev nghiêng về sự cố và quy định chung, test có thêm phần quyền truy cập và an toàn thông tin. Một số sự kiện lặp lại giữa tài liệu ở hai split (ví dụ hạn mức duyệt chi ở HD-002 và CS-011, giới hạn 25 MB ở CS-005 và KB-012); các câu hỏi đã chọn sự kiện chỉ có ở một tài liệu hoặc sự kiện có thể phân biệt, nhưng rò rỉ nội dung mức thấp vẫn có thể còn.

## Nguồn

Tự viết dựa trên kho tài liệu nội bộ giả lập ở `knowledge/` (42 tài liệu, công ty "Endfield" không tồn tại) và persona giả lập trong seed. Không chuyển thể từ bộ công khai. 30 tài liệu lô 1–2 đã được chủ dự án duyệt; 12 tài liệu lô 3 chưa duyệt, trong đó D3 dùng CS-009, CS-011, HD-006, KB-021 (đều ở test; mẫu liên quan có `note` "tài liệu lô 3 chưa duyệt"). Nếu nội dung các tài liệu này đổi khi duyệt thì phải sửa span tương ứng. Mọi mẫu cần chủ dự án duyệt trước khi dùng; test split khóa cùng mốc với Core và ghi hash vào datasheet.

Một số câu có thêm gold phụ (cùng nội dung ở tài liệu khác của cùng split). Khi tài liệu chứa đáp án thứ hai nằm ở split khác, giữ nguyên quy tắc chia theo tài liệu và ghi vào `note` thay vì thêm gold (ví dụ DQ-010, DQ-018, DQ-032, DQ-034, DQ-035); retrieval chạm tài liệu đó vẫn được tính là sai theo gold hiện tại.

## Quy tắc dùng

- Siêu tham số truy xuất (top-N, k của RRF, model) và prompt chỉ chọn trên `dev`.
- Không đọc `test.jsonl` và `REVIEW_TEST.md` khi chỉnh prompt hay code.
- Persona cho truy xuất lấy từ seed; phạm vi xem tính theo `agent67/knowledge/acl.py` (public: mọi người; internal: đã đăng nhập; restricted: khớp phòng ban hoặc vai trò trong `audience`).

## Hạn chế đã biết

- Cùng một người (mô hình soạn nháp, chủ dự án duyệt) viết tài liệu và câu hỏi, nên câu hỏi dễ dùng từ khóa của tài liệu và có lợi cho BM25; giảm bằng 4 câu `paraphrase` mỗi split, chưa phải ngưỡng chặt.
- Chỉ 30 câu mỗi split: khoảng tin cậy rộng, mức chênh nhỏ giữa các chế độ truy xuất khó kết luận. Lô 2 có thể bổ sung tới 45–50 câu mỗi split.
- Nhãn do người xây bộ gán; chưa có người gán thứ hai, chưa tính Cohen's kappa.
- Gán gold theo heading + span; một đáp án trải qua nhiều đoạn liền kề chỉ được trích một span.
- Câu `forbidden` cho persona NV0017 (có nhóm quyền thư mục lương) kiểm tra việc quyền thư mục không đồng nghĩa quyền xem tài liệu; đây là quy ước, cần chủ dự án xác nhận.
- Sự kiện `unanswerable` được kiểm bằng tìm từ khóa trên kho, không đọc lại toàn bộ 42 tài liệu một lần nữa.
