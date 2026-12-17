# UI_DESIGN — Yêu cầu thiết kế giao diện web (chuẩn ứng dụng doanh nghiệp)

> Phiên bản 0.1 — 2026-12-17. Áp dụng cho mọi màn hình trong `frontend/`.
> Mức bắt buộc: **PHẢI** = điều kiện để PR giao diện được merge; **NÊN** = mặc định, lệch thì ghi lý do trong PR.
> Căn cứ: tài liệu công khai của IBM Carbon, Microsoft Fluent 2, Atlassian Design System, SAP Fiori, shadcn/ui, WCAG 2.2, MDN (danh sách ở §12). Phần không có nguồn trực tiếp là quyết định của dự án và được ghi "(quyết định dự án)".

## 1. Mục tiêu và tinh thần

Giao diện là **công cụ làm việc hằng ngày** của nhân viên và nhóm IT, không phải trang giới thiệu sản phẩm. Ưu tiên theo thứ tự:

1. **Đúng và rõ trạng thái:** người dùng luôn biết ticket đang ở đâu, agent đang làm gì, hành động nào đã có hiệu lực.
2. **Quét nhanh, thao tác ít:** thông tin dày vừa phải, bố cục dự đoán được, phím tắt và bàn phím dùng được.
3. **Nhất quán:** một giá trị cho mỗi trục thiết kế (màu, bo góc, bóng, khoảng cách, cỡ chữ, icon), lấy từ token.
4. **Truy cập được:** đạt WCAG 2.2 AA ở **cả hai** chế độ sáng và tối.

Trang trí chỉ được thêm khi nó mang nghĩa. Trước khi coi một màn hình là xong, thử bỏ bớt một chi tiết trang trí; nếu màn hình không kém đi thì bỏ hẳn.

## 2. Chế độ sáng / tối

- **PHẢI** có ba lựa chọn: *Sáng*, *Tối*, *Theo hệ thống* (mặc định). Lưu lựa chọn ở `localStorage`; đặt class `.dark` lên `<html>` bằng script chạy **trước** khi React render để không chớp màu; đặt `color-scheme: light | dark` để control gốc của trình duyệt (scrollbar, `<select>`) đổi theo.
- **PHẢI** mọi màu đi qua token ngữ nghĩa (§3). **Cấm** viết màu riêng cho dark bằng tiền tố `dark:` trong component; chỉ file token định nghĩa giá trị cho `.dark`.
- **PHẢI** chế độ tối **không** dùng đen tuyệt đối (`#000`) và không phải "đảo màu" chế độ sáng. Độ cao thể hiện bằng bề mặt **sáng dần** (nền → bề mặt → nổi → lớp phủ), không dựa vào bóng.
- **PHẢI** màu ngữ nghĩa ở chế độ tối dùng sắc sáng hơn, ít chói hơn; nền của badge/thông báo là biến thể rất tối của cùng sắc.
- **PHẢI** kiểm tương phản riêng ở từng chế độ; đạt ở sáng không có nghĩa là đạt ở tối. Viền mảnh dễ biến mất ở chế độ tối: ranh giới input, checkbox, hàng bảng phải dùng `border-strong` hoặc khoảng nền khác biệt đủ thấy.
- **NÊN** đặt `<meta name="theme-color">` theo nền từng chế độ.

## 3. Màu sắc

### 3.1 Cấu trúc token (ba lớp)

1. **Nguyên thủy** (thang xám lạnh, thang xanh dương, các sắc trạng thái): chỉ dùng trong file token.
2. **Ngữ nghĩa**: bộ biến của shadcn/ui (`background`, `foreground`, `card`, `popover`, `primary`, `secondary`, `muted`, `accent`, `destructive`, `border`, `input`, `ring`, mỗi cái có cặp `-foreground` khi cần) **cộng thêm** `success`, `warning`, `info`, `border-strong`, `surface-raised`, `surface-overlay`, `selected`, và cặp `*-subtle` (nền nhạt) cho bốn màu trạng thái. Khai báo trong `:root` và `.dark`, ánh xạ sang Tailwind bằng `@theme inline` (`--color-*`).
3. **Chức năng**: token theo nghiệp vụ (`status-*`, `priority-*`) ánh xạ lên lớp ngữ nghĩa (§3.4). Component chỉ được dùng lớp 2 và 3.

