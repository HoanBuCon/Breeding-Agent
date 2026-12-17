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
  - Từ chối phê duyệt bắt buộc lý do **ở giao diện**; API vẫn chấp nhận `note` rỗng (`DecisionRequest.note` tùy chọn), nên đây là luật phía giao diện (UI_DESIGN §7.3), chưa có ở máy chủ.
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
- §6: ô tìm kiếm ticket trên header (cổng IT) chưa có, vì backend chưa có tìm kiếm; nút quay lại **giữ bộ lọc** trước đó chưa có (breadcrumb dẫn về danh sách không kèm tham số); hai cột danh sách-chi tiết ở ≥ 1366 px chưa làm; chi tiết ticket chưa có "header tóm tắt" dính đủ mọi trường (mã, SLA, người xử lý, hành động chính) và dòng thời gian vẫn là danh sách thô.
- §7.2: chưa có sắp xếp ba trạng thái và `aria-sort`; chip bộ lọc đang áp dụng; chọn số dòng/trang (đang cố định 25); chọn nhiều hàng; menu "⋯" theo hàng; cột Danh mục, Người yêu cầu và "SLA còn lại" (đang hiện hạn xử lý, không đếm ngược); mặc định lọc "chưa đóng" và sắp theo SLA. Chữ ô 13 px đã có qua density.
- §7.3: kiểm tra khi rời trường và lỗi ngay dưới trường (`aria-invalid`, `aria-describedby`), đánh dấu "(tùy chọn)" thống nhất, hộp thoại xác nhận cho từ chối phê duyệt (lý do bắt buộc đã có ở giao diện, chưa có hộp thoại), cảnh báo rời trang: chưa làm (các form giữ cấu trúc cũ).
- §7.5: toast, banner hệ thống, vùng `aria-live` riêng: chưa có.
- §7.7: tự cuộn có điều kiện (≤ 80 px) và nút "Tin mới", nhãn bước lấy từ SSE đã có nhưng còn chữ mặc định "Trợ lý đang xử lý...", nút "Dừng", thông điệp riêng từng loại lỗi chat, giữ chiều cao bong bóng khi stream, trích dẫn có tooltip tên tài liệu: chưa làm. Đã có `role="log"` và `aria-live`.
- §8: dropdown và tooltip dùng hoạt ảnh mặc định của Radix (chỉ khi có lớp CSS; hiện chưa khai báo nên không có chuyển động); `prefers-reduced-motion` đã tắt chuyển động chung.
- §9: vùng bấm 24x24 px ở mọi nơi chưa kiểm hết (liên kết văn bản trong bảng có thể thấp hơn).
- §10 mục 10 (thẻ lồng thẻ) và các mục "kiểm khi review" không tự động.
- §11: ảnh chụp mới có sáng/tối và 375 px cho chat và ticket của tôi; chưa chụp đủ ma trận (rỗng, tải, lỗi, chuỗi dài) cho mọi màn hình; chưa có review riêng bằng agent ngữ cảnh mới; CI cho frontend chưa có (vẫn là nợ của HO-010).
- Bundle 609 kB (gzip 191 kB), chưa tách chunk.
- Mặc định đang chờ chủ dự án quyết (PROGRESS): font Inter, màu chủ đạo `#1F4FD8`.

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
5. CI cho frontend.

## 8. Tích hợp API của HO-013 (2026-12-18): dừng giữa chừng, chưa xong
Đã gộp `origin/develop` vào nhánh này (mới giải xung đột, chưa commit merge): xung đột duy nhất ở `docs/handover/README.md` đã giải (giữ HO-011, HO-012, HO-013). `npm run api:sync` đã chạy; `openapi.json` và `schema.d.ts` khớp backend.

Đã làm (chưa có test, chưa chạy thật trên trình duyệt):
- `api/endpoints.ts`: `myTickets(filter)` trả cả `TicketPage`; `approvals(filter)` nhận `status[]`, `limit`, `offset`; `DeskFilter` có `q`, `mine`. `api/types.ts`: thêm `ApprovalStatus`, `ApprovalActionType`, `Citation`.
- `api/sse.ts`: tùy chọn `afterId` (gửi `?after_id=` ở lần nối đầu). `useConversationStream` chờ có `afterId` mới mở; `features/chat/events.ts`: `streamStartAfter` (`first_unreported_event_id - 1`, nếu null thì `last_event_id`).
- `ConversationView`: bỏ `visibleMessages`, truyền `citations` vào `Bubble`, thêm khối `Sources` ("Nguồn") dưới câu trả lời.

Dở dang, trạng thái code hiện **không biên dịch được** ở `components/SafeMarkdown.tsx`: đã sửa `CitationLabel` và `withCitations` nhận `known`, nhưng còn thiếu import `Citation`, hàm `sourceTitle`, prop `citations` của `SafeMarkdown` và các chỗ gọi `withCitations(children)` trong bảng `components` (cần tạo bảng theo `citations`).

Chưa làm:
- Cập nhật `ConversationView`/test và fixture hội thoại (`last_event_id`, `first_unreported_event_id`); xóa test về tin assistant rỗng.
- "Ticket của tôi": phân trang `page` trong URL, đổi bộ lọc về trang 1 (hàm `myTickets` đã đổi chữ ký nên trang hiện không biên dịch).
- Phê duyệt: phân trang, tab "Đã xử lý" (`status` lặp), cột loại/trạng thái/tiêu đề ticket bằng nhãn tiếng Việt, hiển thị lỗi 422 `invalid_rejection_reason` từ máy chủ.
- Cổng IT: ô tìm kiếm `q` (tối đa 100 ký tự), công tắc "Của tôi" (`mine`).
- Thành phần `Pager` dùng chung, test cho từng hành vi, thử làm sai code, chạy thật, ảnh chụp.
