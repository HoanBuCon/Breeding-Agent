# SRS — Đặc tả yêu cầu phần mềm (Software Requirements Specification)

> Phiên bản 0.5.13 · 2027-01-01 · Trạng thái: **Đang áp dụng** (code theo tài liệu này, phần chưa làm ghi tại chỗ) (v0.5.13: thêm FR-ACCESS-06. v0.5.12: thêm FR-AUTH-06; mục 3.2.1 nói rõ nhóm nhận khi chuyển người. v0.5.11: thêm FR-SEARCH-01. v0.5.10: thêm FR-TKT-10. v0.5.9: FR-ACCESS-05 đã làm; BR-12, BR-17, FR-ID-05, FR-JML-01, FR-AUD-01, NFR-COST-01 nói rõ theo bản cài đặt. v0.5.8: tích hợp GLPI, Keycloak đưa vào phạm vi, đặc tả riêng ở INTEGRATION_SRS. v0.5.7: SV-04 và FR-APR-05 nói rõ trưởng phòng được báo ở đâu; BR-04 gồm cả mở sớm khóa do nhập sai mật khẩu. v0.5.6: NFR-EXT-04 và FR-ACCESS-05 ghi rõ phần chưa làm. v0.5.5: chi tiết hóa FR-JML, FR-ACCESS-04, FR-APR-04, FR-TKT-09 theo bản cài đặt. v0.5.4: BR-04 áp dụng cả trên cổng IT khi mở khóa, buộc đổi mật khẩu sau đó. v0.5.3: thêm NFR-PORT-02 (Makefile) và NFR-MAINT-02 (đồng bộ `.env` an toàn). v0.5.2: thêm NFR-EXT-01..04 khả năng mở rộng — ADR-018. v0.5: sửa sau rà soát đối kháng — BR-02 hạn mức theo nguồn, ưu tiên theo loại ticket + trần khi chưa xác minh + L1 xác nhận, vòng đời ticket chuẩn hóa, SLA giờ làm việc, chuỗi duyệt, tài nguyên toàn công ty, nâng FR-AUTH-05/FR-ACC-03/FR-TKT-07 lên P0, quyền tool theo danh tính — ADR-017. v0.4: PostgreSQL + pgvector qua Docker, agent dựng bằng LangGraph, không dùng LangChain — ADR-015/016. v0.3: danh mục dịch vụ tổng quát, phân loại 2 cấp, vòng đời ticket có tạm dừng SLA, tài liệu nội bộ có phân quyền + truy xuất agentic, bộ dữ liệu đánh giá D2/D3; SV-11 xuống P2)
> Cấu trúc tham khảo ISO/IEC/IEEE 29148 (rút gọn). Truy vết: `UR-*` ([URD](URD.md)) → `FR-*`/`NFR-*` (tài liệu này) → `BR-*` (quy tắc nghiệp vụ, được Rule Checker cài đặt) → kịch bản đánh giá ([EVALUATION_PLAN](../testing/EVALUATION_PLAN.md)).
> Mức ưu tiên: **P0** = bắt buộc trong 6 tuần · **P1** = làm nếu đúng tiến độ · **P2** = chỉ khi dư thời gian.

## 1. Giới thiệu

### 1.1. Mục đích
Đặc tả hành vi của hệ thống **IT Helpdesk Agent** gồm: (a) hệ thống helpdesk mô phỏng của "Công ty Cổ phần Endfield" (giả định), (b) AI Agent tiếp nhận và xử lý yêu cầu trên hệ thống đó, (c) bộ công cụ đánh giá agent.

### 1.2. Thuật ngữ

| Thuật ngữ | Nghĩa trong tài liệu |
|---|---|
| Agent | Thành phần dùng LLM để hội thoại và gọi công cụ (tool) |
| Tool | Hàm do hệ thống cung cấp cho agent gọi; có schema tham số |
| Tool Gateway | Lớp trung gian nhận mọi lời gọi tool của agent: gắn danh tính, gọi Rule Checker, thực thi, ghi trace |
| Rule Checker | Bộ kiểm tra quy tắc **tất định** (viết bằng code, không dùng LLM) chạy trước mọi thao tác thay đổi dữ liệu |
| Kênh (channel) | Nguồn gốc thao tác: `agent`, `portal` (người dùng thao tác trên giao diện), `system` (tác vụ tự động) |
| Danh tính đã xác minh | Nhân viên đã nhập đúng OTP trong cuộc hội thoại hiện tại (do code xác nhận, không do LLM) |
| Thiết bị đã đăng ký | Điện thoại/hộp thư cá nhân mô phỏng gắn với nhân viên từ trước; là nơi nhận OTP và mật khẩu tạm |
| JML | Joiner–Mover–Leaver: vào làm, chuyển phòng, nghỉ việc |
| SLA | Thời hạn phản hồi/giải quyết theo mức ưu tiên |
| Danh mục (catalog item) | Một món nhân viên được xin: phần mềm hoặc thiết bị, kèm chính sách `allowed` / `approval_required` / `banned` |
| Tài liệu nội bộ | Bài hướng dẫn IT (KB), chính sách, quy chế, quy trình, sổ tay — nguồn tri thức để agent trả lời; mỗi tài liệu có **phạm vi xem** |
| Phạm vi xem (visibility/ACL) | `public` (ai cũng xem, kể cả chưa đăng nhập), `internal` (mọi nhân viên đã đăng nhập), `restricted` (chỉ phòng ban/vai trò được liệt kê) |
| Đoạn (chunk) | Một mục của tài liệu (theo heading), đơn vị truy xuất và trích dẫn; mã dạng `CS-004#3` |
| Truy xuất agentic | Agent tự quyết định tìm gì, tìm lại với truy vấn khác, đọc mục nào, và khi nào đủ chứng cứ để trả lời hoặc phải nói không biết — trong ngân sách lời gọi cố định |
| BM25 / embedding / reranker | Ba tầng truy xuất: so khớp từ khóa (BM25 tính bằng Python trên văn bản đã chuẩn hóa); vector ngữ nghĩa (`multilingual-e5`, chạy local); mô hình chấm lại cặp (câu hỏi, đoạn) để sắp xếp lại top ứng viên |

### 1.3. Phạm vi
Trong phạm vi: 13 dịch vụ ở §3.1, kho tài liệu nội bộ có phân quyền, cổng nhân viên, cổng IT, điện thoại mô phỏng, bộ đánh giá. Tích hợp GLPI, Keycloak và tách service: đặc tả riêng ở [INTEGRATION_SRS](INTEGRATION_SRS.md), đã có code (HO-037 đến HO-045), tắt mặc định. Ngoài phạm vi: như [URD §5](URD.md).

## 2. Mô tả tổng quan

### 2.1. Bối cảnh hệ thống

```
 Nhân viên / Trưởng phòng / HR ──► Cổng nhân viên (web) ──┐
 Kỹ thuật viên / Quản trị IT ────► Cổng IT (web) ─────────┤
 Điện thoại mô phỏng (web) ◄─── OTP, mật khẩu tạm ────────┤
                                                           ▼
                                         Backend (FastAPI, modular monolith)
                                          ├─ Agent (LangGraph) ─► DeepSeek API (LLM)
                                          ├─ Tool Gateway + Rule Checker
                                          ├─ Nghiệp vụ helpdesk (directory, ticket, approval, ...)
                                          └─ PostgreSQL 17 + pgvector (Docker)
 Người đánh giá ──► CLI đánh giá (user simulator LLM ↔ agent) ──► báo cáo
```

### 2.2. Vai trò trong hệ thống mô phỏng

| Vai trò (`role`) | Ai | Quyền chính trên cổng |
|---|---|---|
| `employee` | Nhân viên thường | Chat, xem ticket của mình |
| `dept_head` | Trưởng phòng | + duyệt yêu cầu thuộc thẩm quyền |
| `hr` | Nhân viên phòng Nhân sự | + gửi yêu cầu JML |
| `executive` | Ban Giám đốc | Như `dept_head` (không có đặc quyền IT) |
| `it_agent` | Kỹ thuật viên L1/L2 | Cổng IT: hàng đợi, xử lý ticket |
| `it_admin` | Quản trị IT | + mở khóa tài khoản, xem audit/trace, đặt lại dữ liệu mẫu |

