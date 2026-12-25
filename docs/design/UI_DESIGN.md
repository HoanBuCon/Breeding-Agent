# UI_DESIGN — Thiết kế giao diện web

> Phiên bản 1.9, 2026-12-25. Tên sản phẩm trên giao diện: **Agent 67**. Áp dụng cho mọi màn hình trong `frontend/`.
> **PHẢI** là điều kiện để PR giao diện được merge; **NÊN** là mặc định, lệch thì ghi lý do trong PR.
> Bản 1.9: nút Demo; ghi chú dưới ô nhập dùng `FootNote`, luôn căn giữa.
> Bản 1.8: chữ dài không làm tràn trang (mẫu bị cấm số 13); lời người yêu cầu trên trang ticket của IT đọc trong hộp thoại; một ô tìm cho cả cổng (ticket, hội thoại, phê duyệt, nhân sự, trang), mở bằng Ctrl+K.
> Bản 1.7 theo góp ý của chủ dự án: bỏ thanh trên, đưa tìm kiếm, chế độ màu và tài khoản vào thanh bên; menu ghim, đặt tên hội thoại; ô soạn cao hơn; nền hạt ở chat, tắt được.
>
> Bản 1.6 theo góp ý của chủ dự án: font Google Sans Flex, khung OTP màu trung tính, hạt kéo thành giọt nước, thanh bên thu gọn chỉ còn logo.
> Bản 1.5: ô tìm trên điện thoại là nút mở, hỏi trước khi rời trang còn chữ chưa gửi, cột cuối của bảng thẳng lề cả khi có thanh cuộn.
> Bản 1.4: ô gõ chữ không có viền focus, thông báo nổi có khối icon màu.
> Bản 1.3 theo góp ý vòng sau: bỏ vạch màu ở cạnh, ô nhập và nút phụ là mảng màu không viền, hạt tròn, ba cỡ màn hình.
> Bản 1.2 theo góp ý của chủ dự án sau khi xem bản 1.1: bỏ tông xám ám xanh, làm lại nút trong hàng, thanh cuộn, khung ứng dụng và trang chủ.

## 1. Hướng thiết kế

Công cụ làm việc hằng ngày của service desk, theo lối phần mềm quản trị doanh nghiệp: **các mặt phẳng liền nhau sát mép, phân vùng bằng đường kẻ và nền, không bằng thẻ**; giao diện vô sắc, một màu thương hiệu dùng rất ít. Thứ tự ưu tiên: đúng và rõ trạng thái, quét nhanh, hành động nằm cạnh thứ nó tác động, truy cập được (WCAG 2.2 AA ở cả hai chế độ).

Bản 0.1 bị bác vì tông xám ám xanh và xanh ngả tím, mọi khối là hộp bo góc. Bản 1.1 bị bác vì trắng cộng xám xanh mòng két, nút to chèn sát hàng, thanh cuộn mặc định, ô tìm lệch lề và trang chủ rối.

## 2. Màu

### 2.1 Quy tắc

- **PHẢI** nền, đường kẻ, chữ, nút chính, focus và mục đang chọn là vô sắc (R = G = B) ở cả hai chế độ. Có test (`tokens.test.ts`): mọi token trừ `brand`, `success`, `warning`, `destructive` phải vô sắc.
- **PHẢI** một màu thương hiệu **vàng nghệ** (`brand`), chỉ dùng ở: số đếm chờ duyệt, một phần hạt ở trang chủ. Không làm chữ trên nền sáng, không làm nền mảng lớn.
- **PHẢI** màu trạng thái chỉ còn `success`, `warning` (nâu hổ phách), `destructive`, chỉ ở icon hoặc chữ trạng thái và khối icon của thông báo nổi, không bao giờ là tín hiệu duy nhất; `info` là xám trung tính.
- **PHẢI** liên kết có màu chữ thường: trong câu thì gạch chân mảnh (lớp `link`), trong bảng và danh sách thì đậm vừa, gạch chân khi trỏ vào.
- **PHẢI** mọi màu qua token; chỉ `index.css` định nghĩa giá trị cho `.dark`. Không dùng `dark:`, mã hex hay màu thô Tailwind trong component.

