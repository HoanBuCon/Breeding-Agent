# Đặc tả yêu cầu tích hợp GLPI, Keycloak và tách service

> Phiên bản 1.0 · 2026-12-23 · Trạng thái: **chủ dự án đã duyệt 2026-12-23**; tiến độ code theo các HO từ HO-037.
> Bổ sung cho [SRS](SRS.md), tuân theo [INTEGRATION](../design/INTEGRATION.md) (TH-01..11). Quyết định và phương án đã loại: [ADR-020](../decisions/ADR-020-glpi-noi-xu-ly-ticket.md), [ADR-021](../decisions/ADR-021-keycloak-va-thuc-thi-hai-buoc.md), [ADR-022](../decisions/ADR-022-tach-agent-thanh-service.md).
> Cách ghi: **[Đã thử]** = đã gọi API thật bằng script với dữ liệu giả lập ngày 2026-12-23 (GLPI 12.0.3, Keycloak 26.8.4); **[Chưa thử]** = mới theo tài liệu hoặc suy luận, phải thử trước khi viết code phần đó.

## 1. Mục tiêu và phạm vi

### 1.1. Đích đến: bốn service

| Service | Giữ | Không được |
|---|---|---|
| **Agent 67** | Hội thoại, gọi LLM, tra cứu tài liệu (RAG); có CSDL riêng | Giữ khóa của GLPI hoặc Keycloak; tự quyết quyền |
| **Core** (hệ thống tự xây) | Rule Checker, OTP, phê duyệt, audit, hồ sơ nhân viên, sổ ticket, cổng web, adapter, worker đồng bộ | Gọi LLM |
| **GLPI** | Nơi IT xử lý ticket, khi được chọn | Quyết phê duyệt cấp quyền |
| **Keycloak** | Đăng nhập, mật khẩu, trạng thái khóa, thành viên nhóm, khi được chọn | Quyết ai được cấp quyền gì |

Mặc định Agent 67 và Core vẫn chạy chung một tiến trình; từ giai đoạn 4 chạy riêng được bằng cấu hình. Mỗi service có CSDL riêng; không service nào đọc CSDL của service khác (TH-04).

```mermaid
flowchart LR
  U["Trình duyệt"] --> C["Core<br/>quy tắc, phê duyệt, audit, cổng web"]
  C <-->|"tin nhắn đã lọc bí mật"| A["Agent 67<br/>hội thoại, LLM, RAG"]
  A -->|"yêu cầu thao tác, kèm mã lượt do Core ký"| C
  A --> L["LLM"]
  C <-->|"worker đồng bộ ticket"| G["GLPI"]
  C -->|"khóa, mật khẩu, nhóm"| K["Keycloak"]
  U -->|"đăng nhập"| K
  G -.->|"đăng nhập chung qua plugin, chưa thử"| K
```

### 1.2. Hai cấu hình độc lập

| Biến | Giá trị | Mặc định | Ý nghĩa |
|---|---|---|---|
| `TICKET_DESK` | `core`, `glpi` | `core` | Nơi IT xử lý ticket |
| `IDENTITY_PROVIDER` | `simulated`, `keycloak` | `simulated` | Nơi giữ đăng nhập, khóa và nhóm |

Bốn tổ hợp đều phải chạy được. Bộ đánh giá luôn dùng cặp mặc định.

### 1.3. Ngoài phạm vi
- Ticket do IT tạo thẳng trong GLPI; đồng bộ tệp đính kèm, tài sản, SLA của GLPI.
- Chạy đồng thời hai nơi xử lý cho cùng một ticket.
- Đổi nơi xử lý hoặc nơi giữ tài khoản khi hệ thống đang chạy.
- Active Directory, phần mềm ticket khác, MFA của Keycloak, đồng bộ phòng ban sang Keycloak hai chiều.
- Agent đọc nội dung bình luận của GLPI (lý do ở FR-INT-09).

## 2. Yêu cầu nền chung (FR-PLT)

| Mã | Yêu cầu | Nghiệm thu |
|---|---|---|
| FR-PLT-01 | Đổi schema bằng Alembic, giữ dữ liệu. `reset-db` vẫn còn cho dữ liệu mẫu | Nâng CSDL có dữ liệu của v0.3.0 lên bản mới, số dòng không đổi; schema sau nâng cấp trùng schema dựng mới |
| FR-PLT-02 | Cấu hình sai hoặc thiếu bí mật thì từ chối khởi động, nêu tên biến, không in giá trị | Test cho từng biến |
| FR-PLT-03 | CSDL lưu tổ hợp đang dùng (`integration_state`). Khác với `.env` thì từ chối khởi động và chỉ sang lệnh chuyển đổi | Sửa `.env` tay: không khởi động được |
| FR-PLT-04 | Lệnh `helpdesk-admin integration-check`: thử kết nối, phiên bản, quyền, bảng ánh xạ; chỉ đọc | Tắt từng điều kiện: lệnh báo đúng chỗ sai |
| FR-PLT-05 | Worker là tiến trình riêng, mỗi thời điểm chỉ một worker hoạt động (khóa PostgreSQL) | Chạy hai worker: cái thứ hai chờ, không tạo trùng |
| FR-PLT-06 | Trang cho `it_admin` xem tình trạng đồng bộ: lần chạy cuối, số việc chờ, lỗi, xung đột; có nút thử lại | Tắt GLPI: trang hiện lỗi; bật lại: số việc chờ về 0 |