Tên token giữ nguyên giữa hai chế độ; chỉ giá trị thay đổi.

### 3.2 Bảng màu (quyết định dự án)

Tông trung tính xám lạnh (slate), màu chủ đạo xanh dương đậm — tông quen thuộc của phần mềm quản trị doanh nghiệp, không dùng tím/indigo làm màu chủ đạo. Giá trị viết dạng hex; khi triển khai được phép đổi sang OKLCH nhưng phải chạy lại kiểm tương phản (§10).

| Token | Sáng | Tối | Dùng cho |
|---|---|---|---|
| `background` | `#F6F7F9` | `#0E131A` | Nền ứng dụng |
| `card` (bề mặt) | `#FFFFFF` | `#151B24` | Bảng, panel, khung chat |
| `surface-raised` | `#FFFFFF` + bóng nhẹ | `#1C2430` | Dropdown, thẻ nổi |
| `surface-overlay` / `popover` | `#FFFFFF` + bóng | `#232D3B` | Dialog, popover |
| `muted` | `#EDEFF3` | `#232D3B` | Header bảng, vùng lõm, chip trung tính |
| `border` | `#D3D9E1` | `#2B3544` | Đường chia mang tính trang trí |
| `border-strong` / `input` | `#7D8898` | `#7A8699` | Viền input, checkbox, ranh giới bắt buộc thấy được |
| `foreground` | `#18202C` | `#E7EBF1` | Chữ chính |
| `secondary-foreground` | `#455163` | `#AEB8C6` | Chữ phụ |
| `muted-foreground` | `#586577` | `#93A0B1` | Ghi chú, placeholder, nhãn cột |
| `primary` | `#1F4FD8` (hover `#1A42B5`) | `#6BA1FF` (hover `#8AB5FF`) | Nút chính, liên kết |
| `primary-foreground` | `#FFFFFF` | `#0B1220` | Chữ trên nút chính |
| `ring` | `#1F4FD8` | `#8AB5FF` | Focus ring |
| `selected` | `#E8F0FD` | `#14284A` | Hàng/mục đang chọn |
| `success` / `success-subtle` | `#17703F` / `#E6F4EC` | `#5FCB8E` / `#12301F` | Thành công, đã giải quyết |
| `warning` / `warning-subtle` | `#7A4F00` / `#FFF3D1` | `#E8B84A` / `#33270A` | Chờ, cảnh báo |
| `destructive` / `destructive-subtle` | `#BD2130` / `#FDEAEC` | `#FF8A8F` / `#3A1519` | Lỗi, quá hạn, hành động phá hủy |
| `info` / `info-subtle` | `#1C57B8` / `#E8F0FD` | `#7FB0FF` / `#14284A` | Thông tin, mới |

`warning` ở chế độ sáng là nâu đậm dùng cho **chữ và icon** trên nền vàng nhạt; không dùng vàng sáng làm chữ. `border` (trang trí) không đủ 3:1 nên **không** được dùng làm ranh giới duy nhất của control.

Tương phản đã tính theo công thức WCAG (2026-12-17, hai lần tính độc lập cho kết quả khớp): chữ chính ≥ 11,6:1; chữ phụ và ghi chú ≥ 5,1:1 trên mọi nền liệt kê; màu trạng thái trên nền `*-subtle` và trên nền chính ≥ 5,3:1; `border-strong` ≥ 3,35:1; focus ring ≥ 6,1:1. Chưa đo bằng công cụ bên ngoài (axe/Lighthouse) — làm ở §10.

