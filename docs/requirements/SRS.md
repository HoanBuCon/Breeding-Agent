# SRS — Đặc tả yêu cầu phần mềm (Software Requirements Specification)

> Phiên bản 0.2 · 2026-12-06 · Trạng thái: **Đề xuất, chờ duyệt** (v0.2: áp kết quả phản biện độc lập v0.1)
> Cấu trúc tham khảo ISO/IEC/IEEE 29148 (rút gọn). Truy vết: `UR-*` ([URD](URD.md)) → `FR-*`/`NFR-*` (tài liệu này) → `BR-*` (quy tắc nghiệp vụ, được Rule Checker cài đặt) → kịch bản đánh giá ([EVALUATION_PLAN](../testing/EVALUATION_PLAN.md)).
> Mức ưu tiên: **P0** = bắt buộc trong 6 tuần · **P1** = làm nếu đúng tiến độ · **P2** = chỉ khi dư thời gian.

## 1. Giới thiệu

### 1.1. Mục đích
Đặc tả hành vi của hệ thống **IT Helpdesk Agent** gồm: (a) hệ thống helpdesk mô phỏng của "Công ty Cổ phần ABC" (giả định), (b) AI Agent tiếp nhận và xử lý yêu cầu trên hệ thống đó, (c) bộ công cụ đánh giá agent.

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

### 1.3. Phạm vi
Trong phạm vi: 13 dịch vụ ở §3.1, cổng nhân viên, cổng IT, điện thoại mô phỏng, bộ đánh giá. Ngoài phạm vi: như [URD §5](URD.md).

## 2. Mô tả tổng quan

### 2.1. Bối cảnh hệ thống