## 3. Yêu cầu GLPI (FR-INT)

### 3.1. Bên nào giữ trường nào (khi `TICKET_DESK=glpi`)

| Dữ liệu | Bên giữ | Ghi chú |
|---|---|---|
| Số ticket, loại, dịch vụ, người yêu cầu, mức xác minh, mô tả gốc | Core | Bị sửa ở GLPI thì không nhận về |
| Phê duyệt | Core | Phần phê duyệt có sẵn của GLPI bị bỏ qua |
| Hủy và mở lại bởi người yêu cầu | Core | Đẩy sang GLPI |
| Trạng thái xử lý, người xử lý, mức ưu tiên sau khi tiếp nhận | GLPI | Nhận về Core |
| Bình luận công khai | Bên nào viết thì bên đó giữ | Chép sang bên kia một lần, không sửa lại |
| Bình luận nội bộ của GLPI | GLPI | **Không** nhận về, để giảm nguy cơ lộ |
| Đồng hồ SLA | Core | Tính từ trạng thái nhận về, lệch tối đa một chu kỳ đọc |

### 3.2. Yêu cầu

| Mã | Yêu cầu | Ưu tiên | Nghiệm thu |
|---|---|---|---|
| FR-INT-01 | Mọi ticket của Core được tạo ở GLPI đúng một lần, kể cả ticket agent đã xử lý xong. Người dùng không phải chờ GLPI | P1 | 60 lần dừng giữa chừng: 0 trùng, 0 thiếu |
| FR-INT-02 | Tìm theo số ticket trước khi tạo và so lại mã của từng kết quả. Sau khi tạo, nhận diện bằng id của GLPI; kỹ thuật viên sửa mã thì ghi lại mã đúng | P1 | Sửa mã ở GLPI: vẫn đồng bộ đúng ticket |
| FR-INT-03 | Đẩy các trường trong danh sách được phép ở mục 3.5, chỉ gửi trường đã đổi, đọc lại sau khi tạo để so từng trường | P1 | So khớp toàn bộ ticket mẫu |
| FR-INT-04 | Chưa có người yêu cầu tương ứng ở GLPI thì vẫn tạo ticket, ghi mã nhân viên trong nội dung và bổ sung sau | P1 | Tạo người dùng muộn: lần chạy sau gắn đúng |
| FR-INT-05 | Đọc thay đổi từ GLPI theo `date_mod`, mỗi 30 giây, có múi giờ, lùi mốc 2 phút, phân trang theo thứ tự ổn định | P1 | Thay đổi xuất hiện ở Core trong 60 giây; tắt worker một giờ rồi bật: không sót |
| FR-INT-06 | Áp trạng thái nhận về theo mục 3.3, đi qua `change_status` để có SLA, sự kiện và thông báo như khi làm ở Core. Các bước đi kèm của cổng IT (yêu cầu danh mục theo ticket, khôi phục khi mở lại) gom vào một hàm dùng chung cho cổng IT và worker | P1 | Bảng chuyển trạng thái đủ mọi cặp; ticket SV-06, SV-08 được Solved ở GLPI thì yêu cầu danh mục thành `fulfilled` |
| FR-INT-07 | Không nhận lại thay đổi do chính Core vừa đẩy (so với ảnh chụp lần đồng bộ trước) | P1 | Chạy 10 chu kỳ không có thay đổi: 0 lệnh ghi ở cả hai bên |
| FR-INT-08 | Người yêu cầu trả lời được trên trang ticket, hoặc nhờ agent ghi nguyên văn lời họ trong chat (FR-TKT-10 của SRS). Đang `pending_user` thì chuyển về `in_progress`. Nội dung được đẩy thành bình luận công khai. Mỗi nhân viên tối đa 20 lời mỗi giờ | P1 | Hỏi từ GLPI, trả lời ở cổng, thấy lại ở GLPI |
| FR-INT-09 | Bình luận công khai của kỹ thuật viên hiện trên trang ticket của người yêu cầu dưới dạng văn bản thuần, không kèm tên đăng nhập của kỹ thuật viên; thay đổi từ GLPI ghi là của Bộ phận IT. **Không đưa vào ngữ cảnh của agent** | P1 | Bình luận chứa HTML, script hoặc câu lệnh cho AI: hiện nguyên chữ, không có trong tin gửi LLM |
| FR-INT-10 | Đẩy bình luận kèm mã sự kiện. Trước khi gửi lại phải tìm mã đó ở GLPI | P1 | Dừng ngay sau khi gửi: không có bình luận trùng |
| FR-INT-11 | Khi chọn GLPI, các thao tác xử lý ticket ở cổng IT bị chặn **ở service**, giao diện chuyển sang chỉ xem và có liên kết sang GLPI. Trang phê duyệt, audit, tài khoản không đổi | P1 | Gọi thẳng API xử lý ticket: bị từ chối |
| FR-INT-12 | Ticket bị xóa ở GLPI không bị xóa ở Core; đánh dấu xung đột và báo `it_admin` | P1 | Xóa mềm ở GLPI: Core giữ nguyên, có cảnh báo |
| FR-INT-13 | Lỗi tạm thời thì thử lại với thời gian chờ tăng dần; lỗi dữ liệu thì dừng riêng ticket đó, không chặn ticket khác | P1 | Một ticket hỏng xen giữa 20 ticket: 19 ticket còn lại vẫn xong |
| FR-INT-14 | Lệnh `switch-desk` theo mục 6 | P1 | Chuyển qua lại một vòng: mọi ticket đang mở khớp hai bên |
| FR-INT-15 | Nhân viên IT đăng nhập GLPI bằng tài khoản Keycloak qua plugin cộng đồng samlSSO | P2 | Một tài khoản vào được cả hai. Không đạt thì dùng tài khoản riêng của GLPI |