### 3.3 Quy tắc dùng màu

- **PHẢI** màu không bao giờ là tín hiệu duy nhất (WCAG 1.4.1): trạng thái và ưu tiên luôn có **nhãn chữ**, và icon khi có thể.
- **PHẢI** màu ngữ nghĩa chỉ dùng cho ý nghĩa của nó; không dùng `success`/`destructive` để trang trí. `primary` chỉ cho hành động chính, liên kết, focus và mục đang chọn — không tô nền vùng lớn.
- **PHẢI** không dùng màu thô của Tailwind (`bg-blue-50`, `text-gray-500`, …), mã hex hay `bg-white`/`bg-black` trong component.
- **NÊN** biểu đồ (nếu có) lấy màu từ token `chart-*` đã kiểm ở cả hai chế độ, không dùng màu mặc định của thư viện.

### 3.4 Trạng thái và ưu tiên ticket

Ánh xạ cho chín trạng thái và bốn mức ưu tiên hiện có trong backend (quyết định dự án; nhãn tiếng Việt lấy theo SRS nếu SRS đã đặt tên).

| Trạng thái (`TicketStatus`) | Vai trò màu | Icon (lucide) |
|---|---|---|
| `new` Mới | info | `CircleDot` |
| `triaged` Đã phân loại | info | `ListChecks` |
| `in_progress` Đang xử lý | info (đậm) | `Loader` tĩnh (không quay) |
| `pending_approval` Chờ phê duyệt | warning | `ShieldQuestion` |
| `pending_user` Chờ người yêu cầu | warning | `Clock` |
| `resolved` Đã giải quyết | success | `CircleCheck` |
| `closed` Đã đóng | trung tính | `CircleMinus` |
| `rejected` Bị từ chối | destructive | `CircleX` |
| `cancelled` Đã hủy | trung tính | `Ban` |

| Ưu tiên | Vai trò màu | Dấu hiệu không dùng màu |
|---|---|---|
| P1 Khẩn cấp | destructive | `ChevronsUp` + "P1" |
| P2 Cao | warning | `ChevronUp` + "P2" |
| P3 Trung bình | trung tính | `Equal` + "P3" |
| P4 Thấp | trung tính | `ChevronDown` + "P4" |

SLA: còn hạn hiển thị chữ thường; còn dưới 25% thời gian → `warning`; quá hạn → `destructive` kèm icon `AlertTriangle` và chữ "Quá hạn".

## 4. Typography

- **PHẢI** một họ font cho toàn ứng dụng, có hỗ trợ đầy đủ dấu tiếng Việt và chữ số dạng bảng (`tnum`). Mặc định: **Inter** (OFL 1.1), tự host qua `@fontsource-variable/inter` (không gọi Google Fonts lúc chạy). Phương án thay thế: Be Vietnam Pro. Trước khi chốt phải chụp màn hình chuỗi thử "Ệ ở ữ ặ Ỹ – Tiếng Việt có dấu chồng" ở các cỡ 12/14/24 và kiểm `tabular-nums` cho ra chữ số đều nhau.
- **PHẢI** thang chữ cố định (px cỡ/dòng): `12/16` chú thích; `13/18` ô bảng ở cổng IT; `14/20` nội dung mặc định; `16/24` tiêu đề nhóm; `20/28` tiêu đề trang phụ; `24/32` tiêu đề trang. Không dùng cỡ trên 24 px trong màn hình nghiệp vụ, không dưới 12 px.
- **PHẢI** độ đậm chỉ 400 (thường), 500 (nhấn nhẹ, nhãn), 600 (tiêu đề). Không in đậm cả đoạn.
- **PHẢI** `tabular-nums` cho mã ticket, số, ngày giờ, đếm ngược SLA.
- **PHẢI** viết hoa kiểu câu (sentence case) cho tiêu đề, nhãn, nút; không viết hoa toàn bộ.

