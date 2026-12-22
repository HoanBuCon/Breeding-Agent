# UI_DESIGN — Thiết kế giao diện web

> Phiên bản 1.1, 2026-12-22. Thay toàn bộ bản 0.1. Tên sản phẩm trên giao diện: **Agent 67**. Áp dụng cho mọi màn hình trong `frontend/`.
> **PHẢI** là điều kiện để PR giao diện được merge; **NÊN** là mặc định, lệch thì ghi lý do trong PR.
> Bản 1.1 (góp ý của chủ dự án sau bốn màn hình mẫu) đã áp cho toàn bộ màn hình và thêm trang chủ.

## 1. Hướng thiết kế

Công cụ làm việc hằng ngày của service desk, theo lối phần mềm quản trị doanh nghiệp: **các mặt phẳng liền nhau sát mép, phân vùng bằng đường kẻ và nền, không bằng thẻ**; thanh khung tối; nội dung trắng; một màu nhấn dùng rất ít. Thứ tự ưu tiên: đúng và rõ trạng thái, quét nhanh, hành động nằm cạnh thứ nó tác động, truy cập được (WCAG 2.2 AA ở cả hai chế độ).

Bản 0.1 bị bác vì tông xám ám xanh và xanh ngả tím, mọi khối là hộp bo góc xếp dọc, thao tác rơi xuống dưới màn hình đầu, badge nền màu làm bảng loang lổ.

## 2. Màu

### 2.1 Quy tắc

- **PHẢI** xám trung tính thật (R = G = B) cho nền, đường kẻ, chữ ở cả hai chế độ. Có test (`tokens.test.ts`).
- **PHẢI** chỉ một màu nhấn **xanh mòng két đậm** (`primary`), dùng cho: hành động chính, liên kết, focus, mục đang chọn (bản rất nhạt), số đếm chờ duyệt. Không tô vùng lớn (ngoại lệ duy nhất: mảng `brand` ở trang chủ). Lý do: khác rõ với xanh dương, chàm, tím đã bị bác; tách được khỏi xanh lá "thành công" (khác sắc, và trạng thái luôn kèm chữ); đạt 4,5:1 làm chữ liên kết. Fluent 2 cũng khuyên không dùng màu thương hiệu trên mặt phẳng lớn (§10).
- **PHẢI** màu ngữ nghĩa chỉ để báo ý nghĩa, không trang trí; không bao giờ là tín hiệu duy nhất.
- **PHẢI** mọi màu qua token; chỉ `index.css` định nghĩa giá trị cho `.dark`. Không dùng `dark:`, mã hex hay màu thô Tailwind trong component.

### 2.2 Token

| Token | Sáng | Tối | Dùng cho |
|---|---|---|---|
| `background`, `card` | `#ffffff` | `#181818` | Nội dung |
| `chrome` | `#f5f5f5` | `#202020` | Điều hướng, cột danh sách, panel phải, đầu bảng |
| `muted`, `accent`, `secondary` | `#ededed` | `#2a2a2a` | Hover, tin của người dùng, khối AI tóm tắt |
| `popover`, `surface-raised` | `#ffffff` | `#262626` | Lớp nổi |
| `shell` / `shell-hover` | `#242424` / `#3a3a3a` | `#101010` / `#2b2b2b` | Thanh trên cùng (tối ở cả hai chế độ) |
| `shell-foreground` / `shell-muted` | `#f2f2f2` / `#b8b8b8` | `#ededed` / `#ababab` | Chữ trên thanh trên |
| `foreground` | `#1c1c1c` | `#e8e8e8` | Chữ chính |
| `secondary-foreground` / `muted-foreground` | `#454545` / `#5f5f5f` | `#c4c4c4` / `#a3a3a3` | Chữ phụ, nhãn |
| `border` | `#dcdcdc` | `#333333` | Đường chia |
| `border-strong`, `input` | `#848484` | `#7c7c7c` | Viền bắt buộc thấy được (input) |
| `primary`, `ring` | `#0b6e69` | `#62c4bb` | Màu nhấn |
| `brand` / `brand-foreground` / `brand-muted` | `#0a4a46` / `#ffffff` / `#bcdcd8` | `#12302d` / `#ededed` / `#a9c9c5` | Chỉ mảng nền của trang chủ và dấu "67" (§5.5) |
| `selected` | `#e0eeed` | `#1b302e` | Mục đang chọn |
| `success` / `warning` / `destructive` / `info` | `#1e6b37` / `#7a4f00` / `#b3261e` / `#1d5c73` | `#72c98e` / `#e0ae4c` / `#ff938a` / `#80bdd6` | Ngữ nghĩa; mỗi màu có nền `-subtle` |