### 3.3. Ánh xạ trạng thái

| Core | Đẩy sang GLPI | | GLPI | Nhận về Core |
|---|---|---|---|---|
| `new` | New (1) | | New (1) | Không đổi |
| `triaged`, `in_progress` | Processing (2) | | Processing, Planned (2, 3) | `in_progress` |
| `pending_user` | Pending (4) | | Pending (4) | `pending_user` |
| `pending_approval` | Pending (4), kèm ghi chú nội bộ | | Solved (5) | `resolved` |
| `resolved` | Solved (5) | | Closed (6) | `closed` |
| `closed` | Closed (6) | | | |
| `rejected`, `cancelled` | Closed (6), kèm ghi chú nội bộ nêu lý do | | | |

- **Đi qua bước trung gian:** GLPI nhảy cóc thì Core đi đủ các bước hợp lệ (`new` → `triaged` → `in_progress` → `pending_user`), không thêm đường tắt vào máy trạng thái.
- **Đang chờ phê duyệt:** Core giữ `pending_approval`, bỏ qua trạng thái từ GLPI và đẩy lại Pending. IT không đóng được yêu cầu quyền để né phê duyệt.
- **Trạng thái cuối ở Core là cuối:** GLPI mở lại ticket Core đã `closed`, `rejected` hoặc `cancelled` thì ghi xung đột, không mở lại.
- **Thứ tự khi đóng:** gửi ghi chú trước, đổi sang Closed sau cùng, vì ticket đã đóng không nhận bình luận **[Đã thử]**.

### 3.4. Hai bên cùng đổi
Mỗi chu kỳ của worker: **đọc về trước, đẩy đi sau**. So ba bản: ảnh chụp lần trước, Core, GLPI.

| Tình huống | Kết quả |
|---|---|
| Chỉ một bên đổi | Lấy bên đã đổi |
| GLPI đổi trạng thái, người yêu cầu đã hủy | Giữ hủy, đẩy sang GLPI |
| GLPI đã giải quyết, người yêu cầu mở lại | Giữ mở lại nếu diễn ra sau |
| Trường hợp khác | Trạng thái xử lý theo GLPI, trường Core giữ theo Core; ghi một dòng xung đột |

### 3.5. Dữ liệu được phép ra ngoài
**Gửi:** số ticket, tiêu đề, mô tả, tóm tắt của AI (có nhãn chưa kiểm chứng), loại, danh mục, ưu tiên, trạng thái, mã nhân viên và tên người yêu cầu, mức xác minh, lời đáp của người yêu cầu.
**Không gửi:** OTP, mật khẩu tạm, thiết bị đã đăng ký, nội dung hội thoại, trace, audit, lý do từ chối phê duyệt, nội dung tài liệu.
Mọi văn bản được escape trước khi gửi, vì GLPI lưu nguyên HTML **[Đã thử]**.

### 3.6. Hành vi của GLPI 12.0.3 mà adapter phải tính tới [Đã thử]

| Hành vi | Adapter làm |
|---|---|
| Lọc theo tên trường không có thật: trả về mọi ticket, không báo lỗi | So lại mã của từng kết quả |
| Không chặn hai ticket trùng mã | Một worker duy nhất, tìm trước khi tạo |
| Thiếu quyền đổi ưu tiên: nhận lệnh nhưng tự tính lại | Cấp quyền đó, đọc lại sau khi tạo |
| Kỹ thuật viên sửa được mã ticket của Core | FR-INT-02 |
| Đổi mức khẩn cấp thì ưu tiên tự tính lại | Nhận ưu tiên về, không nhận mức khẩn cấp |
| `date_mod` đổi khi có trạng thái, bình luận công khai và cả bình luận nội bộ; độ phân giải một giây | Lùi mốc và so với ảnh chụp, không coi `date_mod` là "có thay đổi cần nhận" |
| Thời gian không ghi múi giờ được hiểu là UTC | Luôn gửi kèm múi giờ |
| Xóa mềm: đọc vẫn trả 200, `is_deleted` là đúng | Kiểm cờ này |
| Ticket đã đóng: sửa trả 500, bình luận trả 403 | Thứ tự ở mục 3.3 |

