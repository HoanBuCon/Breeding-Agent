# HO-014 — Bảng danh sách và trang chi tiết ticket

> Ngày: 2026-12-19 · Commit: nhánh `feat/ui-list-detail` · Mốc ROADMAP: M3 · Trạng thái: **Xong một phần** (xem mục 5)

## 1. Mục tiêu và truy vết
Hoàn thành phần bảng và trang chi tiết ticket của `docs/design/UI_DESIGN.md` (§5, §6, §7.2, §7.3): sắp xếp, chip bộ lọc, chọn số dòng, cột đầy đủ của hàng đợi IT, header tóm tắt dính, dòng thời gian, mở lại ticket, form cổng IT, ô tìm ở header.
Truy vết: FR-TKT-05, FR-TKT-08 (giao diện mở lại), FR-TKT-09; HO-011, HO-012 mục 5, HO-013.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| API sắp xếp | `services/ticket_portal.py` (`DeskTicketSort`, `MyTicketSort`, `_SORT_EXPRESSIONS`, `_ordering`), `api/routers/desk.py`, `api/routers/tickets.py` | `sort` và `order` là enum; giá trị lạ bị 422. Không có `sort` thì giữ thứ tự cũ (hàng đợi: ưu tiên, hạn xử lý, id; ticket của tôi: mới nhất trước), `order` khi đó bị bỏ qua. Luôn thêm `Ticket.id` cùng chiều làm khóa phụ. Mọi cột sắp xếp đều NOT NULL nên không phải quyết định chỗ đặt NULL. `status` sắp theo vòng đời (mới trước), `subject` không phân biệt hoa thường |
| Người yêu cầu và người xử lý | `DeskTicketSummaryOut` (`requester_code`, `requester_name`) | Nạp bằng một truy vấn có hai LEFT JOIN, chỉ lấy 4 cột (không kéo cả dòng nhân viên). Một trang tốn 2 câu lệnh dù bao nhiêu hàng. `MyTicketOut` và `TicketSummaryOut` không thêm gì |
| Hợp đồng sinh tự động | `frontend/openapi.json`, `frontend/src/api/schema.d.ts` | Sinh bằng `npm run api:sync`; chạy lại sau cùng không đổi |
| Sắp xếp ba trạng thái | `lib/sort.ts`, `components/ui/table.tsx` (`SortableTableHead`) | Chu kỳ chưa sắp, tăng, giảm; nút trong `th`, `aria-sort` chỉ trên cột đang dùng, mũi tên chỉ ở cột đó. `sort`/`order` trên URL, đổi sắp xếp về trang 1, khóa lạ bị bỏ qua |
| Chip bộ lọc | `components/FilterChips.tsx` | Nút xóa riêng có tên "Xóa bộ lọc <tên chip>"; xóa chip chuyển focus sang chip kế (hoặc trước), hết chip thì về điều khiển lọc đầu tiên; "Xóa bộ lọc" xóa tất cả (không hiện khi khối "không khớp" đã có nút này) |
| Số dòng mỗi trang | `components/Pager.tsx`, `lib/useSearchParam.ts` (`usePageSize`) | 25/50/100, `size` trên URL, giá trị lạ về 25, đổi cỡ về trang 1. Áp dụng cả ba danh sách |
| Cột hàng đợi IT | `features/desk/DeskQueuePage.tsx` | Mã, Tiêu đề, Trạng thái, Ưu tiên, Danh mục, Người yêu cầu, Người xử lý, SLA còn lại, Cập nhật. Cột Nhóm bỏ khỏi bảng (còn là bộ lọc) vì bảng đã 9 cột |
| SLA còn lại | `lib/sla.ts` (`readSla`, hàm thuần nhận `now`), `components/TicketBadges.tsx` (`SlaText`), `lib/useNow.ts` | Xem mục 3 về cách gọi tên. Ticket đã giải quyết/đóng/từ chối/hủy: "Đã dừng tính"; chờ người dùng hoặc phê duyệt: "Tạm dừng" |
| Giữ hàng cũ khi đổi sắp xếp | `lib/pagedQuery.ts` | Xem mục 3 |
| Quay lại giữ bộ lọc | `lib/breadcrumb.ts` (`listReturnFrom`), `components/ui/table.tsx` (`RowLink`), `components/Layout.tsx`, thẻ ở `MyTicketsPage.tsx` | Địa chỉ danh sách đi theo router state; chỉ nhận khi bắt đầu bằng đúng đường dẫn danh sách (có hoặc không kèm `?`). Mở thẳng bằng link thì về danh sách mặc định. Phê duyệt: chỉ qua breadcrumb vì `ApprovalPage.tsx` không được sửa |
| Header tóm tắt dính | `components/Shared.tsx` (`TicketHeader`, `HeaderFact`), `lib/stickyOffset.ts` | `md:sticky`; hook cộng chiều cao header vào `scroll-padding-top` của trang khi đang dính (không sửa `index.css`) |
| Hành động chính cổng IT | `features/desk/nextAction.ts`, `DeskTicketPage.tsx` | Mới: phân loại (đưa focus tới form); chưa có người nhận: nhận; đã phân loại: bắt đầu xử lý; còn lại: cập nhật trạng thái (đưa focus tới form); đã kết thúc hoặc chờ phê duyệt: không có |
| Dòng thời gian | `lib/timeline.ts`, `EventList` trong `Shared.tsx` | Danh sách có thứ tự, `time`, người làm theo `actor_type`, một câu cho mỗi `event_type`, chữ người nhập tách riêng kèm loại ("Ghi chú nội bộ", "Lý do"), nhãn "Nội bộ". Chỉ đọc các trường được liệt kê, không bao giờ hiện khóa hay giá trị thô. Xóa `eventLabel`, `describeEventPayload` khỏi `format.ts` |
| Mở lại ticket | `features/tickets/ReopenForm.tsx`, `MyTicketPage.tsx`, `api/endpoints.ts` | Nút chỉ hiện khi `reopen_until` khác null và còn sau thời điểm hiện tại. Lý do bắt buộc, tối đa 300 ký tự, lỗi dưới trường, focus vào trường, lỗi máy chủ hiện trong form, xong thì làm mới và báo "Đã mở lại ticket" |
| Form cổng IT | `features/desk/DeskActions.tsx`, `components/Shared.tsx` (`Field`), `components/ui/input.tsx` | Mỗi mục là một form (Enter gửi), nhãn "(tùy chọn)", lỗi dưới trường với `aria-invalid`/`aria-describedby`, kiểm khi rời trường (chỉ sau khi đã gõ) và khi gửi, nút chỉ khóa lúc đang gửi. Ghi chú tối đa 1000 ký tự (trước đây ô cho 2000, quá giới hạn máy chủ) |
| Ô tìm ở header | `components/HeaderSearch.tsx`, `Layout.tsx` | Xem mục 3 |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- **Tên SLA.** Hạn SLA do máy chủ tính theo giờ làm việc, còn chữ "còn 2 giờ" là hiệu giờ đồng hồ giữa hạn và bây giờ nên có thể lệch với giờ làm việc còn lại. Cột giữ tên "SLA còn lại" theo UI_DESIGN, header trang chi tiết ghi "Hạn SLA: còn ...", tooltip nêu thời điểm hạn và lưu ý này; chữ cho trình đọc màn hình có thời điểm hạn. Chưa có API trả "giờ làm việc còn lại".
- **Giữ hàng cũ.** Yêu cầu là đổi sắp xếp/cỡ trang/bộ lọc không giữ hàng cũ. Làm đúng như vậy thì bảng bị gỡ (hiện khung xương) và focus rơi khỏi nút tiêu đề vừa bấm. Chọn cách gọn nhất: `keepRowsOfSameList` giữ hàng cũ khi chỉ đổi `offset`, `limit`, `sort`, `order` (cùng một tập hàng, chỉ đổi cách xem), kèm `aria-busy` và "Đang tải..." ở Pager; đổi bộ lọc hoặc tab vẫn không giữ. Lệch yêu cầu ở chỗ đổi cỡ trang cũng giữ hàng cũ, để ô chọn số dòng giữ focus.
- **Ô tìm.** Chỉ còn một ô, nằm ở header cho nhân viên IT; trang hàng đợi bỏ ô riêng. Lý do: ít thành phần nhất, không có hai ô trùng, và ô header hiện đúng `q` đang áp dụng khi ở hàng đợi. Trên hàng đợi gửi thì đổi `q` và giữ các bộ lọc khác; ở trang khác thì mở `/desk?q=...`. Nút gửi là nút kính lúp tên "Tìm". Ở màn hẹp ô chiếm chỗ ở header, chưa xem bố cục.
- **Một nút primary mỗi trang** (UI_DESIGN 7.1): nút chính nằm ở header; các nút gửi trong thẻ "Thao tác" đều là `outline`. Khi form mở lại ticket mở, nút "Mở lại ticket" ẩn và nút gửi form là primary. Thay điều ghi ở HO-012 mục 6 về `DeskActions`.
- Hành động chính "Bắt đầu xử lý" gọi đổi trạng thái ngay một lần bấm, không hộp xác nhận (đổi được lại).
- Sắp xếp theo Danh mục, Người yêu cầu, Người xử lý chưa có (cột chưa là khóa sắp xếp phía máy chủ). Màn hẹp (thẻ) ở "Ticket của tôi" không có điều khiển sắp xếp.
- Thêm `components/FilterChips.tsx`, `HeaderSearch.tsx`, `ui/input.tsx` (nhận `ref`, kiểu `aria-invalid`) ngoài danh sách file ban đầu vì cần thiết; `index.css`, `App.tsx` không đổi (`DeskPages.tsx` và `TicketsPages.tsx` giữ nguyên tên export và re-export).
- Đã sửa SRS FR-TKT-05 và HO-012 mục 5 (các dòng §6, §7.2) theo phần đã làm.

