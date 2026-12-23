# HO-026 — Đóng gói chạy một tiến trình và tài liệu hướng dẫn

> Ngày: 2026-12-22 · Nhánh `feat/release-prep` · Mốc ROADMAP: M6 · Trạng thái: **Xong một phần** (chưa thử hết trên Linux)

## 1. Mục tiêu và truy vết
Cài, chạy và trình diễn được từ bản clone sạch: một lệnh, một địa chỉ, có hướng dẫn.
- Truy vết: NFR-PORT-01, NFR-PORT-02, NFR-SEC-07, FR-TKT-02.

## 2. Đã làm
| Thành phần | File | Ghi chú |
|---|---|---|
| Phục vụ bản build | `api/web.py`, `api/app.py` | Gắn làm `router.default`, nên route API luôn được xét trước và 405 giữ nguyên |
| Make | `Makefile` | `build`, `demo`; `PORT` cho `api` và `demo` |
| Tách bundle | `App.tsx`, `SystemBanner.tsx`, `States.tsx` | Tải khi cần: Cổng IT, nhật ký, điện thoại mô phỏng |
| Hủy ticket mới | `features/desk/DeskActions.tsx` | Máy chủ đã cho phép từ trước; chỉ thiếu nút |
| Sửa hai bong bóng sau **Gặp kỹ thuật viên** | `features/chat/ConversationView.tsx`, `test/chat-turn.test.tsx` | Máy chủ đã lưu câu trả lời vào lịch sử, thẻ cục bộ lại hiện nó lần nữa; thẻ nay chỉ còn liên kết hoặc mã ticket. Đã thử lại trên trình duyệt: một bong bóng. Thử đưa câu trả lời trở lại thẻ thì test đỏ |
| Hướng dẫn | `docs/guides/INSTALL.md`, `USER_GUIDE.md`, `DEMO.md`, `README.md` | |
| Chạy không có khóa LLM (nhánh `feat/install-hardening`) | `agent/bootstrap.py`, `tests/integration/graph/test_no_api_key.py` | Khóa rỗng: provider thay thế ném `LLMError` không thử lại, nên `AgentRuntime._recover` xin lỗi và tạo ticket; một cảnh báo lúc khởi động; không tạo client, không gọi mạng. `OpenAICompatProvider` không đổi, nên lệnh đánh giá vẫn dừng sớm |
| Cài từ bản clone sạch (cùng nhánh) | `INSTALL.md`, `.env.example` | Đặt `.env` trước khi tạo container (`quickstart` tạo ngay với mật khẩu mẫu); `COMPOSE_PROJECT_NAME` cho bản clone thứ hai |

## 3. Quyết định và chỗ lệch tài liệu
- Đường dẫn `frontend/dist` là hằng số, không thêm biến môi trường.
- `style-src` có `'unsafe-inline'` vì thư viện dialog chèn thẻ `style`. Script inline của `index.html` được cho phép bằng hash tính lúc khởi động.
- `/docs` của FastAPI giữ nguyên, không gắn CSP (tải từ CDN).
- WORKFLOWS ghi `new → cancelled` là "người yêu cầu hủy"; FR-TKT-02 gồm cả ticket trùng, nên đã bổ sung nhãn IT.
- ARCHITECTURE mục triển khai đã cập nhật.

