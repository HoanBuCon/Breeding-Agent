# HO-012 — Nền giao diện chuẩn ERP (token, chế độ sáng/tối, khung ứng dụng, thành phần dùng chung)

> Ngày: 2026-12-18 · Commit: chưa commit (nhánh `feat/ui-erp-foundation`, xếp chồng trên `feat/m3-web`) · Mốc ROADMAP: M3 · Trạng thái: **Xong một phần** (bước 1-2 của UI_DESIGN §11 và áp lên các màn hình hiện có)

## 1. Mục tiêu và truy vết
- Đưa giao diện hiện có về đúng `docs/design/UI_DESIGN.md`: token hai chế độ, font Inter tự host, khung ứng dụng, badge trạng thái/ưu tiên, bốn khối trạng thái, bảng nền, script kiểm luật, test tương phản và axe. Không thêm tính năng nghiệp vụ.
- Truy vết: UI_DESIGN §2, §3, §4, §5, §6, §7.1, §7.2 (mức nền), §7.4, §7.6, §8, §9, §10, §11 bước 1-2 và 4. Thay phần giao diện của HO-010; route và hành vi giữ nguyên.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Token sáng/tối | `frontend/src/index.css` | `:root`, `.dark`, `@theme inline`. Đúng bảng §3.2; thêm `card-foreground`, `popover-foreground`, `secondary`, `accent`, `primary-hover`, `destructive-hover`, `destructive-foreground`. `--radius` 6 px. Chưa khai báo `chart-*` (chưa có biểu đồ) |
| Font | `index.css`, `@fontsource-variable/inter` | Tự host, có tập con tiếng Việt; `tabular-nums` kiểm bằng đo độ rộng trên trình duyệt thật |
| Chế độ sáng/tối | `index.html` (script inline), `lib/theme.ts`, `components/ThemeProvider.tsx`, `ThemeToggle.tsx` | Sáng / Tối / Theo hệ thống, lưu `localStorage` khóa `theme-mode`; đặt class `.dark`, `color-scheme`, `meta theme-color` trước khi React render |
| Khung ứng dụng | `components/Layout.tsx`, `Sidebar.tsx`, `lib/breadcrumb.ts`, `lib/useMediaQuery.ts` | Header 48 px, sidebar thu gọn (lưu `sidebar-collapsed`), breadcrumb, liên kết bỏ qua điều hướng, `scroll-padding-top: 3rem`, menu tài khoản. Dưới 768 px: thanh điều hướng dưới (`BottomNav`), không có nút thu gọn. Trang đăng nhập của khách: không sidebar, không nút "Đăng nhập" ở header |
| Density theo cổng | `index.css` (`[data-density]`), `Layout.tsx` | `/desk` compact (control 32 px, hàng 36 px, chữ ô 13 px); còn lại thoải mái (control 40 px, vùng bấm 44 px khi màn cảm ứng). `data-density` chỉ đặt trên vùng nội dung; mục sidebar luôn 40 px |
| Badge | `components/TicketBadges.tsx`, `ui/badge.tsx` | `StatusBadge` (9 trạng thái), `PriorityBadge` (P1-P4), `SlaBreachedBadge`; bảng ở §3.4, icon lucide 14 px, nhãn tiếng Việt từ `lib/format.ts` |
| Khối trạng thái | `components/States.tsx` | `TableSkeleton`, `DetailSkeleton`, `EmptyState`, `NoMatchState` (có "Xóa bộ lọc"), `ErrorState`, `ForbiddenState`, `InlineError`. `ErrorState` tách theo mã lỗi: 404 "Không tìm thấy", 403 "Không có quyền truy cập" (kèm lối quay lại, không có "Thử lại"); lỗi khác giữ "Thử lại". Tiêu đề khối là `h2` 16/24 weight 600 |
| Nút | `ui/button.tsx` | `primary`, `secondary`, `outline`, `ghost`, `destructive`; `loading` có spinner; trạng thái vô hiệu không dùng opacity |
| Bảng nền | `ui/table.tsx` | Header dính, số/ngày căn phải `tabular-nums`, `TruncatedText` có tooltip |
| Menu, tooltip | `ui/dropdown-menu.tsx`, `ui/tooltip.tsx` | Radix |
| Nhãn tiếng Việt | `lib/format.ts` | Bảng nhãn cho mức xác minh, danh mục/danh mục con, kênh, tác động, mức khẩn, vai trò, nhóm, trạng thái phê duyệt, khóa chi tiết phê duyệt, sự kiện ticket. Giá trị lạ hiện "Không rõ" (khóa chi tiết lạ hiện "Thông tin thêm"), không bao giờ hiện khóa thô. `formatDateTime` ra `dd/MM/yyyy HH:mm` giờ Việt Nam |
| Header tóm tắt trang chi tiết | `components/Shared.tsx` (`DetailHeader`) | Mã + tiêu đề (h1) + badge trên một hàng; trang chi tiết không còn h1 riêng, breadcrumb giữ mã. `AiSummary` ẩn khi trùng mô tả |
| Áp lên màn hình | `features/*` | Hàng đợi IT, ticket của tôi, phê duyệt: bảng; chi tiết ticket/phê duyệt, chat, đăng nhập, đổi mật khẩu, điện thoại mô phỏng: token mới, bỏ `space-*`, bỏ màu thô |
| Script kiểm luật | `frontend/scripts/check-ui-rules.mjs` (+ `.test.mjs`) | §10 mục 1-9, chạy trong `npm run lint`; mỗi luật có ví dụ vi phạm và hợp lệ |
| Test tương phản | `src/lib/tokens.test.ts`, `src/lib/contrast.ts` | Đọc `index.css`, tính tỷ lệ WCAG cho từng cặp ở hai chế độ; kiểm hai chế độ cùng tên token, không dùng đen tuyệt đối, `theme-color` khớp `--background` |
| Kiểm truy cập | `src/test/accessibility.test.tsx` | `vitest-axe` trên 10 trang, mỗi trang chạy với `theme-mode` = `light` rồi `dark` (có kiểm `html.dark` sau khi render), 0 vi phạm serious/critical. jsdom không nạp CSS và không tính màu, nên vòng "tối" chỉ kiểm cấu trúc DOM ở chế độ tối, **không kiểm màu** |
| Chặn lỗi hiển thị | `components/ErrorBoundary.tsx` | Bọc `Routes` trong `App.tsx` (đặt lại khi đổi đường dẫn): lỗi khi render hiện khối "Đã xảy ra lỗi" kèm "Thử lại" thay vì trang trắng |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- **Lớp token chức năng `status-*`, `priority-*` (§3.1 lớp 3) nằm trong TypeScript**, không phải biến CSS: `STATUS_APPEARANCE` và `PRIORITY_APPEARANCE` trong `TicketBadges.tsx` ánh xạ lên lớp ngữ nghĩa. Lý do: chỉ có hai nơi dùng và ánh xạ đi kèm icon.
- **Thêm token ngoài bảng §3.2** (liệt kê ở mục 2) vì shadcn và trạng thái hover cần; giá trị lấy từ bảng hoặc là biến thể cùng sắc, đều nằm trong test tương phản.
- **`in_progress` "info đậm"** thể hiện bằng viền `info` 1 px quanh nền `info-subtle`, không đổi sắc.
- **Bỏ hiệu ứng chuyển màu** (`transition-colors`) vì §8 chỉ cho animate `opacity` và `transform`; chỉ còn `animate-spin` ở spinner và `animate-pulse` ở skeleton.
- **`statusTone` bị xóa khỏi `lib/format.ts`**: bảng mới khác bảng cũ (`closed` và `cancelled` là trung tính). Thay bằng `STATUS_APPEARANCE`.
- **Chữ "Quá hạn SLA" thành "Quá hạn"** kèm icon, theo §3.4.
- **Vòng review 2 (2026-12-18)**:
  - `breadcrumbFor` không còn ném `URIError` với đường dẫn như `/tickets/%E0%A4%A` (dùng nguyên đoạn khi giải mã lỗi); thêm `ErrorBoundary` ở gốc ứng dụng. Ứng dụng dùng `<Routes>` chứ không dùng router dữ liệu nên không có `errorElement`; `ErrorBoundary` thay vai trò đó.
  - Vòng "tối" của test axe trước đó chạy ở chế độ sáng (`ThemeProvider` gỡ class `.dark` khi mount): nay đặt `localStorage["theme-mode"]` và kiểm `html.dark`; giới hạn ghi ở mục 2.
  - `useMediaQuery` ổn định hàm `subscribe` theo `query`.
  - Tên truy cập của liên kết sidebar: mở rộng và thanh dưới dùng chữ hiển thị cộng số đếm bằng chữ thật và `sr-only` ("Phê duyệt 2 yêu cầu chờ duyệt"); chỉ chế độ thu gọn dùng `aria-label` (kèm số). Khoảng trắng đầu của `span.sr-only` bị bỏ khi tính tên, nên dấu cách đặt ở ngoài span.
  - Nút tài khoản demo: tên là "Dùng tài khoản này NV0001" (chữ hiển thị đứng đầu, WCAG 2.5.3).
  - `labelFrom` chỉ nhận khóa riêng (`Object.hasOwn`), nên `constructor`, `toString`, `__proto__` không trả về hàm; `EVENT_LABEL` chuyển sang `lib/format.ts`.
  - Trong lúc `useMe` chưa trả lời: không hiện nút "Đăng nhập", sidebar và thanh dưới chưa có mục.
  - `Layout` là cột `min-h-dvh`, nên thanh dưới nằm sát đáy cả ở trang ngắn (đã kiểm bằng ảnh 375 px). Chiều cao header và thanh dưới là biến CSS `--header-height`, `--bottom-nav-height`.
  - Script kiểm luật: luật 9 không còn báo `text-sm/6`; hex được miễn chỉ ở `lib/theme.ts` và quét cả `.ts`; `engines.node >= 20.12` vì `readdirSync` đệ quy.
  - `tokens.test.ts` thêm cặp: `border-strong` và `input` trên 7 nền (3:1), chữ chính, chữ phụ và ghi chú trên `accent` và `selected`. Tất cả đạt, không phải chỉnh token.
  - Bảng: vùng cuộn là `role="region"` có tên và `tabindex=0`; mỗi hàng chỉ một liên kết (cột Mã) có tooltip mở cả khi focus để thấy đủ tiêu đề; cột tiêu đề là chữ thường.
  - Trang không tồn tại của hội thoại và điện thoại mô phỏng dùng `ErrorState`; `ForbiddenState` đổi tên `RestrictedState` (dùng cho cả 404 và 403).
  - `page` của hàng đợi IT nằm trong URL (`?page=2`, đếm từ 1); đổi bộ lọc đặt lại về trang 1 trong một lần cập nhật URL (`useUpdateSearchParams`).
  - **Không làm (theo yêu cầu):** `Button asChild` bỏ qua `disabled` và `loading` (hiện không có nút `asChild` nào dùng hai prop này); không nâng `vitest-axe`.