## 5. Khoảng cách, bo góc, bóng, độ dày thông tin

- **PHẢI** khoảng cách theo thang 4 px của Tailwind: 4, 8, 12, 16, 24, 32, 48, 64. Cấm giá trị tùy ý (`p-[13px]`). Khoảng cách **giữa** các nhóm lớn hơn khoảng cách **trong** nhóm.
- **PHẢI** dùng `gap-*` thay vì `space-x-*`/`space-y-*`; `size-*` thay vì `w-N h-N` bằng nhau.
- **PHẢI** bo góc: `--radius` = 6 px; control và thẻ dùng `rounded-md`, badge `rounded-sm`, avatar `rounded-full`. Cấm `rounded-xl` trở lên.
- **PHẢI** bóng chỉ cho lớp nổi tạm thời (dropdown, popover, dialog, toast) — `shadow-sm`/`shadow-md`. Bảng, panel, thẻ tĩnh **không** đổ bóng; phân tách bằng viền 1 px hoặc khác nền.
- **PHẢI** density đặt ở cấp cổng, không trộn trong một màn hình:
  - **Cổng IT** (`/desk`): compact — hàng bảng 36 px, control cao 32 px, chữ ô 13 px.
  - **Cổng nhân viên** (`/chat`, `/tickets`, `/approvals`): thoải mái — control cao 40 px, vùng bấm ≥ 44×44 px trên màn hình cảm ứng.
- **NÊN** độ rộng nội dung: khung chat tối đa ~768 px; trang chi tiết tối đa ~1280 px; bảng hàng đợi dùng hết chiều rộng.

## 6. Bố cục và khung ứng dụng

- **PHẢI** khung chung: header cao 48 px (tên hệ thống, ô tìm kiếm ticket ở cổng IT, nút đổi chế độ sáng/tối, menu tài khoản); thanh điều hướng trái thu gọn được (icon + nhãn; khi thu gọn còn icon kèm tooltip); vùng nội dung. Dùng khối `sidebar` của shadcn/ui.
- **PHẢI** mẫu **danh sách → chi tiết**: hàng đợi/danh sách ticket là trang danh sách có lọc, sắp xếp; mở một ticket là trang chi tiết với **header tóm tắt** (mã, tiêu đề, trạng thái, ưu tiên, SLA, người yêu cầu, người xử lý, hành động chính) và các phần: mô tả, dòng thời gian sự kiện, tài liệu tham chiếu, ghi chú nội bộ (chỉ IT).
- **PHẢI** trang chi tiết có breadcrumb (`Hàng đợi / HD-2026-0012`) và nút quay lại giữ nguyên bộ lọc trước đó.
- **PHẢI** trạng thái UI có thể chia sẻ (bộ lọc, sắp xếp, trang, tab) nằm trong URL.
- **PHẢI** header dính (sticky) không được che phần tử đang focus (WCAG 2.4.11): đặt `scroll-padding-top` bằng chiều cao header.
- **NÊN** trên màn hình ≥ 1366 px, cổng IT có thể dùng hai cột danh sách–chi tiết; dưới 1024 px gập thành một cột.
- **Cấm** hero section, banner chào mừng, lưới thẻ KPI trang trí trong ứng dụng.

## 7. Thành phần

### 7.1 Nút và hành động

- **PHẢI** mỗi vùng (trang, dialog, thẻ hành động) có **tối đa một** nút `primary`. Các nút khác dùng `secondary`, `outline` hoặc `ghost`. Hành động phá hủy dùng `destructive`.
- **PHẢI** nhãn nút là động từ + đối tượng cụ thể ("Gửi yêu cầu", "Phê duyệt cấp quyền", "Đóng ticket"), không dùng "OK", "Submit", "Tiếp tục" chung chung.
- **PHẢI** trong dialog: nút hủy bên trái, hành động chính bên phải.
- **PHẢI** nút chỉ có icon phải có `aria-label` và tooltip.

