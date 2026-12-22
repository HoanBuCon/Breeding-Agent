# UI_DESIGN — Thiết kế giao diện web

> Phiên bản 1.0, 2026-12-22. Thay toàn bộ bản 0.1. Áp dụng cho mọi màn hình trong `frontend/`.
> **PHẢI** là điều kiện để PR giao diện được merge; **NÊN** là mặc định, lệch thì ghi lý do trong PR.
> Đợt triển khai đầu: token, khung ứng dụng, thành phần chung và bốn màn hình (hàng đợi IT, chi tiết ticket cổng IT, chat, chi tiết phê duyệt). Màn hình chi tiết ticket của người yêu cầu đã dùng khung bản ghi. Các màn còn lại chưa làm lại.

## 1. Hướng thiết kế

Công cụ làm việc hằng ngày của service desk, theo lối phần mềm quản trị doanh nghiệp: **các mặt phẳng liền nhau sát mép, phân vùng bằng đường kẻ và nền, không bằng thẻ**; thanh khung tối; nội dung trắng; một màu nhấn dùng rất ít. Thứ tự ưu tiên: đúng và rõ trạng thái, quét nhanh, hành động nằm cạnh thứ nó tác động, truy cập được (WCAG 2.2 AA ở cả hai chế độ).

Bản 0.1 bị bác vì tông xám ám xanh và xanh ngả tím, mọi khối là hộp bo góc xếp dọc, thao tác rơi xuống dưới màn hình đầu, badge nền màu làm bảng loang lổ.

## 2. Màu

### 2.1 Quy tắc

- **PHẢI** xám trung tính thật (R = G = B) cho nền, đường kẻ, chữ ở cả hai chế độ. Có test (`tokens.test.ts`).
- **PHẢI** chỉ một màu nhấn **xanh mòng két đậm** (`primary`), dùng cho: hành động chính, liên kết, focus, mục đang chọn (bản rất nhạt), số đếm chờ duyệt. Không tô vùng lớn. Lý do: khác rõ với xanh dương, chàm, tím đã bị bác; tách được khỏi xanh lá "thành công" (khác sắc, và trạng thái luôn kèm chữ); đạt 4,5:1 làm chữ liên kết. Fluent 2 cũng khuyên không dùng màu thương hiệu trên mặt phẳng lớn (§10).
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
| `selected` | `#e0eeed` | `#1b302e` | Mục đang chọn |
| `success` / `warning` / `destructive` / `info` | `#1e6b37` / `#7a4f00` / `#b3261e` / `#1d5c73` | `#72c98e` / `#e0ae4c` / `#ff938a` / `#80bdd6` | Ngữ nghĩa; mỗi màu có nền `-subtle` |

Tương phản được test tự động theo công thức WCAG: chữ ≥ 4,5:1, viền input và focus ≥ 3:1. `border` là trang trí, không được làm ranh giới duy nhất của ô nhập.

### 2.3 Chế độ sáng / tối

**PHẢI** có ba lựa chọn *Sáng*, *Tối*, *Theo hệ thống* (mặc định), lưu ở `localStorage`, áp class `.dark` trước khi React render, đặt `color-scheme` và `theme-color`. Chế độ tối là xám than, không đen tuyệt đối.

## 3. Chữ, mật độ, hình khối

- Font **Inter** tự host (`@fontsource-variable/inter`, có subset tiếng Việt), dự phòng `system-ui`, `Segoe UI`. Giữ vì đã có sẵn trong dự án, đủ dấu, có chữ số đều bề rộng.
- Thang chữ: 12 (chú thích), 13 (`text-cell`: ô bảng, thuộc tính, dòng meta), 14 (nội dung), 16 (tên danh sách), 18 (tiêu đề bản ghi). Không dùng cỡ lớn hơn 18 ở màn nghiệp vụ. Đậm 400, 500, 600.
- **PHẢI** viết hoa kiểu câu; không viết hoa cả chữ, không giãn chữ, không nhãn nhỏ đứng trên tiêu đề. `tabular-nums` cho mã, số, ngày giờ.
- Bo góc 4 px (`--radius`). Bóng chỉ cho lớp nổi tạm thời.
- Mật độ theo cổng: **cổng IT** control 32 px, hàng bảng 36 px; **cổng nhân viên** control 36 px, hàng 44 px. Thiết bị cảm ứng: vùng bấm ≥ 44 px (`pointer-coarse`).
- Khoảng cách theo thang 4 px; không dùng giá trị tùy ý.

## 4. Khung ứng dụng

```
+--------------------------------------------------------------+
| thanh khung tối 44px: thu gọn, tên, tìm ticket, demo, tài khoản
+--------+-----------------------------------------------------+
| điều   |  nội dung trắng, sát mép                            |
| hướng  |                                                     |
| 192px  |                                                     |
+--------+-----------------------------------------------------+
```

- **PHẢI** không có dải ngang nào giữa thanh khung và nội dung, trừ banner mất kết nối. Chế độ demo là một nhãn nhỏ trên thanh khung.
- **PHẢI** không có thanh breadcrumb riêng. Breadcrumb là dòng đầu của tiêu đề bản ghi và cũng là đường quay lại (giữ bộ lọc của danh sách); không thêm nút "Về danh sách".
- Dưới 768 px: điều hướng chuyển xuống thanh đáy; ô tìm và tài khoản thu hẹp.

## 5. Mẫu trang

### 5.1 Danh sách

Một thanh công cụ (tên danh sách và bộ lọc cùng hàng), bảng chạy sát hai mép, thanh phân trang dính đáy và liền với bảng (số dòng/trang bên trái; khoảng đang xem và hai nút mũi tên bên phải). Chip bộ lọc chỉ hiện khi đang lọc.

