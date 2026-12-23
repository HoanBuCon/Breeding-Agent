# ADR-019: ONNX Runtime thay PyTorch cho embedding và reranker; tên tài liệu nằm trong văn bản truy xuất

## Status
Accepted (chủ dự án xác nhận 2026-12-23) — thay điểm 2 của ADR-012 (`sentence-transformers` + PyTorch CPU). Ba tầng, thứ tự lọc quyền và các mô hình của ADR-012 giữ nguyên.

## Date
2026-12-20

## Context
- ADR-012 chọn mô hình theo thẻ model, chưa chạy thử. Trước khi viết code, đã chạy thử trên máy phát triển (AMD Ryzen 7 7840H, CPU, 4 luồng) với kho 42 tài liệu (326 đoạn) và D3 `dev`.
- Cả ba mô hình đều có file ONNX trong chính repo gốc trên Hugging Face, nên không cần PyTorch để chạy.
- D3 `dev` có 30 câu, trong đó **18 câu `answerable`** (24 đoạn vàng). Một câu ứng với khoảng 0,056 Recall@5.

Kết quả thử trên D3 `dev` (script thử nghiệm, dùng hàm chấm của dự án; đây là tập chỉnh, **không phải số liệu báo cáo**):

| Cấu hình | Recall@5 | MRR@10 |
|---|---|---|
| BM25, không có tên tài liệu (trước ADR này) | 0,731 | 0,565 |
| BM25, có tên tài liệu | 0,704 | 0,595 |
| e5-base + BM25 (RRF), có tên tài liệu | 0,759 | 0,641 |
| e5-small + BM25 (RRF), có tên tài liệu | 0,778 | 0,648 |
| e5-base int8 + BM25 (RRF), có tên tài liệu | 0,704 | 0,586 |
| e5-base + BM25 + reranker int8, top 20 | 0,954 | 0,736–0,787 |
| e5-base + BM25 + reranker fp32, top 20 | 0,954 | 0,736 |
| e5-base + BM25 + reranker int8, top 10 | 0,898 | 0,750 |
| e5-small + BM25 + reranker int8, top 20 | 0,898 | 0,718 |
| BM25 + reranker int8 | 0,843 | 0,690 |

- Code chính thức (chấm từng cặp) cho 0,954 / 0,745, trung vị 462 ms mỗi câu kể cả truy vấn CSDL (HO-020).
- So với BM25 cũ, cấu hình đầy đủ tốt hơn ở 5 câu và không kém ở câu nào. Kiểm định dấu hai phía cho p = 0,0625: hướng rõ, **chưa đủ để kết luận có ý nghĩa thống kê**.
- 23/24 đoạn vàng nằm trong top 20 trước khi chấm lại.
- Trộn thêm thứ hạng RRF vào điểm reranker làm kết quả giảm (0,898), nên không dùng.
- Thời gian embedding câu hỏi + chấm 20 đoạn, trung vị: reranker int8 khoảng 0,44 giây. Reranker fp32: riêng chấm lại 1,38 giây, sát trần 1,5 giây của NFR-PERF-03.
- Bộ nhớ cam kết của tiến trình khi nạp e5-base và reranker int8: khoảng 2,5 GB.

## Decision
1. Chạy mô hình bằng `onnxruntime` + `tokenizers` + `numpy` (nhóm tùy chọn `rag`), không dùng PyTorch. `tokenizers` giữ dưới 1.0 vì bản 1.0 bỏ API đang dùng.
2. Embedding mặc định `multilingual-e5-base` bản fp32; `multilingual-e5-small` là lựa chọn cho máy ít RAM. Không dùng bản int8 của e5-base vì tìm kém hơn rõ.
3. Reranker mặc định là bản int8 (`model_qint8_avx512_vnni.onnx`). Chấm từng cặp một: lượng tử hóa động làm điểm phụ thuộc các cặp cùng lô (MRR đổi giữa 0,736 và 0,787 khi đổi kích thước lô).
4. Tên tài liệu nằm trong văn bản của cả ba tầng: `text_norm`, đoạn đưa vào embedding và đoạn đưa vào reranker.
5. Mô hình ghim theo revision. Hệ thống chỉ đọc file trên máy; tải về là lệnh riêng `helpdesk-admin fetch-models`.
6. Thiếu thư viện, thiếu file, hoặc có đoạn chưa có vector đúng mô hình thì hạ về `bm25` kèm cảnh báo (FR-DOC-07). `RETRIEVAL_MODE` mặc định vẫn là `bm25` để cài đặt không bắt buộc tải khoảng 1,3 GB.

## Alternatives Considered
### `sentence-transformers` + PyTorch CPU (ADR-012)
- Pros: API có sẵn, đổi mô hình dễ.
- Cons: phụ thuộc nặng hơn nhiều; phần cần dùng (mean pooling, chuẩn hóa L2) chỉ vài dòng.
- Rejected.
### `bge-m3`, `bge-reranker-v2-m3`, `Vietnamese_Embedding`, `ViRanker`
- Khoảng 0,6 tỷ tham số, 2,27 GB mỗi mô hình. Chưa chạy thử. Trên `dev` chỉ còn một đoạn vàng ngoài top 20, nên tập này không đủ để thấy mô hình lớn có ích hay không.
- Rejected cho lúc này.
### `PhoRanker`
- Cần tách từ bằng VnCoreNLP theo thẻ model, tức thêm một công cụ ngoài Python.
- Rejected.
### Không thêm tên tài liệu
- BM25 đứng riêng có Recall@5 cao hơn một chút (chênh một đoạn vàng), MRR thấp hơn.
- Rejected: tên tài liệu có lợi ở cấu hình đầy đủ (0,954 so với 0,926 khi reranker không thấy tên).

## Consequences
- Chế độ `bm25` trên `dev` đổi từ 0,731/0,565 thành 0,704/0,595; mọi so sánh sau này lấy mốc mới.
- Điểm của bản int8 có thể khác trên CPU không có AVX-512 VNNI. Báo cáo E3 phải ghi loại CPU và tên mô hình.
- Siêu tham số (k = 60, top 30, top 20, top 5) không được chỉnh trên tập `test`.
- Cỡ tập `dev` nhỏ là hạn chế khi chọn cấu hình.
- Ở chế độ lai, tìm kiếm gần như luôn trả về đoạn nào đó kể cả khi không có tài liệu liên quan; việc nói "không tìm thấy" dựa vào bước sinh câu trả lời, cho tới khi có node `grade` (P1).