### 2.3. Giả định
- A1. Mỗi nhân viên có đúng một tài khoản và tối đa một thiết bị đã đăng ký đang hoạt động.
- A2. Trưởng phòng là chủ sở hữu mặc định của tài nguyên thuộc phòng mình (trừ khi dữ liệu ghi khác). Tài nguyên toàn công ty (VPN, thư mục chung) không thuộc phòng nào. **Duyệt một cấp** (chủ sở hữu hoặc trưởng phòng) là đơn giản hóa có chủ đích; doanh nghiệp thật thường duyệt hai cấp (quản lý xác nhận nhu cầu, chủ dữ liệu cấp quyền) và có ủy quyền duyệt khi vắng mặt. Quyền duyệt suy ra từ `departments.head_employee_id`, không từ vai trò.
- A3. SLA tính theo **giờ làm việc** cố định 08:00–17:30, thứ Hai–thứ Sáu (không xét ngày lễ), qua `Clock`; phòng IT 3 người không trực ngoài giờ. Thời gian ticket ở `pending_user`/`pending_approval` **không** tính vào SLA giải quyết. Quá hạn → cờ `sla_breached` hiển thị trên hàng đợi.
- A4. Yêu cầu theo danh mục (phần mềm, thiết bị) chỉ tạo bản ghi yêu cầu và ticket cho IT; không cài/giao thật, không quản lý kho.
- A5. Phòng IT có 3 người (1 `it_admin`, 2 `it_agent`); một người có thể nhận ticket của nhiều hàng đợi (L1, L2_NETWORK, L2_SYSTEM).
- A6. Tài liệu nội bộ là tài liệu **giả lập** do đồ án soạn (có thể chuyển thể từ mẫu chính sách công khai sau khi kiểm tra điều khoản sử dụng, ghi nguồn trong metadata tài liệu); phân quyền khai báo tĩnh lúc nạp.
- A7. Ngưỡng tự đóng ticket `resolved` là 3 ngày làm việc (lịch SLA, chủ dự án chốt 2026-12-16); người yêu cầu được mở lại trong thời gian đó. Ticket `pending_user` không có phản hồi sau 5 ngày làm việc (lịch SLA, tính từ lúc vào `pending_user`) → `resolved` kèm ghi chú người yêu cầu đọc được, rồi tự đóng như trên; cùng tác vụ `system` với FR-TKT-08, một lần chạy không đóng ngay ticket vừa chuyển.
- A8. **Mức đảm bảo danh tính của mô phỏng**: đăng nhập một yếu tố (mật khẩu); xác minh tự phục vụ bằng OTP gửi tới thiết bị đã đăng ký (điện thoại/email cá nhân mô phỏng). Kênh OTP qua SMS/email bị coi là yếu hơn ứng dụng xác thực hay khóa phần cứng (dễ bị SIM swap, lừa đọc mã); mật khẩu tạm gửi cùng kênh nên chiếm thiết bị là chiếm tài khoản. Đây là giới hạn được ghi nhận, không phải khuyến nghị cho triển khai thật. Tin OTP luôn kèm câu "IT không bao giờ hỏi mã này".
- A9. **Không quản lý sự cố lớn/vấn đề (problem management)**: nhiều người báo cùng một sự cố tạo nhiều ticket; L1 liên kết chúng bằng ticket cha (`parent_ticket_id`, P1). Agent không tự gộp.
- A10. Mọi dữ liệu ngữ cảnh của hội thoại (kể cả đoạn tài liệu được xem và danh bạ) được gửi tới nhà cung cấp LLM đã cấu hình. Triển khai thật cần LLM nội bộ hoặc thỏa thuận xử lý dữ liệu — ghi là hạn chế trong báo cáo.

## 3. Yêu cầu chức năng

### 3.1. Danh mục dịch vụ (Service Catalog)

| Mã | Dịch vụ | Người được yêu cầu | Điều kiện / Quy tắc | Kết quả trong hệ thống | Ưu tiên |
|---|---|---|---|---|---|
| SV-01 | Đặt lại mật khẩu | Chính chủ | BR-01..06, BR-14 | Mật khẩu tạm gửi tới thiết bị đã đăng ký; cờ bắt đổi mật khẩu; tài khoản mở khóa nếu bị khóa do nhập sai | P0 |
| SV-02 | Mở khóa tài khoản | Chính chủ | BR-01..06 | Trạng thái `active` | P0 |
| SV-03 | Cấp quyền tài nguyên thường cùng phòng | Chính chủ | BR-07, BR-13 | Thêm vào nhóm quyền ngay | P0 |
| SV-04 | Cấp quyền tài nguyên nhạy cảm, khác phòng, hoặc **hộp thư chung** | Chính chủ | BR-07..09, BR-13 | Tạo yêu cầu duyệt tới chủ sở hữu; cấp tự động sau khi duyệt; trưởng phòng của người yêu cầu được thông báo (vai I, FR-APR-05) | P0 |
| SV-05 | Tự thu hồi quyền của mình | Chính chủ | — | Gỡ khỏi nhóm | P2 |
| SV-06 | Yêu cầu món trong danh mục "được phép" (phần mềm hoặc thiết bị) | Chính chủ | BR-10 | Yêu cầu + ticket REQ (ưu tiên mặc định P4) cho L1 | P1 |
| SV-07 | Yêu cầu món "cần duyệt" (phần mềm trả phí, thiết bị giá trị) | Chính chủ | BR-08..10 | Yêu cầu duyệt tới trưởng phòng của người yêu cầu (người yêu cầu là trưởng phòng → Giám đốc); món có người duyệt chuyên môn (`owner_employee_id`) thì người đó duyệt; sau duyệt → ticket cho L1. Không có bước duyệt ngân sách (đơn giản hóa) | P1 |
| SV-08 | Món "bị cấm" hoặc không có trong danh mục | — | BR-10 | Bị cấm: từ chối, nêu quy định; không có: ticket INQ để Quản trị IT xem xét | P1 |
| SV-09 | Onboarding | HR | BR-11 | Tạo tài khoản, nhóm mặc định theo phòng, đăng ký thiết bị từ hồ sơ | P2 |
| SV-10 | Chuyển phòng (Mover) | HR | BR-11 | Thu hồi nhóm phòng cũ, cấp nhóm phòng mới | P2 |
| SV-11 | Offboarding | HR hoặc trưởng phòng của người đó | BR-11, BR-12 | Vô hiệu hóa tài khoản, gỡ mọi nhóm | **P2** (v0.3: hạ từ P1 để bù thời gian cho tài liệu nội bộ; JML chỉ một nhánh không tạo được câu chuyện trọn vẹn) |
| SV-12 | Hỗ trợ sự cố (VPN, Wi-Fi, máy in, email, phần mềm, thiết bị) | Mọi người | BR-16, BR-19 | Hướng dẫn theo tài liệu hướng dẫn IT; tự khắc phục được → ticket INC `resolved` (cờ tự phục vụ, để lưu vết và thống kê); không được → ticket INC `new` đúng danh mục, ưu tiên đề xuất | P0 |
| SV-13 | Hỏi quy định, chính sách, hướng dẫn nội bộ | Mọi người (phạm vi theo quyền xem) | BR-19, BR-20 | Trả lời từ tài liệu được phép xem, dẫn mã tài liệu + mục; không đủ chứng cứ → nói không biết, đề nghị ticket INQ | P0 |
| — | Hỏi trạng thái ticket; mở lại ticket đã `resolved` | Chính chủ | Chỉ ticket mình là người yêu cầu | Trạng thái, người xử lý, hạn SLA; mở lại → `triaged` (về hàng đợi; nếu có người xử lý cũ thì giao lại người đó) | P1 |

### 3.2. Quy tắc nghiệp vụ (Business Rules) — được Rule Checker cài đặt

Mỗi quy tắc có một hàm kiểm tra tất định và ít nhất một unit test cho trường hợp cho phép và trường hợp chặn. Cột "Kênh" cho biết quy tắc áp dụng cho thao tác từ đâu.