## 4. Cách chạy và kiểm chứng
```
# backend/, HELPDESK_TEST_DB=helpdesk_test_list
uv run ruff format --check . ../scripts ; uv run ruff check . ../scripts ; uv run pyright ; uv run lint-imports ; uv run pytest
# frontend/
npm run api:sync ; npm run typecheck ; npm run lint ; npm test ; npm run build
```
Kết quả (2026-12-19): ruff format/check sạch (340 file), pyright 0 lỗi, lint-imports 3 hợp đồng giữ nguyên; frontend typecheck và lint sạch, `npm test` 32 file 744 test đạt, build thành công (vẫn cảnh báo bundle lớn); `api:sync` chạy lại không đổi gì. pytest toàn bộ sau khi sửa theo review: 2516 đạt, 1 bỏ qua (symlink). Lần trước có 3 test đỏ ở `test_db_locks.py` vì test đếm cả khóa của database khác đang chạy song song; đã sửa ở nhánh `feat/ui-chat-form` (HO-015).

Thử làm sai code (sao lưu, sửa một điều kiện, chạy test liên quan, khôi phục):
| Quy tắc | Cách làm sai | Kết quả |
|---|---|---|
| Khóa phụ `Ticket.id` | Bỏ khỏi chiều giảm; bỏ khỏi chiều tăng | Giảm: đỏ. Tăng: lần đầu **xanh** (thứ tự vật lý của PostgreSQL trùng id); đã thêm test dịch ORDER BY ra SQL và kiểm kết thúc bằng `tickets.id ASC/DESC` cho mọi khóa, rồi đỏ |
| Sắp xếp trạng thái theo vòng đời | Dùng cột thô | Đỏ |
| Sắp xếp tiêu đề không phân biệt hoa thường | Bỏ `lower` | Đỏ |
| `order` có tác dụng | Bỏ nhánh giảm | Đỏ |
| Không có `sort` thì giữ thứ tự mặc định | Trả `(Ticket.id,)` | Đỏ |
| Giá trị lạ bị 422 | Đổi enum thành `str` | Đỏ |
| Không N+1 | Thêm một lần `session.get` mỗi hàng | Đỏ (test đếm câu lệnh với 2 và 12 hàng) |
| `MyTicketOut` không lộ người | Thêm `requester_name` vào `MyTicketOut` | Đỏ |
| Tối đa 100 dòng | Bỏ `le=MAX_PAGE_SIZE` ở hai router | Đỏ cả hai |
| Frontend: chu kỳ sắp xếp, khóa lạ, đổi sắp xếp về trang 1, `order` bị bỏ qua, `aria-sort` đảo, mũi tên mọi cột | 6 phép | Đỏ cả 6 |
| Frontend: giữ hàng cũ (bỏ `sort`; bỏ `limit` khỏi khóa xem), cỡ trang lạ, đổi cỡ không về trang 1, bỏ ô chọn số dòng | 5 phép | Đỏ cả 5 |
| Frontend: chip (focus kế, focus dự phòng, focus sau "Xóa bộ lọc", nút trùng ở khối không khớp, nhãn "Của tôi") | 5 phép | Đỏ cả 5 |
| Frontend: SLA (dừng, tạm dừng, ngưỡng cảnh báo, đúng hạn bằng 0, cờ breached, làm tròn) | 6 phép | Đỏ cả 6 |
| Frontend: quay lại giữ bộ lọc (không kiểm state, chỉ kiểm tiền tố, RowLink, breadcrumb, nút quay lại của hai trang) | 6 phép | Đỏ cả 6 |
| Frontend: thẻ ở màn hẹp truyền state | Bỏ `state` ở thẻ | Lần đầu **xanh**; đã thêm test với `matchMedia` hẹp, rồi đỏ |
| Frontend: mở lại (bằng nhau thì ẩn, không cửa sổ, lý do rỗng, không cắt khoảng trắng, không focus, không làm mới, bỏ `maxLength`, thiếu `aria-*`) | 9 phép | Đỏ cả 9 |
| Frontend: form IT (ghi chú rỗng, không kiểm khi rời, kiểm khi chưa gõ, nút khóa khi rỗng, "(tùy chọn)", ticket đã kết thúc) | 6 phép | Đỏ cả 6 |
| Frontend: dòng thời gian (rơi về JSON, nhãn nội bộ, nhãn người làm, giờ tạm dừng tối thiểu 1) | 4 phép | Đỏ cả 4 |
| Frontend: hành động chính, header dính, scroll-padding (không đặt, không trả lại), ô tìm (mọi người, bỏ bộ lọc, không đồng bộ, trang khác), gửi `sort`/`order` lên API, cột người yêu cầu | 13 phép | Đỏ cả 13 |