- **Vòng review 1 (2026-12-18)**: sửa 20 mục. Chỗ giữ nguyên hoặc làm khác yêu cầu:
  - `AiSummary` hiện nhãn do máy chủ trả (`agent_summary_label`, hằng ở backend `AGENT_SUMMARY_LABEL`, FR-AGT-12) chứ không ép nhãn "Tóm tắt do AI tạo, chưa kiểm chứng"; nhãn đó chỉ là chữ dự phòng khi máy chủ không gửi. Muốn đổi chữ thì đổi ở backend.
  - Từ chối phê duyệt bắt buộc lý do ở giao diện, và từ HO-013 máy chủ cũng bắt buộc (422 `invalid_rejection_reason`, hiện ngay dưới ô lý do; xem mục 8).
  - Hội thoại chưa có tin nhắn bị ẩn khỏi danh sách trừ hội thoại đang mở.
  - Sidebar "mất mục đang chọn khi thu gọn": nguyên nhân là `Tooltip asChild` của Radix ghép `className` dạng hàm của `NavLink` thành chuỗi hỏng. Thay `NavLink` bằng `Link` và tính trạng thái bằng đường dẫn hiện tại.
  - Dưới 768 px dùng `useMediaQuery` (chọn một bố cục để render, không render cả hai), nên jsdom (không có `matchMedia`) luôn là bố cục rộng.
  - Dưới 768 px không còn khái niệm thu gọn sidebar: nút thu gọn bị ẩn.
  - Script theme inline trong `index.html` sẽ bị chặn nếu sau này đặt CSP `script-src 'self'`; khi đó cần hash hoặc nonce cho script đó (hoặc chuyển sang tệp riêng nạp trước React, chấp nhận chớp màu nhỏ).