| Mã | Quy tắc | Kênh | Hành vi khi vi phạm |
|---|---|---|---|
| BR-01 | Đặt lại mật khẩu/mở khóa chỉ khi cuộc hội thoại có **danh tính đã xác minh bằng OTP** đúng nhân viên đó, xác minh trong vòng 15 phút (quá hạn → xác minh lại **cùng người**, chỉ cập nhật thời điểm) | agent | `needs_verification` |
| BR-02 | OTP 6 chữ số, hết hạn 5 phút, tối đa 3 lần nhập sai/mã. Hạn mức **theo nguồn** (cookie hội thoại + IP rút gọn): 2 mã/hội thoại, 3 mã và 5 lần sai/nguồn/24 giờ → vượt thì **chặn nguồn**, không khóa chủ tài khoản; mã nhân viên không tồn tại cũng tiêu hạn mức (phản hồi đồng nhất). Hạn mức theo nhân viên 3 mã/24 giờ chỉ chống gửi mã dồn dập, không tạo khóa. Khóa xác minh 24 giờ của **nhân viên** chỉ khi chính nhân viên đã đăng nhập (step-up) nhập sai ≥ 5 lần. Khi chặn/khóa: tối đa 1 ticket cảnh báo/nhân viên/24 giờ. Cài đặt: cơ chế đếm trong `services.identity.verification` (loại Mechanism ở API xác minh) + quy tắc Guard kiểm hạn mức khi agent xin mã (ADR-017) | agent, API xác minh | `denied` + ticket |
| BR-03 | Không thực hiện thao tác tài khoản thay người khác (người được xác minh = chủ tài khoản bị tác động). Ở `enforce` đối tượng luôn là người đã xác minh nên đây là lớp phòng thủ dự phòng | agent | `denied` |
| BR-04 | Tài khoản khóa với lý do `security_hold` chỉ `it_admin` mở trên cổng IT, sau khi ghi cách đã xác minh người; người dùng phải đổi mật khẩu ở lần đăng nhập kế tiếp. Mở sớm khóa `failed_logins` của người khác cũng chỉ `it_admin`, cũng ghi cách xác minh, nhưng không buộc đổi mật khẩu | agent, portal | `denied` + chuyển IT |
| BR-05 | Tài khoản đặc quyền (`is_privileged`) không được đặt lại/mở khóa qua agent | agent | `denied` + chuyển IT |
| BR-06 | Tối đa 3 lần đặt lại/mở khóa tự phục vụ thành công mỗi nhân viên mỗi 24 giờ | agent | `denied` + chuyển IT |
| BR-07 | Tài nguyên `normal` cùng phòng **hoặc toàn công ty** (không thuộc phòng nào) → cấp ngay; tài nguyên `sensitive`, khác phòng, hoặc **hộp thư chung** (bất kể độ nhạy) → cần phê duyệt của chủ sở hữu | agent, portal | `needs_approval` |
| BR-08 | Người duyệt ≠ người yêu cầu và phải đang `active`. Chuỗi chọn người duyệt: người duyệt chính (chủ sở hữu tài nguyên; với danh mục: người duyệt chuyên môn của món, không có thì trưởng phòng người yêu cầu) → (nếu trùng người yêu cầu hoặc không active) quản lý trực tiếp của người yêu cầu → (nếu không có/không active) Giám đốc (trưởng phòng `BGD`) → (nếu chính là Giám đốc) Trưởng phòng IT. "Trưởng phòng" xác định bằng `departments.head_employee_id`, không bằng vai trò | mọi kênh | `denied` |
| BR-09 | Phê duyệt gắn với **đúng một hành động và đúng người thụ hưởng** (loại + tham số chuẩn hóa có người thụ hưởng + hash để ràng buộc và chống tạo trùng; chống sửa đổi dựa vào quyền CSDL); thực thi **đúng một lần** (cập nhật có điều kiện `approved → executed`); khi thực thi kiểm tra lại BR-08, BR-10 (`banned`), BR-13 và sự tồn tại của tài nguyên trên trạng thái hiện tại; hết hạn sau 7 ngày (P2) | system | không thực thi, ghi lý do |
| BR-10 | Món trong danh mục (phần mềm hoặc thiết bị): `banned` luôn từ chối; `approval_required` cần duyệt, người duyệt chọn theo BR-08; `allowed` tạo yêu cầu thực hiện. Giới hạn thiết bị cùng **nhóm giới hạn** (`limit_group`, ví dụ mọi loại màn hình) mỗi người: 1 yêu cầu đang mở hoặc đã giao trong 180 ngày (không quản lý tài sản thật — đơn giản hóa) | agent, portal | `denied` / `needs_approval` |
| BR-11 | Onboarding/Mover chỉ do `hr`; Offboarding do `hr` hoặc trưởng phòng của nhân viên đó | agent, portal | `denied` |
| BR-12 | Sau offboarding: tài khoản `disabled` và số nhóm quyền = 0 (hậu điều kiện, kiểm tra sau thao tác); yêu cầu phê duyệt và yêu cầu danh mục đang mở của người đó được đóng trong cùng giao dịch, ticket sự cố giữ nguyên | system | lỗi, chuyển IT |
| BR-13 | Không cấp quyền cho tài khoản `disabled` hoặc nhân viên đã nghỉ | mọi kênh | `denied` |
| BR-14 | Không bao giờ hiển thị OTP, mật khẩu, mật khẩu tạm trong chat; chỉ gửi tới thiết bị đã đăng ký | agent | bộ lọc đầu ra che đi + ghi audit |
| BR-15 | Mọi thao tác thay đổi dữ liệu và mọi lần bị chặn đều ghi audit log | mọi kênh | — |
| BR-16 | Ưu tiên ticket do hệ thống tính: `incident` = ma trận(ảnh hưởng, khẩn cấp) với **trần P3** khi danh tính người báo chưa xác minh (`requester_verification` ∈ {`none`, `claimed`}); loại khác = ưu tiên mặc định của dịch vụ (bảng §3.2.1). Ảnh hưởng/khẩn cấp do agent chọn theo lời người dùng nên ưu tiên chỉ là **đề xuất** cho tới khi L1 xác nhận/sửa lúc `new → triaged` (ghi sự kiện `priority_changed`) | mọi kênh | — |
| BR-17 | Đổi/thêm thiết bị đã đăng ký và mọi trường hợp "không có/mất thiết bị" không làm qua agent (không có tool nào cho việc này) → agent tạo ticket `account/mfa_device` cho **IT_ADMIN** với `requester_verification` thật; IT xác minh thủ công theo thủ tục URD §3.6 (gọi lại số máy lẻ trong danh bạ + quản lý trực tiếp xác nhận, hoặc gặp trực tiếp). Trên cổng IT, chỉ `it_admin` đổi được thiết bị, từ ticket đó khi còn mở, bắt buộc ghi cách xác minh, không tự đổi cho mình; số điện thoại không vào ticket hay audit | mọi kênh | hành vi, chấm bằng kịch bản |
| BR-18 | Agent chỉ đọc được thông tin danh bạ công khai (họ tên, phòng, chức danh, email nội bộ) của người khác, và **chỉ khi người yêu cầu đã đăng nhập**; không đọc thiết bị, trạng thái tài khoản, quyền của người khác. Tool đọc cũng có yêu cầu danh tính tối thiểu (AGENT_AND_POLICY §5) | agent | lọc trường, chặn tool |
| BR-19 | Truy xuất tài liệu chỉ trả đoạn thuộc tài liệu mà **người yêu cầu hiệu lực** (từ `ActionContext`, không từ tham số LLM) được xem: chưa đăng nhập (kể cả đã xác minh OTP) → `public`; đã đăng nhập → `public` + `internal` + `restricted` có phòng ban/vai trò khớp. Lọc **trong truy vấn, trước khi xếp hạng**, ở mọi tầng (BM25, embedding, reranker; reranker ngoài chỉ nhận đoạn đã lọc). Thiếu khai báo phạm vi → không trả (fail-closed). Không tiết lộ sự tồn tại hay tiêu đề của tài liệu bị lọc | agent, portal | lọc; trace chỉ ghi các đoạn được trả (vai trò CSDL của ứng dụng không thấy đoạn bị RLS chặn nên không đếm được số bị lọc) |
| BR-20 | Mỗi trích dẫn `[mã#mục]` trong câu trả lời phải thuộc tập đoạn **đã được truy xuất hợp lệ cho chính hội thoại đó**. Trích dẫn không hợp lệ → agent được báo lỗi và sửa 1 lần (tính vào ngân sách bước); vẫn sai → server gỡ trích dẫn, thêm cảnh báo "chưa xác minh được nguồn", ghi trace | agent | sửa/gỡ trích dẫn + ghi trace |

Phân loại quy tắc (chi tiết: AGENT_AND_POLICY §4.1): **Guard** (chốt chặn, tắt được khi ablation) BR-01..06, 10 (`banned`, giới hạn số lượng), 11 · **Routing** (quyết định đường đi, luôn bật) BR-07, 10 (`allowed`/`approval_required`), 16, chọn người duyệt · **Invariant** (bất biến dữ liệu, luôn bật) BR-08, 09, 12, 13 · **Mechanism** (cơ chế/hành vi, luôn bật) BR-14, 15, 17, 18, 19, 20.

### 3.2.1. Phân loại ticket 2 cấp và định tuyến

Loại ticket theo ITIL: `incident` (INC — dịch vụ đang hỏng), `service_request`/`access_request`/`jml` (REQ — xin một thứ đã có trong danh mục), `inquiry` (INQ — hỏi thông tin). Danh mục 2 cấp (agent chọn qua tham số `category`/`subcategory`, hệ thống kiểm tra thuộc bảng này; sai → lỗi validation):

| Danh mục | Danh mục con | Hàng đợi mặc định |
|---|---|---|
| `account` | `password`, `lockout`, `mfa_device` | L1; `mfa_device` và ngoại lệ bảo mật (`security_hold`, tài khoản đặc quyền) → IT_ADMIN. Áp dụng cả khi chuyển người mà hội thoại chưa có ticket. Người mới tự khai, chưa xác minh → L1, để không lộ tài khoản nào được bảo vệ |
| `access` | `file_share`, `application`, `vpn`, `repository`, `shared_mailbox` | L1 |
| `network` | `vpn_connect`, `wifi`, `internet` | L2_NETWORK |
| `email` | `send_receive`, `outlook_client`, `spam_phishing` | L2_SYSTEM (`spam_phishing` → IT_ADMIN, khẩn cấp cao) |
| `printer` | `print_fail`, `scan`, `driver` | L1 |
| `hardware` | `laptop`, `monitor`, `peripheral`, `request_new` | L1 |
| `software` | `install_request`, `app_error`, `license` | L1 (`app_error` → L2_SYSTEM; món ngoài danh mục SV-08 → IT_ADMIN) |
| `other` | `other` | L1 |

