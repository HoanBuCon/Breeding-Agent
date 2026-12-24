# ADR-012: Pipeline truy xuất BM25 → multilingual-e5 → reranker, bật/tắt theo cấu hình

## Status
Accepted (chủ dự án xác nhận 2026-12-23) — thay thế một phần ADR-008; phần lưu trữ được cập nhật bởi ADR-015 (BM25 bằng Python, vector trong pgvector thay vì SQLite FTS5/BLOB); điểm 2 (PyTorch) được thay bởi ADR-019

Phạm vi đã cài đặt: ba tầng `bm25`, `hybrid`, `hybrid_rerank`. `jina_api` (P2) chưa làm. Mặc định trong code là `bm25` theo ADR-019 mục 6, không theo kết quả E3 như điểm 4.

## Date
2026-12-06

## Context
- Yêu cầu của người dùng (2026-12-06): embedding chạy local bằng E5; có thể thêm reranker bằng model nhỏ loại "L12" hoặc API ngoài như Jina.
- DeepSeek không có API embedding. Máy phát triển là laptop Windows không GPU, ổ C ít chỗ.
- Thông tin đã kiểm tra qua thẻ model / trang nhà cung cấp (2026-12-06), **chưa tự chạy thử**:
  - `intfloat/multilingual-e5-{small,base,large}`: vector 384/768/1024 chiều, bản large khoảng 560M tham số; giấy phép MIT theo thẻ model (bản `base` cần xác nhận lại trên thẻ chính thức); yêu cầu tiền tố `query: ` / `passage: `; mô tả hỗ trợ 100+ ngôn ngữ, **không có số liệu riêng cho tiếng Việt**.
  - `cross-encoder/ms-marco-MiniLM-L12-v2`: huấn luyện trên MS MARCO **tiếng Anh** → không phù hợp tiếng Việt.
  - `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`: cùng kiến trúc MiniLM L12, huấn luyện trên mMARCO (MS MARCO dịch máy), thẻ model liệt kê tiếng Việt, Apache-2.0.
  - `jina-reranker-v2-base-multilingual`: trọng số CC BY-NC 4.0 (dùng thương mại qua API); trang model ghi đã có bản mới thay thế; API tính theo token, có token miễn phí cho khóa mới.

## Decision
1. Ba tầng, chọn bằng `RETRIEVAL_MODE`:
   - `bm25` (P0): chuẩn hóa tiếng Việt (giữ từ ADR-008); ~~SQLite FTS5~~ → BM25 tính bằng Python trên tập đoạn được phép (ADR-015).
   - `hybrid` (P1): + `multilingual-e5` local, **mặc định bản `base`** (`EMBEDDING_MODEL` cấu hình được; `small` là phương án khi máy chậm). Vector tính lúc nạp, ~~lưu BLOB float32, cosine bằng numpy~~ → lưu cột `vector` của pgvector, cosine quét chính xác trên tập đoạn được phép (ADR-015); trộn với BM25 bằng RRF (k=60).
   - `hybrid_rerank` (P1): + reranker chấm lại top-20. Interface `Reranker` với cài đặt `none`, `local_cross_encoder` (mặc định `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`), `jina_api` (P2, tắt mặc định, tên model và khóa trong `.env`).
2. Thư viện `sentence-transformers` + PyTorch CPU nằm trong nhóm phụ thuộc tùy chọn `rag`; thiếu thì tự hạ về `bm25` kèm cảnh báo. Cache model qua `HF_HOME` ở ổ D.
3. Phân quyền (BR-19) áp **trước** cả ba tầng; reranker API ngoài chỉ nhận đoạn đã lọc.
4. Chọn cấu hình mặc định cho hệ thống **theo kết quả E3 trên D3 dev**, không theo giả định.

## Alternatives Considered
### `ms-marco-MiniLM-L12-v2` (bản "L12" phổ biến)
- Pros: nhỏ, nhanh, rất phổ biến.
- Cons: chỉ tiếng Anh.
- Rejected; thay bằng bản đa ngôn ngữ cùng kích thước `mmarco-mMiniLMv2-L12-H384-v1`.
### `bge-m3` + `bge-reranker-v2-m3`
- Pros: đa ngôn ngữ mạnh theo nhiều bảng xếp hạng.
- Cons: lớn hơn (khoảng 568M tham số mỗi model theo nguồn thứ cấp) → chậm trên CPU, tốn ổ đĩa; giấy phép reranker chưa tự xác minh.
- Rejected cho mặc định; có thể thêm làm một dòng trong E3 nếu dư thời gian (P2).
### Jina API làm mặc định
- Pros: không cần PyTorch, chất lượng tốt.
- Cons: phụ thuộc mạng và khóa API; model phía API có thể đổi → khó tái lập kết quả E3; giấy phép trọng số không cho dùng thương mại ngoài API. (Ghi chú trung thực: "không gửi tài liệu ra ngoài" **không** phải lý do, vì đoạn tài liệu đã được gửi tới nhà cung cấp LLM ở bước sinh câu trả lời — đây là hạn chế chung của hệ thống, ghi trong báo cáo: triển khai thật cần LLM nội bộ hoặc thỏa thuận xử lý dữ liệu.)
- Rejected cho mặc định; giữ làm tùy chọn P2 để so sánh trong E3.
### Vector DB (Chroma, Qdrant, LanceDB) hoặc sqlite-vec
- Cons: kho chỉ vài nghìn đoạn; thêm phụ thuộc; lọc phân quyền phải làm lại ở hệ khác.
- Rejected.

## Consequences
- Thêm phụ thuộc nặng (PyTorch CPU) nhưng tùy chọn; CI và test không cần nó (`FakeEmbedder`, `FakeReranker`).
- E3 trở thành thí nghiệm có số liệu về đóng góp của từng tầng trên tiếng Việt, rẻ vì không gọi LLM.
- Nếu reranker đa ngôn ngữ không cải thiện trên D3 dev, cấu hình mặc định giữ `hybrid` và báo cáo đúng như vậy.