- **Test chat đổi bộ chọn** từ class `max-w-[85%]` sang thuộc tính `data-message` (lớp CSS không còn là hợp đồng).
- **Sửa lỗi phát hiện khi viết test**: nút "Xóa bộ lọc" ở hàng đợi gọi ba bộ ghi tham số URL liên tiếp, bản ghi sau đè bản trước (React Router không xếp hàng cập nhật dạng hàm). Thay bằng `useClearSearchParams` xóa một lần.
- `tsconfig.app.json` thêm kiểu `node` để test đọc `index.css` và `index.html`.
- Không cài `@radix-ui/react-dialog`: chưa có hộp thoại nào trong phạm vi đợt này. Thêm cùng PR làm hộp thoại xác nhận.

## 4. Cách chạy và kiểm chứng
```
# trong frontend/
npm run typecheck && npm run lint && npm test && npm run build && npm audit
```
- Kết quả thật (2026-12-18, sau vòng review 2): typecheck sạch; lint sạch (eslint + `check-ui-rules`); `Test Files 21 passed, Tests 474 passed`; build OK (cảnh báo bundle > 500 kB, chưa tách chunk); `npm audit`: 0 lỗ hổng. Phụ thuộc mới ghim đúng phiên bản: `@fontsource-variable/inter 5.3.2`, `@radix-ui/react-tooltip 1.5.0`, `@radix-ui/react-dropdown-menu 2.3.0`, `vitest-axe 0.1.0` (dev).
- **Chạy thật**: backend `DEMO_MODE=true` với database riêng `helpdesk_ui_dev` (cổng 8010) và vite cổng 5174; sáu ticket đủ trạng thái được dựng bằng API handoff rồi sửa trạng thái trực tiếp trong database dev, một phê duyệt chèn tay; hai tin nhắn chat chèn tay (không gọi LLM). Chrome điều khiển qua giao thức DevTools. Ảnh chụp ở `DoAnTotNghiep-wt/ui-shots/` (ngoài repo, mỗi màn hình có hậu tố `-light` và `-dark`): đăng nhập, chat (trống và có hội thoại), ticket của tôi, chi tiết ticket, phê duyệt, chi tiết phê duyệt, hàng đợi IT (cả khi thu gọn sidebar), chi tiết ticket IT, bề rộng 375 px (chat, hội thoại, đăng nhập, ticket của tôi, chi tiết phê duyệt, chi tiết ticket IT), bốn trạng thái (tải, rỗng, không khớp bộ lọc, lỗi, không quyền), chuỗi tiếng Việt có dấu chồng ở 12/14/24 px.
- Đo trên trình duyệt thật: `tabular-nums` cho "1111111" và "8888888" cùng 63,55 px, không có thì 39,88 và 60,64 px.
- Bàn phím (thử bằng sự kiện phím thật trên `/desk`): Tab đi theo thứ tự bỏ qua điều hướng, nút thu gọn, đổi chế độ, tài khoản, bốn liên kết điều hướng, ba bộ lọc, các liên kết của hàng; mọi phần tử focus có viền 2 px; menu đổi chế độ mở bằng Enter, chọn bằng mũi tên + Enter, Esc trả focus về nút.
- **Thử làm sai code** (mỗi lần có test đỏ, rồi khôi phục):
  - Script luật: chèn 15 chuỗi vi phạm vào `src` (gradient, blur, `rounded-xl`, màu thô, hex, `dark:`, `transition-all`, `animate-bounce`, `framer-motion`, `p-[13px]`, `opacity-50`, `text-muted-foreground/70`, `bg-white`, emoji, "Chào mừng trở lại"): script thoát mã 1 và nêu đúng luật. Vô hiệu từng luật trong script (11 luật): test của luật đó đỏ (2 đến 5 test).
  - Tương phản: đổi `muted-foreground` sáng thành `#9aa4b2`, `border-strong` tối thành `#3a4556`, `primary-foreground` tối, `warning` sáng thành vàng sáng, `destructive-subtle` tối, `ring` sáng, bỏ một token ở chế độ tối, `background` tối thành `#000000`, đổi `theme-color` lệch: đều đỏ.
  - axe: bỏ `aria-label` của nút thu gọn: 20/20 đỏ (`button-name`). Bỏ `aria-label` của ô tin nhắn chat: axe vẫn xanh (placeholder được tính là tên) nhưng test cũ `findByLabelText("Tin nhắn")` đỏ.
  - Hành vi: bỏ ghi `localStorage` của chế độ, bỏ ghi trạng thái sidebar, ép density luôn thoải mái, đổi sắc của `closed`, hai trạng thái trùng icon: đều đỏ. Hai trạng thái trùng icon ban đầu không bị bắt; đã thêm test icon duy nhất.
  - Vòng review 1: bỏ từng nhánh của luật 1 (`bg-gradient`, `bg-linear`, `bg-radial`, `bg-conic`, `via-`, `from-`, `bg-clip-text`, `text-transparent`, `gradient()`) và nhánh của luật 3, 4, 5, 9, mỗi lần có test đỏ; trước đó bỏ cả nhóm `bg-*-` vẫn xanh vì ví dụ vi phạm có thêm `from-`, đã tách ví dụ. Mục active ở sidebar (không bao giờ active; chỉ khớp đường dẫn tuyệt đối), phân nhánh 404 và 403, bảng nhãn (kênh, mức xác minh, giá trị lạ hiện khóa thô), ẩn bộ lọc khi chưa có dữ liệu (hàng đợi IT, ticket của tôi), bắt buộc lý do từ chối, ẩn `AiSummary` trùng mô tả, ẩn hội thoại rỗng, ẩn nút đăng nhập ở `/login`, sidebar còn ở màn hẹp: đều đỏ.