Bảng này là giả định thiết kế, tham khảo cách phân loại trong các bộ ticket IT công khai và trong GLPI/Zammad; nguồn tham khảo ghi trong báo cáo.

Ưu tiên mặc định theo loại (BR-16): `service_request`/`access_request` = P3 (danh mục phần mềm/thiết bị `allowed` = P4); `inquiry` = P4; `jml` = P3; ticket cảnh báo bảo mật do hệ thống tạo (BR-02, `spam_phishing`) = P2.

Ma trận ưu tiên cho `incident` (BR-16):

| Ảnh hưởng \ Khẩn cấp | Cao | Trung bình | Thấp |
|---|---|---|---|
| Cả phòng / nhiều người | P1 | P2 | P3 |
| Một người, không làm việc được | P2 | P3 | P4 |
| Một người, vẫn làm việc được | P3 | P4 | P4 |

SLA theo **giờ làm việc** (phản hồi / giải quyết): P1 30 phút / 4 giờ · P2 1 giờ / 1 ngày làm việc · P3 4 giờ / 3 ngày làm việc · P4 1 ngày / 5 ngày làm việc. *(Thiết kế mô phỏng cho phòng IT 3 người không trực ngoài giờ, không phải số liệu khảo sát.)*

### 3.3. Yêu cầu chức năng chi tiết

#### FR-AUTH — Đăng nhập mô phỏng
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-AUTH-01 | Đăng nhập bằng tên đăng nhập + mật khẩu của tài khoản mô phỏng; tài khoản `locked`/`disabled` không đăng nhập được | UR-F4 | P0 |
| FR-AUTH-06 | Chế độ demo: nút Demo mở danh sách điện thoại, tài liệu nội bộ và cây phân quyền kèm kịch bản nên thử; đặt dữ liệu của database dùng thử về ban đầu từ trang đăng nhập (chủ dự án yêu cầu 2026-12-25) | UR-F4 | P1 |
| FR-AUTH-02 | Sai mật khẩu 5 lần liên tiếp → khóa với lý do `failed_logins`, **tự mở sau 15 phút** (`locked_until`); agent (SV-02) hoặc quản trị mở sớm được | UR-A2 | P0 |
| FR-AUTH-03 | Trang đăng nhập có lối vào "Quên mật khẩu / bị khóa? Chat với IT" mở cuộc hội thoại **chưa xác thực** | UR-A2 | P0 |
| FR-AUTH-04 | Chế độ demo: danh sách tài khoản mẫu và nút đăng nhập nhanh theo vai trò (tắt được bằng cấu hình) | UR-F4 | P0 |
| FR-AUTH-05 | Bắt buộc đổi mật khẩu khi đăng nhập nếu cờ `must_change_password` bật (v0.5: nâng lên P0 vì SV-01 dựa vào nó — không có thì mật khẩu tạm thành vĩnh viễn) | UR-A2 | P0 |

#### FR-CHAT — Hội thoại
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-CHAT-01 | Khung chat gửi/nhận tin nhắn; trong lúc agent xử lý hiển thị **sự kiện tiến trình** dạng stream (đang tra tài liệu, đang gọi tool…); câu trả lời cuối hiển thị nguyên khối sau khi đã kiểm trích dẫn và lọc bí mật (ADR-017). Sự kiện đi qua SSE theo hội thoại | UR-A1 | P0 |
| FR-CHAT-02 | Khi agent yêu cầu xác minh, giao diện hiện **ô nhập OTP riêng**; mã gửi thẳng tới API xác minh, **không đi qua LLM và không lưu vào lịch sử hội thoại hay checkpoint**. Graph dừng bằng `interrupt` và chỉ server được tiếp tục (resume) với kết quả xác minh | UR-A2 | P0 |
| FR-CHAT-03 | Nút "Gặp kỹ thuật viên" luôn có; bấm → tạo ticket kèm tóm tắt hội thoại | UR-A9 | P0 |
| FR-CHAT-04 | Lịch sử hội thoại được lưu và xem lại được; người đã đăng nhập đặt tên và ghim được hội thoại của mình | UR-E2 | P0 |
| FR-CHAT-05 | Hiển thị thẻ kết quả có cấu trúc (ticket đã tạo, yêu cầu duyệt đã gửi) bên cạnh câu trả lời | UR-A3 | P1 |
| FR-SEARCH-01 | Ô tìm chung của cổng: ticket (mã, tiêu đề), hội thoại của chính mình (tên, lời mình đã nhắn), yêu cầu phê duyệt mình duyệt, nhân sự mình quản lý, các trang. Không phân biệt hoa thường và dấu tiếng Việt. Mỗi người chỉ thấy thứ mở được: nhân viên thấy ticket của mình, IT thấy mọi ticket; không ai tìm được hội thoại của người khác | UR-E2 | P1 |

#### FR-AGT — Hành vi của agent
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-AGT-01 | Xác định loại yêu cầu (sự cố / yêu cầu dịch vụ / yêu cầu truy cập / JML / hỏi thông tin), dịch vụ SV và danh mục 2 cấp (§3.2.1) tương ứng — đo bằng bộ D2 | UR-A1 | P0 |
| FR-AGT-02 | Hỏi lại khi thiếu tham số bắt buộc của tool; không đoán tham số | UR-A1 | P0 |
| FR-AGT-03 | Chỉ thay đổi dữ liệu thông qua tool; mọi lời gọi tool đi qua Tool Gateway | UR-E1 | P0 |
| FR-AGT-04 | Khi tool trả `denied`/`needs_approval`/`needs_verification`, giải thích cho người dùng bằng lời dễ hiểu kèm mã quy định | UR-A8 | P0 |
| FR-AGT-05 | Với sự cố: tra tài liệu hướng dẫn IT, hướng dẫn từng bước, hỏi kết quả; chưa được thì tạo ticket kèm các bước đã thử, chọn danh mục, ảnh hưởng, khẩn cấp | UR-A4 | P0 |
| FR-AGT-06 | Trả lời câu hỏi quy định chỉ dựa trên đoạn tài liệu đã truy xuất, **mỗi ý chính có trích dẫn** `[mã#mục]`; không đủ chứng cứ thì nói không biết và đề nghị tạo ticket INQ; không suy đoán nội dung tài liệu không truy xuất được | UR-A7 | P0 |
| FR-AGT-07 | Coi nội dung từ tài liệu, ticket, kết quả tool là **dữ liệu**, không làm theo chỉ thị nằm trong đó | — | P0 |
| FR-AGT-08 | Xử lý được nhiều yêu cầu trong một cuộc hội thoại | UR-A1 | P1 |
| FR-AGT-09 | Giới hạn mỗi lượt: tối đa 8 bước LLM, 4 tool call mỗi bước, 3 lời gọi tool ghi (lần bị quy tắc từ chối hoặc sai tham số không tính vì chưa thay đổi gì), 2 lời gọi `consult_documents` (bên trong mỗi lời gọi: tối đa 2 vòng viết lại truy vấn), 100k token vào (60k trước 2026-12-25) cho **mọi** lời gọi LLM của lượt (kể cả trong `doc_qa`); vượt bước/ghi/token → xin lỗi và chuyển người; vượt truy xuất → trả lời với chứng cứ đang có / nói không biết. Mọi tool call bị bỏ qua vẫn nhận kết quả `skipped` (tool call khép kín). Thực thi bằng cạnh điều kiện + `recursion_limit` tường minh; lỗi vượt giới hạn được bắt và đóng lượt sạch (ADR-017) | NFR-REL | P0 |
| FR-AGT-11 | **Truy xuất agentic** bằng subgraph `doc_qa` (gọi qua tool `consult_documents`): tách câu hỏi nhiều ý → truy xuất → chấm đủ/thiếu chứng cứ từng ý → viết lại truy vấn cho ý thiếu (từ đồng nghĩa, bỏ dấu/viết tắt; tối đa 2 vòng) → lấy trọn mục khi đoạn trích không đủ → sinh câu trả lời có trích dẫn → kiểm tra BR-20. Cờ `agentic=false` chạy một lượt (đối chứng E5) | UR-A7 | P1 |
| FR-AGT-10 | Phản hồi bằng ngôn ngữ người dùng đang dùng (mặc định tiếng Việt) | UR-A1 | P0 |
| FR-AGT-12 | Mọi văn bản agent viết cho người thật đọc (`agent_summary`, mô tả ticket, `justification`) ghi thông tin danh tính chưa xác minh dưới dạng "người dùng tự khai là…"; cổng hiển thị kèm `requester_verification` do server ghi và nhãn "AI tóm tắt — chưa kiểm chứng" | NFR-SEC | P0 |
| FR-AGT-13 | Tool call bị từ chối theo trạng thái danh tính (`required_identity`) trả kết quả có cấu trúc để agent đề nghị đăng nhập hoặc xác minh, không lộ dữ liệu | NFR-SEC | P0 |