### 2.2 Token

| Token | Sáng | Tối | Dùng cho |
|---|---|---|---|
| `background`, `card` | `#ffffff` | `#1c1c1c` | Nội dung, thanh trên |
| `chrome` | `#f7f7f7` | `#161616` | Thanh bên, cột danh sách, panel phải, đầu bảng |
| `muted`, `accent` | `#efefef` | `#2b2b2b` | Hover, tin của người dùng, khối AI tóm tắt |
| `secondary` / `secondary-hover` | `#e6e6e6` / `#d9d9d9` | `#353535` / `#424242` | Nền nút phụ và gợi ý |
| `field` / `field-hover` | `#efefef` / `#e8e8e8` | `#292929` / `#303030` | Nền ô nhập, ô chọn, ô soạn; trên panel xám ở chế độ sáng dùng `field-on-chrome` trắng (lớp `chrome-panel`) |
| `field-focus` | `#e8e8e8` | `#323232` | Ô gõ chữ đang được chọn; trên panel xám dùng `field-focus-on-chrome` (sáng: giữ trắng) |
| `popover`, `surface-raised` | `#ffffff` | `#272727` | Lớp nổi |
| `selected` | `#e8e8e8` | `#333333` | Mục đang chọn |
| `foreground` | `#171717` | `#ececec` | Chữ chính |
| `secondary-foreground` / `muted-foreground` | `#404040` / `#5c5c5c` | `#c8c8c8` / `#a6a6a6` | Chữ phụ, nhãn |
| `border` | `#e2e2e2` | `#343434` | Đường chia |
| `border-strong`, `input` | `#858585` | `#7f7f7f` | Viền ô đánh dấu; viền ô nhập khi người dùng chọn tăng tương phản |
| `primary` / `primary-hover` | `#1f1f1f` / `#3d3d3d` | `#ececec` / `#ffffff` | Nút chính |
| `ring` | `#171717` | `#ececec` | Viền focus của nút, liên kết, ô chọn, ô đánh dấu |
| `brand` / `brand-foreground` | `#f5b700` / `#171717` | `#f2b824` / `#171717` | Thương hiệu (§2.1) |
| `success` / `warning` / `destructive` / `info` | `#1e6b37` / `#7d4a0b` / `#b3261e` / `#404040` | `#72c98e` / `#d4a373` / `#ff938a` / `#c8c8c8` | Ngữ nghĩa; mỗi màu có nền `-subtle` |
| `scrollbar-thumb` / `-hover` | `#bdbdbd` / `#858585` | `#4d4d4d` / `#7f7f7f` | Thanh cuộn |

Tương phản được test tự động theo công thức WCAG: chữ ≥ 4,5:1, viền ô đánh dấu và focus ≥ 3:1.

**PHẢI** ô nhập, ô chọn, ô tìm và nút phụ là mảng màu không viền. Vì mảng xám nhạt không đạt 3:1 so với nền, mỗi ô phải có nhãn, chữ gợi ý hoặc icon nhìn thấy được; khi hệ thống bật tăng tương phản (`prefers-contrast: more`) ô có viền `input`. Viền mảnh chỉ còn ở lớp nổi (dialog, menu, toast), đường chia và ô đánh dấu.

**PHẢI** ô gõ chữ (input, textarea, ô soạn chat) khi focus **không có viền**: chỉ có con trỏ nháy và nền đậm hơn một nấc. Lý do: trình duyệt coi mọi cú bấm vào ô gõ chữ là `:focus-visible`, nên viền sẽ hiện suốt lúc gõ. Nền đậm hơn không đạt 3:1, dấu hiệu chính là con trỏ nháy; viền 2 px trở lại khi hệ thống bật tăng tương phản hoặc `forced-colors`. Các điều khiển khác giữ viền 2 px, chỉ hiện khi đi bằng bàn phím.