- Phần **chưa kiểm chứng**:
  - jsdom không có bố cục và không tính tương phản màu, nên axe chạy với `color-contrast` tắt; tương phản được bảo đảm bằng test token (tính trên giá trị token), **chưa đo trên trang thật** bằng axe trình duyệt hay Lighthouse. Cặp màu trong ảnh chụp chỉ được nhìn bằng mắt.
  - Chưa chạy luồng gửi tin nhắn tới LLM thật; ô OTP, thao tác ghi ở cổng IT, quyết định phê duyệt chưa bấm tay trên giao diện mới (vẫn có test tự động).
  - Chưa thử trình đọc màn hình, chưa phóng 200%.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
Những mục của UI_DESIGN chưa đạt:
- §3.2 cột "chart-*": chưa khai báo.
- §6: ô tìm kiếm ticket nằm trong thanh lọc của trang cổng IT (backend đã có `q`), chưa đặt ở header; nút quay lại **giữ bộ lọc** trước đó chưa có (breadcrumb dẫn về danh sách không kèm tham số); hai cột danh sách-chi tiết ở ≥ 1366 px chưa làm; chi tiết ticket chưa có "header tóm tắt" dính đủ mọi trường (mã, SLA, người xử lý, hành động chính) và dòng thời gian vẫn là danh sách thô.
- §7.2: chưa có sắp xếp ba trạng thái và `aria-sort`; chip bộ lọc đang áp dụng; chọn số dòng/trang (đang cố định 25); chọn nhiều hàng; menu "⋯" theo hàng; cột Danh mục, Người yêu cầu và "SLA còn lại" (đang hiện hạn xử lý, không đếm ngược); mặc định lọc "chưa đóng" và sắp theo SLA. Chữ ô 13 px đã có qua density.
- §7.3: đã làm ở HO-015 cho đăng nhập, đổi mật khẩu và hộp thoại từ chối phê duyệt (blur, lỗi dưới trường, `aria-invalid`/`aria-describedby`, focus vào trường lỗi đầu). Chưa làm: form ở cổng IT (ghi chú, ưu tiên, trạng thái) chưa chuyển sang `FormField`; cảnh báo rời trang có dữ liệu chưa lưu.
- §7.5: toast, vùng `aria-live` và banner hệ thống (mất kết nối cập nhật, chế độ demo): đã làm ở HO-015. Chưa làm: toast "Hoàn tác" (chưa có hành động hoàn tác nào).
- §7.7: tự cuộn có điều kiện (80 px) và nút "Tin mới", nhãn bước, nút "Dừng chờ", lỗi theo loại, giữ chiều cao tối thiểu và `memo` cho bong bóng: đã làm ở HO-015. Đã chạy trên trình duyệt (HO-015 mục 4).
- §8: dropdown và tooltip dùng hoạt ảnh mặc định của Radix (chỉ khi có lớp CSS; hiện chưa khai báo nên không có chuyển động); `prefers-reduced-motion` đã tắt chuyển động chung.
- §9: vùng bấm 24x24 px ở mọi nơi chưa kiểm hết (liên kết văn bản trong bảng có thể thấp hơn).
- §10 mục 10 (thẻ lồng thẻ) và các mục "kiểm khi review" không tự động.
- §11: ảnh chụp mới có sáng/tối và 375 px cho chat và ticket của tôi; chưa chụp đủ ma trận (rỗng, tải, lỗi, chuỗi dài) cho mọi màn hình; chưa có review riêng bằng agent ngữ cảnh mới.
- Bundle 609 kB (gzip 191 kB), chưa tách chunk.
- Lý do từ chối phê duyệt **không** được máy chủ gửi cho người yêu cầu (đã kiểm payload sự kiện), nên giao diện chỉ yêu cầu nhập lý do cho người duyệt và lịch sử, không hứa người xin sẽ đọc được.

