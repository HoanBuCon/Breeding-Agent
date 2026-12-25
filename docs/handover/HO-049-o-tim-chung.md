# HO-049 — Ô tìm chung của cổng

> 2026-12-25 · nhánh `feat/ticket-add-info` · FR-SEARCH-01

## 1. Đã làm
- `GET /api/search?q=` (2 đến 100 ký tự, cần đăng nhập): tối đa 5 mục mỗi nhóm `tickets`, `conversations`, `approvals`, `people`. Code: `services/search.py`, `api/routers/search.py`.
- `services/text_search.py`: so khớp bỏ hoa thường và dấu tiếng Việt, mỗi từ phải có trong ít nhất một cột, không bao giờ là mẫu tìm. Hàng đợi, nhân sự, tài khoản bị khóa dùng chung hàm này.
- Giao diện `app/Search.tsx`: hộp thoại mở bằng nút hoặc Ctrl+K, thay ô tìm ticket cũ (cả bản điện thoại). Danh sách trang lấy từ `app/navItems.ts`, dùng chung với thanh bên.

## 2. Phạm vi của từng nhóm
| Nhóm | Ai thấy gì |
|---|---|
| Ticket | IT: mọi ticket, mọi trạng thái. Người khác: ticket mình yêu cầu |
| Hội thoại | Chỉ hội thoại của chính mình, kể cả với IT |
| Phê duyệt | Yêu cầu mình là người duyệt |
| Nhân sự | Như trang Nhân sự: HR thấy mọi người, trưởng phòng thấy phòng mình |

## 3. Hạn chế
- Hội thoại chỉ tìm theo tên và lời người dùng. Câu trả lời của agent nằm ở CSDL của Agent 67, Core không đọc (ADR-022).
- So khớp theo phần của từ, nên "thu" khớp cả "thuật". Chưa xếp hạng theo độ khớp, mới nhất đứng trước. Không có index cho phép so này, đủ cho dữ liệu cỡ hiện tại; chưa đo với CSDL lớn.
- Chưa tìm trong nội dung tài liệu nội bộ (hỏi Agent 67).

## 4. Kiểm chứng
- `tests/integration/api/test_search.py`, `frontend/src/test/search.test.tsx`. Kết quả cả bộ: 1782 test backend đạt, 9 bỏ qua (cần file model); 235 test giao diện đạt. Bỏ thử từng điều kiện phạm vi của ticket, hội thoại, phê duyệt đều đỏ.
- Đã xem trên trình duyệt với bản sao dữ liệu demo: kỹ thuật viên, trưởng phòng; 1280 px và 375 px.