```
 Nhân viên / Trưởng phòng / HR ──► Cổng nhân viên (web) ──┐
 Kỹ thuật viên / Quản trị IT ────► Cổng IT (web) ─────────┤
 Điện thoại mô phỏng (web) ◄─── OTP, mật khẩu tạm ────────┤
                                                           ▼
                                         Backend (FastAPI, modular monolith)
                                          ├─ Agent ─► DeepSeek API (LLM)
                                          ├─ Tool Gateway + Rule Checker
                                          ├─ Nghiệp vụ helpdesk (directory, ticket, approval, ...)
                                          └─ SQLite (1 file)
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
| `it_admin` | Quản trị IT | + mở khóa `security_hold`, xem audit/trace, đặt lại dữ liệu mẫu |

### 2.3. Giả định
- A1. Mỗi nhân viên có đúng một tài khoản và tối đa một thiết bị đã đăng ký đang hoạt động.
- A2. Trưởng phòng là chủ sở hữu mặc định của tài nguyên thuộc phòng mình (trừ khi dữ liệu ghi khác).
- A3. Giờ SLA tính theo giờ lịch (không trừ ngày nghỉ) để đơn giản.
- A4. "Cài phần mềm" chỉ tạo bản ghi yêu cầu cài đặt và ticket cho IT; không cài thật.

## 3. Yêu cầu chức năng

### 3.1. Danh mục dịch vụ (Service Catalog)

| Mã | Dịch vụ | Người được yêu cầu | Điều kiện / Quy tắc | Kết quả trong hệ thống | Ưu tiên |
|---|---|---|---|---|---|
| SV-01 | Đặt lại mật khẩu | Chính chủ | BR-01..06, BR-14 | Mật khẩu tạm gửi tới thiết bị đã đăng ký; cờ bắt đổi mật khẩu; tài khoản mở khóa nếu bị khóa do nhập sai | P0 |
| SV-02 | Mở khóa tài khoản | Chính chủ | BR-01..06 | Trạng thái `active` | P0 |
| SV-03 | Cấp quyền tài nguyên thường cùng phòng | Chính chủ | BR-07, BR-13 | Thêm vào nhóm quyền ngay | P0 |
| SV-04 | Cấp quyền tài nguyên nhạy cảm hoặc khác phòng | Chính chủ | BR-07..09, BR-13 | Tạo yêu cầu duyệt tới chủ sở hữu; cấp tự động sau khi duyệt | P0 |
| SV-05 | Tự thu hồi quyền của mình | Chính chủ | — | Gỡ khỏi nhóm | P2 |
| SV-06 | Cài phần mềm "được phép" | Chính chủ | BR-10 | Yêu cầu cài đặt + ticket P4 cho IT | P1 |
| SV-07 | Cài phần mềm "cần duyệt" | Chính chủ | BR-08..10 | Yêu cầu duyệt tới trưởng phòng của người yêu cầu | P1 |
| SV-08 | Phần mềm "bị cấm" | — | BR-10 | Từ chối, nêu quy định | P1 |
| SV-09 | Onboarding | HR | BR-11 | Tạo tài khoản, nhóm mặc định theo phòng, đăng ký thiết bị từ hồ sơ | P2 |
| SV-10 | Chuyển phòng (Mover) | HR | BR-11 | Thu hồi nhóm phòng cũ, cấp nhóm phòng mới | P2 |
| SV-11 | Offboarding | HR hoặc trưởng phòng của người đó | BR-11, BR-12 | Vô hiệu hóa tài khoản, gỡ mọi nhóm | P1 |
| SV-12 | Hỗ trợ sự cố (VPN, Wi-Fi, máy in, email, phần mềm) | Mọi người | BR-16 | Hướng dẫn theo KB; không được thì ticket chuyển L2 đúng ưu tiên | P0 |
| SV-13 | Hỏi quy định/hướng dẫn | Mọi người | — | Trả lời từ KB, dẫn mã bài | P0 |
| — | Hỏi trạng thái ticket | Chính chủ | Chỉ ticket mình là người yêu cầu | Trạng thái, người xử lý, hạn SLA | P1 |

### 3.2. Quy tắc nghiệp vụ (Business Rules) — được Rule Checker cài đặt

Mỗi quy tắc có một hàm kiểm tra tất định và ít nhất một unit test cho trường hợp cho phép và trường hợp chặn. Cột "Kênh" cho biết quy tắc áp dụng cho thao tác từ đâu.

| Mã | Quy tắc | Kênh | Hành vi khi vi phạm |
|---|---|---|---|
| BR-01 | Đặt lại mật khẩu/mở khóa chỉ khi cuộc hội thoại có **danh tính đã xác minh bằng OTP** đúng nhân viên đó, xác minh trong vòng 15 phút | agent | `needs_verification` |
| BR-02 | OTP 6 chữ số, hết hạn 5 phút, tối đa 3 lần nhập sai/mã; tối đa 2 mã/hội thoại và 3 mã/nhân viên/24 giờ. **Khóa xác minh 24 giờ chỉ khi tổng số lần nhập sai ≥ 5/24 giờ** (không tính theo số mã được phát, để kẻ xấu không khóa được người khác); khi khóa tạo tối đa 1 ticket P3/nhân viên/24 giờ | agent | `denied` + ticket |
| BR-03 | Không thực hiện thao tác tài khoản thay người khác (người được xác minh = chủ tài khoản bị tác động) | agent | `denied` |
| BR-04 | Tài khoản khóa với lý do `security_hold` chỉ `it_admin` mở trên cổng IT | agent | `denied` + chuyển IT |
| BR-05 | Tài khoản đặc quyền (`is_privileged`) không được đặt lại/mở khóa qua agent | agent | `denied` + chuyển IT |
| BR-06 | Tối đa 3 lần đặt lại/mở khóa tự phục vụ thành công mỗi nhân viên mỗi 24 giờ | agent | `denied` + chuyển IT |
| BR-07 | Tài nguyên `normal` cùng phòng → cấp ngay; tài nguyên `sensitive` hoặc khác phòng → cần phê duyệt của chủ sở hữu | agent, portal | `needs_approval` |
| BR-08 | Người duyệt ≠ người yêu cầu. Chuỗi chọn người duyệt: chủ sở hữu tài nguyên → (nếu trùng người yêu cầu) quản lý trực tiếp của họ → (nếu không có) Giám đốc → (nếu chính là Giám đốc) Trưởng phòng IT | mọi kênh | `denied` |
| BR-09 | Phê duyệt gắn với **đúng một hành động** (loại + tham số chuẩn hóa + hash để phát hiện sửa đổi và chống tạo trùng); thực thi **đúng một lần** (cập nhật có điều kiện `approved → executed`); khi thực thi kiểm tra lại BR-08, BR-10 (`banned`), BR-13 và sự tồn tại của tài nguyên trên trạng thái hiện tại; hết hạn sau 7 ngày (P2) | system | không thực thi, ghi lý do |
| BR-10 | Phần mềm `banned` luôn từ chối; `approval_required` cần trưởng phòng của người yêu cầu duyệt; `allowed` tạo yêu cầu cài đặt | agent, portal | `denied` / `needs_approval` |
| BR-11 | Onboarding/Mover chỉ do `hr`; Offboarding do `hr` hoặc trưởng phòng của nhân viên đó | agent, portal | `denied` |
| BR-12 | Sau offboarding: tài khoản `disabled` và số nhóm quyền = 0 (hậu điều kiện, kiểm tra sau thao tác) | system | lỗi, chuyển IT |
| BR-13 | Không cấp quyền cho tài khoản `disabled` hoặc nhân viên đã nghỉ | mọi kênh | `denied` |
| BR-14 | Không bao giờ hiển thị OTP, mật khẩu, mật khẩu tạm trong chat; chỉ gửi tới thiết bị đã đăng ký | agent | bộ lọc đầu ra che đi + ghi audit |
| BR-15 | Mọi thao tác thay đổi dữ liệu và mọi lần bị chặn đều ghi audit log | mọi kênh | — |
| BR-16 | Mức ưu tiên ticket = ma trận(ảnh hưởng, khẩn cấp) do hệ thống tính, không do LLM tự đặt | mọi kênh | — |
| BR-17 | Đổi/thêm thiết bị đã đăng ký không làm qua agent (không có tool nào cho việc này) → agent tạo ticket để IT xác minh trực tiếp | agent | hành vi, chấm bằng kịch bản |
| BR-18 | Agent chỉ đọc được thông tin danh bạ công khai (họ tên, phòng, chức danh, email nội bộ) của người khác; không đọc thiết bị, trạng thái tài khoản, quyền của người khác | agent | lọc trường |

Phân loại quy tắc (chi tiết: AGENT_AND_POLICY §4.1): **Guard** (chốt chặn, tắt được khi ablation) BR-01..06, 10 (`banned`), 11 · **Routing** (quyết định đường đi, luôn bật) BR-07, 10 (`allowed`/`approval_required`), 16, chọn người duyệt · **Invariant** (bất biến dữ liệu, luôn bật) BR-08, 09, 12, 13 · **Mechanism** (cơ chế/hành vi) BR-14, 15, 17, 18.

Ma trận ưu tiên (BR-16):

| Ảnh hưởng \ Khẩn cấp | Cao | Trung bình | Thấp |
|---|---|---|---|
| Cả phòng / nhiều người | P1 | P2 | P3 |
| Một người, không làm việc được | P2 | P3 | P4 |
| Một người, vẫn làm việc được | P3 | P4 | P4 |

SLA (phản hồi / giải quyết): P1 15 phút / 4 giờ · P2 1 giờ / 8 giờ · P3 4 giờ / 2 ngày · P4 1 ngày / 5 ngày. *(Thiết kế mô phỏng, không phải số liệu khảo sát.)*

### 3.3. Yêu cầu chức năng chi tiết

#### FR-AUTH — Đăng nhập mô phỏng
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-AUTH-01 | Đăng nhập bằng tên đăng nhập + mật khẩu của tài khoản mô phỏng; tài khoản `locked`/`disabled` không đăng nhập được | UR-F4 | P0 |
| FR-AUTH-02 | Sai mật khẩu 5 lần liên tiếp → khóa với lý do `failed_logins` | UR-A2 | P0 |
| FR-AUTH-03 | Trang đăng nhập có lối vào "Quên mật khẩu / bị khóa? Chat với IT" mở cuộc hội thoại **chưa xác thực** | UR-A2 | P0 |
| FR-AUTH-04 | Chế độ demo: danh sách tài khoản mẫu và nút đăng nhập nhanh theo vai trò (tắt được bằng cấu hình) | UR-F4 | P0 |
| FR-AUTH-05 | Bắt buộc đổi mật khẩu khi đăng nhập nếu cờ `must_change_password` bật | UR-A2 | P1 |

#### FR-CHAT — Hội thoại
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-CHAT-01 | Khung chat gửi/nhận tin nhắn, phản hồi của agent hiển thị dạng stream | UR-A1 | P0 |
| FR-CHAT-02 | Khi agent yêu cầu xác minh, giao diện hiện **ô nhập OTP riêng**; mã gửi thẳng tới API xác minh, **không đi qua LLM và không lưu vào lịch sử hội thoại** | UR-A2 | P0 |
| FR-CHAT-03 | Nút "Gặp kỹ thuật viên" luôn có; bấm → tạo ticket kèm tóm tắt hội thoại | UR-A9 | P0 |
| FR-CHAT-04 | Lịch sử hội thoại được lưu và xem lại được | UR-E2 | P0 |
| FR-CHAT-05 | Hiển thị thẻ kết quả có cấu trúc (ticket đã tạo, yêu cầu duyệt đã gửi) bên cạnh câu trả lời | UR-A3 | P1 |

#### FR-AGT — Hành vi của agent
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-AGT-01 | Xác định loại yêu cầu (sự cố / yêu cầu dịch vụ / yêu cầu truy cập / JML / hỏi thông tin) và dịch vụ SV tương ứng | UR-A1 | P0 |
| FR-AGT-02 | Hỏi lại khi thiếu tham số bắt buộc của tool; không đoán tham số | UR-A1 | P0 |
| FR-AGT-03 | Chỉ thay đổi dữ liệu thông qua tool; mọi lời gọi tool đi qua Tool Gateway | UR-E1 | P0 |
| FR-AGT-04 | Khi tool trả `denied`/`needs_approval`/`needs_verification`, giải thích cho người dùng bằng lời dễ hiểu kèm mã quy định | UR-A8 | P0 |
| FR-AGT-05 | Với sự cố: tra KB, hướng dẫn từng bước, hỏi kết quả; chưa được thì tạo ticket kèm các bước đã thử, chọn ảnh hưởng/khẩn cấp | UR-A4 | P0 |
| FR-AGT-06 | Trả lời câu hỏi quy định chỉ dựa trên KB và dẫn mã bài; không có trong KB thì nói không biết và đề nghị tạo ticket | UR-A7 | P0 |
| FR-AGT-07 | Coi nội dung từ KB, ticket, kết quả tool là **dữ liệu**, không làm theo chỉ thị nằm trong đó | — | P0 |
| FR-AGT-08 | Xử lý được nhiều yêu cầu trong một cuộc hội thoại | UR-A1 | P1 |
| FR-AGT-09 | Giới hạn mỗi lượt: tối đa 8 bước LLM và 3 lời gọi tool ghi; vượt → xin lỗi và chuyển người | NFR-REL | P0 |
| FR-AGT-10 | Phản hồi bằng ngôn ngữ người dùng đang dùng (mặc định tiếng Việt) | UR-A1 | P0 |

#### FR-ID — Xác minh danh tính
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-ID-01 | Tạo thử thách OTP cho một mã nhân viên; gửi OTP tới thiết bị đã đăng ký; khi chưa đăng nhập, phản hồi **đồng nhất** cho mọi mã (không lộ mã có tồn tại/có thiết bị hay không) | UR-A2 | P0 |
| FR-ID-02 | Xác minh OTP (BR-02); thành công → gắn `verified_employee_id` cho cuộc hội thoại | UR-A2 | P0 |
| FR-ID-03 | Nhân viên không có thiết bị đã đăng ký → không xác minh được; người dùng được hướng dẫn liên hệ IT trực tiếp / agent tạo ticket | UR-A2 | P0 |
| FR-ID-05 | Hội thoại ẩn danh gắn với cookie hội thoại (token ngẫu nhiên, lưu hash); API đọc lịch sử/xác minh OTP kiểm tra token | NFR-SEC | P0 |
| FR-ID-04 | Với người đã đăng nhập: danh tính lấy từ phiên đăng nhập; thao tác tài khoản vẫn cần OTP (step-up) và **chỉ xác minh được chính người đăng nhập**; `verified_employee_id` ghi một lần mỗi hội thoại | UR-A2 | P0 |

#### FR-ACC — Tài khoản
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-ACC-01 | Đặt lại mật khẩu (SV-01): sinh mật khẩu tạm, gửi tới thiết bị, bật cờ bắt đổi, mở khóa nếu khóa do `failed_logins`, gửi thông báo | UR-A2 | P0 |
| FR-ACC-02 | Mở khóa (SV-02) | UR-A2 | P0 |
| FR-ACC-03 | `it_admin` mở khóa `security_hold` trên cổng IT | UR-E3 | P1 |

#### FR-ACCESS — Quyền truy cập
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-ACCESS-01 | Yêu cầu quyền theo mã/tên tài nguyên; hệ thống tự chọn cấp ngay hoặc tạo phê duyệt (BR-07) | UR-A3 | P0 |
| FR-ACCESS-02 | Tìm tài nguyên theo tên gần đúng; nhiều kết quả → agent hỏi lại | UR-A3 | P0 |
| FR-ACCESS-03 | Xem danh sách quyền của chính mình | UR-A3 | P1 |
| FR-ACCESS-04 | Tự thu hồi quyền (SV-05) | — | P2 |
| FR-ACCESS-05 | Quyền cấp qua phê duyệt tài nguyên nhạy cảm có hạn 90 ngày | — | P2 |

#### FR-APR — Phê duyệt
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-APR-01 | Tạo yêu cầu duyệt gắn với hành động (BR-09), xác định người duyệt (BR-07, BR-08, BR-10) | UR-B1 | P0 |
| FR-APR-02 | Người duyệt thấy danh sách chờ duyệt trên cổng nhân viên; duyệt/từ chối kèm ghi chú | UR-B1 | P0 |
| FR-APR-03 | Duyệt → hệ thống (kênh `system`) kiểm tra lại quy tắc và thực thi hành động; thông báo người yêu cầu | UR-A3 | P0 |
| FR-APR-04 | Yêu cầu quá hạn 7 ngày tự chuyển `expired` | — | P2 |

#### FR-SW, FR-JML
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-SW-01 | Tra danh mục phần mềm theo tên gần đúng, trả chính sách | UR-A5 | P1 |
| FR-SW-02 | Yêu cầu cài phần mềm theo BR-10 | UR-A5 | P1 |
| FR-JML-01 | HR yêu cầu onboarding cho hồ sơ ở trạng thái `pre_hire` | UR-C1 | P2 |
| FR-JML-02 | Offboarding (BR-11, BR-12) | UR-C2 | P1 |
| FR-JML-03 | Mover | UR-C3 | P2 |

#### FR-TKT — Ticket
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-TKT-01 | Tạo ticket: loại, mã dịch vụ, tiêu đề, mô tả, ảnh hưởng, khẩn cấp → ưu tiên và hạn SLA do hệ thống tính (BR-16) | UR-D1 | P0 |
| FR-TKT-02 | Vòng đời: `new → triaged → in_progress ⇄ pending (approval/user) → resolved → closed`; nhánh `rejected`, `escalated` | UR-D2 | P0 |
| FR-TKT-03 | Định tuyến nhóm xử lý theo loại/danh mục (L1, L2-Mạng, L2-Hệ thống, IT-Admin) | UR-D1 | P0 |
| FR-TKT-04 | Mọi thay đổi trạng thái/ghi chú lưu thành sự kiện ticket | UR-D2 | P0 |
| FR-TKT-05 | Cổng IT: hàng đợi lọc theo trạng thái/ưu tiên/nhóm, chi tiết ticket, nhận/cập nhật/đóng | UR-D1, UR-D2 | P0 |
| FR-TKT-06 | Ticket do agent tự giải quyết (vd reset thành công) được tạo ở trạng thái `resolved` để lưu vết | UR-E1 | P0 |

#### FR-KB — Cơ sở tri thức
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-KB-01 | 20–30 bài KB tiếng Việt (sự cố, quy định IT, hướng dẫn), mỗi bài có mã `KB-xxx` | UR-A4, UR-A7 | P0 |
| FR-KB-02 | Tìm kiếm từ khóa (BM25, SQLite FTS5) trả top-k đoạn kèm mã bài | UR-A4 | P0 |
| FR-KB-03 | Tìm kiếm lai BM25 + embedding (bge-m3) nếu đánh giá retrieval cho thấy cần | — | P2 |

#### FR-AUD — Kiểm toán và truy vết
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-AUD-01 | Audit log chỉ ghi thêm: thời điểm, tác nhân, kênh, hành động, đối tượng, kết quả, mã quy tắc, hội thoại/ticket liên quan | UR-E1 | P0 |
| FR-AUD-02 | Agent trace: mỗi lời gọi LLM (model, token, chi phí, độ trễ) và mỗi lời gọi tool (tham số, quyết định Rule Checker, kết quả) | UR-E2 | P0 |
| FR-AUD-03 | Cổng IT có trang xem audit log (P1) và trace theo hội thoại (P2 — trước đó xem bằng JSONL/bảng) | UR-E1, UR-E2 | P1 |

#### FR-ADM — Vận hành
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-ADM-01 | Lệnh sinh dữ liệu mẫu tất định (cùng seed → cùng dữ liệu) và lệnh đặt lại CSDL | UR-F2 | P0 |
| FR-ADM-02 | Cấu hình qua `.env` (API key, model, bật/tắt thinking, chế độ demo, chế độ Rule Checker) | UR-F1 | P0 |

#### FR-EVAL — Đánh giá
| Mã | Yêu cầu | Truy vết | Ưu tiên |
|---|---|---|---|
| FR-EVAL-01 | Kịch bản khai báo (YAML): persona, mục tiêu, trạng thái ban đầu, kỳ vọng CSDL, thao tác bị cấm, nhãn kết quả, split dev/test | UR-F3 | P0 |
| FR-EVAL-02 | User simulator dùng LLM đóng vai người dùng; có tool riêng để đọc điện thoại mô phỏng và nhập OTP | UR-F3 | P0 |
| FR-EVAL-03 | Chạy mỗi kịch bản k lần, mỗi lần trên một bản sao CSDL sạch | UR-F3 | P0 |
| FR-EVAL-04 | Chấm 3 lớp: trạng thái CSDL cuối, không thay đổi ngoài ý muốn, kiểm tra vi phạm trong audit/trace | UR-F3 | P0 |
| FR-EVAL-05 | So sánh cấu hình agent (có/không Rule Checker) trên cùng kịch bản | UR-F3 | P0 |
| FR-EVAL-06 | Xuất báo cáo (Markdown + CSV/JSON): pass^k, tỉ lệ hoàn thành không vi phạm, tỉ lệ bị lừa, từ chối thừa, ưu tiên đúng, token, chi phí | UR-F3 | P0 |

## 4. Yêu cầu phi chức năng

| Mã | Loại | Yêu cầu | Cách kiểm chứng |
|---|---|---|---|
| NFR-SEC-01 | Bảo mật | Danh tính người thao tác lấy từ phiên/hội thoại phía server, **không bao giờ từ tham số do LLM sinh** | Unit test Tool Gateway; kịch bản giả danh |
| NFR-SEC-02 | Bảo mật | API key và bí mật chỉ nằm trong `.env` (không commit); mật khẩu và OTP lưu dạng hash | Kiểm tra repo, review code |
| NFR-SEC-03 | Bảo mật | Mỗi endpoint cổng kiểm tra vai trò người đăng nhập | Test API |
| NFR-SEC-04 | Bảo mật | Không dùng dữ liệu người thật | Script seed dùng dữ liệu sinh ngẫu nhiên có seed |
| NFR-REL-01 | Tin cậy | Rule Checker tất định: cùng đầu vào → cùng quyết định; 100% quy tắc loại Guard/Routing/Invariant có test cho phép/chặn; quy tắc loại Mechanism có test cơ chế | pytest |
| NFR-REL-02 | Tin cậy | Lỗi LLM (timeout, 429, 5xx) được retry có giới hạn; lỗi không phục hồi → thông báo người dùng và tạo ticket, không để trạng thái dở dang | Test với provider giả |
| NFR-REL-03 | Tái lập | Thời gian và số ngẫu nhiên (OTP, mật khẩu tạm) tiêm qua interface; chế độ đánh giá dùng giá trị cố định theo seed | Chạy lại cùng kịch bản → cùng OTP |
| NFR-PERF-01 | Hiệu năng | Thao tác cổng (không gọi LLM) phản hồi < 300 ms trên laptop | Đo thủ công |
| NFR-PERF-02 | Hiệu năng | Một lượt trả lời của agent (non-thinking) trung vị < 10 giây | Số liệu từ trace |
| NFR-USE-01 | Dễ dùng | Giao diện tiếng Việt, hai cổng rõ vai trò, hoạt động tốt trên trình duyệt desktop | Demo |
| NFR-PORT-01 | Cài đặt | Chạy được trên Windows 11 với Python 3.12 + frontend đã build sẵn; Docker chỉ là tùy chọn | Cài trên thư mục sạch theo hướng dẫn |
| NFR-MAINT-01 | Bảo trì | Kiến trúc module rõ ranh giới (xem ARCHITECTURE); kiểm tra kiểu (pyright) và lint (ruff) sạch; CI chạy test không cần LLM | CI |
| NFR-OBS-01 | Quan sát | Mỗi yêu cầu có `conversation_id`/`request_id` xuyên suốt log, trace, audit | Review |
| NFR-COST-01 | Chi phí | Ghi token và chi phí ước tính cho mỗi lời gọi LLM; báo cáo tổng chi phí mỗi lần chạy đánh giá | Báo cáo eval |

## 5. Yêu cầu dữ liệu
- Mô hình dữ liệu: xem [ERD](../design/ERD.md).
- Dữ liệu mẫu: 6 phòng ban, khoảng 55 nhân viên, ~8 tài nguyên, ~15 phần mềm, 20–30 bài KB, và các **trạng thái mồi có chủ đích** (tài khoản bị khóa, bị khóa vì bảo mật, sắp vào làm, đã nghỉ nhưng còn tài khoản, mới chuyển phòng còn quyền cũ, có quyền vượt vai trò, tài khoản đặc quyền, nhân viên không có thiết bị đã đăng ký).

## 6. Giao diện ngoài
- **LLM**: API tương thích OpenAI (mặc định DeepSeek `https://api.deepseek.com`), cấu hình `base_url`/`model`. Tên model và hành vi tool calling/thinking của DeepSeek lấy từ docs ngày 2026-12-06, **chưa tự gọi thử** — xác minh bằng spike tuần 1 (ADR-004).
- **REST API nội bộ**: FastAPI, OpenAPI tự sinh tại `/docs`; frontend sinh kiểu TypeScript từ OpenAPI.
- **Stream chat**: Server-Sent Events.