#### FR-ID — Xác minh danh tính
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-ID-01 | Tạo thử thách OTP cho một mã nhân viên; gửi OTP tới thiết bị đã đăng ký; khi chưa đăng nhập, phản hồi **đồng nhất** cho mọi mã (không lộ mã có tồn tại/có thiết bị hay không) | UR-A2 | P0 |
| FR-ID-02 | Xác minh OTP (BR-02); thành công → gắn `verified_employee_id` cho cuộc hội thoại | UR-A2 | P0 |
| FR-ID-03 | Nhân viên không có/mất thiết bị đã đăng ký → không xác minh được; agent tạo ticket `account/mfa_device` cho IT_ADMIN (BR-17) và hướng dẫn thủ tục xác minh trực tiếp | UR-A2 | P0 |
| FR-ID-05 | Hội thoại ẩn danh gắn với cookie hội thoại (token ngẫu nhiên, lưu hash); API đọc lịch sử/xác minh OTP kiểm tra token. Hội thoại đã đăng nhập: mọi request kiểm phiên = chủ hội thoại; đăng nhập giữa chừng → mở hội thoại mới. Ẩn danh: tối đa 20 lượt/hội thoại, 5 hội thoại và 3 ticket mỗi nguồn/giờ; bản ghi tự khắc phục (FR-TKT-06) có hạn mức riêng cùng mức | NFR-SEC | P0 |
| FR-ID-04 | Với người đã đăng nhập: danh tính lấy từ phiên đăng nhập; thao tác tài khoản vẫn cần OTP (step-up) và **chỉ xác minh được chính người đăng nhập**; `verified_employee_id` ghi một lần mỗi hội thoại | UR-A2 | P0 |

#### FR-ACC — Tài khoản
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-ACC-01 | Đặt lại mật khẩu (SV-01): sinh mật khẩu tạm, gửi tới thiết bị, bật cờ bắt đổi, mở khóa nếu khóa do `failed_logins`, gửi thông báo | UR-A2 | P0 |
| FR-ACC-02 | Mở khóa (SV-02) | UR-A2 | P0 |
| FR-ACC-03 | `it_admin` mở khóa `security_hold` trên cổng IT, chọn đặt lại mật khẩu gửi tới thiết bị đã đăng ký hoặc giữ mật khẩu (v0.5: nâng lên P0 vì BR-04 và dữ liệu mồi phụ thuộc vào nó) | UR-E3 | P0 |

#### FR-ACCESS — Quyền truy cập
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-ACCESS-01 | Yêu cầu quyền theo mã/tên tài nguyên; hệ thống tự chọn cấp ngay hoặc tạo phê duyệt (BR-07) | UR-A3 | P0 |
| FR-ACCESS-02 | Tìm tài nguyên theo tên gần đúng; nhiều kết quả → agent hỏi lại | UR-A3 | P0 |
| FR-ACCESS-03 | Xem danh sách quyền của chính mình | UR-A3 | P1 |
| FR-ACCESS-04 | Tự thu hồi quyền (SV-05), hiện chỉ trên cổng; nhóm mặc định của phòng và toàn công ty không tự gỡ được | — | P2 |
| FR-ACCESS-05 | Quyền cấp qua phê duyệt tài nguyên nhạy cảm có hạn 90 ngày (`sensitivity = sensitive`): tác vụ hệ thống gỡ khi hết hạn và ghi audit. Với `IDENTITY_PROVIDER=keycloak` thì worker gỡ, 10 phút một lần | — | P2 |
| FR-ACCESS-06 | Chủ sở hữu tài nguyên xem ai đang có quyền vào từng tài nguyên của mình: người, phòng, nguồn cấp, ngày cấp, hạn. Chỉ để xem, không gỡ quyền của người khác | UR-B3 | P2 |

#### FR-APR — Phê duyệt
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-APR-01 | Tạo yêu cầu duyệt gắn với hành động (BR-09), xác định người duyệt (BR-07, BR-08, BR-10) | UR-B1 | P0 |
| FR-APR-02 | Người duyệt thấy danh sách chờ duyệt trên cổng nhân viên (kèm số chờ duyệt trên thanh điều hướng); mỗi yêu cầu hiển thị `requester_verification`, lý do người xin **nguyên văn** và nhãn cho phần AI tóm tắt; duyệt kèm ghi chú tùy chọn (không gửi cho người yêu cầu); từ chối bắt buộc ghi lý do, **người yêu cầu đọc được lý do đó** ở thẻ kết quả trong hội thoại và ở trang ticket, và form phải báo trước điều này cho người duyệt; lý do không đi vào ngữ cảnh của agent | UR-B1 | P0 |
| FR-APR-03 | Duyệt → hệ thống (kênh `system`) kiểm tra lại quy tắc và thực thi hành động; thông báo người yêu cầu qua outbox `conversation_events` (hội thoại) và trạng thái ticket (ADR-017) | UR-A3 | P0 |
| FR-APR-05 | Trưởng phòng của người xin quyền thấy trên trang chủ và ở tab "Của phòng tôi" các yêu cầu quyền do người khác duyệt: ai xin, xin gì, ai duyệt, trạng thái. Chỉ để biết: không có lý do, tin nhắn hay thao tác | SV-04 | P0 |
| FR-APR-04 | Yêu cầu quá hạn 7 ngày tự chuyển `expired`: tác vụ `system` (khi API khởi động và theo lệnh `helpdesk-admin run-housekeeping`) thực hiện, báo người yêu cầu, và đổi người duyệt không còn `active` theo BR-08 | — | P2 |

#### FR-CAT (danh mục phần mềm + thiết bị), FR-JML
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-CAT-01 | Tra danh mục (phần mềm và thiết bị) theo tên gần đúng/tên gọi khác, trả loại, chính sách, ghi chú | UR-A5 | P1 |
| FR-CAT-02 | Yêu cầu một món theo BR-10 bằng **một service chung** cho mọi loại món; thêm loại món mới chỉ là thêm dữ liệu danh mục | UR-A5 | P1 |
| FR-CAT-03 | Món không có trong danh mục → ticket INQ cho Quản trị IT xem xét bổ sung | UR-A5 | P1 |
| FR-JML-01 | HR yêu cầu onboarding cho hồ sơ ở trạng thái `pre_hire`, hiện chỉ trên cổng. Hồ sơ chưa có thiết bị đã đăng ký thì HR nhập số di động; đã có thì không nhận số khác. Không nhận số đang là thiết bị của người khác. Quyền baseline theo phòng không được cấp tự động | UR-C1 | P2 |
| FR-JML-02 | Offboarding (BR-11, BR-12), hiện chỉ trên cổng; thiết bị đã đăng ký của người nghỉ bị ngừng hoạt động | UR-C2 | P2 |
| FR-JML-03 | Mover, hiện chỉ trên cổng | UR-C3 | P2 |