- **PHẢI** đầu bảng dính, sắp xếp có `aria-sort`, chữ trái, số và ngày phải, tiêu đề dài cắt kèm tooltip, một liên kết mỗi hàng.
- **NÊN** hàng đợi IT vừa đủ chín cột ở 1366 px.

### 5.2 Bản ghi (`RecordHeader`, `RecordLayout`)

```
| Cổng IT / Hàng đợi / INC-000002                                |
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
- Ghi chú nội bộ nằm ngay trên lịch sử mà nó ghi vào.
- Dưới 1024 px: một cột, thứ tự nội dung, panel, lịch sử.

### 5.3 Chat

Ba vùng liền nhau: điều hướng, danh sách hội thoại (nền `chrome`), bản ghi hội thoại với cột đọc tối đa 736 px ở giữa. Tin của người dùng là khối xám bên phải; tin của trợ lý là văn bản không khung, có tên "Trợ lý AI"; sự kiện hệ thống là một dòng có vạch trái. Ô soạn là một khung gồm vùng nhập và hàng nút bên dưới ("Gặp kỹ thuật viên" trái, "Gửi" phải), câu nhắc không gửi mật khẩu luôn hiện. Giữ: `role="log"`, chỉ tự cuộn khi đang ở cuối, nhãn bước cụ thể khi chờ, ô OTP tách khỏi ô chat.

### 5.4 Form ngắn

Một cột, nhãn hiển thị phía trên, lỗi ngay dưới trường và focus vào trường lỗi, đánh dấu "(tùy chọn)". Nút gửi chỉ vô hiệu khi đang gửi. Hành động không hoàn tác phải xác nhận bằng dialog nêu đúng hành động và hậu quả.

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

Script `scripts/check-ui-rules.mjs` chặn mục 1 đến 10 trong `npm run lint`:

1. Gradient. 2. Kính mờ. 3. Bo góc từ `rounded-xl`, bóng từ `shadow-lg`. 4. Màu ngoài token, mã hex, `dark:`. 5. `transition-all`, `animate-bounce`, `hover:scale-`, thư viện animation. 6. Emoji. 7. Câu chữ quảng cáo. 8. Giá trị tùy ý. 9. Làm mờ chữ bằng opacity. 10. Viết hoa cả chữ, giãn chữ.

Kiểm khi review:

- Xám ám xanh hoặc tím; thêm màu nhấn thứ hai.
- Hộp viền bo góc bọc từng nhóm nội dung; hộp xám trong hộp trắng; chồng thẻ cho dòng sự kiện.
- Dải banner thường trực; nhiều tầng điều hướng trước nội dung; breadcrumb trùng nút quay lại.
- Badge nền màu trên mọi hàng.
- Nội dung chỉ dùng nửa trái trong khi thao tác rơi xuống dưới màn hình đầu.
- Hai nút viền xếp chồng trong một ô bảng; nút lớn đặc chạy hết chiều ngang; phân trang tách rời bảng.
- Lưới thẻ KPI, hero, lời chào.

## 9. Kiểm chứng cho PR giao diện

`npm run typecheck`, `npm run lint`, test; ảnh chụp 1366×768 sáng và tối, 375 px; đi một luồng chính bằng bàn phím.

## 10. Nguồn tham khảo (khảo sát 2026-12-22)

Đọc được trang gốc:

- IBM Carbon, [status indicator](https://carbondesignsystem.com/patterns/status-indicator-pattern/): dùng ít nhất hai đến ba trong hình, màu, chữ; không gắn chỉ báo cho thông tin không cần xử lý. Áp ở §6.
- IBM Carbon, [data table](https://carbondesignsystem.com/components/data-table/usage/): thanh công cụ trên bảng, phân trang liền đáy bảng, chiều cao đi theo cỡ hàng. Áp ở §5.1.
- Microsoft Fluent 2, [color](https://fluent2.microsoft.design/color): trung tính làm nền tảng, màu thương hiệu không phủ mặt phẳng lớn, màu ngữ nghĩa không trang trí. Áp ở §2.
- Atlassian, [color](https://atlassian.design/foundations/color): trung tính cho phần lớn bề mặt và nút phụ; trạng thái chọn cần thêm dấu hiệu ngoài màu.
- Zendesk, [giao diện agent bản cũ](https://support.zendesk.com/hc/en-us/articles/4408883355546): thuộc tính ticket ở cột riêng cạnh hội thoại.

Chỉ đọc qua kết quả tìm kiếm (trang gốc trả 403/404 hoặc chưa mở), dùng làm gợi ý:

- ServiceNow Horizon: [trang bản ghi](https://horizon.servicenow.com/workspace/page-templates/record) gồm tiêu đề bản ghi có hành động, tab, form, dòng hoạt động, panel bên.
- SAP Fiori: [object page](https://www.sap.com/design-system/fiori-design-web/v1-136/page-types/floorplans/object-page) đặt thông tin chính ở tiêu đề, một hành động chính; hành động kết thúc ở thanh chân trang. Dự án này đặt quyết định ở panel đầu trang để thấy ngay ở 1366×768.
- Zendesk Agent Workspace: thuộc tính trái, hội thoại giữa, ngữ cảnh phải.
- Atlassian lozenge, Freshservice, Salesforce Lightning, Oracle Redwood: không thu được chi tiết đủ chắc để dẫn.

Phần không ghi nguồn là quyết định của dự án.

## 11. Chưa kiểm chứng

Chưa chạy axe trên trang thật (test axe trong jsdom bỏ luật tương phản); chưa thử trình đọc màn hình; chưa thử thiết bị cảm ứng thật; bảng hàng đợi ở 375 px vẫn cuộn ngang.