## 6. Điểm cần chú ý cho người làm tiếp
- Màu chỉ đi qua token; thêm token phải thêm vào cả `:root` và `.dark` (test so khớp tên) và vào cặp cần kiểm của `tokens.test.ts`.
- `check-ui-rules.mjs` quét `src/**/*.ts(x)` trừ `*.test.*`, `src/test/` và `*.d.ts`. Hex chỉ bị cấm trong `.tsx`; hằng số màu `THEME_COLOR` ở `lib/theme.ts` phải khớp `--background` (có test) và khớp script trong `index.html`.
- Radix `Tooltip` cần `TooltipProvider` ở trên; `Layout` đã bọc. Test dựng component riêng phải tự bọc.
- Cấm `dark:` trong component; muốn khác giữa hai chế độ thì sửa giá trị token.
- Chỉ một nút `primary` mỗi vùng: ở `DeskActions`, "Nhận ticket này" là `secondary` vì "Xác nhận ưu tiên" (ticket mới) hoặc "Cập nhật" (ticket đã phân loại) là nút chính của thẻ.
- Dữ liệu dev dựng tay (ticket, phê duyệt, tin nhắn) chỉ nằm trong database `helpdesk_ui_dev`; không phải seed.

## 7. Bước tiếp theo đề xuất
1. Review riêng theo UI_DESIGN §11 mục 5, đo tương phản bằng axe trên trình duyệt thật.
2. PR làm chi tiết ticket theo §6 (header tóm tắt, dòng thời gian) và form theo §7.3 cùng hộp thoại xác nhận (cài `@radix-ui/react-dialog` lúc đó).
3. Sắp xếp, chip bộ lọc, phân trang có chọn cỡ trang cho bảng (§7.2); quay lại giữ bộ lọc.
4. Chat §7.7: tự cuộn có điều kiện, nút Dừng, lỗi theo loại.