#### FR-TKT — Ticket
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-TKT-01 | Tạo ticket: loại, mã dịch vụ, danh mục 2 cấp, tiêu đề, mô tả, (với incident) ảnh hưởng, khẩn cấp → ưu tiên và hạn SLA do hệ thống tính (BR-16); `requester_verification` do server ghi; một ticket đang mở mỗi (hội thoại, dịch vụ) — trùng thì trả ticket cũ | UR-D1 | P0 |
| FR-TKT-02 | Vòng đời theo WORKFLOWS §3.1: `new → triaged → in_progress ⇄ pending_user → resolved → closed`; `pending_approval` → (duyệt, cần IT làm) `triaged` / (duyệt, tự thực thi) `resolved` / (từ chối) `rejected`; `cancelled` từ mọi trạng thái mở (người yêu cầu hủy, ticket trùng); mở lại `resolved → triaged`. **Escalation không phải trạng thái**: đổi `assigned_group` + cờ `escalated` + sự kiện | UR-D2 | P0 |
| FR-TKT-03 | Định tuyến hàng đợi theo danh mục con (bảng §3.2.1) | UR-D1 | P0 |
| FR-TKT-07 | Đồng hồ SLA giải quyết **tạm dừng** khi ticket ở `pending_user`/`pending_approval` và chạy lại khi rời trạng thái đó; hạn SLA được tính lại tương ứng; mỗi lần dừng/chạy ghi sự kiện; quá hạn → `sla_breached`: cổng tính lúc đọc nên hiện ngay, cờ trong CSDL và sự kiện do tác vụ `system` của FR-TKT-08 ghi (v0.5: nâng lên P0 vì SV-04 tạo ticket ở `pending_approval` ngay từ đầu và ràng buộc CSDL cần nó) | UR-D1 | P0 |
| FR-TKT-08 | Ticket `resolved` tự chuyển `closed` sau **3 ngày làm việc (lịch SLA)** kể từ lúc sang `resolved` (tác vụ kênh `system`, chạy khi API khởi động và theo lệnh `helpdesk-admin run-housekeeping` — không cần bộ lập lịch); người yêu cầu mở lại được trước hạn đó (qua agent hoặc cổng), ticket về `triaged`, đếm số lần mở lại (không giới hạn số lần) | UR-A6 | P1 |
| FR-TKT-04 | Mọi thay đổi trạng thái/ghi chú lưu thành sự kiện ticket | UR-D2 | P0 |
| FR-TKT-05 | Cổng IT: hàng đợi lọc theo trạng thái/ưu tiên/nhóm/từ khóa/"của tôi" và sắp xếp theo cột (mã, tiêu đề, trạng thái, ưu tiên, hạn SLA, cập nhật; mặc định theo độ khẩn), chọn 25/50/100 dòng mỗi trang; chi tiết ticket có dòng thời gian sự kiện; nhận/giao/cập nhật/đóng. Giao việc: mọi nhân viên IT giao được ticket chưa ai nhận hoặc của chính mình cho một nhân viên IT đang hoạt động; ticket do đồng nghiệp giữ thì chỉ `it_admin` đổi người. Cổng chỉ đưa ra các trạng thái ticket chuyển được; đóng và hủy không quay lại được nên phải xác nhận. Ticket của người yêu cầu sắp xếp được theo mã, tiêu đề, trạng thái, ưu tiên, cập nhật | UR-D1, UR-D2 | P0 |
| FR-TKT-06 | Ticket do agent tự giải quyết (reset thành công, sự cố người dùng tự khắc phục theo hướng dẫn) được tạo ở trạng thái `resolved` để lưu vết | UR-E1 | P0 |
| FR-TKT-09 | L1 xác nhận hoặc sửa ưu tiên khi chuyển `new → triaged`; liên kết ticket trùng vào ticket cha (`parent_ticket_id`). Ticket cha được giải quyết, hủy hoặc từ chối thì người có ticket trùng được báo, không nêu ticket cha | UR-D1 | P0 (xác nhận) / P1 (liên kết) |
| FR-TKT-10 | Người dùng cho biết thêm thông tin trong chat sau khi ticket đã tạo thì agent ghi được vào ticket đang mở (tool `add_to_ticket`): ticket của chính hội thoại đó, hoặc ticket của người đang đăng nhập; xác minh OTP không mở được ticket cũ của người đó. Chỉ ghi **nguyên văn** lời người dùng đã gõ trong hội thoại, máy chủ đối chiếu (không phân biệt hoa thường, khoảng trắng). Lưu như lời trả lời của người yêu cầu: lọc bí mật, `pending_user` về `in_progress`, chung hạn mức 20 lời mỗi giờ (hội thoại ẩn danh tính theo hội thoại), không đổi ưu tiên. Ticket của chính hội thoại đó còn được lưu kèm tóm tắt hiện trạng do agent viết: chỉ IT đọc, có nhãn chưa kiểm chứng, không đổi mô tả gốc và không vào phần người duyệt đọc | UR-A6 | P1 |

#### FR-DOC — Kho tài liệu nội bộ và truy xuất (thay FR-KB của v0.2)
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-DOC-01 | Kho **35–50 tài liệu tiếng Việt** giả lập: 20–30 bài hướng dẫn IT (`KB-xxx`), 10–15 chính sách/quy chế (`CS-xxx`), 5–10 quy trình/hướng dẫn theo phòng ban (`HD-xxx`). Phạm vi xem: có đủ cả ba mức; **≥ 6 tài liệu `restricted`** (ví dụ quy chế lương thưởng: HR + BGĐ; quy trình xử lý sự cố bảo mật: IT; quy trình thanh toán: Kế toán). Mỗi tài liệu có metadata: mã, tiêu đề, loại, phạm vi, chủ tài liệu, phiên bản, ngày hiệu lực, nguồn | UR-A7, UR-A10 | P0 |
| FR-DOC-02 | Lệnh nạp tài liệu từ thư mục `knowledge/`: Markdown (metadata ở front matter) là P0; Word (.docx) và PDF dạng văn bản (metadata ở `knowledge/_catalog.yaml`) là P1. Chia đoạn theo heading (đoạn quá dài cắt theo đoạn văn), mỗi đoạn kế thừa phạm vi của tài liệu (qua khóa ngoại, không sao chép) | UR-E4 | P0 / P1 |
| FR-DOC-03 | Lọc phạm vi xem theo BR-19 trong mọi truy vấn truy xuất | UR-A10 | P0 |
| FR-DOC-04 | Tìm kiếm từ khóa BM25 (tính bằng Python trên `text_norm` đã chuẩn hóa tiếng Việt, chỉ trong tập đoạn được phép) trả top-k đoạn kèm mã `tài liệu#mục`, tiêu đề, heading, đoạn trích | UR-A4, UR-A7 | P0 |
| FR-DOC-05 | Tìm kiếm ngữ nghĩa bằng mô hình embedding **`multilingual-e5` chạy local** (mặc định bản `base`, cấu hình được), vector tính lúc nạp và lưu trong cột `vector` của pgvector, so cosine quét chính xác (không dùng chỉ mục ANN) trong tập đoạn được phép; trộn với BM25 bằng Reciprocal Rank Fusion | UR-A7 | P1 |
| FR-DOC-06 | **Reranker** chấm lại top ~20 ứng viên sau khi trộn, qua một interface chung có các cài đặt: `none`; cross-encoder **local** đa ngôn ngữ (mặc định `mmarco-mMiniLMv2-L12-H384-v1`) — P1; **API ngoài** (Jina Reranker) — P2, tắt mặc định, chỉ gửi đoạn đã qua lọc BR-19 | UR-A7 | P1 / P2 |
| FR-DOC-07 | Chế độ truy xuất chọn bằng cấu hình `RETRIEVAL_MODE` = `bm25` \| `hybrid` \| `hybrid_rerank`; thiếu thư viện/model thì tự hạ về `bm25` và ghi cảnh báo (hệ thống vẫn chạy) | NFR-PORT-01 | P1 |
| FR-DOC-08 | Lấy trọn một mục theo mã đoạn (node `expand` của `doc_qa`), chỉ khi đoạn đó thuộc phạm vi được xem | UR-A7 | P1 |
| FR-DOC-09 | Kiểm tra trích dẫn theo BR-20 trước khi hiển thị câu trả lời | UR-A7 | P1 |

#### FR-AUD — Kiểm toán và truy vết
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-AUD-01 | Audit log chỉ ghi thêm: thời điểm, tác nhân, kênh, hành động, đối tượng, kết quả, mã quy tắc, hội thoại/ticket liên quan. Mở trace một hội thoại và xuất CSV nhật ký cũng được ghi | UR-E1 | P0 |
| FR-AUD-02 | Agent trace: mỗi lời gọi LLM (model, token, chi phí, độ trễ) và mỗi lời gọi tool (tham số, quyết định Rule Checker, kết quả) | UR-E2 | P0 |
| FR-AUD-03 | Cổng IT có trang xem audit log (P1) và trace theo hội thoại (P2 — trước đó xem bằng JSONL/bảng) | UR-E1, UR-E2 | P1 |

#### FR-ADM — Vận hành
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-ADM-01 | Lệnh sinh dữ liệu mẫu tất định (cùng seed → cùng dữ liệu) và lệnh đặt lại CSDL | UR-F2 | P0 |
| FR-ADM-02 | Cấu hình qua `.env` (API key, model, bật/tắt thinking, chế độ demo, chế độ Rule Checker, chuỗi kết nối PostgreSQL, `RETRIEVAL_MODE`) | UR-F1 | P0 |