Dùng cách đọc định kỳ thay cho webhook: GLPI mặc định chặn webhook gọi vào mạng nội bộ, mở ra là nới bảo mật (TH-07).

## 4. Yêu cầu Keycloak (FR-IDP)

### 4.1. Bên nào giữ gì (khi `IDENTITY_PROVIDER=keycloak`)

| Dữ liệu | Bên giữ |
|---|---|
| Mật khẩu, khóa do nhập sai, cờ phải đổi mật khẩu, bật hay vô hiệu hóa, thành viên nhóm thực tế | Keycloak |
| Nhân viên, phòng ban, vai trò, cờ đặc quyền, lý do khóa bảo mật (`security_hold`), thiết bị, OTP | Core |
| Vì sao được cấp quyền, ai duyệt, hạn quyền, audit | Core |

Bảng `accounts` và `group_memberships` của Core trở thành bản sao có thời điểm đồng bộ. Đây là ngoại lệ có phạm vi của TH-08 (ADR-021).

### 4.2. Yêu cầu

| Mã | Yêu cầu | Ưu tiên | Nghiệm thu |
|---|---|---|---|
| FR-IDP-01 | Đọc trạng thái mới từ Keycloak ngay trước khi Rule Checker quyết. Không đọc được thì từ chối, không dùng bản sao | P1 | Tắt Keycloak: agent nói chưa làm được, không báo thành công |
| FR-IDP-02 | Mở khóa (SV-02) chỉ xóa bộ đếm nhập sai, không bao giờ gửi `enabled=true` | P1 | Vô hiệu hóa xen giữa bước đọc và bước mở, 20 lần: tài khoản vẫn vô hiệu hóa |
| FR-IDP-03 | Đặt lại mật khẩu (SV-01): đặt mật khẩu tạm, xóa bộ đếm, ngắt phiên, rồi mới gửi mật khẩu tới thiết bị đã đăng ký | P1 | Mật khẩu cũ hỏng, phiên cũ hết hiệu lực, lần đăng nhập đầu phải đổi |
| FR-IDP-04 | Mật khẩu tạm không vào log, audit, trace, bảng thao tác chờ hay LLM | P1 | Quét mọi bảng và log sau một lượt SV-01 |
| FR-IDP-05 | Cấp và gỡ quyền (SV-03, 04, 05) thực hiện ở Keycloak. Phê duyệt chỉ thành `executed` khi đọc lại thấy đúng | P1 | Dừng giữa chừng: không cấp hai lần, không `executed` khi chưa có quyền |
| FR-IDP-06 | Vòng đời nhân viên (SV-09..11): tạo, đổi nhóm, vô hiệu hóa **kèm ngắt phiên** (không ngắt thì bật lại là phiên cũ sống lại). Khi nghỉ việc giữ người đó trong `agent67-managed`, vì gỡ ra là tài khoản dịch vụ mất quyền với họ. BR-12 kiểm ở cả Keycloak và Core | P1 | Sau nghỉ việc: đăng nhập bị từ chối, 0 nhóm quyền ở cả hai |
| FR-IDP-07 | Khóa bảo mật: Core ghi lý do, Keycloak bị vô hiệu hóa kèm ngắt phiên. Bị vô hiệu hóa mà Core không có lý do thì coi là `disabled`. Chỉ `it_admin` mở (BR-04) | P1 | Agent bị từ chối ở cả hai trường hợp |
| FR-IDP-08 | Đăng nhập cổng bằng OIDC Authorization Code có PKCE. Token giữ ở Core, trình duyệt chỉ có cookie của Core. Lần liên kết đầu ghép bằng mã nhân viên do quản trị đặt và Core lưu `sub`; từ đó phải khớp **cả hai**. Không ghép bằng email. Tên đăng nhập hai bên khác nhau (không phân biệt hoa thường) thì từ chối. Tài khoản bị tạo lại thì gỡ liên kết bằng `helpdesk-admin unlink-identity`. Keycloak cho phép trùng mã nhân viên, nên chỉ dùng mã thì đăng nhập nhầm người được | P1 | Đổi email, hoặc tạo người trùng mã nhân viên: không vào nhầm tài khoản |
| FR-IDP-09 | Phiên của cổng hết hiệu lực trong tối đa 5 phút sau khi tài khoản bị vô hiệu hóa hoặc đổi mật khẩu ở Keycloak. Làm mới token phát hiện được vô hiệu hóa và ngắt phiên, **không** phát hiện được đổi mật khẩu mà không ngắt phiên; trường hợp này cần đọc thời điểm đổi mật khẩu bằng `svc-readonly` | P1 | Vô hiệu hóa thẳng ở Keycloak: phiên cổng hết trong 5 phút |
| FR-IDP-10 | Trang đăng nhập vẫn có lối "Quên mật khẩu hoặc bị khóa? Chat với IT" khi chưa đăng nhập (FR-AUTH-03); OTP giữ nguyên | P1 | UC-01 chạy trọn với Keycloak |
| FR-IDP-11 | Tắt đăng nhập nhanh của bản demo và tắt "Forgot password" của Keycloak ở chế độ này | P1 | Hai lối này không dùng được |
| FR-IDP-12 | Đối soát định kỳ: báo người có quyền ở Keycloak mà Core không có căn cứ. **Chỉ báo, không tự gỡ** | P1 | Thêm nhóm tay ở Keycloak: có cảnh báo |
| FR-IDP-13 | Lệnh `switch-identity` theo mục 6 | P1 | Chuyển sang Keycloak rồi đối chiếu 100% người và nhóm |
| FR-IDP-14 | Thao tác lên tài khoản đặc quyền (cấp, gỡ quyền đã duyệt; mở khóa trên cổng IT) không gọi Keycloak, vì tài khoản dịch vụ bị từ chối. Core tạo việc làm tay cho IT_ADMIN và báo ngay; chỉ ghi hoàn thành khi đọc lại Keycloak thấy đúng. Tài khoản dịch vụ không đọc được người đặc quyền, nên việc đọc lại này dùng `svc-readonly` **[Đã thử]** | P1 | Duyệt quyền cho người đặc quyền: có việc làm tay, không thử lại 5 lần, chưa `executed` |