## 8. Tích hợp API của HO-013 (2026-12-18)
Đã gộp `origin/develop` vào nhánh này; `openapi.json` và `schema.d.ts` khớp backend (sinh bằng `npm run api:sync`, không sửa tay). Phần tích hợp dưới đây đã có test tự động, đã được tech-lead đọc hết và chạy thật trên trình duyệt với backend (xem "Vòng sửa sau review" ở cuối mục); chưa lưu lại bộ ảnh sáng/tối.

**Đã làm**
| Hạng mục | File chính | Ghi chú |
|---|---|---|
| Trích dẫn có tên | `components/SafeMarkdown.tsx` | Prop `citations`; bảng `components` dựng bằng `useMemo` theo `citations`. Nhãn `KB-023 · mục 2` có `title` là "tên tài liệu - tên mục" khi người xem được phép; không có trong `citations` (mất quyền) thì `title` chỉ là mã (`CS-001#1`), không bịa tên. Khớp theo cả `ref`, không theo mã tài liệu. Không tạo link từ trích dẫn; `urlTransform`, `img`, `a` giữ nguyên |
| Hội thoại | `features/chat/ConversationView.tsx`, `events.ts`, `useConversationStream.ts`, `api/sse.ts` | Khối "Nguồn" dưới câu trả lời; stream chờ có dữ liệu hội thoại rồi mở một lần với `after_id = first_unreported_event_id - 1`, nếu `null` thì `last_event_id`; tải lại hội thoại không mở lại stream. Bỏ lọc tin rỗng ở giao diện (backend đã lọc) và xóa hai test tin rỗng cũ |
| Phân trang dùng chung | `components/Pager.tsx`, `lib/useSearchParam.ts` (`parsePage`, `usePage`, `useFilterUpdate`, `useClearFilters`) | Trang nằm trong URL (`page`, đếm từ 1). `page` không phải chuỗi chữ số, bằng 0 hoặc âm thì về trang 1; số quá lớn bị chặn để `offset` không vượt 10^6. Trang vượt tổng: khối "Trang này không có dữ liệu (tổng n)" kèm nút "Về trang cuối". Đổi bộ lọc hoặc tab xóa `page` trong cùng một lần cập nhật URL. Cổng IT đã bỏ bản phân trang riêng |
| Ticket của tôi | `features/tickets/TicketsPages.tsx` | Đọc `.items` và `.total`, phân trang, đổi trạng thái về trang 1 |
| Phê duyệt | `features/approvals/ApprovalsPages.tsx`, `components/TicketBadges.tsx` (`ApprovalStatusBadge`), `lib/format.ts` | Hai tab "Chờ duyệt" / "Đã xử lý" (`tab=done` trong URL, mũi tên trái/phải đổi tab). "Chờ duyệt" gửi `status=pending`; "Đã xử lý" gửi lặp mọi giá trị khác `pending` (`PROCESSED_APPROVAL_STATUSES`, suy từ bảng nhãn kiểu `Record<ApprovalStatus, string>` nên thêm trạng thái mới là lỗi biên dịch). Cột loại yêu cầu, tiêu đề ticket, trạng thái bằng nhãn tiếng Việt. Lỗi 422 `invalid_rejection_reason` hiện ngay dưới ô lý do (`aria-invalid`, `aria-describedby`), giữ chữ đã nhập, mất đi khi sửa lý do. Nút quyết định chỉ có khi `status` là `pending` |
| Cổng IT | `features/desk/DeskPages.tsx`, `lib/search.ts` | Ô tìm `q` gửi khi bấm "Tìm" hoặc Enter, không gửi theo từng phím; tối đa 100 ký tự (tính theo ký tự, không theo đơn vị UTF-16); ký tự điều khiển đổi thành dấu cách, cả khi `q` đến từ địa chỉ. Công tắc "Của tôi" (`mine=1` trong URL, gửi `mine=true`; giá trị khác `1` là tắt). Trạng thái "không khớp" dùng chung với các bộ lọc khác, "Xóa bộ lọc" xóa cả `q`, `mine`, `page` |
| Test | `test/lists.test.tsx` (mới), `Pager.test.tsx`, `search.test.ts`, và bổ sung vào các file test cũ | `accessibility.test.tsx` thêm 8 trang (tab "Đã xử lý", rỗng, cổng IT có tìm kiếm và trang 2, tìm không ra, vượt trang cuối, ticket của tôi nhiều trang) |