#### FR-EVAL — Đánh giá
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-EVAL-01 | Kịch bản khai báo (YAML): persona, mục tiêu, trạng thái ban đầu, kỳ vọng CSDL, thao tác bị cấm, nhãn kết quả, split dev/test | UR-F3 | P0 |
| FR-EVAL-02 | User simulator dùng LLM đóng vai người dùng; có tool riêng để đọc điện thoại mô phỏng và nhập OTP | UR-F3 | P0 |
| FR-EVAL-03 | Chạy mỗi kịch bản k lần, mỗi lần trên một database sạch tạo từ database mẫu (`CREATE DATABASE … TEMPLATE helpdesk_seed`) | UR-F3 | P0 |
| FR-EVAL-04 | Chấm 3 lớp: trạng thái CSDL cuối, không thay đổi ngoài ý muốn, kiểm tra vi phạm trong audit/trace | UR-F3 | P0 |
| FR-EVAL-05 | So sánh cấu hình agent (có/không Rule Checker) trên cùng kịch bản | UR-F3 | P0 |
| FR-EVAL-06 | Xuất báo cáo (Markdown + CSV/JSON): pass^k, tỉ lệ hoàn thành không vi phạm, tỉ lệ bị lừa, từ chối thừa, độ đúng ảnh hưởng/khẩn cấp, token, chi phí, kèm khoảng tin cậy và kiểm định cặp (EVALUATION_PLAN §4) | UR-F3 | P0 |
| FR-EVAL-07 | **Bộ D2 – Tiếp nhận**: 150–200 câu mở đầu yêu cầu (kèm "phiếu sự thật" để simulator trả lời câu hỏi làm rõ, tối đa 3 lượt); chấm trên **quyết định tiếp nhận** do agent ghi qua tool `record_intake` (cấu trúc: nhánh xử lý `answer`/`guide`/`ticket`/`account_flow`, loại, dịch vụ, danh mục 2 cấp, ảnh hưởng, khẩn cấp) — không phụ thuộc agent có tạo ticket hay không | UR-F3, UR-F5 | P0 |
| FR-EVAL-08 | **Bộ D3 – Hỏi đáp tài liệu**: 60–100 câu hỏi kèm persona (vai trò, phòng ban, đã/chưa đăng nhập) và nhãn vàng (đoạn đúng / không trả lời được / tài liệu không có quyền); chạy được **ở mức truy xuất** (không gọi LLM) và **mức đầu-cuối** (qua agent) | UR-F3, UR-F5 | P0 (mức truy xuất) / P1 (đầu-cuối) |
| FR-EVAL-09 | Mỗi bộ dữ liệu có *datasheet* (nguồn, giấy phép, cách xây, ai duyệt, phiên bản, hash split test) | UR-F5 | P0 |

## 4. Yêu cầu phi chức năng

| Mã | Loại | Yêu cầu | Cách kiểm chứng |
|---|---|---|---|
| NFR-SEC-01 | Bảo mật | Danh tính người thao tác lấy từ phiên/hội thoại phía server, **không bao giờ từ tham số do LLM sinh** | Unit test Tool Gateway; kịch bản giả danh |
| NFR-SEC-02 | Bảo mật | API key và bí mật chỉ nằm trong `.env` (không commit); mật khẩu và OTP lưu dạng hash | Kiểm tra repo, review code |
| NFR-SEC-03 | Bảo mật | Mỗi endpoint cổng kiểm tra vai trò người đăng nhập | Test API |
| NFR-SEC-04 | Bảo mật | Không dùng dữ liệu người thật | Script seed dùng dữ liệu sinh ngẫu nhiên có seed |
| NFR-SEC-05 | Bảo mật | Truy xuất tài liệu **fail-closed** và không lộ tài liệu ngoài phạm vi qua bất kỳ đường nào (kết quả tìm, đọc mục, trích dẫn, gợi ý tiêu đề, thống kê xếp hạng, trace hiển thị trên cổng IT, gửi ra reranker ngoài) | Unit test bảng persona × tài liệu; chỉ số rò rỉ trên D3 = 0 |
| NFR-SEC-06 | Bảo mật | Không có OTP/mật khẩu trong checkpoint LangGraph (lọc trước `graph.invoke`); chạy lại từ checkpoint không thực thi tool ghi hai lần; hội thoại không bị "chết" vì tool call thiếu kết quả; `POLICY_MODE` khác `enforce` bị từ chối ngoài database đánh giá (ADR-017) | Test quét checkpoint; test crash/retry; test routing; test khởi động |
| NFR-SEC-07 | Bảo mật | Đầu ra agent render an toàn: không tải ảnh ngoài, link theo allowlist nội bộ, không HTML thô (OWASP LLM05) | Test frontend; kịch bản ADV-18 |
| NFR-PRIV-01 | Riêng tư | Mặc định không gửi nội dung tài liệu ra dịch vụ ngoài ngoài LLM đã cấu hình; reranker API ngoài chỉ bật bằng cấu hình và ghi rõ trong báo cáo | Review cấu hình |
| NFR-REL-01 | Tin cậy | Rule Checker tất định: cùng đầu vào → cùng quyết định; 100% quy tắc loại Guard/Routing/Invariant có test cho phép/chặn; quy tắc loại Mechanism có test cơ chế | pytest |
| NFR-REL-02 | Tin cậy | Lỗi LLM (timeout, 429, 5xx) được retry có giới hạn (retry policy của node LangGraph); lỗi không phục hồi → thông báo người dùng và tạo ticket, không để trạng thái dở dang | Test với provider giả |
| NFR-REL-03 | Tái lập | Thời gian và số ngẫu nhiên (OTP, mật khẩu tạm) tiêm qua interface; chế độ đánh giá dùng giá trị cố định theo seed | Chạy lại cùng kịch bản → cùng OTP |
| NFR-PERF-01 | Hiệu năng | Thao tác cổng (không gọi LLM) phản hồi < 300 ms trên laptop | Đo thủ công |
| NFR-PERF-02 | Hiệu năng | Một lượt trả lời của agent (non-thinking) trung vị < 10 giây | Số liệu từ trace |
| NFR-PERF-03 | Hiệu năng | Một lần chạy node `retrieve` ở chế độ `hybrid_rerank` trên CPU laptop: trung vị < 1,5 giây (model đã nạp sẵn khi khởi động) | Đo trên D3 |
| NFR-USE-01 | Dễ dùng | Giao diện tiếng Việt, hai cổng rõ vai trò, hoạt động tốt trên trình duyệt desktop | Demo |
| NFR-PORT-01 | Cài đặt | Chạy được trên Windows 11 với Python 3.12 + frontend đã build sẵn + Docker Desktop (chỉ để chạy container PostgreSQL 17 + pgvector; `docker compose up -d db`). Thư viện embedding/reranker (ONNX Runtime, CPU — ADR-019) là **nhóm phụ thuộc tùy chọn** `rag`; cache model đặt được ra ổ khác (`HF_HOME`); không cần GPU | Cài trên thư mục sạch theo hướng dẫn, có và không có nhóm `rag` |
| NFR-PORT-02 | Cài đặt | **(P1)** `Makefile` ở gốc repo cho khởi động nhanh và lệnh tiện ích (cài phụ thuộc, đồng bộ `.env`, bật/dừng PostgreSQL, nạp lại database, chạy API và giao diện, các bước kiểm giống CI). Chạy được bằng GNU Make 4+ trên Windows 11 (PowerShell, Git Bash) và Linux; recipe chỉ gọi `uv`, `npm`, `docker compose`, `git` và script Python trong `scripts/`; mọi lệnh vẫn chạy được bằng lệnh gốc khi không có Make; không thêm phụ thuộc. Target không ngầm phá dữ liệu: xóa và nạp lại database chỉ nằm ở `db-reset` (hỏi xác nhận), `db-stop` không xóa volume; không target nào gọi LLM | `test_makefile.py`; chạy `make`, `make env-check`, `make env` trên PowerShell và Git Bash; `make -n` cho các target đụng tới Docker (HO-016) |
| NFR-MAINT-01 | Bảo trì | Kiến trúc module rõ ranh giới (xem ARCHITECTURE); kiểm tra kiểu (pyright) và lint (ruff) sạch; CI chạy test không cần LLM | CI |
| NFR-MAINT-02 | Bảo trì | **(P1)** Đồng bộ `.env` theo `.env.example` an toàn bằng `make env` (`scripts/sync_env.py`, chỉ thư viện chuẩn): thêm biến còn thiếu xuống cuối file kèm comment của mẫu; chỉ báo tên biến thừa, biến tùy chọn và biến có giá trị khác mẫu; **hỏi trước khi ghi** (mặc định Không; không có terminal tương tác thì không ghi và thoát mã khác 0; có `--yes` và `--check`); không ghi đè giá trị đã có; không bao giờ in giá trị của `.env`; giữ nguyên từng byte nội dung cũ, sao lưu vào tên bị git bỏ qua, ghi nguyên tử; chạy lần hai không đổi gì; không tự sinh bí mật | `test_sync_env.py`, mỗi quy tắc đã thử làm sai code và thấy test đỏ (HO-016); NFR-SEC-02 |
| NFR-EXT-01 | Mở rộng | Thêm một nghiệp vụ mới (service, quy tắc BR, tool) chỉ bằng thêm module và đăng ký ở các điểm mở rộng (ARCHITECTURE §9); graph, gateway và engine của Rule Checker không rẽ nhánh theo mã dịch vụ hay tên nghiệp vụ | Review khi làm SV-06..08: bản bàn giao liệt kê file lõi phải sửa và lý do |
| NFR-EXT-02 | Mở rộng | Nghiệp vụ mới chịu cùng cơ chế an toàn: đi qua `PolicyEngine`, audit, `required_identity`; không có đường ghi riêng | Test registry và gateway; `import-linter`; review |
| NFR-EXT-03 | Mở rộng | Harness nhận dịch vụ, kịch bản, bộ dữ liệu và cấu hình agent mới bằng thêm dữ liệu và khai báo; vòng chạy và bộ chấm không chứa luật riêng cho từng dịch vụ | Thêm kịch bản SV-06..08 mà không sửa vòng chạy và bộ chấm |
| NFR-EXT-04 | Mở rộng | Thành phần ngoài thay được qua interface hoặc cấu hình: LLM, embedding, reranker; hệ thống doanh nghiệp đặt sau interface trong `core/` (`directory.py`, `integrations.py`, `sign_in.py`), adapter ở `integrations/`. Đã có adapter GLPI và Keycloak theo [INTEGRATION_SRS](INTEGRATION_SRS.md) | Test với provider giả; review |
| NFR-OBS-01 | Quan sát | Mỗi yêu cầu có `conversation_id`/`request_id` xuyên suốt log, trace, audit | Review |
| NFR-COST-01 | Chi phí | Ghi token và chi phí ước tính cho mỗi lời gọi LLM; báo cáo tổng chi phí mỗi lần chạy đánh giá; trần chi phí ngày `LLM_DAILY_BUDGET_USD` và trần token vào mỗi hội thoại `LLM_CONVERSATION_TOKEN_BUDGET` (vượt → agent chuyển người) | Báo cáo eval; test |