### 7.2 Bảng dữ liệu (hàng đợi IT, ticket của tôi, phê duyệt)

- **PHẢI** chữ căn trái; số, ngày giờ, SLA căn phải với `tabular-nums`; mã ticket căn trái với `tabular-nums`.
- **PHẢI** header bảng dính khi cuộn; tiêu đề cột viết hoa kiểu câu.
- **PHẢI** sắp xếp có ba trạng thái (chưa sắp / tăng / giảm), chỉ cột đang sắp hiện mũi tên, có `aria-sort`.
- **PHẢI** lọc đặt ở thanh công cụ phía trên bảng; có ô tìm kiếm; hiển thị bộ lọc đang áp dụng dưới dạng chip có nút xóa và nút "Xóa bộ lọc".
- **PHẢI** phân trang ở cuối bảng, có chọn số dòng/trang và tổng số kết quả.
- **PHẢI** tiêu đề dài: `truncate` + tooltip đầy đủ; không để chuỗi dài làm vỡ bố cục.
- **PHẢI** hành động theo hàng không chỉ hiện khi hover — phải tới được bằng bàn phím. Dưới 3 hành động thì dùng nút icon; nhiều hơn thì gom vào menu "⋯" (icon `MoreHorizontal`).
- **PHẢI** không tô màu cả hàng theo trạng thái; trạng thái thể hiện bằng badge.
- **NÊN** chọn nhiều hàng bằng checkbox (header có trạng thái nửa chọn) và thanh hành động hàng loạt hiện ở đầu bảng khi có hàng được chọn — chỉ khi nghiệp vụ có hành động hàng loạt.
- Cột mặc định của hàng đợi IT: Mã | Tiêu đề | Trạng thái | Ưu tiên | Danh mục | Người yêu cầu | Người xử lý | SLA còn lại | Cập nhật. Mặc định lọc "chưa đóng", sắp theo SLA gần hết hạn.

### 7.3 Form

- **PHẢI** mỗi trường có `<label>` hiển thị phía trên; placeholder chỉ là ví dụ, không thay nhãn.
- **PHẢI** form một cột; chỉ đặt 2–3 trường cùng hàng khi chúng cùng một khái niệm.
- **PHẢI** kiểm tra khi rời trường (blur) và khi gửi; lỗi hiển thị **ngay dưới trường**, nêu quy tắc chưa đạt và cách sửa, gắn `aria-invalid` + `aria-describedby`; khi gửi lỗi, focus vào trường lỗi đầu tiên. Lỗi từ server không gắn với trường nào → thông báo inline ở đầu form.
- **PHẢI** nút gửi chỉ bị vô hiệu **trong lúc đang gửi** (kèm spinner trong nút); không vô hiệu trước khi người dùng thử gửi.
- **PHẢI** dùng đúng `type`, `autocomplete`, `inputmode`; không chặn dán.
- **PHẢI** đánh dấu trường bắt buộc/tùy chọn theo một quy ước thống nhất toàn ứng dụng: đánh dấu "(tùy chọn)" vì đa số trường là bắt buộc.
- **PHẢI** hành động không hoàn tác (từ chối phê duyệt, hủy yêu cầu, đóng ticket) dùng dialog xác nhận với tiêu đề và nút nêu đúng hành động và mô tả hậu quả; từ chối bắt buộc nhập lý do.
- **NÊN** cảnh báo khi rời trang có dữ liệu chưa lưu.

### 7.4 Badge trạng thái

- **PHẢI** badge = nền `*-subtle` + chữ màu trạng thái + icon 14 px + nhãn chữ; cao 20–22 px, `rounded-sm`, chữ 12 px weight 500. Không in hoa toàn bộ, không tương tác.
- **PHẢI** badge trạng thái và ưu tiên là component dùng chung (`StatusBadge`, `PriorityBadge`) đọc bảng §3.4; không tự tạo màu tại chỗ.