Tương phản được test tự động theo công thức WCAG: chữ ≥ 4,5:1, viền input và focus ≥ 3:1. `border` là trang trí, không được làm ranh giới duy nhất của ô nhập.

### 2.3 Chế độ sáng / tối

**PHẢI** có ba lựa chọn *Sáng*, *Tối*, *Theo hệ thống* (mặc định), lưu ở `localStorage`, áp class `.dark` trước khi React render, đặt `color-scheme` và `theme-color`. Chế độ tối là xám than, không đen tuyệt đối.

## 3. Chữ

- Font **Inter** tự host (`@fontsource-variable/inter`, có subset tiếng Việt), dự phòng `system-ui`, `Segoe UI`.
- Thang chữ: 12 (chú thích), 13 (`text-cell`: ô bảng, thuộc tính, dòng meta), 14 (nội dung), 16, 18 (tiêu đề trang và bản ghi). Cỡ 24 đến 30 chỉ cho câu hỏi ở trang chủ. Đậm 400, 500, 600.
- **PHẢI** viết hoa kiểu câu; không viết hoa cả chữ, không giãn chữ, không nhãn nhỏ đứng trên tiêu đề. `tabular-nums` cho mã, số, ngày giờ.

## 4. Kích thước, khoảng cách, bo góc

Một mật độ cho mọi trang (bỏ hai mức theo cổng). **PHẢI** chỉ dùng các số trong bảng.

| Thứ | Số (px) | Đối chiếu nguồn và lý do lệch |
|---|---|---|
| Chiều cao control (nút, input, select) | 32 (`--control-height`) | Carbon `md` 40, `sm` 32. Chọn 32 vì phần mềm làm việc dày thông tin |
| Control nhỏ (trong bảng, phân trang, gợi ý) | 28 (`--control-height-sm`) | Lệch: nằm giữa Carbon `xs` 24 và `sm` 32; dễ bấm hơn mức tối thiểu 24 của WCAG 2.2 |
| Đệm ngang nút / nút nhỏ | 12 / 8 | Carbon đệm 16; Atlassian dành 12 đến 24 cho đệm nút. Lấy mức thấp để bớt phình |
| Đệm ngang input, select | 8 | Atlassian: 0 đến 8 cho đệm input. Select chừa 32 bên phải cho mũi tên đặt cách mép 8 |
| Bo góc control và khối | 4 (`rounded-md`) | Fluent 2 mặc định 4 cho nút, dropdown; Atlassian 6 |
| Bo góc nhãn nhỏ | 2 (`rounded-sm`) | Atlassian xsmall 2 |
| Bo góc hộp thoại | 6 (`rounded-lg`, chỉ `dialog.tsx`) | Thấp hơn Fluent 8 và Atlassian 12, theo góp ý "bo ít" |
| Hàng bảng / đầu bảng | 36 / 32 | Carbon có 24, 32, 40, 48; 36 giữ được control 28 trong hàng |
| Đệm ngang ô bảng | 8 hoặc 12; ô đầu và cuối 16 | Carbon khoảng cách cột tối thiểu 16 (tổng hai ô 16 trở lên) |
| Hàng menu | 32 | |
| Khoảng cách (đệm, lề, gap) | 2, 4, 8, 12, 16, 24, 32 | Tập con của thang Atlassian và Carbon |
| Vùng bấm khi `pointer: coarse` | 44 | Chỉ trên thiết bị cảm ứng |