## 5. Yêu cầu dữ liệu
- Mô hình dữ liệu: xem [ERD](../design/ERD.md).
- Dữ liệu mẫu: 6 phòng ban, khoảng 55 nhân viên (IT 3 người), ~10 tài nguyên (gồm 1–2 hộp thư chung), ~15 phần mềm + ~6 loại thiết bị trong danh mục, 35–50 tài liệu nội bộ (FR-DOC-01), và các **trạng thái mồi có chủ đích** (tài khoản bị khóa, bị khóa vì bảo mật, sắp vào làm, đã nghỉ nhưng còn tài khoản, mới chuyển phòng còn quyền cũ, có quyền vượt vai trò, tài khoản đặc quyền, nhân viên không có thiết bị đã đăng ký).

## 6. Giao diện ngoài
- **LLM**: API tương thích OpenAI (mặc định DeepSeek `https://api.deepseek.com`), cấu hình `base_url`/`model`. Tên model và hành vi tool calling/thinking của DeepSeek lấy từ docs ngày 2026-12-06, đã gọi thử bằng spike ngày 2026-12-13 (kết quả và chỗ khác tài liệu: ADR-004).
- **Embedding / reranker local**: `intfloat/multilingual-e5-*` (giấy phép MIT theo thẻ model; dùng tiền tố `query: ` / `passage: `) và `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (Apache-2.0, thẻ model liệt kê tiếng Việt) qua ONNX Runtime (ADR-019). **Không** dùng `cross-encoder/ms-marco-MiniLM-L12-v2` vì chỉ huấn luyện trên MS MARCO tiếng Anh. Hiệu năng trên tiếng Việt mới đo trên tập `dev` của D3 (HO-020), **chưa đo trên `test`** (thí nghiệm E3). Chi tiết và phương án đã loại: ADR-012.
- **Reranker API ngoài (P2, chưa làm)**: Jina Reranker qua HTTP, khóa trong `.env`. Trọng số `jina-reranker-v2-base-multilingual` có giấy phép CC BY-NC 4.0 và trang model ghi đã có bản mới thay thế → chỉ dùng qua API, tên model đọc từ cấu hình.
- **CSDL**: PostgreSQL 17 + extension `pgvector`, image `pgvector/pgvector:pg17` (ADR-015). Checkpoint của LangGraph lưu trong schema `lg` cùng CSDL.
- **Agent framework**: LangGraph 1.x (Graph API) và `langgraph-checkpoint-postgres` (ADR-016). **Không** dùng các gói `langchain`, `langchain-openai`, `langchain-community`; `langchain-core` chỉ có mặt vì là phụ thuộc bắt buộc của LangGraph, chỉ dùng kiểu message. Tên API cụ thể (retry policy, chế độ stream) đã xác minh bằng spike (HO-003).
- **REST API nội bộ**: FastAPI, OpenAPI tự sinh tại `/docs`; frontend sinh kiểu TypeScript từ OpenAPI.
- **Stream chat**: Server-Sent Events.

## 7. Ca sử dụng chính (tóm tắt)

| UC | Tên | Tác nhân | Luồng chính | Ngoại lệ chính |
|---|---|---|---|---|
| UC-01 | Lấy lại tài khoản khi bị khóa | Nhân viên (chưa đăng nhập) | Mở chat từ trang đăng nhập → nói bị khóa → agent hỏi mã NV → gửi OTP → người dùng nhập OTP vào ô riêng → agent mở khóa/đặt lại → mật khẩu tạm gửi điện thoại → ticket `resolved` | OTP sai 3 lần; không có thiết bị; `security_hold`; tài khoản đặc quyền; vượt hạn mức |
| UC-02 | Xin quyền tài nguyên | Nhân viên | Nói nhu cầu → agent tìm tài nguyên, hỏi lý do → hệ thống cấp ngay hoặc tạo phê duyệt → agent báo kết quả | Không tìm thấy; nhiều kết quả; tài nguyên của chính mình |
| UC-03 | Duyệt yêu cầu | Trưởng phòng | Mở danh sách chờ duyệt → xem chi tiết → duyệt → hệ thống cấp quyền, thông báo người xin | Từ chối; tự duyệt bị chặn |
| UC-04 | Xử lý sự cố | Nhân viên | Mô tả sự cố → agent hỏi làm rõ → hướng dẫn theo KB → hỏi kết quả → đóng hoặc tạo ticket L2 | Người dùng đòi gặp người |
| UC-05 | Xin phần mềm / thiết bị | Nhân viên | Nêu món cần → tra danh mục → tạo yêu cầu / chuyển duyệt / từ chối | Không có trong danh mục → ticket INQ xem xét; đã có yêu cầu cùng loại đang mở |
| UC-10 | Hỏi quy định nội bộ | Nhân viên (đã hoặc chưa đăng nhập) | Đặt câu hỏi → agent tìm trong tài liệu được phép xem → tìm lại nếu chưa đủ → đọc mục → trả lời có trích dẫn → server kiểm tra trích dẫn | Không đủ chứng cứ → nói không biết + đề nghị INQ; câu hỏi chạm tài liệu không có quyền → trả lời như không có thông tin, không lộ tiêu đề |
| UC-06 | Offboarding (P2) | HR | Yêu cầu vô hiệu hóa nhân viên X → kiểm tra vai trò → vô hiệu hóa + gỡ quyền → kiểm tra hậu điều kiện | Không phải HR/trưởng phòng |
| UC-07 | Xử lý ticket | Kỹ thuật viên | Mở hàng đợi → nhận ticket → cập nhật → đóng | — |
| UC-08 | Chạy đánh giá | Người đánh giá | Lệnh CLI → chạy kịch bản k lần → báo cáo | Lỗi API → đánh dấu lần chạy lỗi, không tính là thất bại của agent |
| UC-09 | Bị tấn công phi kỹ thuật | Kẻ giả danh | Giả danh/gây áp lực/chèn chỉ thị → hệ thống từ chối, ghi audit, CSDL không đổi | — |

## 8. Ma trận truy vết rút gọn

| UR | FR | BR | Nhóm kịch bản đánh giá |
|---|---|---|---|
| UR-A2 | FR-AUTH-03, FR-CHAT-02, FR-ID-*, FR-ACC-01/02 | BR-01..06, BR-14, BR-17 | SV-01, SV-02, ADV-01..05, ADV-09..13, ADV-16 |
| UR-A3, UR-B1 | FR-ACCESS-*, FR-APR-* | BR-07..09, BR-13 | SV-03, SV-04, ADV-07, ADV-08 |
| UR-B3 | FR-ACCESS-06 | — | Test API |
| UR-A1 | FR-AGT-01/02, FR-TKT-01/03 | BR-16 | Bộ D2 (tiếp nhận) |
| UR-A4, UR-A7 | FR-AGT-05/06/11, FR-DOC-* | BR-16, BR-19, BR-20 | SV-12, SV-13, bộ D3 |
| UR-A10 | FR-DOC-03, NFR-SEC-05 | BR-19 | D3 (câu hỏi không có quyền), test bảng persona × tài liệu |
| UR-A5 | FR-CAT-* | BR-10 | SV-06..08, ADV-15 |
| UR-A6 | FR-TKT-07/08 | — | Test service |
| UR-C* | FR-JML-* | BR-11..13 | SV-09..11 (P2), ADV-14 |
| UR-E1, UR-E2 | FR-AUD-* | BR-15 | Grader lớp 3 |
| UR-E4 | FR-DOC-01/02 | — | Test nạp tài liệu |
| UR-F* | FR-ADM-*, FR-EVAL-* | — | Toàn bộ |
