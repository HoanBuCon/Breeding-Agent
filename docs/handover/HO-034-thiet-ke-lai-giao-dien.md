# HO-034 — Thiết kế lại giao diện web và trang chủ

> Ngày: 2026-12-22 · Nhánh: `feat/ui-redesign` · Mốc ROADMAP: M6 · Trạng thái: **Xong**, đã review

## 1. Mục tiêu và truy vết
- Thay giao diện bị đánh giá là giống sản phẩm sinh tự động: màu xám trung tính và một màu nhấn, bỏ thẻ, một bảng kích thước duy nhất, bố cục thống nhất, tên "Agent 67", thêm trang chủ.
- Truy vết: `docs/design/UI_DESIGN.md` bản 1.3. Không đổi API, backend, agent.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Token, kích thước | `frontend/src/index.css`, `components/ui/*` | Vô sắc cộng vàng thương hiệu; control 32/28, hàng 24; bo 4/6/12; bỏ `ui/card.tsx` |
| Thanh cuộn | `components/ui/scroll-area.tsx` | Cuộn gốc của trình duyệt, chỉ đổi dáng |
| Khung, điều hướng, tên | `components/Layout.tsx`, `Sidebar.tsx`, `BrandMark.tsx`, `lib/pageTitle.ts`, `public/favicon.svg` | Nhóm mục, tiêu đề tab, bỏ nhãn demo |
| Trang danh sách | `components/Shared.tsx`, `Lists.tsx`, các `*Page.tsx` | Tiêu đề, bộ lọc, bảng, phân trang; 375 px thành danh sách |
| Trang bản ghi | `features/desk/*`, `approvals/ApprovalPage.tsx` | Panel gọn, ghi chú dưới lịch sử, nhãn AI trong lịch sử |
| Trang chủ | `features/home/*` (`WorkSummary`, `ParticleField`, `particleMath`), `ConversationView.tsx` | Ô soạn giữa trang, một dòng việc, nền hạt; câu đầu qua router state, gửi một lần |
| Luật tự động | `frontend/scripts/check-ui-rules.mjs` | Thêm luật khoảng cách và bo góc |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Bảng số đo: UI_DESIGN §4.
- Toán của nền hạt tách khỏi canvas (`particleMath.ts`) để kiểm được; không thêm thư viện.
- Số ticket chờ IT xử lý ở trang chủ lấy `total` của API với ba trạng thái IT đang phải xử lý; liên kết mở hàng đợi không lọc nên danh sách ở đó có thể nhiều hơn.
- "Cổng IT" đổi thành "Hàng đợi"; breadcrumb bắt đầu từ tên danh sách.
- Thanh đáy của nhân viên IT đưa Hàng đợi vào, chuyển "Ticket" vào "Thêm".
- Số "ticket đang mở" ở trang chủ lọc phía giao diện trong 50 ticket cập nhật gần nhất, vì API chỉ lọc một trạng thái mỗi lần.
- Ô nhập, ô chọn, nút phụ là mảng màu không viền; mục menu và khối chữ không có vạch cạnh (theo góp ý). Nền ô nhập không đạt 3:1, cách bù ở UI_DESIGN §2.2.
- Bảng rộng thành danh sách dưới 1280 px, thanh bên thu gọn ở tablet (UI_DESIGN §4.1, §5.1).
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
- Kết quả (2026-12-23): lint (gồm `check-ui-rules`) và typecheck không lỗi; 59 file test, 1161 test đạt (3 shard); `vite build` thành công, còn cảnh báo cỡ chunk.
- Thử làm sai rồi khôi phục, mỗi mục đều đỏ: primary hoặc ring có màu, `overflow-y-auto` rời, `rounded-lg` ngoài chỗ cho phép, bề rộng thanh cuộn, nút phá hủy đỏ sẵn (lúc đầu test không bắt, đã sửa test), ngưỡng gom menu, dòng việc (phần bằng 0, ticket đã xong, hàng đợi cho người không phải IT, đếm theo trang, giấu lỗi), toán hạt (trần bước thời gian, lực đẩy, xoáy, lò xo, quán tính, xung, độ nhạt, tỉ lệ vàng, số hạt tối đa), giảm chuyển động, tab ẩn, dọn khi rời trang, `aria-hidden`, màu số đếm.
- Đo trên trang thật (Edge không đầu, script ngoài repo) ở 1366 px (thanh bên mở và thu gọn) và 375 px: 0 phát hiện ngoài bảng số; ô tìm, tiêu đề, chữ cột đầu và cụm tài khoản lệch lề 0 px (đo khi ẩn thanh cuộn). Sửa thử lề tiêu đề thì script báo lệch 8 px.
- Thời gian JavaScript mỗi khung hình của hạt ở 1366 px: trung vị 0,3 ms, phân vị 95 0,4 ms; khoảng cách khung hình 16,7 ms. Chạy không đầu, không GPU; thời gian vẽ điểm ảnh của trình duyệt không tách riêng.
- Vòng 1.3: trang và bảng không cuộn ngang ở 320, 768, 1024, 1280 px và (giả lập cảm ứng) 375, 820, 1180 px, 21 màn hình; vùng chạm dưới 44 px chỉ còn kính lúp trong ô tìm và breadcrumb. Thử làm sai: mốc màn hình, thanh bên tablet, cột nhật ký, nền ô nhập, luật vạch cạnh, lực hút hạt, `isComposing` đều đỏ (ba điều kiện phải thêm hoặc sửa test).
- Ảnh mọi trang ở sáng, tối, 375 px và trang chủ với chuột ở ba vị trí, sau khi bấm, đã xem bằng mắt.
- Gửi từ trang chủ với LLM thật (2026-12-23, `bm25`, mỗi vai một lượt: khách và nhân viên): mở hội thoại, gửi đúng một tin, địa chỉ không chứa nội dung, router state trống sau khi gửi, tải lại trang không gửi lại, trợ lý trả lời. Khách hỏi về mật khẩu nhận câu "không tìm thấy" vì tài liệu ở mức `internal`.
- **Chưa kiểm chứng:** axe trên trang thật, trình đọc màn hình, thiết bị cảm ứng thật (nền hạt khi chạm), trình duyệt ngoài Edge, chạy lại kịch bản demo.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Trang trace hiện nguyên mã trích dẫn `[KB-..]` trong câu trả lời (có từ trước).
- Ảnh giao diện dùng trong tài liệu khác là của giao diện cũ.

## 6. Điểm cần chú ý cho người làm tiếp
- `ConversationView` xóa `firstMessage` khỏi router state trước khi gửi và có `ref` chặn chạy lại; bỏ một trong hai có thể gửi hai lần.
- Không đưa nội dung tin nhắn vào URL hay tiêu đề tab.
- Kích thước mới phải vào token hoặc `components/ui`, không đặt riêng ở màn hình.

## 7. Bước tiếp theo đề xuất
- Chạy lại kịch bản demo với LLM thật, chụp lại ảnh.