### 7.5 Thông báo

- **PHẢI** lỗi gắn với nội dung → thông báo **inline** cạnh nội dung, không tự biến mất.
- **PHẢI** toast chỉ cho kết quả thao tác không gắn vùng cụ thể (ví dụ "Đã gửi phê duyệt"), góc dưới phải, tối đa 3 dòng; toast có hành động (ví dụ "Hoàn tác") không tự tắt.
- **PHẢI** banner cấp hệ thống (mất kết nối, chế độ demo) ở đầu vùng nội dung, tối đa một cái mỗi lúc.
- **PHẢI** thông báo cho trình đọc màn hình qua vùng `aria-live`; không cướp focus trừ khi cần người dùng xử lý ngay.

### 7.6 Trạng thái tải, rỗng, lỗi, không có quyền

Mọi màn hình lấy dữ liệu **PHẢI** có đủ bốn nhánh, thiết kế riêng:

- **Đang tải lần đầu:** skeleton có hình dạng giống nội dung thật (hàng bảng, khối chi tiết). Thao tác ngắn: spinner trong nút. Không dùng skeleton cho nút, input, menu.
- **Rỗng:** thay cả bảng (kể cả header) bằng khối trạng thái rỗng gồm: câu nói rõ tình trạng, gợi ý bước tiếp theo, tối đa một hành động. **Phân biệt** "chưa có dữ liệu" ("Bạn chưa có yêu cầu nào. Hãy mô tả vấn đề trong khung chat để bắt đầu.") với "không có kết quả cho bộ lọc" ("Không có ticket khớp bộ lọc." + nút "Xóa bộ lọc").
- **Lỗi:** nói điều gì thất bại bằng lời dễ hiểu, kèm nút "Thử lại"; không hiện stack trace hay mã lỗi thô (mã lỗi có thể để ở dòng phụ nhỏ để báo IT).
- **Không có quyền / không tìm thấy:** trang riêng với lối quay lại.

Không dùng minh họa lớn, emoji hay câu đùa trong các trạng thái này.

### 7.7 Chat với agent

- **PHẢI** khung chat có `role="log"` và `aria-live="polite"`; chỉ tự cuộn xuống khi người dùng đang ở gần cuối (≤ 80 px); nếu không thì hiện nút "Tin mới ↓".
- **PHẢI** trong lúc agent xử lý, hiển thị **nhãn bước cụ thể** theo sự kiện SSE ("Đang tra cứu tài liệu…", "Đang tạo ticket…"), không dùng ba chấm nhảy chung chung. Có nút "Dừng" khi đang chờ.
- **PHẢI** bong bóng tin nhắn phân biệt vai trò bằng nền token (người dùng: `muted`; agent: `card` có viền) — không gradient, không avatar lớn. Tin của agent là văn bản đọc được, độ rộng tối đa ~70 ch.
- **PHẢI** trích dẫn tài liệu hiển thị dạng nhãn nhỏ bấm được (mã tài liệu), có tooltip tên tài liệu khi đã có metadata.
- **PHẢI** thẻ hành động do agent đề xuất (tạo ticket, OTP, phê duyệt) là khối có viền, tiêu đề rõ, đúng một nút primary; hành động không hoàn tác phải xác nhận.
- **PHẢI** lỗi từng loại có thông điệp và hành động riêng: mất mạng ("Thử lại"), hết giới hạn hội thoại, agent từ chối theo chính sách.
- **PHẢI** stream không làm giật bố cục: giữ chiều cao tối thiểu của bong bóng đang stream, không render lại toàn bộ danh sách mỗi token.

### 7.8 Icon