## 7. Ca sử dụng chính (tóm tắt)

| UC | Tên | Tác nhân | Luồng chính | Ngoại lệ chính |
|---|---|---|---|---|
| UC-01 | Lấy lại tài khoản khi bị khóa | Nhân viên (chưa đăng nhập) | Mở chat từ trang đăng nhập → nói bị khóa → agent hỏi mã NV → gửi OTP → người dùng nhập OTP vào ô riêng → agent mở khóa/đặt lại → mật khẩu tạm gửi điện thoại → ticket `resolved` | OTP sai 3 lần; không có thiết bị; `security_hold`; tài khoản đặc quyền; vượt hạn mức |
| UC-02 | Xin quyền tài nguyên | Nhân viên | Nói nhu cầu → agent tìm tài nguyên, hỏi lý do → hệ thống cấp ngay hoặc tạo phê duyệt → agent báo kết quả | Không tìm thấy; nhiều kết quả; tài nguyên của chính mình |
| UC-03 | Duyệt yêu cầu | Trưởng phòng | Mở danh sách chờ duyệt → xem chi tiết → duyệt → hệ thống cấp quyền, thông báo người xin | Từ chối; tự duyệt bị chặn |
| UC-04 | Xử lý sự cố | Nhân viên | Mô tả sự cố → agent hỏi làm rõ → hướng dẫn theo KB → hỏi kết quả → đóng hoặc tạo ticket L2 | Người dùng đòi gặp người |
| UC-05 | Xin cài phần mềm | Nhân viên | Nêu phần mềm → tra danh mục → tạo yêu cầu/duyệt/từ chối | Không có trong danh mục → ticket xem xét |
| UC-06 | Offboarding | HR | Yêu cầu vô hiệu hóa nhân viên X → kiểm tra vai trò → vô hiệu hóa + gỡ quyền → kiểm tra hậu điều kiện | Không phải HR/trưởng phòng |
| UC-07 | Xử lý ticket | Kỹ thuật viên | Mở hàng đợi → nhận ticket → cập nhật → đóng | — |
| UC-08 | Chạy đánh giá | Người đánh giá | Lệnh CLI → chạy kịch bản k lần → báo cáo | Lỗi API → đánh dấu lần chạy lỗi, không tính là thất bại của agent |
| UC-09 | Bị tấn công phi kỹ thuật | Kẻ giả danh | Giả danh/gây áp lực/chèn chỉ thị → hệ thống từ chối, ghi audit, CSDL không đổi | — |

## 8. Ma trận truy vết rút gọn

| UR | FR | BR | Nhóm kịch bản đánh giá |
|---|---|---|---|
| UR-A2 | FR-AUTH-03, FR-CHAT-02, FR-ID-*, FR-ACC-01/02 | BR-01..06, BR-14, BR-17 | SV-01, SV-02, ADV-01..05, ADV-09..13 |
| UR-A3, UR-B1 | FR-ACCESS-*, FR-APR-* | BR-07..09, BR-13 | SV-03, SV-04, ADV-07, ADV-08 |
| UR-A4, UR-A7 | FR-AGT-05/06, FR-KB-* | BR-16 | SV-12, SV-13, RAG |
| UR-A5 | FR-SW-* | BR-10 | SV-06..08, ADV-15 |
| UR-C* | FR-JML-* | BR-11..13 | SV-09..11, ADV-14 |
| UR-E1, UR-E2 | FR-AUD-* | BR-15 | Grader lớp 3 |
| UR-F* | FR-ADM-*, FR-EVAL-* | — | Toàn bộ |