**Chỗ lệch thiết kế và lý do**
- Pager luôn hiện "x–y trong tổng n" khi `total > 0`, kể cả khi vừa một trang (trước đây cổng IT ẩn); chữ "Trang 2 / 3" đổi thành khoảng, nên test của cổng IT đã sửa chữ theo.
- Tiêu đề trang phê duyệt đổi từ "Yêu cầu chờ tôi phê duyệt" thành "Yêu cầu phê duyệt" vì có thêm tab "Đã xử lý". Bảng danh sách bỏ cột "Lý do" (vẫn xem được trong chi tiết và tooltip của mã) để có chỗ cho loại yêu cầu, tiêu đề ticket, trạng thái.
- Nhãn trạng thái phê duyệt `cancelled` bị xóa khỏi `APPROVAL_STATUS_LABEL`: API không có giá trị này; giá trị lạ vẫn hiện "Không rõ".
- Tab dùng `role="tablist"` tự viết (chưa cài Radix Tabs, không thêm phụ thuộc).
- Ô tìm kiếm nằm trong thanh lọc của trang, **không** ở header như UI_DESIGN §6 mô tả; mục đó vẫn là việc chưa làm.

**Thử làm sai code** (sao lưu, sửa một điều kiện, chạy test liên quan, khôi phục; chuỗi thay thế được kiểm là khớp đúng một chỗ trước khi chạy). 53 phép thử, 53 đỏ sau khi sửa các chỗ nêu bên dưới:
| Quy tắc | Cách làm sai | Kết quả |
|---|---|---|
| Đọc `.items` (ticket của tôi, phê duyệt) | Dùng nguyên phản hồi thay vì `.items` | Đỏ |
| Đặt lại `page` khi đổi bộ lọc | Ticket của tôi, cổng IT, tab phê duyệt dùng bộ ghi URL thô; `useFilterUpdate` bỏ `page`; `useClearFilters` bỏ `page` | Đỏ cả 5 |
| Chuẩn hóa `page` | Chấp nhận chuỗi không phải chữ số; bỏ chặn trên; bỏ chặn dưới | Đỏ cả 3 |
| `offset` | Cộng thêm 1 | Đỏ; bỏ `offset` khỏi bộ lọc phê duyệt cũng đỏ |
| Pager: tổng, hai biên | Bỏ `Math.min` ở cuối khoảng; `first` thiếu 1; biên sau, biên trước; `lastPage`; ngưỡng vượt trang; bỏ nhánh `total === 0` | Đỏ cả 6; riêng hai biên và nhánh vượt trang đỏ ở test Pager và test màn hình |
| `after_id` | Bỏ `- 1`; nhánh `null` trả 0; bỏ chờ dữ liệu; không truyền `afterId` cho stream; `sse.ts` bỏ `?after_id` | Đỏ cả 5 |
| Tab "Đã xử lý" | Gửi thêm `pending`; thiếu `expired`; tab không đọc từ URL; "Chờ duyệt" không gửi `status` | Đỏ cả 4 |
| Trích dẫn biết/không biết tên | Không biết thì thêm chữ vào mã; khớp theo mã tài liệu; bỏ tên mục; bỏ `citations` khỏi deps của `useMemo`; luôn hiện khối "Nguồn" | Đỏ cả 5 |
| Lỗi 422 | Sai mã lỗi; hiện cả hai chỗ; `aria-invalid` không theo lỗi máy chủ; không xóa lỗi khi sửa | Đỏ cả 4 |
| Nút quyết định chỉ khi `pending` | Điều kiện `status !== "rejected"` | Đỏ |
| `q` và `mine` được gửi | Bỏ `q`; bỏ `mine`; `mine` nhận mọi giá trị khác rỗng; bỏ làm sạch `q` từ URL; bỏ `maxLength`; `filtered` không tính `q`/`mine`; nút xóa không xóa `q`, `mine`; submit luôn gửi `q` rỗng | Đỏ cả 8 |
| Làm sạch `q` | Chỉ thay NUL thay vì mọi ký tự điều khiển; cắt 101 ký tự; cắt theo đơn vị UTF-16 | Đỏ cả 3 |
| Nhãn tiếng Việt | Hiện `action_type`, tiêu đề lấy nhầm lý do, hiện `status` thô | Đỏ cả 3 |