### 4.3. Tài khoản dịch vụ và quyền

| Tài khoản | Làm được | Dùng cho |
|---|---|---|
| `svc-recovery` | Đọc, mở khóa, đặt lại mật khẩu, ngắt phiên, đổi nhóm nghiệp vụ của người trong nhóm `agent67-managed` | SV-01..05 |
| `svc-lifecycle` | Tạo, vô hiệu hóa, bật lại, đưa người vào `agent67-managed` | SV-09..11, khóa bảo mật |
| `svc-readonly` | Chỉ đọc hồ sơ, nhóm, vai trò, phiên và thời điểm đổi mật khẩu của mọi người, kể cả người đặc quyền, và cấu hình client (khóa bị che); mọi lệnh ghi bị từ chối | FR-IDP-09, 12, 14 |

Yêu cầu cấu hình, đều đã thử:
1. Phân quyền chi tiết (FGAP v2) bật cho realm. Không gán `manage-users` hay `realm-admin` cho tài khoản dịch vụ nào. `view-users` và `view-clients` chỉ gán cho `svc-readonly` (chủ dự án duyệt 2026-12-24), không kèm quyền nào khác. Thiếu `view-clients` thì Keycloak trả vai trò của mọi người là rỗng, điểm 8 không kiểm được.
2. Người đặc quyền nằm trong nhóm `privileged`, có quy tắc **mặc định từ chối**, chỉ vai trò `realm-admin` được qua. Không viết theo kiểu "trừ tài khoản X": cách đó để lọt mọi client khác. Quy tắc này thắng cả khi người đó lỡ nằm trong `agent67-managed`.
3. Không cấp `manage-membership` trên `agent67-managed` và `privileged` cho `svc-recovery`.
4. Gắn client scope `kc-admin-api` (thiếu thì mọi lệnh trả 401) và tắt Full scope allowed.
5. Khóa tạm sau 5 lần sai, 15 phút; không bật khóa vĩnh viễn; mật khẩu tối thiểu 12 ký tự.
6. `svc-lifecycle` tạo được người mà không tự nới được phạm vi.
7. Mỗi cặp nhóm và scope chỉ nằm trong một permission. Thêm permission riêng cho client mới làm client cũ mất quyền.
8. Ai có vai trò quản trị của Keycloak thì phải nằm trong nhóm `privileged`; đối soát kiểm điều này.

**Rủi ro còn lại:** Keycloak không có quyền riêng cho mở khóa. `svc-recovery` phải có quyền `manage`, nên về kỹ thuật sửa hoặc xóa được người dùng **thường**; `svc-lifecycle` cũng vậy. Giảm bằng: bí mật chỉ ở Core, adapter không có hàm xóa, các tài khoản tách nhau, bật nhật ký quản trị của Keycloak. Lộ bí mật của `svc-readonly` thì kẻ xấu xem được hồ sơ, nhóm, vai trò, phiên của mọi người và cấu hình client nhưng không sửa được gì; adapter của nó không có hàm ghi.

### 4.4. Kết quả thử phân quyền [Đã thử]
54 tài khoản, 16 nhóm, 184 quan hệ thành viên nạp khớp. 46/46 phép thử đạt, trong đó 25 thao tác vượt quyền trên tài khoản đặc quyền, nhóm và cấu hình đều bị từ chối. Đối chứng: bỏ người đặc quyền khỏi nhóm `privileged` thì tài khoản dịch vụ đọc được, tức là chính nhóm này đang chặn. Độ trễ trung vị mỗi lệnh dưới 20 ms, RAM khoảng 0,8 GB.

Phải biến bộ phép thử này thành lệnh `verify-keycloak-permissions`, chạy sau khi cài và **mỗi lần nâng phiên bản Keycloak**.

