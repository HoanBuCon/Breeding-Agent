# HO-045 — Xử lý các vấn đề tồn sau v0.4.0

> Ngày: 2026-12-24 · Nhánh `fix/open-issues`, `fix/keycloak-access-expiry` · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Đóng các lỗi, lỗ hổng và phần thiếu so với SRS còn lại sau khi tích hợp GLPI, Keycloak và tách service.
- Truy vết: BR-12, BR-13, BR-17, FR-ACCESS-05, FR-ID-05, FR-JML-01, FR-AUD-01, FR-TKT-06, NFR-COST-01, FR-INT-08, FR-INT-09, FR-IDP-08, ADR-017 mục 10; ADR-023 (môi trường đã kiểm).

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Địa chỉ nguồn | `api/client_address.py`, `API_TRUSTED_PROXIES` | `X-Forwarded-For` chỉ đọc khi kết nối tới từ proxy đã khai báo, đi từ phải sang. Từ nơi khác thì mọi yêu cầu có header này tính chung một nguồn |
| Đổi thiết bị nhận OTP | `services/desk/otp_device.py`, `policy/rules/br_17_device_change.py`, `ChangeDeviceDialog.tsx` | Chỉ `it_admin` trên cổng, từ ticket `account/mfa_device` đang mở, không tự đổi cho mình. Bắt buộc cách xác minh và ghi chú. Mã đang chờ bị hủy, thiết bị cũ nhận tin báo |
| Số điện thoại không trùng | `services/identity/phone.py` | Kiểm khi tiếp nhận và khi đổi thiết bị, gồm cả số của người đang được tạo ở Keycloak. Thông báo không nói số thuộc về ai |
| Quyền nhạy cảm hết hạn | `requests/actions/grant_access.py`, `services/requests/access_expiry.py` | 90 ngày, chỉ tài nguyên `sensitivity = sensitive`; tác vụ hệ thống gỡ và ghi audit `access.expire` |
| Quyền hết hạn với Keycloak | `services/integration/external_expiry.py`, job `access_expiry` trong `worker.py` | Worker gỡ qua thao tác hai bước. Tài khoản đặc quyền hoặc bị Keycloak từ chối thì có đúng một ticket cho IT_ADMIN |
| Người nghỉ việc | `services/requests/departure.py` | Phê duyệt đang chờ thành `expired`, yêu cầu danh mục thành `cancelled`, cùng giao dịch. Không đụng ticket sự cố |
| Hạn mức ẩn danh | `services/tickets/filing.py` | Bản ghi tự khắc phục có hạn mức riêng, không chiếm hạn mức ticket thật |
| Trace | `agent67/doc_qa`, `gateway/gateway.py`, `services/conversation/trace.py` | Mỗi truy vấn gửi đi truy xuất là một dòng con `doc_search` của `consult_documents` |
| Dấu vết người đọc | `services/oversight/` | Mở trace ghi `conversation.view_trace`, xuất CSV ghi `audit.export` |
| Ngân sách hội thoại | `agent67/runtime.py`, `LLM_CONVERSATION_TOKEN_BUDGET` | 600.000 token vào, kiểm trước khi bắt đầu lượt; hết thì chuyển kỹ thuật viên, không gọi LLM |
| GLPI | `GLPI_PUBLIC_URL`, `ticket_reply.py`, `ticket_views.py` | Link ticket dùng địa chỉ trình duyệt mở được; tối đa 20 lời trả lời mỗi người mỗi giờ; người yêu cầu không thấy tên đăng nhập GLPI, thay đổi từ GLPI ghi là của Bộ phận IT |
| Keycloak | `portal_login.py`, `helpdesk-admin unlink-identity` | Từ chối khi tên đăng nhập hai bên khác nhau; lệnh gỡ liên kết khi tài khoản được tạo lại |
| Giao diện | `UnsavedChangesGuard.tsx`, `HeaderSearch.tsx`, `table.tsx`, `vite.config.ts` | UI_DESIGN 1.5. Lần tải đầu của trang chủ 240 kB còn 200 kB (gzip, không tính font) |
| Log | `core/logging.py` | Tiếng Việt ghi thẳng khi stderr là UTF-8 |
| Trang trace | `api/schemas/trace.py` | Trước đây lỗi 500 khi hội thoại có thao tác đang chờ hệ thống ngoài |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Không có migration: `group_memberships.expires_at` và `tool_invocations.parent_invocation_id` đã có sẵn.
- **Prompt, schema tool và nội dung gửi model không đổi**, nên số đo đánh giá cũ vẫn dùng được. Bộ đánh giá không đếm dòng con `doc_search`.
- "Tài nguyên nhạy cảm" hiểu hẹp nhất: đúng giá trị `sensitive`. Quyền cấp trước bản này không bị gắn hạn. Xin lại khi còn quyền vẫn trả "đã có quyền", không gia hạn.
- Với Keycloak, việc gỡ dùng hành động `access.expire`, vốn chỉ kênh `system` được làm. BR-03 (chỉ tự gỡ quyền của mình) giữ nguyên. Thao tác dùng chung loại `revoke_access` với việc tự gỡ, để hai việc không chạy cạnh nhau và không cần migration; phân biệt bằng `params.expired_at`.
- Các con số 20 lời mỗi giờ và 600.000 token do người làm chọn; tài liệu gốc không quy định.
- Router dùng một route `*` của data router, cây `<Routes>` giữ nguyên: `useBlocker` chỉ cần data router, và router chỉ cho một blocker nên mọi form báo về một nơi chặn.
- Đã cập nhật SRS 0.5.9, INTEGRATION_SRS, ERD, ARCHITECTURE, AGENT_AND_POLICY, ADR-017, UI_DESIGN, INSTALL.