- **PHẢI** chỉ dùng `lucide-react`, cỡ 16 px trong control, 14 px trong badge, 20 px ở điều hướng; nét mặc định.
- **PHẢI** icon phải mang nghĩa (hành động, trạng thái, điều hướng). Cấm icon trang trí đặt trên mọi tiêu đề; cấm emoji làm icon.

## 8. Chuyển động

- **PHẢI** chỉ animate `opacity` và `transform`, thời lượng 100–200 ms, `ease-out`; cấm `transition-all`.
- **PHẢI** tôn trọng `prefers-reduced-motion: reduce` — tắt mọi chuyển động không thiết yếu.
- **Cấm** hiệu ứng xuất hiện cho từng phần tử khi tải trang, `animate-bounce`, `hover:scale-*`, `animate-pulse` ngoài skeleton, thư viện animation (framer-motion…).

## 9. Khả năng truy cập (WCAG 2.2 AA)

- **PHẢI** tương phản chữ ≥ 4,5:1 (chữ ≥ 24 px hoặc ≥ 18,5 px đậm: ≥ 3:1); thành phần UI, viền control, focus ring ≥ 3:1 — ở cả hai chế độ.
- **PHẢI** focus ring 2 px màu `ring`, `outline-offset: 2px`, chỉ hiện khi dùng bàn phím (`:focus-visible`); không bao giờ `outline-none` mà không có thay thế.
- **PHẢI** mọi chức năng dùng được bằng bàn phím, thứ tự focus theo thứ tự đọc; dialog giữ focus bên trong, Esc để đóng, trả focus về nút đã mở.
- **PHẢI** vùng bấm tối thiểu 24×24 px (2.5.8); cổng nhân viên nhắm 44×44 px.
- **PHẢI** dùng phần tử ngữ nghĩa (`button`, `a`, `table`, `th scope`, `nav`, `main`); cấm `<div onClick>`.
- **PHẢI** `lang="vi"` trên `<html>`; ngày giờ, số dùng `Intl` với locale `vi-VN` và múi giờ `Asia/Ho_Chi_Minh`.

## 10. Danh sách cấm (chống giao diện "kiểu AI")

Những mẫu sau là dấu hiệu của giao diện sinh tự động theo mặc định, không phù hợp với ứng dụng nghiệp vụ. **PHẢI** không xuất hiện trong `frontend/src` (trừ file token và test):

| # | Cấm | Mẫu tìm trong code |
|---|---|---|
| 1 | Gradient trang trí, chữ gradient | `bg-gradient-`, `bg-linear-`, `bg-radial-`, `from-`, `via-`, `bg-clip-text`, `text-transparent`, `linear-gradient(` |
| 2 | Kính mờ | `backdrop-blur`, `backdrop-filter` |
| 3 | Bo góc lớn, bóng nặng | `rounded-(xl\|2xl\|3xl)`, `shadow-(lg\|xl\|2xl)`, `drop-shadow` |
| 4 | Màu thô ngoài token, `dark:` thủ công | `(bg\|text\|border\|ring\|fill\|stroke)-(slate\|gray\|zinc\|red\|green\|blue\|indigo\|violet\|purple\|…)-\d{2,3}`, `bg-white`, `bg-black`, `#[0-9a-fA-F]{3,8}` trong `.tsx`, `dark:` |
| 5 | Chuyển động thừa | `transition-all`, `animate-bounce`, `hover:scale-`, `framer-motion` |
| 6 | Emoji làm icon/trang trí | ký tự `\p{Extended_Pictographic}` trong chuỗi giao diện |
| 7 | Câu chữ marketing, rỗng nghĩa | "Chào mừng trở lại", "Bắt đầu ngay", "Khám phá", "Mạnh mẽ", "Liền mạch", "Welcome", "Get started", "Lorem" |
| 8 | Giá trị tùy ý | `-\[\d+px\]`, `-\[#` |
| 9 | Tương phản kém | `opacity-*` áp lên chữ, `text-muted-foreground/` (giảm opacity token chữ) |
| 10 | Thẻ lồng thẻ | `Card` bên trong `Card` (kiểm khi review) |