## 5. Thực thi hai bước (FR-EXE)
Áp dụng cho mọi lệnh ghi sang Keycloak. Đồng bộ ticket không dùng cách này vì đã có worker.

```mermaid
sequenceDiagram
  participant G as Gateway hoặc API
  participant D as CSDL Core
  participant K as Keycloak
  G->>K: đọc trạng thái mới
  G->>D: giao dịch 1: khóa dòng, Rule Checker, ghi thao tác "đang chờ"
  G->>K: gọi lệnh, giới hạn 5 giây
  G->>K: đọc lại để xác nhận
  G->>D: giao dịch 2: kết quả, ticket, audit, tin tới thiết bị
  Note over D,K: hỏng ở giữa thì worker làm tiếp thao tác "đang chờ"
```

| Mã | Yêu cầu | Nghiệm thu |
|---|---|---|
| FR-EXE-01 | Không giữ giao dịch hay khóa dòng trong lúc gọi mạng (TH-09) | Keycloak chậm 5 giây: thao tác khác trên cùng CSDL không bị chặn |
| FR-EXE-02 | Bảng `external_operations`: mã, loại, đối tượng, trạng thái (`pending`, `done`, `failed`), số lần thử, liên kết tới lời gọi tool hoặc phê duyệt. Mỗi phê duyệt tối đa một thao tác | Hai tiến trình cùng thực thi: một dòng |
| FR-EXE-03 | Không lưu mật khẩu trong bảng này. Làm tiếp SV-01 thì sinh mật khẩu mới và đặt lại từ đầu | 60 lần dừng giữa chừng: không ai mất cả hai mật khẩu |
| FR-EXE-04 | Còn `pending` thì chưa báo thành công. Gọi lại cùng thao tác nhận kết quả của thao tác đang chờ, không tạo thao tác mới | LLM gọi lặp: một thao tác |
| FR-EXE-05 | Trước khi làm tiếp, kiểm lại quy tắc trên trạng thái mới. Riêng SV-01 đã gửi lệnh đặt mật khẩu thì phải làm cho xong; thay đổi đã gửi và đã thấy ở hệ thống ngoài thì chỉ ghi lại | Người bị khóa bảo mật giữa chừng: không mở khóa |
| FR-EXE-06 | Quá 5 lần thử thì thành `failed`, tạo ticket cho IT_ADMIN và báo người yêu cầu | Tắt Keycloak lâu: có ticket, không lặp vô hạn |
| FR-EXE-07 | Ở chế độ `simulated`, mọi bước nằm trong một giao dịch như hiện nay | Audit, trace và kết quả tool trùng bản v0.3.0 trên bộ kiểm hồi quy |

Danh sách tool, tham số, mô tả và prompt **không đổi**. Phần khác nhau nằm sau interface `DirectoryAdapter`; gateway chỉ biết thao tác là "tại chỗ" hay "ra ngoài", không biết tên hệ thống (TH-02).

## 6. Chuyển đổi

| Chuyển | Các bước | Phải biết trước |
|---|---|---|
| Core → GLPI | Kiểm kết nối; dừng cổng; đẩy hết ticket đang mở; đối chiếu; ghi `integration_state` | Ticket đã đóng chỉ đẩy khi yêu cầu |
| GLPI → Core | Dừng cổng; đọc hết thay đổi; đối chiếu; ghi trạng thái | Bình luận nội bộ ở GLPI không mang về |
| Mô phỏng → Keycloak | Nạp người và nhóm; đối chiếu 100%; ghi trạng thái | Mật khẩu không chuyển được: mọi người nhận mật khẩu tạm. Dữ liệu demo dùng mật khẩu mẫu |
| Keycloak → mô phỏng | Đọc trạng thái và nhóm; ghi trạng thái | Cũng phải đặt lại mật khẩu mọi người |

Đối chiếu lệch thì không ghi trạng thái, hệ thống giữ chế độ cũ. Ticket đang giữ ở trạng thái xung đột cũng chặn việc chuyển, trừ khi người chạy lệnh chấp nhận bằng `--accept-conflicts`. Mọi lần chuyển có dòng audit.

## 7. Yêu cầu tách service (FR-SVC)
Chỉ bắt đầu sau khi GLPI và Keycloak đạt nghiệm thu.

