# HO-050 — Nút Demo: điện thoại, tài liệu, cây phân quyền; đặt lại dữ liệu demo

> 2026-12-25 · nhánh `feat/ticket-add-info` · FR-AUTH-04, FR-AUTH-06

## 1. Đã làm
- Nút **Demo** ở chân thanh bên và ở thanh trên (trang đăng nhập, điện thoại), chỉ có khi `DEMO_MODE=true`. Code: `frontend/src/app/DemoMenu.tsx`, `features/demo/`.
- **Danh sách điện thoại** (`/demo/phones`): cả công ty, tìm theo mã hoặc tên, mở điện thoại mô phỏng ở tab mới.
- **Tài liệu nội bộ** (`/demo/documents`): danh sách, lọc theo phạm vi đọc, trang đọc từng tài liệu. Số mục trùng với trích dẫn của trợ lý (`KB-001#2` là mục 2).
- **Cây phân quyền** (`/demo/rights`): theo phòng ban, theo tài nguyên (cách cấp, chủ sở hữu), theo vai trò. Trang từng người có mô tả, quyền nghiệp vụ, nhóm quyền đang có, tài liệu hạn chế đọc được, kịch bản nên thử.
- Trang đăng nhập: tên từng nhân sự, nút **Đặt lại dữ liệu demo**. Khung chat: nút **Mở điện thoại** khi đang chờ mã.

## 2. Hợp đồng
| Endpoint | Ghi chú |
|---|---|
| `GET /api/demo/company`, `GET /api/demo/documents` | 404 khi không ở chế độ demo. Không cần đăng nhập, như đăng nhập nhanh: ai mở được cổng demo thì vào được mọi tài khoản mẫu |
| `POST /api/auth/demo-reset` | Chỉ có khi chạy trên `helpdesk_demo` (404 nếu không); 409 khi một lượt khác đang chạy |
| `GET /api/conversations/{id}/demo-phone` | Token điện thoại của người đang được xác minh trong hội thoại |

- Quyền, chủ sở hữu, thành viên nhóm đọc từ CSDL lúc mở trang (`services/people/access_map.py`), nên thao tác khi demo hiện ra ngay. Câu chữ về quyền nghiệp vụ nằm ở `features/demo/duties.ts`, viết theo BR-04, 05, 07, 08, 10, 11, 13, 17; đổi quy tắc thì phải sửa theo.
- Tài liệu đọc từ thư mục `knowledge/`, không qua bảng của Agent 67 (ADR-022). Trang này không đổi quyền tra cứu của trợ lý (BR-19).
- Kịch bản: `seed/fixtures/demo_scenarios.yaml`.
- Đặt lại: dựng CSDL mới dưới tên khác rồi thay thế, máy chủ không phải dừng. Mọi phiên bị đăng xuất.

## 3. Kiểm chứng
- `tests/integration/api/test_demo_pages.py`, `test_auth.py`; `frontend/src/test/demo.test.tsx`. Cả bộ giao diện: 241 test đạt. Backend mới chạy các nhóm liên quan, cả bộ chạy trước khi mở PR.
- Với LLM thật (`hybrid_rerank`, CSDL nháp): đã chạy mọi kịch bản có câu mẫu, sửa các kỳ vọng không khớp dữ liệu mẫu. Các kịch bản chỉ có bước thao tác trên cổng **chưa** chạy lại trong đợt này.
- Đặt lại thật khi máy chủ đang chạy: 48 và 57 giây; ở lượt đầu, 1 trong 220 lượt đọc bị lỗi 500 đúng lúc đổi CSDL.
- Đã xem trên trình duyệt: 1366 px và 375 px, có chế độ tối và sáng (không phải trang nào cũng xem đủ các tổ hợp).

## 4. Hạn chế
- Kịch bản trên cùng một người ảnh hưởng nhau (đã xin quyền rồi thì lần sau trợ lý báo đã có). Bấm **Đặt lại dữ liệu demo** để thử lại.
- Xin mã OTP quá ba lần liền cho một người thì hệ thống ngừng gửi mà không nói ra (BR-02).