**Chạy thật trên trình duyệt** (2026-12-19, 30 ticket mẫu; 1366x768 sáng và tối, 375x812 tối): sắp xếp, chip, header dính, và chuỗi phân loại, nhận, bắt đầu xử lý bằng nút chính. Bốn lỗi test không thấy, đã sửa:
| Lỗi | Sửa | Test |
|---|---|---|
| 1366 px: bảng rộng hơn khung 62 px, cột "Cập nhật" bị cắt | Cột Danh mục chỉ hiện danh mục con; tên đầy đủ ở tooltip và cho trình đọc màn hình | tên ô (bề rộng thì không, jsdom không có layout). **Chưa dứt điểm:** với tên dài và nhãn "Đã phân loại", bảng vẫn rộng hơn khung tới 63 px và phải cuộn ngang |
| 375 px: ô tìm của IT chỉ rộng khoảng 48 px (nay 135 px) | Ẩn chữ "IT Helpdesk" với nhân viên IT ở màn hẹp, rút ngắn tên người dùng | không |
| "Phân loại ticket" đưa focus tới form nhưng form nằm sát mép dưới | Cuộn tiêu đề form lên ngay dưới header dính | có |
| Nút phụ nền xám trông như nút bị khóa | Đổi sang kiểu viền | không |