**Thông báo nổi:** khối nền `success` kín chiều cao bên trái, rộng 40 px, chứa icon dấu kiểm. Chỉ dùng để báo việc đã làm xong; lỗi hiện cạnh chỗ gây lỗi. Không dùng vạch màu mảnh ở cạnh.

### 2.3 Chế độ sáng / tối

**PHẢI** có ba lựa chọn *Sáng*, *Tối*, *Theo hệ thống* (mặc định), lưu ở `localStorage`, áp class `.dark` trước khi React render, đặt `color-scheme` và `theme-color`. Chế độ tối là xám than, không đen tuyệt đối.

## 3. Chữ

- Font **Google Sans Flex** tự host (`@fontsource-variable/google-sans-flex`, OFL-1.1, có subset tiếng Việt), trục `ROND` 40 cho đầu nét mềm, dự phòng `system-ui`, `Segoe UI`.
- Thang chữ: 12 (chú thích), 13 (`text-cell`: ô bảng, thuộc tính, dòng meta), 14 (nội dung), 16, 18 (tiêu đề trang và bản ghi). Cỡ 24 đến 30 chỉ cho câu hỏi ở trang chủ. Đậm 400, 500, 600.
- **PHẢI** viết hoa kiểu câu; không viết hoa cả chữ, không giãn chữ, không nhãn nhỏ đứng trên tiêu đề. `tabular-nums` cho mã, số, ngày giờ.

## 4. Kích thước, khoảng cách, bo góc

Một mật độ cho mọi trang. **PHẢI** chỉ dùng các số trong bảng.

| Thứ | Số (px) | Ghi chú |
|---|---|---|
| Chiều cao control (nút, input, select) | 32 (`--control-height`) | Carbon `md` 40, `sm` 32; chọn 32 vì phần mềm làm việc dày thông tin |
| Control nhỏ (phân trang, gợi ý, bộ lọc) | 28 (`--control-height-sm`) | Trên mức tối thiểu 24 của WCAG 2.2 |
| Hành động trong hàng (`size="row"`) | 24 | Hàng 36 còn 6 trên dưới |
| Đệm ngang nút / nút nhỏ / nút trong hàng | 12 / 8 / 8 với lề âm 8 | Lề âm để chữ thẳng cột |
| Đệm ngang input, select | 8 | Select chừa 32 bên phải cho mũi tên |
| Bo góc nút, ô nhập, khối | 6 (`rounded-md`) | |
| Bo góc nhãn nhỏ | 4 (`rounded-sm`) | |
| Bo góc hộp thoại và hai ô soạn | 12 (`rounded-lg`, chỉ `dialog.tsx`, `AskBox.tsx`, `MessageForm.tsx`) | |
| Tròn hẳn | `rounded-full` | Nút gửi và gợi ý ở trang chủ |
| Hàng bảng / đầu bảng | 36 / 32 | |
| Lề trang `--page-gutter` | 16; 24 từ 1024 | Thanh trên, tiêu đề, bộ lọc, ô đầu và cuối của bảng, phân trang, bản ghi |
| Đệm ngang ô bảng | 12; ô đầu và cuối bằng lề trang | |
| Hàng menu | 32 | |
| Khoảng cách (đệm, lề, gap) | 2, 4, 8, 12, 16, 24, 32 | Tập con của thang Atlassian và Carbon |
| Thanh cuộn (bề rộng rãnh) | `sm` 8, `md` 12, `lg` 16; con trượt bằng một nửa | |
| Icon trong nút | 16, nét 1,75 (mọi icon lucide) | Nút chỉ có icon phải có tooltip và `aria-label` |
| Vùng bấm khi `pointer: coarse` | 44 | Chỉ trên thiết bị cảm ứng |