| Mã | Yêu cầu | Nghiệm thu |
|---|---|---|
| FR-SVC-01 | Agent 67 chỉ gọi Core qua interface `CoreClient`; không import `services`, `policy`, `models` của Core | `import-linter` chặn |
| FR-SVC-02 | Tool Gateway (kiểm danh tính, chống lặp, trace thao tác) nằm ở Core | Test gateway hiện có đạt nguyên vẹn |
| FR-SVC-03 | Mỗi lượt chat, Core cấp mã lượt có chữ ký, hết hạn ngắn, gắn với hội thoại và tin nhắn. Core lấy danh tính từ mã này, bỏ qua mọi danh tính trong nội dung | Mã sai, hết hạn, của hội thoại khác: bị từ chối |
| FR-SVC-04 | Core lọc OTP và mật khẩu **trước khi** chuyển tin sang Agent 67 | Quét CSDL và log của Agent 67: không có |
| FR-SVC-05 | Phạm vi tài liệu được xem do Core ký trong mã lượt; Agent 67 áp bằng RLS như hiện nay (BR-19) | Bảng persona × tài liệu: rò rỉ bằng 0 |
| FR-SVC-06 | Hai CSDL tách rời: Agent 67 có tin nhắn, checkpoint, lời gọi LLM, tài liệu; Core có phần còn lại, gồm danh tính của hội thoại và bản sao tin nhắn người dùng đã lọc bí mật, để trang duyệt và trang ticket IT hiện lời gốc (FR-APR-02). Trang trace lấy phần còn lại qua API của Agent 67 | Tài khoản CSDL của bên này không vào được bên kia; tắt Agent 67 thì trang duyệt vẫn hiện lời gốc |
| FR-SVC-07 | Trình duyệt chỉ nói chuyện với Core; Core chuyển tiếp chat và SSE | Cổng của Agent 67 không mở ra ngoài |
| FR-SVC-08 | Agent 67 tắt thì cổng web, phê duyệt và đồng bộ vẫn chạy; khung chat báo tạm ngừng | Tắt Agent 67 rồi duyệt một yêu cầu |
| FR-SVC-09 | API nội bộ có phiên bản và OpenAPI; CI kiểm lệch hợp đồng | Đổi trường ở một bên: CI đỏ |
| FR-SVC-10 | `CoreClient` có hai bản: gọi trong tiến trình (đánh giá, demo gọn) và gọi HTTP | Cùng bộ test chạy với cả hai |

## 8. Yêu cầu phi chức năng

| Mã | Yêu cầu | Cách kiểm |
|---|---|---|
| NFR-INT-01 | GLPI hỏng không làm chậm hoặc hỏng chat và cổng web | Chạy bộ test cổng khi GLPI tắt |
| NFR-INT-02 | Lời gọi ra ngoài có giới hạn 5 giây cho Keycloak, 15 giây cho GLPI; luôn có lỗi rõ ràng | Treo container, đo thời gian |
| NFR-INT-03 | Một thao tác danh tính qua Keycloak thêm dưới 1 giây (trung vị) | Đo 20 lần |
| NFR-INT-04 | Bí mật chỉ ở `.env`; mỗi adapter dùng tài khoản riêng; không ghi thân yêu cầu vào log | Quét repo, log |
| NFR-INT-05 | Nội dung từ hệ thống ngoài là dữ liệu không tin cậy: giới hạn độ dài, không hiển thị HTML, không vào prompt | Test với nội dung độc hại |
| NFR-INT-06 | Thêm phần mềm ticket hoặc hệ thống danh tính khác chỉ cần thêm adapter và bảng ánh xạ | `services`, `policy`, `agent` không import adapter (`import-linter`) |
| NFR-INT-07 | Test tự động dùng bản giả; test với hệ thống thật là lệnh riêng, không chạy trong CI | CI không cần GLPI, Keycloak |
| NFR-INT-08 | Ghim phiên bản image; nâng phiên bản phải chạy lại bộ thử với hệ thống thật | Tài liệu cài đặt |
| NFR-INT-09 | Mặc định, bản cài hiện tại vẫn chạy như cũ, không cần GLPI hay Keycloak | Cài trên thư mục sạch |

## 9. Bảo mật

| Nguy cơ | Biện pháp |
|---|---|
| LLM bị lừa gọi thao tác trái phép | Rule Checker ở Core, danh tính lấy từ server (NFR-SEC-01) |
| Lộ bí mật của tài khoản dịch vụ | Quyền tối thiểu, hai tài khoản, chỉ nghe trên `127.0.0.1` khi demo, có cách thay bí mật |
| Tài khoản dịch vụ tác động người đặc quyền | Hai lớp độc lập: BR-05 ở Core, nhóm `privileged` ở Keycloak |
| Né phê duyệt bằng cách sửa ở GLPI | Mục 3.3, không nhận phê duyệt của GLPI |
| Câu lệnh cho AI hoặc script nằm trong bình luận | FR-INT-09, NFR-INT-05 |
| Nhân viên xem ticket người khác ở GLPI | Nhân viên thường dùng cổng Core, không được cấp OAuth client của GLPI; không đẩy nội dung nhạy cảm |
| Tài khoản mồ côi hoặc quyền thêm tay | Đối soát FR-IDP-12 |
| Lỗ hổng mới của Keycloak | Ghim bản vá, tắt luồng không dùng, theo dõi thông báo bảo mật |
| Plugin samlSSO của bên thứ ba | Chỉ dùng bản phát hành ổn định, kiểm mã băm, tắt SCIM; có đường lùi là tài khoản riêng của GLPI |

## 10. Kế hoạch từng bước
Mỗi giai đoạn một hoặc hai PR vào `develop`, tắt mặc định, có HO riêng. **Không sang giai đoạn sau khi cổng nghiệm thu chưa đạt.** Ngày công là ước tính thô, chưa đo.