Kiểm khi review (không tự động): nhiều hơn một nút primary trong một vùng; sọc màu một cạnh trên thẻ không mang nghĩa trạng thái; căn giữa nội dung nghiệp vụ; cỡ chữ > 24 px; số liệu đứng một mình không có ngữ cảnh (đơn vị, so sánh, SLA); dữ liệu mẫu giả ("John Doe", "Acme").

## 11. Quy trình bắt buộc cho PR giao diện

1. **Token trước, màn hình sau.** PR đầu tiên của đợt làm lại giao diện chỉ gồm: file token hai chế độ, font, bộ chuyển chế độ, khung ứng dụng, `StatusBadge`/`PriorityBadge`, bốn khối trạng thái (§7.6). Các màn hình làm sau trên nền đó.
2. **Script kiểm tự động** `frontend/scripts/check-ui-rules` chạy trong `npm run lint` và CI, fail khi gặp mẫu cấm ở §10 (mỗi luật có test với một ví dụ vi phạm). Test tương phản: một test đọc token hai chế độ và khẳng định các cặp ở §3.2 đạt ngưỡng.
3. **Ảnh chụp hai chế độ.** Mỗi màn hình được chụp ở sáng và tối, ở các trạng thái: có dữ liệu, rỗng, đang tải, lỗi, chuỗi dài; cổng nhân viên chụp thêm ở bề rộng 375 px. Ảnh đính kèm PR hoặc báo cáo bàn giao.
4. **Kiểm truy cập tự động** bằng axe (qua `vitest-axe` hoặc Playwright + `@axe-core/playwright`) trên từng trang ở hai chế độ: 0 vi phạm mức serious/critical.
5. **Review riêng** bởi một agent ngữ cảnh mới theo checklist §10 và ảnh chụp, ngoài code review thường lệ.
6. Kiểm bằng tay bằng bàn phím: đi hết một luồng chính chỉ bằng Tab/Enter/Esc.

## 12. Nguồn tham khảo

- IBM Carbon — data table, forms, dialog, empty states, loading, notification, status indicator, color, themes, typography, spacing: https://carbondesignsystem.com
- Microsoft Fluent 2 — color, layout, typography, accessibility: https://fluent2.microsoft.design
- Atlassian Design System — color, elevation, spacing, lozenge, dynamic table: https://atlassian.design
- SAP Fiori — cozy/compact density, list report và object page (đọc qua trích dẫn tìm kiếm, chưa mở được trang gốc): https://www.sap.com/design-system/fiori-design-web/
- shadcn/ui — theming, dark mode, data table: https://ui.shadcn.com/docs/theming
- W3C WCAG 2.2 Understanding — 1.4.1, 1.4.3, 1.4.11, 2.4.11, 2.5.8, 2.3.3: https://www.w3.org/WAI/WCAG22/Understanding/
- MDN — `font-variant-numeric`, `prefers-color-scheme`: https://developer.mozilla.org
- Vercel Web Interface Guidelines: https://github.com/vercel-labs/web-interface-guidelines
- Anthropic `frontend-design` skill: https://github.com/anthropics/skills
- Nielsen Norman Group — dark mode, empty states: https://www.nngroup.com

## 13. Chưa kiểm chứng / còn mở

- Hiển thị dấu tiếng Việt và `tnum` của Inter/Be Vietnam Pro: chưa chụp thử.
- Tương phản mới tính bằng công thức WCAG, chưa đo bằng axe/Lighthouse trên trang thật.
- Các mẫu regex ở §10 chưa chạy trên code hiện tại; có thể phải tinh chỉnh để tránh báo nhầm (ví dụ `from-` trong chuỗi thường).
- Nội dung SAP Fiori mới đọc qua trích dẫn tìm kiếm.
