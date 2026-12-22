# HO-010 — Giao diện web (React) của mốc M3

> Ngày: 2026-12-17 · Commit: chưa commit · Mốc ROADMAP: M3 · Trạng thái: **Xong một phần** (đủ 6 nhóm màn hình, test và build đạt; chưa thử luồng chat với LLM thật và các thao tác ghi của cổng IT trên trình duyệt thật, xem mục 4 và 5)

> Cập nhật 2026-12-18: phần kiểu dáng, khung ứng dụng, badge, bảng và khối trạng thái được thay bằng [HO-012](HO-012-nen-giao-dien-erp.md). Route, API, luồng chat/OTP/phê duyệt trong tài liệu này vẫn đúng. Các thành phần `Badge`, `Card`, `Input`, `Button` nay dùng token mới; `statusTone` đã bị xóa.

## 1. Mục tiêu và truy vết
Giao diện cho nhân viên (chat, ticket của tôi, phê duyệt), cho kỹ thuật viên IT (cổng IT) và trang điện thoại mô phỏng, nối vào REST/SSE của HO-007. Kiểu dữ liệu sinh từ OpenAPI, không viết tay.
- Truy vết: FR-AUTH-01..05, FR-CHAT-01..04, FR-APR-02, FR-AGT-12 (nhãn "chưa kiểm chứng"), FR-TKT-05/09 (phần P0 của API), NFR-SEC-07; WORKFLOWS (UC chat, OTP, phê duyệt, cổng IT).

## 2. Đã làm
| Thành phần | File / module chính (trong `frontend/`) | Ghi chú |
|---|---|---|
| Kiểu từ OpenAPI | `scripts/export_openapi.py` (gốc repo), `openapi.json`, `src/api/schema.d.ts`, `src/api/types.ts` | `npm run api:sync` = xuất `create_app().openapi()` bằng `uv run` (không cần server, không cần CSDL) rồi chạy `openapi-typescript`. Cả hai file sinh ra được commit để typecheck không cần backend |
| API client | `src/api/client.ts`, `src/api/endpoints.ts` | `credentials: "include"` mọi request; `X-Requested-With: helpdesk-web` cho mọi method khác GET/HEAD/OPTIONS; lỗi đọc theo `{"error":{"code","message"}}` thành `ApiError` có `kind` (`unauthorized`, `password_change_required`, `conversation_busy`, `rate_limited`, `forbidden`, `not_found`); `onApiSignal` báo 401 và `password_change_required` cho lớp phiên |
| Luồng SSE | `src/api/sse.ts`, `src/features/chat/useConversationStream.ts` | Đọc bằng `fetch` (không dùng `EventSource`); tự nối lại, gửi `Last-Event-ID` là id outbox cuối; backoff khi lỗi mạng hoặc 5xx; dừng hẳn khi 401/403/404 |
| Phiên và cổng quyền | `src/features/auth/session.tsx` | `useMe` (401 thành `null`), `RequireUser` (chưa đăng nhập về `/login`; `must_change_password` về `/change-password`), `RequireIt` (chỉ `is_it_staff`), `SessionWatcher` (401 ở bất kỳ đâu xóa cache và coi như đã đăng xuất) |
| Đăng nhập, demo, đổi mật khẩu | `LoginPage.tsx`, `ChangePasswordPage.tsx` | Đăng nhập nhanh theo persona chỉ hiện khi `GET /auth/demo-accounts` trả 200; lối vào "Chat với IT" mở hội thoại chưa đăng nhập (FR-AUTH-03); mật khẩu xóa khỏi state sau mỗi lần gửi |
| Chat | `src/features/chat/` (`ChatPage`, `ConversationView`, `OtpBox`, `Notices`, `events.ts`) | Danh sách hội thoại của tôi, mở hội thoại mới, gửi tin (trả lời nguyên khối), dòng tiến trình từ SSE, ô OTP chỉ hiện khi `ui_action = otp_input` hoặc `awaiting_otp`, nút "Gặp kỹ thuật viên", thẻ kết quả phê duyệt và đổi trạng thái ticket từ outbox |
| Điện thoại mô phỏng | `src/features/phone/PhonePage.tsx` | `/phone/:token`, tự làm mới mỗi 2 giây, thông báo rõ khi 404 (không ở chế độ demo) |
| Ticket của tôi | `src/features/tickets/TicketsPages.tsx` | Danh sách, lọc trạng thái (lưu trong query string), chi tiết và lịch sử |
| Phê duyệt | `src/features/approvals/ApprovalsPage.tsx`, `ApprovalPage.tsx`, `Layout.tsx` | Danh sách, chi tiết (lý do nguyên văn trong khối trích dẫn), quyết định kèm ghi chú, badge số chờ duyệt (lấy từ `/auth/me`, làm mới 30 giây và sau mỗi quyết định), nhãn "AI tóm tắt — chưa kiểm chứng" |
| Cổng IT | `src/features/desk/DeskPages.tsx` | Hàng đợi lọc trạng thái, ưu tiên, nhóm, phân trang; chi tiết; nhận việc; phân loại với nút "Xác nhận ưu tiên Px"; đổi trạng thái; ghi chú nội bộ |
| Render an toàn | `src/lib/safeLinks.ts`, `src/components/SafeMarkdown.tsx` | Xem mục 3 |
| Cấu hình | `vite.config.ts`, `tsconfig*.json`, `eslint.config.js`, `package.json` | Proxy `/api` sang `http://127.0.0.1:8000` (đổi bằng biến `API_TARGET`) |
| Test | `src/**/*.test.ts(x)`, `src/test/` | 88 test, 7 file |
| Trích dẫn tài liệu | `src/lib/citations.ts`, `SafeMarkdown.tsx` | Xem mục 3 |