## 4. Cách chạy và kiểm chứng
```
cd backend && uv run pytest -m "not llm" -q
cd frontend && npx vitest run && npm run build
```
- Kết quả: backend 1767 passed, 9 skipped, 2 deselected (hai nhóm chạy song song: 1105 và 662) (bỏ qua vì model không có trong cache mặc định); frontend `231 passed`; `ruff`, `pyright`, `lint-imports` (10 hợp đồng), Prettier, ESLint sạch.
- Thử làm sai: mỗi quy tắc nghiệp vụ, bảo mật, chống ghi trùng và tranh chấp mới đều có test đỏ khi bỏ điều kiện. Vài điều kiện lúc đầu không test nào bắt được: đã bổ sung test, hoặc bỏ điều kiện nếu thừa.
- Chạy thật trên Windows, CSDL riêng, API thật, trình duyệt nhân Chromium (1366 và 375 px, chế độ tối):
  - 88 yêu cầu mở hội thoại mang địa chỉ giả, chỉ 20 được nhận (đúng trần), gồm 40 yêu cầu gửi tới bản chạy thiếu `--no-proxy-headers`;
  - `it_agent` đổi thiết bị bị từ chối, `it_admin` đổi được, ghi chú có số điện thoại bị từ chối;
  - duyệt quyền nhạy cảm có hạn 90 ngày, chỉnh cho quá hạn thì `run-housekeeping` gỡ, chạy lại không gỡ nữa;
  - rời trang khi còn chữ thì được hỏi; xem trace và xuất CSV có dòng nhật ký;
  - một câu hỏi với LLM thật (3 lời gọi, 0,0013 USD) có dòng `doc_search` trong trace.
- Chạy thật với Keycloak 26.8.4: worker gỡ hai quyền quá hạn, giữ quyền còn hạn, chạy lại không gỡ trùng; tắt Keycloak thì không đổi gì; tài khoản tạo lại bị từ chối đăng nhập cho tới khi chạy `unlink-identity`; tên đăng nhập lệch bị từ chối.
- Chạy thật với GLPI 12.0.3: link ticket dùng `GLPI_PUBLIC_URL`, người yêu cầu không thấy tên đăng nhập kỹ thuật viên, gửi 22 lời thì 20 lời được nhận và có đủ ở GLPI.
- Container `core` bằng Docker Compose: kết nối thẳng thì mọi client chung một nguồn (trần 20); khai báo gateway trong `API_TRUSTED_PROXIES` thì hai mạng giả lập bằng header có hạn mức riêng (40 trên 48 yêu cầu được nhận).
- **Chưa kiểm chứng:** một reverse proxy thật (mới gửi header thay cho nó); tài khoản đặc quyền có quyền hết hạn trên Keycloak thật (có test với bản giả); các môi trường ở ADR-023.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Chế độ Keycloak: tài khoản không còn trên Keycloak thì quyền hết hạn không gỡ được, worker ghi cảnh báo mỗi lượt và không tạo ticket.
- Chế độ `simulated`: quyền hết hạn chỉ bị gỡ khi tác vụ chạy, lúc API khởi động hoặc khi gọi `run-housekeeping`. Muốn đúng ngày thì đặt lịch cho lệnh này.
- Đường dẫn GLPI đã lưu từ trước chỉ đổi khi ticket đó có thay đổi bên GLPI.
- `unlink-identity` không ngắt phiên cổng đang mở.
- Ticket `mfa_device` của người ẩn danh không có người yêu cầu nên không đổi thiết bị từ ticket đó được.
- Chữ đang gõ ở ô chat không được cảnh báo khi rời trang.
- Trên Windows, stderr chuyển hướng ra file mà không đặt `PYTHONUTF8=1` vẫn ghi `\uXXXX`.

## 6. Điểm cần chú ý cho người làm tiếp
- Đếm lời gọi tool ở đâu cũng phải thêm `parent_invocation_id IS NULL`.
- Thứ tự khóa khi cho nghỉ việc: hạn mức của người, yêu cầu phê duyệt, nhân viên và tài khoản, rồi ticket. Đổi thứ tự sẽ deadlock với `approvals.decide`; có test giữ thứ tự này.
- Đặt sau reverse proxy phải khai báo `API_TRUSTED_PROXIES` và giữ `--no-proxy-headers`, nếu không mọi người dùng chung một hạn mức theo nguồn.
- `ActionType` mới mà không có rule thì `PolicyEngine` cho qua: luôn thêm rule dạng invariant cho mọi kênh.

## 7. Bước tiếp theo đề xuất
- Thử với một reverse proxy thật khi triển khai.
