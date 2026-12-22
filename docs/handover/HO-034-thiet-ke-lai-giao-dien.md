# HO-034 — Thiết kế lại giao diện web và trang chủ

> Ngày: 2026-12-22 · Nhánh: `feat/ui-redesign` · Mốc ROADMAP: M6 · Trạng thái: **Xong**, đã review

## 1. Mục tiêu và truy vết
- Thay giao diện bị đánh giá là giống sản phẩm sinh tự động: màu xám trung tính và một màu nhấn, bỏ thẻ, một bảng kích thước duy nhất, bố cục thống nhất, tên "Agent 67", thêm trang chủ.
- Truy vết: `docs/design/UI_DESIGN.md` bản 1.1. Không đổi API, backend, agent.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Token, kích thước | `frontend/src/index.css`, `components/ui/*` | Control 32/28, bo 2/4/6, một mật độ; bỏ `ui/card.tsx` |
| Khung, điều hướng, tên | `components/Layout.tsx`, `Sidebar.tsx`, `BrandMark.tsx`, `lib/pageTitle.ts`, `public/favicon.svg` | Nhóm mục, tiêu đề tab, bỏ nhãn demo |
| Trang danh sách | `components/Shared.tsx`, `Lists.tsx`, các `*Page.tsx` | Tiêu đề, bộ lọc, bảng, phân trang; 375 px thành danh sách |
| Trang bản ghi | `features/desk/*`, `approvals/ApprovalPage.tsx` | Panel gọn, ghi chú dưới lịch sử, nhãn AI trong lịch sử |
| Trang chủ | `features/home/*`, `features/chat/composer.ts`, `ConversationView.tsx` | Chuyển câu đầu qua router state, gửi một lần |
| Luật tự động | `frontend/scripts/check-ui-rules.mjs` | Thêm luật khoảng cách và bo góc |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Số đo lệch Carbon/Fluent/Atlassian và lý do: bảng ở UI_DESIGN §4.
- "Cổng IT" đổi thành "Hàng đợi"; breadcrumb bắt đầu từ tên danh sách.
- Thanh đáy của nhân viên IT đưa Hàng đợi vào, chuyển "Ticket của tôi" vào "Thêm".
- Danh sách "ticket đang mở" ở trang chủ lọc phía giao diện trong 50 ticket cập nhật gần nhất, vì API chỉ lọc một trạng thái mỗi lần.
- Kịch bản demo và hướng dẫn sử dụng đã sửa theo nhãn mới.

## 4. Cách chạy và kiểm chứng
```
# trong frontend/
npm run lint
npx vitest run scripts/check-ui-rules.test.mjs
npm run typecheck
npx vitest run --maxWorkers=2
npm run build
```
- Kết quả: lint (gồm `check-ui-rules`) và typecheck không lỗi; `Test Files 55 passed (55)`, `Tests 1088 passed (1088)`; `vite build` thành công, còn cảnh báo cỡ chunk.
- Thử làm sai từng quy tắc rồi khôi phục, test đều đỏ: gửi hai lần (lúc đầu không bắt được, đã thêm test với lịch sử có sẵn), giữ lại state, gửi vào hội thoại đã có tin, gợi ý tự gửi, khách gọi API cần phiên, hàng đợi hiện cho mọi người, gọi phê duyệt khi không chờ gì, hiện ticket đã xong, mất đường quay lại sau đăng nhập, đổi trang mặc định, gửi ô rỗng, không đặt tiêu đề tab, nhãn AI cho mọi tác nhân, thứ tự thanh đáy.
- Review thử thêm: bỏ nhãn mức xác minh yếu ở danh sách phê duyệt, bỏ xác nhận khi đóng ticket, bỏ cảnh báo ghi chú chưa gửi, ẩn bộ lọc nâng cao đang có hiệu lực, bỏ nhãn danh tính yếu ở trang trace. Hai mục cuối lúc đầu không bị bắt, đã thêm test.
- Đo trên trang thật (Edge không đầu, script ngoài repo): chiều cao, đệm, gap, bo góc, lệch hàng, tràn ngang ở 1366 và 375 px: 0 phát hiện ngoài các ngoại lệ ở UI_DESIGN §4.
- Ảnh mọi trang ở sáng, tối, 375 px đã xem bằng mắt.
- **Chưa kiểm chứng:** axe trên trang thật, trình đọc màn hình, thiết bị cảm ứng thật, trình duyệt ngoài Edge, gửi từ trang chủ với LLM thật (máy chủ thử không có khóa), chạy lại toàn bộ kịch bản demo.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- 768 đến khoảng 1200 px: bảng nhiều cột cuộn ngang trong khung.
- Trang trace hiện nguyên mã trích dẫn `[KB-..]` trong câu trả lời (có từ trước).
- Ảnh giao diện dùng trong tài liệu khác là của giao diện cũ.

## 6. Điểm cần chú ý cho người làm tiếp
- `ConversationView` xóa `firstMessage` khỏi router state trước khi gửi và có `ref` chặn chạy lại; bỏ một trong hai có thể gửi hai lần.
- Không đưa nội dung tin nhắn vào URL hay tiêu đề tab.
- Kích thước mới phải vào token hoặc `components/ui`, không đặt riêng ở màn hình.

## 7. Bước tiếp theo đề xuất
- Chạy lại kịch bản demo với LLM thật, chụp lại ảnh.