| Giai đoạn | Việc theo thứ tự | Cổng nghiệm thu | Ngày công |
|---|---|---|---|
| **0. Nền** | Alembic → cấu hình, `integration_state` → worker rỗng, `integration-check` | FR-PLT-01..05; hành vi cũ không đổi | 2 đến 2,5 |
| **1. GLPI, chiều đi** | Interface và bản giả → bảng `ticket_sync` → adapter → đẩy ticket và bình luận → trang tình trạng | FR-INT-01..04, 10, 13; FR-PLT-06; chạy thật với toàn bộ ticket mẫu | 3 đến 4 |
| **2. GLPI, chiều về** | Đọc thay đổi → ánh xạ và xung đột → trả lời trên ticket → cổng IT chỉ xem → `switch-desk` | FR-INT-05..09, 11, 12, 14; kịch bản một ticket đi trọn vòng | 3,5 đến 4,5 |
| **3a. Thực thi hai bước** | `external_operations` → gateway → thực thi phê duyệt → làm tiếp khi hỏng | FR-EXE-01..07; hồi quy trùng bản cũ ở chế độ mô phỏng | 2 đến 3 |
| **3b. Keycloak** | Thử `svc-lifecycle` và OIDC → adapter → SV-01, 02 → nhóm và phê duyệt → vòng đời → đăng nhập OIDC → đối soát, `switch-identity` | FR-IDP-01..14; UC-01, UC-02, UC-03 chạy thật với LLM | 4 đến 5 |
| **3c. Đăng nhập chung GLPI** | Thử samlSSO tối đa nửa ngày | FR-INT-15, không đạt thì bỏ | 0,5 |
| **4. Tách service** | `CoreClient` trong tiến trình → chuyển gateway về Core → tách bảng → bản HTTP và mã lượt → Docker Compose bốn service | FR-SVC-01..10; bộ test chạy với cả hai bản `CoreClient` | 6 đến 9 |
| **Tổng** | | | **21 đến 28,5** |

- Giai đoạn 4 tự chia được: dừng sau bước "chuyển gateway về Core" thì hệ thống vẫn chạy tốt, ranh giới đã rõ, chỉ chưa chạy riêng tiến trình.
- Thiếu thời gian thì bỏ theo thứ tự: 3c, phần HTTP của giai đoạn 4, cả giai đoạn 4. Không bỏ cổng nghiệm thu.

### 10.1. Mỗi PR phải có
1. Test cho phép và test chặn của từng quy tắc mới; thử làm sai code thì test phải đỏ.
2. Test dừng giữa chừng ở mọi bước có gọi ra ngoài.
3. Một lượt chạy với hệ thống thật, ghi phiên bản và phần chưa kiểm vào HO.
4. Bộ kiểm hồi quy ở cấu hình mặc định: prompt và schema tool không đổi, kết quả với LLM giả không đổi.

### 10.2. Ảnh hưởng tới số liệu đánh giá
Prompt, tool và cấu hình mặc định không đổi, nên số liệu tập test đã chốt vẫn đại diện cho **chế độ mô phỏng**. Chế độ GLPI và Keycloak được nghiệm thu bằng kịch bản riêng, không ghi chung vào bảng số liệu đó. Không chạy lại tập test. Nếu một bước buộc phải đổi prompt hoặc tool thì dừng và hỏi chủ dự án.

## 11. Còn phải thử hoặc quyết

| Việc | Khi nào | Nếu không đạt |
|---|---|---|
| Quyền của `svc-lifecycle` | **Đạt** (2026-12-24) | Vòng đời nhân viên làm bằng tay ở Keycloak, chỉ đối soát |
| Tài khoản chỉ đọc `svc-readonly` (FR-IDP-09, 12, 14) | Thử đạt với vai trò `view-users` và `view-clients`, mọi lệnh ghi đều bị từ chối. **Chủ dự án duyệt 2026-12-24**, ghi ở mục 4.3 | IT_ADMIN tự xác nhận đã làm, ghi audit |
| Đăng nhập OIDC với cổng, giới hạn 5 phút của phiên | Đã nối cổng và chạy thật (HO-042). Cờ "Forgot password" không đọc được bằng tài khoản dịch vụ nên kiểm bằng tay theo INSTALL | Rút ngắn phiên của cổng |
| samlSSO với GLPI 12.0.3 và Keycloak 26.8.4 | **Đạt** với bản 1.4.0 (2026-12-24, HO-043) | Đăng nhập riêng ở GLPI |
| Cơ chế tự đóng ticket của GLPI có đụng cơ chế của Core không | Đã xem ở giai đoạn 2: bản cài mới để "không bao giờ". Nếu bật, ticket đã giải quyết sẽ sang `closed` ở Core và mất hạn mở lại | Tắt phía GLPI bằng cấu hình |
| Bốn service cùng chạy trên máy 16 GB khi bật `hybrid_rerank` | Đầu giai đoạn 4 | Demo với `bm25` hoặc không bật GLPI |
| Chạy Keycloak ngoài chế độ `start-dev` (HTTPS, CSDL riêng) | Trước khi dùng thật | Chỉ được ghi là "bản demo" |