## 4. Cách chạy và kiểm chứng
- Kích thước JS (npm run build, máy này): trước `index` 708,11 kB (gzip 223,17); sau `index` 681,60 kB (gzip 217,03), `DeskPages` 16,93, `AuditLogPage` 12,34, `PhonePage` 1,34. Cảnh báo trên 500 kB vẫn còn. Đã thử tải khi cần cho mọi trang trừ đăng nhập: `index` 468,91 kB (gzip 152,25) nhưng một test giao diện quá thời gian chờ, nên chưa áp dụng.
- Chạy thật trên Windows 11 với database riêng: `make`, `env-check`, `env`, `quickstart`, `db-up` (container đang chạy sẵn), `db-reset`, `db-docs`, `demo-accounts`, `api`, `web`, `build`, `demo`, `openapi`. `.env` đã có sẵn đủ biến nên `env` không hỏi gì; chưa chạy lại từ một bản clone chưa có `.env`.
- `curl` vào bản một tiến trình: đường dẫn client trả trang, `/api/nope` 404 JSON, đường dẫn vượt thư mục không trả file ngoài, header cache và CSP đúng, ETag trả 304.
- Trình duyệt: đăng nhập nhanh, chat, hàng đợi, hủy, phân loại, nhận, giải quyết, nhật ký, điện thoại; tải lại đường dẫn sâu; sáng ở 375 px, tối ở 1366 px. Không có vi phạm CSP ngoài một ảnh ngoài cố ý chèn để thử.
- LLM không được gọi: khóa giả và `LLM_BASE_URL` trỏ cổng không có dịch vụ.
- Thử làm sai code, lần nào test cũng đỏ: `/api` lọt vào web; asset thiếu trả index; POST lọt vào web; một kiểu cache; bỏ hash script; hash theo CRLF; cho ảnh ngoài; bỏ `nosniff`; bỏ `Referrer-Policy`; phục vụ khi không có index; đọc file không kiểm đường dẫn; ẩn nút hủy ở ticket mới; hiện mục khi không có bước chuyển; hủy không xác nhận; bỏ lý do; hiện ô chọn ở ticket mới; bỏ chặn vai trò ở trang chi tiết; bỏ trạng thái đang tải (hai chỗ).

Bổ sung 2026-12-22 (nhánh `feat/install-hardening`):
- Bản clone sạch trên Windows 11, container PostgreSQL riêng, khóa rỗng: `make`, `quickstart` (không tương tác thì dừng ở `env`, đúng thiết kế), `env ARGS=--yes`, `db-up`, `db-reset`, `demo`.
- Linux (container Debian bookworm, PostgreSQL ở container khác): `make help`, `setup` (qua `quickstart`), `env`, `env-check`, `db-reset`, `demo`, `demo-accounts`; `curl` mở hội thoại ẩn danh và gửi một tin, nhận lời xin lỗi kèm mã ticket.
- Trình duyệt trong ứng dụng: DEMO mục 1 bước 1, mục 3 bước 2 và 3, mục 6 bước 2; CSV kiểm bằng `fetch` trong phiên đăng nhập. Yêu cầu chờ duyệt tạo bằng `services.access.request_access`.
- Thử làm sai, lần nào test cũng đỏ: lỗi cho phép thử lại; không bỏ khoảng trắng của khóa; bỏ cảnh báo; ném lỗi khác `LLMError`; provider thật chấp nhận khóa rỗng.

## 5. Chưa làm, hạn chế
- Liên kết tới ticket dưới câu trả lời chuyển kỹ thuật viên chỉ có ngay sau khi bấm; tải lại trang thì còn câu trả lời (có mã ticket), không còn liên kết (có từ trước).
- Tải trang lười thất bại (bản build vừa đổi) thì nút **Thử lại** không tải lại được; phải F5.
- Chưa thử: `make db-up` và giao diện trên Linux, `make models`, `make db-stop` (container dùng chung), bấm nút **Tải CSV** để lưu file. Kịch bản demo đã chạy với LLM thật ngày 2026-12-22 (`docs/guides/DEMO.md`).
- Lệnh đánh giá khi khóa rỗng dừng bằng traceback (dòng cuối nêu rõ lỗi).

## 6. Điểm cần chú ý
- Thêm trang ít dùng thì khai báo `lazy` trong `App.tsx`; `Suspense` đã có ở `BannerLayout`.
- Thêm nguồn ngoài (font, ảnh, API) sẽ bị CSP chặn; sửa `_content_security_policy` và test.

## 7. Bước tiếp theo
- Chạy DEMO.md với LLM thật và đánh dấu lại từng bước.
- Kiểm `make db-up` trên một máy Linux có Docker.