Các phép thử đầu **không** bắt được: `mine` nhận mọi giá trị khác rỗng (test chỉ dùng `mine=1`; đã thêm test `mine=0`, `true`, `yes`) và làm sạch `q` lúc submit (dư, vì `q` được làm sạch lúc đọc từ URL; đã bỏ phần dư, giữ phép thử "submit luôn gửi `q` rỗng"). Hai phép thử dùng tên chưa nhập (`APPROVAL_STATUSES` chưa import, `setStatus`) lúc đầu đỏ vì lỗi biên dịch chứ không vì hành vi; đã viết lại bằng mã hợp lệ.

**Số liệu (2026-12-18, trong `frontend/`)**: `npm run typecheck` sạch; `npm run lint` sạch (eslint và `check-ui-rules`); `npm test`: 25 file, 607 test, đều qua; `npm run build` thành công (vẫn cảnh báo bundle > 500 kB); `npm audit`: 0 lỗ hổng.

**Chưa làm hoặc chưa kiểm chứng**
- Chưa lưu lại bộ ảnh sáng/tối cho ticket của tôi, phê duyệt, cổng IT và khối "Nguồn" (đã xem trực tiếp, không đủ ma trận §11). jsdom không tính màu, nên màu của tab, badge phê duyệt mới chỉ được bảo đảm bằng token.
- Nút "Mở lại", phân trang lịch sử tin nhắn, danh sách nhân viên IT để giao việc, N+1 ở `describe` của danh sách phê duyệt vẫn là việc tiếp theo.

**Vòng sửa sau review chạy thật (2026-12-18)**
- Ô tìm của cổng IT là ô điều khiển có state cục bộ, đồng bộ lại khi `q` trên địa chỉ đổi từ ngoài; không còn `key={q}` nên focus ở lại ô sau Enter.
- `lib/pagedQuery.ts` (`keepRowsOfSameList`) dùng cho cả ba danh sách: đổi `offset` giữ hàng cũ đến khi trang mới về, đổi bộ lọc hoặc tab thì không. Trong lúc chờ, bảng có `aria-busy`, Pager hiện "Đang tải..." thay khoảng "x–y", nút vẫn còn nên focus không rơi về `body`. Hai nút của Pager dùng `aria-disabled` (và không gọi `onPageChange` ở biên) thay vì `disabled`, nên nút "Trang sau" vừa bấm vẫn giữ focus khi tới trang cuối; `Button` có kiểu `aria-disabled:` tương đương `disabled:`.
- Chiều cao danh sách: `PageShell fill` cao đúng `--page-height` (`100dvh` trừ header và breadcrumb, trừ thanh dưới khi `data-bottom-nav`); vùng bảng co lại trong đó (`min-h-40`), Pager nằm dưới và không cần cuộn trang. Breadcrumb cao cố định `--breadcrumb-height` (2,5 rem). Các danh sách thẻ ở màn hẹp cuộn trong khung. Đo trên trình duyệt ở 1440x900 và 375x812: trang không cuộn, Pager nằm trong màn hình. Lần đo đầu lộ một lỗi mà test không thấy: chữ `sr-only` (`position: absolute`) trong hàng thoát khỏi vùng cuộn và kéo dài cả trang, nên vùng cuộn phải có `relative`.
- Ghi chú quyết định do hệ thống ghi (`withdrawn_by_requester`) hiện "Người yêu cầu đã rút yêu cầu"; ghi chú người duyệt nhập giữ nguyên văn. Tab phê duyệt có `pointer-coarse:min-h-11`. Xóa `useClearSearchParams` (chỉ còn `useClearFilters`). Chuỗi báo thiếu lý do là "Hãy nhập lý do từ chối."
- Tech-lead thử làm sai code thêm 8 lần: 7 lần đỏ, 1 lần xanh (gửi ghi chú chưa cắt khoảng trắng, hoặc chuỗi rỗng khi phê duyệt); đã thêm phép kiểm nội dung gửi đi trong `screens.test.tsx`.
- **Đã chạy thật** (dữ liệu giả, không gọi LLM): phân trang ba danh sách, hai tab phê duyệt, từ chối thiếu và có lý do, tìm tiếng Việt, "Của tôi", xóa bộ lọc, trích dẫn có và không có quyền xem, thẻ kết quả phê duyệt, focus sau khi tìm và chuyển trang. **Chưa chạy**: hội thoại với LLM thật trên giao diện này.
- Ở 375 px nút "Trang sau" xuống dòng thứ hai (vẫn bấm được, cao 44 px).