### Cấu trúc thư mục
```
frontend/
├─ openapi.json, src/api/schema.d.ts   # sinh ra, không sửa tay
├─ src/api/        client, endpoints (hàm theo operationId), sse, types (bí danh kiểu sinh ra)
├─ src/lib/        safeLinks, format (nhãn tiếng Việt), utils, useSearchParam
├─ src/components/ Layout, SafeMarkdown, Shared (AiSummary, EventList), States, ui/ (kiểu shadcn)
├─ src/features/   auth, chat, tickets, approvals, desk, phone
└─ src/test/       setup, harness (backend giả cho test), app.test.tsx
```

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- **Thư mục `frontend/`, không phải `web/`** (theo yêu cầu của hạng mục). Đã sửa ARCHITECTURE §4, sơ đồ tầng và dòng triển khai, và `.gitignore`.
- **SSE bằng `fetch`, không `EventSource`**: `EventSource` bỏ cuộc ngay khi gặp lỗi HTTP, không cho thấy header gửi đi nên không thử được `Last-Event-ID`. Tự đọc luồng cho phép test và xử lý 401/404 riêng. Đổi lại phải tự viết bộ đọc SSE (`SseParser`, có test chia mảnh, CRLF, chú thích).
- **Nguồn sự thật của tin nhắn là `GET /messages`**: sau mỗi lượt (POST xong, hoặc sự kiện `reply` của SSE, hoặc `/otp`) giao diện lấy lại lịch sử; tin vừa gửi hiện tạm cho tới lúc đó. Nhờ vậy câu trả lời đến từ POST hay từ SSE (tab thứ hai) đều không bị hiện hai lần.
- **Ô OTP** hiện khi: `TurnOut.ui_action = otp_input`, hoặc sự kiện SSE `ui_action` có `action = otp_input`, hoặc `ConversationOut.awaiting_otp` (tải lại trang giữa chừng). Mã chỉ đi qua `POST /conversations/{id}/otp`, nằm trong state của ô nhập tới lúc gửi rồi bị xóa; không đưa vào ô chat, danh sách tin, query string, cache.
- **Render an toàn (NFR-SEC-07)**: `react-markdown` không phân tích HTML thô (hiện thành chữ), không cài `rehype-raw`; thành phần `img` không bao giờ tạo thẻ ảnh (hiện `[Hình: alt]`); link chỉ giữ khi `isAllowedLink` đúng: bắt đầu bằng một dấu `/`, không có khoảng trắng, ký tự điều khiển hoặc `\`, sau khi `new URL` vẫn cùng gốc, và đường dẫn thuộc `/chat`, `/tickets`, `/approvals`, `/desk`; link khác hiện dạng chữ. Hai lớp: `urlTransform` và thành phần `a` (xem mục 4: test chỉ chứng minh được lớp thứ hai độc lập). Nội dung người dùng nhập, lý do xin quyền, mô tả ticket, tóm tắt AI, ghi chú: luôn là chuỗi văn bản của React (`whitespace-pre-wrap`); ESLint cấm `dangerouslySetInnerHTML`. `index.html` đặt `referrer: no-referrer`.
- **Trích dẫn tài liệu**: API chỉ trả chuỗi (`TurnOut.reply` và `MessageOut.content`), không có metadata trích dẫn (backend `agent/nodes/citations.py` chỉ kiểm và gỡ mẫu `[MÃ#n]` trong chuỗi). Giao diện dùng hàm thuần `splitCitations` (cùng dạng mẫu với backend: `[CODE#n]`, nhiều mã trong một ngoặc cách nhau bằng `,` hoặc `;`) và `SafeMarkdown` hiện mỗi mã thành nhãn nhỏ "MÃ · mục n" (có `title`), không phải link. Mẫu không hợp lệ (`[KB-023]`, `[KB-1#]`, `[a#1 và b]`...) giữ nguyên chữ. Chỉ áp trong đoạn văn, mục danh sách, tiêu đề, chữ đậm và nghiêng; không dùng HTML thô. Nhãn chưa cho biết tên tài liệu, vì API không trả.
- **Khung rỗng trong chat**: nguyên nhân là API `GET /messages` trả cả lượt assistant chỉ gọi tool (nội dung rỗng; thấy ở bảng `messages` của database thử, `seq` 2). Giao diện bỏ tin có nội dung trống (`visibleMessages`). Gốc nằm ở backend (xem mục 5).
- **Danh sách hội thoại bên trái** được tải lại sau khi gửi tin, nhập OTP và gặp kỹ thuật viên thành công.
- **Chặn lỗi theo lớp phiên**: 401 của cuộc gọi thường xóa cache và về trang đăng nhập; 401 của `/auth/me` và `/auth/login` là câu trả lời bình thường nên không phát tín hiệu. 403 `password_change_required` làm `useMe` tải lại và `RequireUser` chuyển sang `/change-password`.
- **`409 conversation_busy`**: giữ nguyên chữ trong ô nhập, báo "Hội thoại đang được xử lý ở nơi khác"; không tự gửi lại. `429`: hiện thông điệp của máy chủ.
- **Đổi trạng thái ở cổng IT** chỉ đưa ra các trạng thái máy chủ chấp nhận được (không có `new`, `triaged`, `pending_approval`, vì HO-007 quy định phải qua `triage` hoặc qua phê duyệt). Ticket `new` hiện khối phân loại thay cho khối đổi trạng thái.
- **Shadcn/ui**: chưa chạy CLI `shadcn` (cần mạng tới registry và hỏi tương tác); các thành phần `button`, `input`, `badge`, `card` viết tay theo đúng kiểu shadcn (`cva`, `@radix-ui/react-slot`, `cn`). Thêm thành phần phức tạp (dialog, dropdown) thì chạy CLI khi đó.
- **TypeScript 5.9.3**, không phải 7.x mới nhất: `openapi-typescript` yêu cầu `^5.x`, `typescript-eslint` yêu cầu dưới 6.1.
- Không có CSP và không dịch vụ hóa tệp tĩnh: build ra `frontend/dist`, việc FastAPI phục vụ `dist` (ARCHITECTURE §7) chưa làm (nằm ở backend).

## 4. Cách chạy và kiểm chứng
```
# Từ gốc repo. Cần Docker (PostgreSQL), uv, Node 24.
docker compose up -d db
cd backend
DB_NAME=helpdesk_web_dev uv run helpdesk-admin reset-db --database helpdesk_web_dev --yes
DB_NAME=helpdesk_web_dev DEMO_MODE=true uv run uvicorn helpdesk.api.app:app --port 8000
# cửa sổ khác
cd frontend
npm ci
npm run dev                 # http://localhost:5173, /api được proxy sang 127.0.0.1:8000
npm run api:sync            # sinh lại openapi.json và src/api/schema.d.ts khi API đổi
npm run typecheck && npm run lint && npm test && npm run build
```
- Kết quả thật (2026-12-17): `npm run typecheck` sạch; `npm run lint` sạch; `npm test`: `Test Files 7 passed (7)`, `Tests 88 passed (88)`; `npm run build`: đạt (`dist/assets/index-*.js` 496,14 kB, gzip 153,60 kB); `npm audit`: 0 vulnerabilities.
- **Chạy thật**: uvicorn (`DEMO_MODE=true`, database riêng `helpdesk_web_dev` đã seed) cùng `vite`:
  - `curl http://127.0.0.1:5173/api/health` qua proxy: 200, `{"status":"ok","demo_mode":true}`.
  - `GET /api/auth/demo-accounts` qua proxy 200; `POST /api/auth/demo-login` không có header CSRF: 403; có header: 200 và cookie `hd_session`; `GET /api/auth/me` với cookie đó: 200.
  - Trong trình duyệt tích hợp của ứng dụng: trang đăng nhập hiện danh sách persona demo; bấm đăng nhập nhanh một nhân viên IT vào được `/chat` với thanh điều hướng có "Cổng IT"; "Hội thoại mới" tạo hội thoại và vào `/chat/<id>`; luồng `GET /conversations/<id>/events` qua proxy trả 200 `text/event-stream`, khối đầu là `retry: 3000`; `/desk` hiện hàng đợi (trống) với bộ lọc; `/phone/<token>` trả JSON 200 với danh sách tin rỗng.
  - Đã tắt uvicorn và vite sau khi thử. Database `helpdesk_web_dev` còn lại trong container (không đụng `helpdesk`).
- **Thử làm sai code** (đảo hoặc bỏ điều kiện, chạy `vitest`, khôi phục; mỗi lần có test đỏ trừ hai dòng cuối):

| Quy tắc | Cách làm sai | Kết quả |
|---|---|---|
| CSRF header cho request đổi dữ liệu | đảo điều kiện method an toàn | bị bắt (7 test đỏ) |
| `credentials: "include"` | bỏ khỏi `fetch` | bị bắt (7 đỏ) |
| Link: phải bắt đầu bằng `/` | bỏ kiểm tra | bị bắt (1 đỏ) |
| Link: allowlist đường dẫn nội bộ | luôn trả đúng | bị bắt (3 đỏ) |
| Link: ký tự khoảng trắng, điều khiển, `\` | bỏ kiểm tra | bị bắt (1 đỏ) |
| Link: loại `//host` | bỏ riêng kiểm tra `//` | **sống sót, có chủ ý**: `//host` bị chặn bởi hai lớp trùng nhau (kiểm `//` và kiểm gốc `origin`), nên không tách được bằng test từng lớp. Bỏ cả hai thì bị bắt (1 đỏ) |
| Markdown: không tải ảnh ngoài | bỏ thành phần `img` | bị bắt (2 đỏ) |
| Markdown: link chỉ theo allowlist | thành phần `a` luôn tạo link | bị bắt (2 đỏ) |
| Markdown: `urlTransform` | bỏ `urlTransform` cùng thành phần `a` | bị bắt (3 đỏ). Hai lớp trùng nhau có chủ ý nên test mức hiển thị không tách được từng lớp |
| Markdown: `urlTransform` riêng lẻ | chỉ bỏ `urlTransform` (đã xuất `keepOnlyAllowed`, có unit test trực tiếp) | bị bắt (1 đỏ) |
| Bỏ tin rỗng của assistant | không lọc | bị bắt (2 đỏ) |
| Tải lại danh sách hội thoại | bỏ sau gửi tin, sau OTP, sau handoff (ba lần riêng) | mỗi lần bị bắt (1 đỏ) |
| Nhãn trích dẫn | không áp trong đoạn văn; hoặc nới mẫu `[MÃ#n]` | bị bắt (2 đỏ; 6 đỏ) |
| SSE nối lại với `Last-Event-ID` | bỏ header | bị bắt (1 đỏ) |
| SSE: sự kiện tiến trình (không có id) không dời con trỏ | gán id giả | bị bắt (1 đỏ) |
| Ô OTP chỉ hiện khi có `ui_action` | luôn hiện | bị bắt (3 đỏ) |
| `wantsOtp` chỉ nhận `otp_input` | nhận mọi action | bị bắt (1 đỏ) |
| Mã OTP không nằm trên URL | thêm `?code=` | bị bắt (1 đỏ) |
| Cổng IT chỉ cho `is_it_staff` | đảo điều kiện | bị bắt (2 đỏ) |
| Liên kết "Cổng IT" ẩn với người khác | luôn hiện | bị bắt (1 đỏ) |
| Nhận diện `409 conversation_busy` | đổi mã | bị bắt (2 đỏ) |
| Giữ lại chữ khi 409 | bỏ `onError` | bị bắt (1 đỏ) |
| Tín hiệu `password_change_required` | tắt | bị bắt (2 đỏ) |
| Buộc đổi mật khẩu trước khi vào trang khác | tắt | bị bắt (2 đỏ) |

- **Chưa kiểm chứng** (không được coi là đã chạy):
  - Gửi tin thật qua LLM trên trình duyệt: hiển thị dòng tiến trình thật, câu trả lời markdown thật, luồng OTP thật (ô OTP, nhập mã từ trang điện thoại, tiếp tục graph), nút "Gặp kỹ thuật viên", thẻ kết quả phê duyệt từ outbox. Các luồng này chỉ được thử với backend giả trong Vitest.
  - Thao tác ghi của cổng IT (nhận việc, phân loại, đổi trạng thái, ghi chú) và quyết định phê duyệt trên backend thật; mới thử hàng đợi trống.
  - Nối lại SSE sau 300 giây (server đóng luồng) trên trình duyệt thật; chỉ thử bằng test với `fetch` giả. Luồng SSE qua proxy Vite mới thấy khối `retry` đầu tiên, chưa thấy sự kiện thật.
  - Bố cục trên màn hình laptop thật ngoài khung trình duyệt tích hợp, màn hình hẹp (thanh bên của chat bị ẩn dưới 768 px), Firefox và Safari (dùng `TextDecoderStream`), truy cập bàn phím và đọc màn hình.
  - Hành vi với nhiều worker uvicorn (thuộc backend).

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- **API còn thiếu hoặc khó dùng** (không sửa backend theo ràng buộc; đề xuất cho người làm backend):
  1. Không có cách liệt kê hội thoại của người chưa đăng nhập: tải lại `/chat` mất hội thoại ẩn danh, chỉ vào lại được bằng đường dẫn có `public_id`. Cần `GET /conversations` cho cookie hội thoại, hoặc giao diện lưu `public_id` ở `sessionStorage`.
  2. Thẻ kết quả phê duyệt từ outbox hiện lại mỗi lần mở hội thoại, vì không có `Last-Event-ID` ban đầu thì máy chủ gửi mọi sự kiện "chưa được agent báo"; người xem không đánh dấu đã giao nên giao diện không tắt được. Cần dấu "đã xem" hoặc cho phép lấy `after_id` ban đầu.
  3. OpenAPI không mô tả luồng SSE: dạng sự kiện (`progress`, `ui_action`, `reply`, `approval_decided`, `ticket_status_changed`) giao diện phải tự định kiểu tay (`src/features/chat/events.ts`); đây là phần kiểu duy nhất không sinh từ OpenAPI.
  4. Nhiều trường là `string` thay vì enum trong schema: `priority`, `status`, `assigned_group` của các bản tóm tắt ticket, `ConversationOut.status`, `TurnOut.ui_action`, `DemoAccountOut.role`, `PhoneMessageOut.kind`, `TicketEventOut.event_type`, `ApprovalDetailOut.action_type` và `status`. `details` của phê duyệt và `payload` của sự kiện ticket là `object` tự do; giao diện phải đoán cấu trúc và nhãn tiếng Việt (`src/lib/format.ts`, `Shared.tsx`).
  5. `GET /approvals` chỉ trả yêu cầu đang chờ và không có loại hành động hay tiêu đề ticket (`ApprovalSummaryOut` thiếu `action_type`, `ticket_subject`); người duyệt không xem được lịch sử đã duyệt ngoài việc nhớ số.
  6. `GET /tickets` không phân trang; `GET /desk/tickets` không có tìm kiếm chữ, lọc theo người nhận ("của tôi") hay danh sách nhân viên IT để giao việc (chỉ có `claim` cho chính mình).
  7. Số yêu cầu chờ duyệt phải làm mới theo chu kỳ 30 giây từ `/auth/me`; không có kênh đẩy ngoài SSE theo hội thoại.
  8. `GET /messages` trả cả tin assistant có nội dung rỗng (lượt chỉ gọi tool); giao diện phải tự lọc. Đề xuất backend không trả hoặc đánh dấu.
  9. Trích dẫn chỉ là mẫu chữ `[MÃ#n]` trong câu trả lời; không có danh sách trích dẫn có cấu trúc (tên tài liệu, tiêu đề mục) nên nhãn chỉ hiện mã và số mục.
  10. Không có endpoint bỏ hay hủy yêu cầu duyệt, hủy ticket của người yêu cầu (đã ghi ở HO-007 mục 5). **Đã làm ở HO-027** (qua hủy ticket).
- Chưa làm ở giao diện: trang audit, danh bạ, quản trị, mở lại ticket của người yêu cầu, hiển thị trích dẫn tài liệu (FR-CHAT-05 mới có thẻ phê duyệt và trạng thái ticket), trang giới thiệu lúc hết hạn phiên 8 giờ (hiện chỉ chuyển về đăng nhập khi gọi API gặp 401).
- Chưa có test cho các màn hình ghi của cổng IT và trang đổi mật khẩu (chỉ phần chặn quyền và chuyển hướng).
- `openapi.json` và `schema.d.ts` được commit; quên chạy `npm run api:sync` sau khi API đổi sẽ làm kiểu lệch thật. Từ 2026-12-18, job `frontend` trong `.github/workflows/ci.yml` sinh lại hai file và báo lỗi nếu khác bản đã commit.
- CI cho `frontend/` (thêm 2026-12-18) chạy `npm ci`, kiểm lệch API, `typecheck`, `lint`, `test`, `build`. Chưa chạy `npm audit` và chưa có test trên trình duyệt thật.

## 6. Điểm cần chú ý cho người làm tiếp
- Mọi cuộc gọi đi qua `src/api/client.ts`; đừng gọi `fetch` ở nơi khác, trừ luồng SSE (`sse.ts`), nơi cũng đã gửi `credentials: "include"`.
- Thêm endpoint: chạy `npm run api:sync`, thêm hàm vào `endpoints.ts` (kiểu lấy từ `types.ts`); endpoint đổi dữ liệu phải dùng method POST để header CSRF tự được thêm.
- Văn bản từ agent: chỉ `SafeMarkdown` mới được hiển thị dạng markdown, và chỉ cho tin nhắn `assistant`. Mọi văn bản khác (kể cả tóm tắt AI) là chuỗi thường. Không bỏ `urlTransform` hay thành phần `img`/`a` khi nâng cấp `react-markdown`; chạy `SafeMarkdown.test.tsx`.
- Ô OTP: đừng thêm mã vào `react-query` (`queryKey`, `variables` hiện lưu trong mutation cache của TanStack Query trong thời gian mutation tồn tại; không ghi ra log nhưng có trong bộ nhớ trình duyệt).
- Danh sách "đổi trạng thái" ở cổng IT là bản sao quy tắc của máy chủ; đổi máy trạng thái ticket phía backend thì sửa `STATUS_CHOICES` trong `DeskPages.tsx`.
- Vite proxy giữ nguyên `Origin` của trình duyệt (`http://localhost:5173`), nằm trong `API_CORS_ORIGINS` mặc định; chạy giao diện ở cổng khác phải thêm origin đó vào cấu hình backend.

## 7. Bước tiếp theo đề xuất
- Chạy tay một lượt đủ trên trình duyệt thật với LLM thật (ngoài giờ cao điểm, có trần chi phí): xin quyền, OTP, phê duyệt, nhận và đóng ticket ở cổng IT.
- Cho FastAPI phục vụ `frontend/dist` (ARCHITECTURE §7) và đặt CSP.
- Xử lý các mục API ở mục 5, nhất là mục 1 và 2, rồi bỏ các chỗ giao diện phải đoán kiểu.