Sau khi gộp với nhánh chat (2026-12-19, 1366x768 sáng): trang không tràn, banner và header không đè nhau; mở lại ticket chạy đúng từ đầu đến cuối (thiếu lý do thì báo lỗi dưới ô, gửi xong ticket về "Đã phân loại", lịch sử có lý do).

Chưa kiểm chứng: kiểm bằng tay chỉ dùng bàn phím; hàng đợi ở 375 px vẫn là bảng cuộn ngang (cổng IT ưu tiên desktop). Axe (jsdom, không tính tương phản) đã chạy thêm cho 3 trang mới ở hai chế độ, 0 vi phạm nghiêm trọng.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Chưa có review độc lập ngoài tech-lead.
- Hai cột danh sách-chi tiết ≥ 1366 px, mục "tài liệu tham chiếu", chọn nhiều hàng, menu "⋯", hộp thoại xác nhận cho hành động không hoàn tác (đóng ticket), cảnh báo rời trang: chưa làm.
- Sắp xếp theo Danh mục, Người yêu cầu, Người xử lý; sắp xếp ở thẻ màn hẹp: chưa có.
- Trang chi tiết cổng IT chưa hiện tên người nhận qua `assignee_id` trong sự kiện "Nhận xử lý ticket" (payload chỉ có id); câu không nêu tên.
- Khi chạy `pytest` toàn bộ trên máy dùng chung, `tests/integration/db/test_db_locks.py` từng đỏ vì đếm khóa advisory của database khác (một lượt chạy `run_*` của agent khác); chạy riêng lúc rảnh thì đạt. Không liên quan thay đổi này.

## 6. Điểm cần chú ý cho người làm tiếp
- Thêm khóa sắp xếp: thêm giá trị vào enum, vào `_SORT_EXPRESSIONS` (cột phải NOT NULL hoặc phải tự quyết chỗ đặt NULL), `SORT_KEYS` của trang, rồi chạy `npm run api:sync`.
- Thêm loại sự kiện: thêm một nhánh ở `sentenceOf` (`lib/timeline.ts`) và test; loại chưa biết hiện "Có thay đổi khác trên ticket." chứ không hiện payload.
- Khóa xem của `keepRowsOfSameList` nằm ở `VIEW_KEYS`; tham số mới chỉ đổi cách xem thì thêm vào đó, tham số đổi tập hàng thì không.
- `useStickyScrollPadding` ghi trực tiếp vào `documentElement.style`; nếu có hai header dính trên một trang sẽ ghi đè nhau.
- Router state `{ from }` đến từ lịch sử trình duyệt nên luôn kiểm bằng `listReturnFrom`.

## 7. Bước tiếp theo đề xuất
- Hộp thoại xác nhận khi đóng ticket; bố cục hai cột.
