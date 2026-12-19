# HO-020 — Truy xuất lai (BM25 + embedding) và reranker

> Ngày: 2026-12-20 · Nhánh: `feat/rag-hybrid` · Mốc ROADMAP: T5 (P1) · Trạng thái: **Xong** phần truy xuất; phần agentic (FR-AGT-11, FR-DOC-08) chưa làm

## 1. Mục tiêu và truy vết
- Tìm đúng đoạn tài liệu cả khi người hỏi dùng từ khác với tài liệu, vẫn giữ phân quyền ở mọi tầng.
- Truy vết: FR-DOC-04..07, BR-19, NFR-SEC-05, NFR-PERF-03, NFR-PORT-01, NFR-EXT-04; ADR-012, ADR-019; bảng `document_chunks`, `tool_invocations`.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Hợp đồng mô hình | `core/retrieval.py` | `Embedder`, `Reranker`, `RetrievalModels`; nằm trong `RunContext` |
| Chạy mô hình ONNX | `services/knowledge/onnx_models.py` | Mô hình ghim revision; chỉ đọc file trên máy |
| Tìm kiếm ba tầng | `services/knowledge/search.py`, `fusion.py`, `passages.py` | Trả `SearchResult(hits, mode)`, `mode` là chế độ thật sự đã chạy |
| Vector lúc nạp | `services/knowledge/ingest.py` (`embed_chunks`) | Chỉ tính đoạn chưa có vector đúng mô hình; `CHUNKING_VERSION = 2` |
| Nhật ký | `agent/tools/registry.py` (`ToolOutcome.trace`), `agent/gateway.py` | Điểm từng tầng lưu ở `tool_invocations.result.trace`, không gửi cho LLM |
| Đánh giá | `helpdesk_eval/docqa_retrieval.py`, `retrieval_setup.py`, hai runner | Thiếu mô hình hoặc vector thì từ chối chạy hoặc ghi `skipped`; báo cáo ghi chế độ và tên mô hình |
| Lệnh | `helpdesk-admin fetch-models`, `make models` | Tải khoảng 1,25 GB, hỏi trước |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- ONNX Runtime thay PyTorch, chọn bản fp32/int8, tên tài liệu trong văn bản: ADR-019.
- Thiếu reranker ở chế độ `hybrid_rerank` thì hạ về `bm25`, không về `hybrid` (theo chữ của FR-DOC-07).
- Việc thiếu vector chỉ xét trên đoạn người hỏi được xem. Vì vậy hai người dùng có thể chạy hai chế độ khác nhau, và cảnh báo không nêu tên tài liệu.
- Embedding câu hỏi chạy trước khi mở transaction; reranker vẫn chạy trong transaction (giữ một kết nối khoảng 0,4 giây).

## 4. Cách chạy và kiểm chứng
Bật chế độ đầy đủ: `make models`, đặt `RETRIEVAL_MODE=hybrid_rerank` trong `.env`, rồi `make db-docs`.

Đo trên D3 `dev` (30 câu, 18 câu `answerable`; AMD Ryzen 7 7840H, CPU). **Đây là tập chỉnh, không phải số liệu báo cáo:**

| Chế độ | Recall@5 | MRR@10 | Trung vị mỗi câu | Rò rỉ |
|---|---|---|---|---|
| `bm25` | 0,704 | 0,595 | 28 ms | 0 |
| `hybrid` | 0,759 | 0,641 | 62 ms | 0 |
| `hybrid_rerank` | 0,954 | 0,745 | 462 ms | 0 |

- Test: 1867 + 333 + 588 passed, 1 skipped (chia ba phần). Ruff, pyright, lint-imports sạch. Môi trường không có nhóm `rag`: nhóm eval/gateway/knowledge/llm/seed và unit knowledge 446 passed, 4 skipped trên bản cuối của sub-agent; sau đó mới thêm 3 test lúc review.
- Test với mô hình thật (`pytest -m models`): 9 passed.
- Review của tech-lead: thử làm sai 15 điều kiện. Ba điều kiện lúc đầu không test nào bắt được (tiền tố `query:`, tài liệu cấm chiếm chỗ trong top 30, API không nạp mô hình); đã thêm test, nay cả 15 đều đỏ.
- Chạy thật qua API với LLM thật, bốn câu: trả lời đúng kèm trích dẫn; câu về tài liệu lương và câu không có trong tài liệu đều báo không tìm thấy. Nhật ký ghi `hybrid_rerank` cho ba lượt tra tài liệu (câu thứ tư agent tra danh mục thiết bị).
- **Chưa kiểm chứng:** tập `test`; `make models` và lệnh tải qua mạng (file đã tải bằng script riêng); máy không có AVX-512; nhiều người hỏi cùng lúc; ảnh hưởng tới điểm D1/D2 khi bật chế độ mới.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Tập `dev` nhỏ: so với BM25 cũ, kiểm định dấu cho p = 0,0625.
- Chế độ lai gần như luôn trả về đoạn nào đó, nên câu ngoài phạm vi vẫn tốn một lời gọi LLM để kết luận không có. Node `grade` (P1) sẽ xử lý.
- Tiến trình cần khoảng 2,5 GB bộ nhớ khi nạp e5-base và reranker.
- CSV và JSON của báo cáo D1/D2 chưa có cột chế độ truy xuất (metadata từng lượt và bản Markdown đã có).

## 6. Điểm cần chú ý cho người làm tiếp
- Database nạp ở chế độ `bm25` không có vector. Đổi chế độ thì phải chạy lại `ingest-docs`, và tạo lại template trước khi chạy đánh giá.
- `make setup` và `make check-backend` gỡ nhóm `rag`; chạy `make models` để cài lại.
- Đổi tiền tố, pooling hay độ dài cắt thì phải đổi `INPUT_FORMAT_VERSION`, nếu không vector cũ vẫn bị dùng.
- Chấm từng cặp một (`RERANK_BATCH_SIZE = 1`) là có chủ đích: bản int8 cho điểm khác nhau tùy các cặp cùng lô.
- `tokenizers` phải dưới 1.0.

## 7. Bước tiếp theo đề xuất
- Node `decompose`, `grade`, `rewrite`, `expand` của `doc_qa` (FR-AGT-11, FR-DOC-08). Điểm reranker trong nhật ký dùng được để chọn ngưỡng `grade` trên `dev`.