Nguồn: [Carbon button](https://carbondesignsystem.com/components/button/style/), [Carbon data table](https://carbondesignsystem.com/components/data-table/style/), [Fluent 2 shapes](https://fluent2.microsoft.design/shapes), [Atlassian spacing](https://atlassian.design/foundations/spacing), [Atlassian radius](https://atlassian.design/foundations/radius). Trang cách dùng nút của Fluent 2 không nêu kích thước.

- `<select>` là thẻ gốc (giữ bàn phím), tắt giao diện mặc định (`select-field`) và đặt mũi tên lucide.
- Ngoại lệ có chủ đích: thanh đáy điện thoại cao 56; cột đọc của chat căn giữa bằng đệm tính theo bề rộng; lề 160 của ghi chú lịch sử đã thay bằng lưới hai cột.
- `check-ui-rules.mjs` chặn khoảng cách ngoài thang và bo góc ngoài bảng. Số tính toán trên trang thật được đo bằng script riêng ngoài repo.
- Bóng chỉ cho lớp nổi tạm thời.

### 4.1 Khung ứng dụng

```
+--------------------------------------------------------------+
| thanh khung tối 44px: thu gọn, dấu "67" + Agent 67, tìm ticket, giao diện, tài khoản
+--------+-----------------------------------------------------+
| điều   |  nội dung trắng, sát mép                            |
| hướng  |                                                     |
| 192px  |                                                     |
+--------+-----------------------------------------------------+
```

- **PHẢI** không có dải ngang nào giữa thanh khung và nội dung, trừ banner mất kết nối. Không có nhãn "Demo".
- **PHẢI** dấu và tên "Agent 67" về trang chủ. Dấu là chữ "67" trong ô vuông (`BrandMark`, favicon cùng hình), không vẽ logo khác. Tiêu đề tab theo trang: "Hàng đợi · Agent 67" (`lib/pageTitle.ts`), không chứa chữ người dùng gõ.
- Điều hướng: **Trang chủ**, rồi các nhóm *Việc của tôi* (Chat, Ticket của tôi, Phê duyệt), *Hỗ trợ IT* (Hàng đợi), *Quản trị* (Nhân sự, Nhật ký kiểm toán, Tài khoản bị giữ, Trace hội thoại). Tên nhóm chỉ hiện khi có từ hai nhóm.
- Dưới 768 px: thanh đáy bốn mục và **Thêm**. Nhân viên IT có Hàng đợi trên thanh, "Ticket của tôi" vào Thêm.
- Không có thanh breadcrumb riêng. Breadcrumb là dòng đầu của tiêu đề bản ghi và cũng là đường quay lại (giữ bộ lọc của danh sách); không thêm nút "Về danh sách".

## 5. Mẫu trang

### 5.1 Danh sách (`PageShell`, `PageHeader`, `FilterPanel`, `Pager`)

Thứ tự cố định ở mọi trang: tiêu đề và hành động của trang (hành động ở góc phải), mô tả ngắn nếu cần, bộ lọc một hàng, bảng sát hai mép, phân trang dính đáy. Mép trái của tiêu đề, bộ lọc và chữ cột đầu thẳng nhau ở 16 px.

- **PHẢI** đầu bảng dính, sắp xếp có `aria-sort`, chữ trái, số và ngày phải, tiêu đề dài cắt kèm tooltip, một liên kết mỗi hàng. Trạng thái và ưu tiên cùng đường chữ với ô khác.
- **PHẢI** hành động trên một hàng nằm cạnh nhau trong một dòng, không xếp chồng.
- Bộ lọc nhiều trường (nhật ký) hiện các trường hay dùng, phần còn lại sau **Thêm bộ lọc**.
- Dưới 768 px: bảng nhiều cột thành danh sách hai dòng mỗi mục (`RowList`), bộ lọc sau nút **Bộ lọc (n)**. Không cuộn ngang trang.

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
- Tóm tắt do trợ lý AI viết trong lịch sử phải ghi "Tóm tắt do AI tạo, chưa kiểm chứng".
- Dưới 1024 px: một cột, thứ tự nội dung, panel, lịch sử. Trang phê duyệt có nút **Đến phần quyết định** ở tiêu đề.

### 5.3 Chat

Ba vùng liền nhau: điều hướng, danh sách hội thoại (nền `chrome`), bản ghi hội thoại có dòng tiêu đề (câu mở đầu và giờ bắt đầu) với cột đọc tối đa 736 px ở giữa. Tin của người dùng là khối xám bên phải; tin của trợ lý là văn bản không khung, có tên "Trợ lý AI"; sự kiện hệ thống là một dòng có vạch trái. Ô soạn là một khung gồm vùng nhập và hàng nút bên dưới ("Gặp kỹ thuật viên" trái, "Gửi" phải), câu nhắc không gửi mật khẩu luôn hiện. Giữ: `role="log"`, chỉ tự cuộn khi đang ở cuối, nhãn bước cụ thể khi chờ, ô OTP tách khỏi ô chat.

### 5.4 Form ngắn

Một cột, nhãn hiển thị phía trên, lỗi ngay dưới trường và focus vào trường lỗi, đánh dấu "(tùy chọn)". Nút gửi chỉ vô hiệu khi đang gửi. Hành động không hoàn tác phải xác nhận bằng dialog nêu đúng hành động và hậu quả.

### 5.5 Trang chủ (`/`)

Trang mặc định sau khi vào và đăng nhập (nếu trước đó đang mở trang khác thì quay lại trang đó).

- Một điểm nhấn: mảng phẳng màu `brand` chứa câu hỏi cỡ lớn và ô mô tả vấn đề. Gửi thì tạo hội thoại và chuyển câu chữ qua state của router (không qua URL), chat gửi đúng một lần rồi xóa state. Gợi ý chỉ điền vào ô.
- Từ 1280 px có danh sách ba bước "Yêu cầu của bạn đi như thế nào" (đúng là một chuỗi nên được đánh số).
- Bên dưới là danh sách gọn: chờ bạn duyệt (khi có), hàng đợi sắp tới hạn (chỉ IT), ticket đang mở của tôi. Rỗng thì một câu.
- Khách: ô chat vẫn dùng được, có nút đăng nhập, không gọi API cần phiên.
- **PHẢI** không gradient, không thẻ KPI, không biểu đồ, không câu tiếp thị, không lời chào.
- Đã thử bố cục chia đôi (mảng màu nửa trái, danh sách nửa phải) và loại: danh sách bị ép hẹp, nửa màn hình chỉ để tô màu.

## 6. Trạng thái, ưu tiên, nút

- **Trạng thái:** icon riêng từng trạng thái, tô màu ngữ nghĩa, chữ màu thường, **không nền**. **Ưu tiên:** icon và mã; chỉ P1 in đậm màu `destructive`. **Quá hạn:** icon, chữ, màu `destructive`. Bảng phải yên, chỉ điều bất thường nổi lên. Nhãn có nền (`Badge`) chỉ cho ngoại lệ (nội bộ, ưu tiên chưa xác nhận).
- Mỗi trang tối đa **một** nút `primary`: bước tiếp theo ở tiêu đề; khi không còn (ticket đang xử lý) thì là nút cập nhật trạng thái ở panel. Phá hủy đứng cạnh hành động chính dùng `destructive-outline`; nút xác nhận trong dialog dùng `destructive`.
- Nhãn nút là động từ và đối tượng; nhãn rút gọn thì tên truy cập vẫn đầy đủ.

## 7. Yêu cầu chung

- **Bốn trạng thái** tải, rỗng, lỗi, không có quyền cho mọi màn lấy dữ liệu; phân biệt rỗng với không khớp bộ lọc. Không đặt trong hộp, không minh họa.
- **Truy cập:** WCAG 2.2 AA, dùng được hoàn toàn bằng bàn phím, focus 2 px màu `ring`, phần tử ngữ nghĩa, header dính không che phần tử đang focus, `lang="vi"`, ngày giờ `vi-VN` múi `Asia/Ho_Chi_Minh`.
- **Chữ:** tiếng Việt đủ dấu, ngắn, cụ thể.
- **Chuyển động:** chỉ `opacity`/`transform`, 100–200 ms, tôn trọng `prefers-reduced-motion`.
- **An toàn:** giữ lời nguyên văn, nhãn "AI tóm tắt, chưa kiểm chứng", mức xác minh, câu nhắc mật khẩu.

## 8. Mẫu bị cấm

Script `scripts/check-ui-rules.mjs` chặn mục 1 đến 10, cùng khoảng cách và bo góc ngoài bảng §4, trong `npm run lint`:

1. Gradient. 2. Kính mờ. 3. Bo góc từ `rounded-xl`, bóng từ `shadow-lg`. 4. Màu ngoài token, mã hex, `dark:`. 5. `transition-all`, `animate-bounce`, `hover:scale-`, thư viện animation. 6. Emoji. 7. Câu chữ quảng cáo. 8. Giá trị tùy ý. 9. Làm mờ chữ bằng opacity. 10. Viết hoa cả chữ, giãn chữ.

Kiểm khi review:

- Xám ám xanh hoặc tím; thêm màu nhấn thứ hai.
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

Chưa chạy axe trên trang thật (test axe trong jsdom bỏ luật tương phản); chưa thử trình đọc màn hình; chưa thử thiết bị cảm ứng thật; ở bề rộng 768 đến khoảng 1200 px các bảng nhiều cột (nhân sự, hàng đợi, phê duyệt, nhật ký) cuộn ngang trong khung bảng.
