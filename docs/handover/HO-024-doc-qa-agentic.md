# HO-024 — `doc_qa` agentic và lấy trọn mục

> Ngày: 2026-12-22 · Nhánh: `feat/agentic-rag-e5` (chưa commit khi viết) · Mốc ROADMAP: T5 (P1) · Trạng thái: **Xong một phần** (mới kiểm với LLM giả)

## 1. Mục tiêu và truy vết
- Trả lời câu hỏi nhiều ý từ tài liệu nội bộ: tách ý, tìm từng ý, viết lại truy vấn khi thiếu chứng cứ, lấy trọn mục.
- Truy vết: FR-AGT-11, FR-DOC-08, BR-19, BR-20; thí nghiệm E5; tool `consult_documents`.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Subgraph | `agent/doc_qa/subgraph.py` | Ba chế độ `single`, `single_expand`, `agentic` theo `DOC_QA_MODE` |
| Tách ý, viết lại | `agent/doc_qa/planning.py`, `agent/prompts/doc_qa_decompose.v1.md`, `doc_qa_rewrite.v1.md` | Không nhận nội dung tài liệu |
| Gom, chấm, lấy trọn mục | `agent/doc_qa/evidence.py` | Tất định, ngưỡng và trần là hằng có tên |
| Kết quả, BR-20 | `agent/doc_qa/answer.py` | |
| Đọc trọn mục | `services/knowledge/search.py` (`read_section`) | Lọc theo tập được phép và RLS |
| Lắp ráp | `agent/bootstrap.py` (`build_doc_qa`) | Dùng chung cho API, CLI và bộ đánh giá |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Ngưỡng `grade`: BM25 `12.0`, reranker `-4.0`. Chế độ `hybrid` dùng điểm BM25 vì điểm trộn RRF chỉ phản ánh thứ hạng.
- Một ý thiếu chứng cứ vẫn giữ các đoạn điểm thấp; `not_found` không gọi LLM sinh chỉ khi không có đoạn nào. Đoạn đạt ngưỡng của lượt tìm sau được ưu tiên trong giới hạn `top_k` mỗi ý.
- Đoạn do `expand` thêm mang điểm của đoạn kéo nó vào và không có điểm từng tầng.
- Mỗi vòng viết lại là một lời gọi LLM cho mọi ý thiếu; `graph_node` là `doc_qa.decompose`, `doc_qa.rewrite`, `doc_qa`.
- Đã sửa AGENT_AND_POLICY §5.1 và WORKFLOWS §7.2. Sơ đồ cũ có nhánh dừng khi hết ngân sách token trong `doc_qa`: code không có (token được cộng vào lượt ở graph chính), đã bỏ khỏi sơ đồ.

## 4. Cách chạy và kiểm chứng
Đặt `DOC_QA_MODE=agentic` trong `.env`.
```
uv run pytest tests/integration/knowledge tests/integration/graph tests/unit/agent tests/unit/knowledge -q
uv run pytest tests/integration/eval tests/integration/api tests/integration/checkpoint -q
```
- `462 passed`; `417 passed`. `ruff format --check`, `ruff check`, `pyright`, `lint-imports` sạch.

Phân bố điểm cao nhất mỗi câu trên D3 `dev` (30 câu, đo ở mức truy xuất, không dùng LLM; **tập chỉnh, không dùng báo cáo**):

| Nhóm | BM25 thô | Logit reranker |
|---|---|---|
| Trả lời được, có đoạn đúng trong top 5 | n=13: 14,8 đến 28,9 (trung vị 22,6) | n=16: -3,72 đến 4,69 (trung vị 0,61) |
| Trả lời được, trượt đoạn đúng | n=5: 14,0 đến 22,1 | n=2: -7,78; -3,77 |
| Không có trong tài liệu | n=6: 5,8 đến 18,7 (trung vị 10,4) | n=6: -9,35 đến -0,63 (trung vị -5,0) |
| Không được xem | n=6: 5,6 đến 22,3 (trung vị 13,1) | n=6: -8,19 đến 3,41 (trung vị -6,6) |

Điểm reranker được đo bằng cách chấm lại 20 ứng viên BM25, không chạy tầng embedding (máy thiếu bộ nhớ).

Đã đo với LLM thật và `hybrid_rerank` trên 60 câu `dev` (HO-025 mục 4): trung bình 1,72 lượt tìm và 0,27 vòng viết lại mỗi câu; chưa thấy tốt hơn `single`.

**Chưa kiểm chứng:** chất lượng tách ý và viết lại (chưa đọc tay); ngưỡng trên truy vấn ngắn do `decompose` và `rewrite` sinh ra (mới đo trên câu hỏi nguyên văn).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Với kho tài liệu hiện tại, `expand` gần như không đổi gì: khi nạp, 319 trên 322 cặp (tài liệu, heading) chỉ có một đoạn. E5 khó thấy khác biệt giữa `single` và `single_expand`.
- BM25 thô tăng theo độ dài truy vấn, nên truy vấn ngắn dễ bị coi là thiếu (chỉ tốn thêm lời gọi viết lại, không mất đoạn).
- Ngưỡng chọn trên 30 câu; cần đo lại khi `dev` lớn hơn hoặc khi đổi kho tài liệu.

## 6. Điểm cần chú ý cho người làm tiếp
- Mọi mã đoạn đưa vào prompt sinh phải nằm trong `retrieved_refs`, không thừa không thiếu (BR-20).
- `retrieve` chạy song song: nối `retrieve` tới node sau bằng cạnh thường; cạnh điều kiện đặt trên `retrieve` sẽ được xét riêng cho từng nhánh.
- Đổi prompt tách ý hoặc viết lại thì tạo phiên bản file mới.

## 7. Bước tiếp theo đề xuất
- Xem tỷ lệ ý bị chấm thiếu và chỉnh ngưỡng trên `dev`.
