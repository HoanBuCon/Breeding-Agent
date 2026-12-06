# ADR-008: Truy xuất KB bằng SQLite FTS5 (BM25) trước, embedding sau nếu đo thấy cần

## Status
Superseded by ADR-012 và ADR-015. Giữ lại: chuẩn hóa tiếng Việt (chữ thường, bỏ dấu, `đ→d`). Thay đổi: BM25 không còn dùng SQLite FTS5 mà tính bằng Python trên tập đoạn đã lọc quyền (ADR-015); embedding theo ADR-012.

## Date
2026-12-06

## Context
KB chỉ 20–30 bài tiếng Việt. DeepSeek không có embedding API. bge-m3 (MIT) chạy local nhưng tải lớn (cỡ ~2 GB, chưa kiểm chứng) trong khi ổ C hạn chế. Văn liệu cho thấy lợi ích của hybrid retrieval không ổn định sau reranking.

## Decision
- Giai đoạn đầu: chia bài theo heading, đánh chỉ mục FTS5, trả top-k đoạn + mã bài. **Chuẩn hóa tiếng Việt bằng Python** ở cả lúc đánh chỉ mục và lúc truy vấn (chữ thường, bỏ dấu, `đ→d` — tùy chọn `remove_diacritics` của FTS5 không chuyển `đ`), lưu song song cột gốc để hiển thị; escape ký tự đặc biệt của FTS5 (`"`, `-`, `*`, `:`) trong truy vấn.
- Xây bộ ~30 câu hỏi → bài đúng; đo Recall@5. Nếu < 0,8 thì thêm bge-m3 (cache model đặt ở ổ D) và trộn bằng RRF (FR-KB-03, P2).

## Alternatives Considered
### Vector DB (Chroma/LanceDB/Qdrant) ngay từ đầu
- Rejected: thừa cho quy mô KB; thêm phụ thuộc.
### Chỉ đưa toàn bộ KB vào prompt
- Pros: đơn giản, context 1M.
- Cons: tăng token mỗi lượt, khó dẫn nguồn chính xác, không thể hiện được thành phần RAG.
- Rejected.

## Consequences
- Không có model nặng trong giai đoạn đầu.
- Kết quả E3 (BM25 vs lai) trở thành một phát hiện có số liệu thay vì giả định.