Nguồn: [Carbon button](https://carbondesignsystem.com/components/button/style/), [Carbon data table](https://carbondesignsystem.com/components/data-table/style/), [Fluent 2 shapes](https://fluent2.microsoft.design/shapes), [Atlassian spacing](https://atlassian.design/foundations/spacing), [Atlassian radius](https://atlassian.design/foundations/radius).

- `<select>` là thẻ gốc (giữ bàn phím), tắt giao diện mặc định (`select-field`) và đặt mũi tên lucide.
- Ngoại lệ có chủ đích: thanh đáy điện thoại cao 56; cột đọc của chat căn giữa bằng đệm tính theo bề rộng.
- `check-ui-rules.mjs` chặn khoảng cách ngoài thang và bo góc ngoài bảng. Số tính toán trên trang thật được đo bằng script riêng ngoài repo.
- Bóng chỉ cho lớp nổi tạm thời và ô soạn ở trang chủ.

### 4.1 Khung ứng dụng

```
+---------------+-----------------------------------------------+
| 67 tên   Q  ‹ |  nội dung, sát mép trên, lề --page-gutter     |
|               |                                               |
| điều hướng    |                                               |
| 224px         |                                               |
|               |                                               |
| (HT) tên      |                                               |
|      vai trò  |                                               |
+---------------+-----------------------------------------------+
```

- **PHẢI** thanh bên cao hết màn hình; đầu thanh là logo, "Agent 67", nút tìm kiếm và nút thu gọn (thu gọn chỉ còn logo; trỏ chuột vào thanh hoặc focus bằng bàn phím thì logo đổi thành nút mở, màn hình cảm ứng chạm vào logo để mở). Chân thanh là tài khoản: chữ cái đầu, tên, vai trò; bấm mở menu quyền, mật khẩu, đăng xuất và menu con **Giao diện** (chế độ màu, hiệu ứng hạt). Khách thấy **Đăng nhập** và nút chế độ màu. Ở chế độ demo, ngay trên tài khoản có nút **Demo** (menu: danh sách điện thoại, tài liệu nội bộ, cây phân quyền); điện thoại và trang đăng nhập có nút này ở thanh trên. Ba trang dùng đúng mẫu danh sách (§5.1) và bản ghi (§5.2).
- **PHẢI** khi có thanh bên thì không có thanh trên (`--header-height` bằng 0). Chỉ điện thoại và trang đăng nhập có thanh trên cao 44 px. Trái của tiêu đề trang và của chữ cột đầu cùng một lề. Không trang nào có lề riêng.
- **PHẢI** không có dải ngang nào trên nội dung, trừ banner mất kết nối. Nút tìm (hoặc Ctrl+K) mở hộp thoại: kết quả hiện khi gõ, chia nhóm, mỗi nhóm tối đa 5, chỉ có nhóm người đó được dùng; mũi tên để chọn, Enter để mở; chưa gõ thì liệt kê các trang và không mục nào sáng sẵn, đã gõ thì mục đầu sáng vì Enter mở nó. Với nhân viên IT, mục đầu là lọc hàng đợi theo từ khóa. Ở hàng đợi, từ khóa đang áp dụng hiện thành nhãn bỏ được trong bộ lọc. Không có nhãn "Demo".
- **PHẢI** dấu và tên "Agent 67" về trang chủ. Dấu là ảnh động `frontend/src/assets/agent-67.gif` (`BrandMark`, favicon cùng file; chủ dự án chọn 2026-12-25), 32 px; ai bật giảm chuyển động thì thấy ảnh tĩnh. Tiêu đề tab theo trang: "Hàng đợi · Agent 67" (`lib/pageTitle.ts`), không chứa chữ người dùng gõ.
- Điều hướng: **Trang chủ**, rồi các nhóm *Việc của tôi* (Chat, Ticket, Phê duyệt), *Hỗ trợ IT* (Hàng đợi), *Quản trị* (Nhân sự, Nhật ký kiểm toán, Tài khoản bị khóa, Trace hội thoại). Tên nhóm chỉ hiện khi có từ hai nhóm. Mục đang mở có nền `selected` và chữ đậm vừa, không có vạch màu ở cạnh.
- **Ba cỡ màn hình** (mốc `md`, `lg`, `xl` của Tailwind, `lib/useMediaQuery.ts`): điện thoại dưới 768, tablet 768 đến 1023, desktop từ 1024.
- Tablet: thanh bên chỉ còn icon; mở ra thì tự thu lại khi sang trang khác, không ghi vào lựa chọn đã lưu của desktop. Màn cảm ứng: thanh icon rộng 64, vùng chạm của nút, ô nhập và mục menu ít nhất 44 (trừ kính lúp trong ô tìm rộng 28 và liên kết breadcrumb cao 24, vẫn đạt mức 24 của WCAG 2.5.8).
- Dưới 768 px: thanh đáy bốn mục và **Thêm**; dấu "67" nằm ở thanh trên. Nút tìm ở thanh trên mở cùng hộp thoại như trên máy tính.
- Không có thanh breadcrumb riêng. Breadcrumb là dòng đầu của tiêu đề bản ghi và cũng là đường quay lại (giữ bộ lọc của danh sách).

## 5. Mẫu trang

### 5.1 Danh sách (`PageShell`, `PageHeader`, `FilterPanel`, `Pager`)

Thứ tự cố định ở mọi trang: tiêu đề và hành động của trang (hành động ở góc phải), mô tả ngắn nếu cần, bộ lọc một hàng, bảng sát hai mép, phân trang dính đáy. Mép trái của tiêu đề, bộ lọc và chữ cột đầu thẳng nhau ở lề trang.

- **PHẢI** đầu bảng dính, sắp xếp có `aria-sort`, chữ trái, số và ngày phải, tiêu đề dài cắt kèm tooltip, một liên kết mỗi hàng; bấm đúp vào hàng cũng mở liên kết đó. Trạng thái và ưu tiên cùng đường chữ với ô khác.
- **PHẢI** hành động trên một hàng là chữ không viền (`size="row"`), nằm trong một dòng, tối đa hai; từ ba gom vào menu ⋯. Hành động phá hủy chỉ đỏ khi trỏ vào hoặc focus.
- Bộ lọc nhiều trường (nhật ký) hiện các trường hay dùng, phần còn lại sau **Thêm bộ lọc**.
- Bảng thành danh sách (`RowList`) khi không đủ chỗ: hàng đợi, phê duyệt, nhân sự dưới 1280 px; trace dưới 1024 px. Nhật ký dưới 1280 px bỏ cột Kênh và Quy tắc (có trong dòng mở rộng), dưới 768 px còn bốn cột.
- Dưới 768 px: bộ lọc sau nút **Bộ lọc (n)**.
- **PHẢI** không cuộn ngang trang hay bảng từ 320 px trở lên (WCAG 1.4.10).

### 5.2 Bản ghi (`RecordHeader`, `RecordLayout`)

```
| Hàng đợi / INC-000002                                          |
| Tiêu đề                                       [hành động tiếp] |
| trạng thái  ưu tiên  hạn SLA  người yêu cầu  người xử lý       |
+---------------------------------------------+------------------+
| nội dung công việc (đọc để quyết định)      | thao tác         |
| lời nguyên văn, mô tả, AI tóm tắt           | thuộc tính       |
| lịch sử, ghi chú                            | thao tác hiếm    |
+---------------------------------------------+------------------+
```

- **PHẢI** ở 1366×768, hành động chính và thông tin ra quyết định nằm trong màn hình đầu.
- Panel phải 352 px, nền `chrome`, các mục ngăn bằng đường kẻ: bước tiếp theo (phân loại hoặc đổi trạng thái), người xử lý, thuộc tính, rồi thao tác hiếm gập lại (`details`: chuyển nhóm, đánh dấu trùng). Phê duyệt: quyết định ở đầu panel.
- Ghi chú nội bộ là một dòng gọn ngay dưới lịch sử mà nó ghi vào, không chen giữa mô tả và lịch sử.
- Tóm tắt do Agent 67 viết trong lịch sử phải ghi "Tóm tắt do AI tạo, chưa kiểm chứng".
- Dưới 1024 px: một cột, thứ tự nội dung, panel, lịch sử. Trang phê duyệt có nút **Đến phần quyết định** ở tiêu đề.

### 5.3 Chat

Ba vùng liền nhau: điều hướng, danh sách hội thoại (nền `chrome`, hàng bo góc, không đường kẻ), bản ghi hội thoại có dòng tiêu đề (tên hoặc câu mở đầu, và giờ bắt đầu; cao bằng đầu danh sách, 44 px) với cột đọc tối đa 736 px ở giữa. Tin của người dùng là khối xám bên phải; tin của trợ lý là văn bản không khung, có tên "Agent 67"; sự kiện hệ thống là một dòng có icon. Ô soạn là một khung gồm vùng nhập và hàng nút bên dưới ("Gặp kỹ thuật viên" trái, "Gửi" phải), câu nhắc không gửi mật khẩu luôn hiện. Khách có thêm một dòng cố định mời đăng nhập rồi mở hội thoại mới để tra thêm tài liệu nội bộ; dòng này không đổi theo nội dung hội thoại. Giữ: `role="log"`, chỉ tự cuộn khi đang ở cuối, nhãn bước cụ thể khi chờ, ô OTP tách khỏi ô chat, cùng tông nền với ô soạn, ô nhập là màu nền trang.

- Mục đang trỏ trong menu chỉ đổi nền, không có viền (trừ chế độ tăng tương phản).
- Menu của hội thoại (nút ⋯ trên hàng, hoặc tên ở đầu bản ghi): **Ghim**, **Đặt lại tên**. Hội thoại ghim đứng đầu danh sách, có icon. Không có xóa, chia sẻ, sao chép liên kết: hội thoại là hồ sơ của ticket và chỉ chủ nhân mở được.
- **Gặp kỹ thuật viên** hỏi lại một lần trước khi tạo ticket.
- Ô soạn cao theo nội dung, tối đa 224 px (khoảng mười dòng) rồi cuộn; trang chủ dùng chung.
- Nền hạt như trang chủ, rất nhạt sau cột đọc.

- **PHẢI** mọi ghi chú ngay dưới ô soạn hoặc nút gửi dùng `FootNote` (chữ nhỏ, căn giữa); không tự căn lề ở từng trang.

### 5.4 Form ngắn

Một cột, nhãn hiển thị phía trên, lỗi ngay dưới trường và focus vào trường lỗi, đánh dấu "(tùy chọn)". Nút gửi chỉ vô hiệu khi đang gửi. Hành động không hoàn tác phải xác nhận bằng dialog nêu đúng hành động và hậu quả. Còn chữ chưa gửi mà chuyển trang thì hỏi trước, nút mặc định là **Ở lại** (`useUnsavedWarning`, `UnsavedChangesGuard`); phiên đã hết hoặc đã đăng xuất thì không hỏi.

### 5.5 Trang chủ (`/`)

Trang mặc định sau khi vào và đăng nhập (nếu trước đó đang mở trang khác thì quay lại trang đó). Giữa màn hình, từ trên xuống:

- Câu hỏi, ô soạn rộng tối đa 720 px bo 12, nút gửi tròn chỉ có icon mũi tên, giống ô soạn ở trang chat (tên truy cập "Gửi cho trợ lý"), câu lưu ý quyền riêng tư chữ nhỏ, hàng gợi ý.
- Một dòng việc của người đó, mỗi phần là một liên kết: "N yêu cầu chờ duyệt", "N ticket chờ IT xử lý" (chỉ IT, đếm ticket IT đang phải xử lý), "N ticket đang mở" (tính trong 50 ticket cập nhật gần nhất). Phần bằng 0 không hiện.
- Gửi thì tạo hội thoại và chuyển câu chữ qua state của router (không qua URL), chat gửi đúng một lần rồi xóa state. Gợi ý chỉ điền vào ô.
- Khách: ô soạn vẫn dùng được, có liên kết đăng nhập, không gọi API cần phiên.
- Nền (`ParticleField`, dùng chung với chat; bật tắt bằng **Hiệu ứng hạt** trong menu chế độ màu, mặc định bật, lưu trên trình duyệt): canvas 2D, vài trăm chấm tròn trong không gian 3D chiếu phối cảnh; hạt gần con trỏ bị hút về và dừng thành vành quanh nó, càng bị giữ chặt càng kéo thành giọt nước, đầu nhọn hướng về con trỏ (đuôi dài tối đa 2,4 lần bề rộng hạt), về chỗ cũ và tròn lại khi chuột rời; bấm vào nền có xung đẩy. Màu đọc từ token, nhạt đi sau tiêu đề và ô soạn. `aria-hidden`, không nhận sự kiện trỏ, dừng khi tab ẩn, `prefers-reduced-motion` vẽ một khung tĩnh.

## 6. Trạng thái, ưu tiên, nút

- **Trạng thái:** icon riêng từng trạng thái, tô màu ngữ nghĩa, chữ màu thường, **không nền**. **Ưu tiên:** icon và mã; chỉ P1 in đậm màu `destructive`. **Quá hạn:** icon, chữ, màu `destructive`. Bảng phải yên, chỉ điều bất thường nổi lên. Nhãn có nền (`Badge`) chỉ cho ngoại lệ (nội bộ, ưu tiên chưa xác nhận).
- Mỗi trang tối đa **một** nút `primary`: bước tiếp theo ở tiêu đề; khi không còn (ticket đang xử lý) thì là nút cập nhật trạng thái ở panel. Phá hủy đứng cạnh hành động chính dùng `destructive-soft`; nút xác nhận trong dialog dùng `destructive`.
- Biến thể nút: `primary`, `secondary`, `ghost`, `destructive`, `destructive-soft`; trong hàng dùng `ghost` hoặc `destructive` với `size="row"`.
- Nhãn nút là động từ và đối tượng; nhãn rút gọn thì tên truy cập vẫn đầy đủ.

## 7. Yêu cầu chung

- **Bốn trạng thái** tải, rỗng, lỗi, không có quyền cho mọi màn lấy dữ liệu; phân biệt rỗng với không khớp bộ lọc. Không đặt trong hộp, không minh họa.
- **Truy cập:** WCAG 2.2 AA, dùng được hoàn toàn bằng bàn phím, focus thấy được (§2.2), phần tử ngữ nghĩa, header dính không che phần tử đang focus, `lang="vi"`, ngày giờ `vi-VN` múi `Asia/Ho_Chi_Minh`.
- **Chữ:** tiếng Việt đủ dấu, ngắn, cụ thể.
- **Chuyển động:** chỉ `opacity`/`transform`, 100–200 ms, tôn trọng `prefers-reduced-motion`. Ngoại lệ duy nhất là nền hạt ở trang chủ và chat (§5.5).
- **An toàn:** giữ lời nguyên văn, nhãn "AI tóm tắt, chưa kiểm chứng", mức xác minh, câu nhắc mật khẩu.

## 8. Mẫu bị cấm

Script `scripts/check-ui-rules.mjs` chặn mục 1 đến 12, cùng khoảng cách và bo góc ngoài bảng §4, trong `npm run lint`:

1. Gradient. 2. Kính mờ. 3. Bo góc từ `rounded-xl`, bóng từ `shadow-lg`. 4. Màu ngoài token, mã hex, `dark:`. 5. `transition-all`, `animate-bounce`, `hover:scale-`, thư viện animation. 6. Emoji. 7. Câu chữ quảng cáo. 8. Giá trị tùy ý. 9. Làm mờ chữ bằng opacity. 10. Viết hoa cả chữ, giãn chữ. 11. `overflow-auto`/`scroll` ngoài `ui/scroll-area.tsx` (mọi vùng cuộn dùng `ScrollArea`). 12. Vạch màu ở một cạnh của nút, mục menu hay khối chữ. 13. `break-words`, `break-all`, `wrap-*` trong component: `body` đã đặt `overflow-wrap: anywhere` cho mọi chữ, đặt lại chỉ làm yếu đi. Nhãn đứng cạnh giá trị dài thì `shrink-0`; tên trong bảng dùng `TruncatedText` có `max-w-*`; hộp thoại đã tự giới hạn chiều cao và cuộn.

Kiểm khi review:

- Xám ám màu; thêm màu nhấn thứ hai.
- Nút có viền trong hàng bảng.
- Hộp viền bo góc bọc từng nhóm nội dung; hộp xám trong hộp trắng; chồng thẻ cho dòng sự kiện.
- Dải banner thường trực; nhiều tầng điều hướng trước nội dung; breadcrumb trùng nút quay lại.
- Badge nền màu trên mọi hàng.
- Nội dung chỉ dùng nửa trái trong khi thao tác rơi xuống dưới màn hình đầu.
- Hai nút viền xếp chồng trong một ô bảng; nút lớn đặc chạy hết chiều ngang; phân trang tách rời bảng.
- Lưới thẻ KPI, hero kiểu quảng cáo, lời chào.

## 9. Kiểm chứng cho PR giao diện

`npm run typecheck`, `npm run lint`, test; ảnh chụp 1366×768 sáng và tối, 375 px; đi một luồng chính bằng bàn phím.

## 10. Nguồn tham khảo (khảo sát 2026-12-22)

Đọc được trang gốc:

- IBM Carbon, [status indicator](https://carbondesignsystem.com/patterns/status-indicator-pattern/): dùng ít nhất hai đến ba trong hình, màu, chữ; không gắn chỉ báo cho thông tin không cần xử lý. Áp ở §6.
- IBM Carbon, [data table](https://carbondesignsystem.com/components/data-table/usage/): thanh công cụ trên bảng, phân trang liền đáy bảng, chiều cao đi theo cỡ hàng. Áp ở §4, §5.1.
- Microsoft Fluent 2, [color](https://fluent2.microsoft.design/color): trung tính làm nền tảng, màu thương hiệu không phủ mặt phẳng lớn, màu ngữ nghĩa không trang trí. Áp ở §2.
- Atlassian, [color](https://atlassian.design/foundations/color): trung tính cho phần lớn bề mặt và nút phụ; trạng thái chọn cần thêm dấu hiệu ngoài màu.
- Zendesk, [giao diện agent bản cũ](https://support.zendesk.com/hc/en-us/articles/4408883355546): thuộc tính ticket ở cột riêng cạnh hội thoại.

Chỉ đọc qua kết quả tìm kiếm (trang gốc trả 403/404 hoặc chưa mở), dùng làm gợi ý:

- ServiceNow Horizon: [trang bản ghi](https://horizon.servicenow.com/workspace/page-templates/record) gồm tiêu đề bản ghi có hành động, tab, form, dòng hoạt động, panel bên.
- SAP Fiori: [object page](https://www.sap.com/design-system/fiori-design-web/v1-136/page-types/floorplans/object-page) đặt thông tin chính ở tiêu đề, một hành động chính; hành động kết thúc ở thanh chân trang. Dự án này đặt quyết định ở panel đầu trang để thấy ngay ở 1366×768.
- Zendesk Agent Workspace: thuộc tính trái, hội thoại giữa, ngữ cảnh phải.
- Atlassian lozenge, Freshservice, Salesforce Lightning, Oracle Redwood: không thu được chi tiết đủ chắc để dẫn.

Phần không ghi nguồn là quyết định của dự án.

## 11. Chưa kiểm chứng và hạn chế

Chưa chạy axe trên trang thật (test axe trong jsdom bỏ luật tương phản); chưa thử trình đọc màn hình; chưa thử thiết bị cảm ứng thật; nền ô nhập không đạt 3:1 so với nền trang (WCAG 1.4.11 còn được hiểu khác nhau về ô không viền; cách bù ở §2.2). Danh sách xổ xuống của ô chọn chỉ có dáng riêng ở trình duyệt hỗ trợ `appearance: base-select` và dùng chuột; nơi khác là danh sách của hệ thống. Thanh cuộn mới chỉ xem trên Edge; nhánh dành cho trình duyệt không có `::-webkit-scrollbar` chưa thử.
