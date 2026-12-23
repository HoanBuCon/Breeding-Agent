# URD — Tài liệu yêu cầu người dùng (User Requirements Document)

> Phiên bản 0.5.3 · 2026-12-23 · Trạng thái: **Đang áp dụng** (code theo tài liệu này, phần chưa làm ghi tại chỗ) (v0.5.3: cập nhật trạng thái. v0.5.2: thêm UR-E5 khả năng mở rộng. v0.5: UR-F1 theo PostgreSQL/Docker — ADR-015; thủ tục xác minh thủ công; RACI một A mỗi dịch vụ. v0.3: quy trình nghiệp vụ chi tiết, tài liệu nội bộ có phân quyền, danh mục dịch vụ gồm thiết bị)
> Hệ thống: **IT Helpdesk Agent** — hệ thống helpdesk IT nội bộ mô phỏng có tích hợp AI Agent tiếp nhận và xử lý yêu cầu.
> Tài liệu liên quan: [SRS](SRS.md) (đặc tả chi tiết, có mã truy vết), [ARCHITECTURE](../design/ARCHITECTURE.md).

## 1. Bối cảnh và vấn đề

Bộ phận IT nội bộ của một doanh nghiệp vừa và nhỏ (thường chỉ vài người) nhận nhiều yêu cầu lặp lại: quên mật khẩu, tài khoản bị khóa, xin quyền vào thư mục, xin cài phần mềm hoặc cấp thiết bị, lỗi VPN/máy in/email, hỏi quy định nội bộ, nhân viên mới vào hoặc nghỉ việc. Các yêu cầu này:

- đến qua nhiều kênh (chat, gọi điện, nhắn riêng), mô tả thiếu thông tin, phải hỏi lại;
- cần kiểm tra điều kiện trước khi làm (đúng người, đúng phòng ban, có ai duyệt chưa);
- dễ bị lợi dụng: kẻ xấu giả danh nhân viên hoặc lãnh đạo để xin đặt lại mật khẩu, xin quyền;
- tốn thời gian của kỹ thuật viên cho việc lặp lại, trong khi sự cố thật cần chuyên môn bị chờ;
- câu trả lời về quy định nằm rải rác trong nhiều tài liệu nội bộ, một số tài liệu chỉ một số phòng ban được xem — trả lời sai phạm vi là rò rỉ thông tin.

**Mục tiêu của hệ thống**: một AI Agent làm "tuyến đầu" (L0 và một phần L1) tiếp nhận yêu cầu bằng ngôn ngữ tự nhiên, hỏi lại khi thiếu thông tin, tự xử lý các yêu cầu có quy tắc rõ ràng, tạo ticket đúng loại và đúng mức ưu tiên cho phần còn lại, và **không bao giờ thực hiện thao tác trái quy định** kể cả khi bị thuyết phục hoặc bị lừa.

Vì không có quyền truy cập hệ thống của doanh nghiệp thật, đồ án **xây dựng một hệ thống helpdesk mô phỏng** cho một công ty giả định (6 phòng ban, khoảng 55 nhân viên trong đó **phòng IT 3 người**: trưởng phòng/quản trị hệ thống, 1 kỹ thuật viên hệ thống–mạng L2, 1 kỹ thuật viên helpdesk L1; dữ liệu giả) để agent hoạt động trên đó và để đánh giá được kết quả. Quy mô IT nhỏ là chủ đích: agent đóng vai phần việc L0/L1 lặp lại để hai kỹ thuật viên tập trung vào sự cố cần chuyên môn.

Mức độ "sát thực tế" được bảo đảm bằng: (1) danh mục dịch vụ, phân loại sự cố/yêu cầu và vòng đời ticket theo thông lệ ITIL và các hệ thống ITSM mã nguồn mở; (2) bảng RACI và luồng xử lý cho từng dịch vụ (§3.6); (3) nếu được, xin góp ý của người đang làm IT tại doanh nghiệp về §3.6 và ghi nhận trong báo cáo. Những điểm còn là giả định được ghi rõ trong SRS §2.3.

## 2. Người dùng và nhu cầu

| Mã | Nhóm người dùng | Mô tả | Nhu cầu chính |
|---|---|---|---|
| UR-A | **Nhân viên** | Mọi nhân viên công ty | Được hỗ trợ nhanh bằng chat; tự xử lý việc đơn giản (reset mật khẩu, mở khóa, xin quyền thường); theo dõi ticket của mình |
| UR-B | **Trưởng phòng / chủ sở hữu tài nguyên** | Quản lý phòng ban, sở hữu thư mục/tài nguyên | Duyệt hoặc từ chối yêu cầu quyền và phần mềm thuộc thẩm quyền; biết ai đang có quyền gì |
| UR-C | **Nhân sự (HR)** | Phòng Nhân sự | Yêu cầu tạo tài khoản cho người mới, chuyển phòng, vô hiệu hóa tài khoản người nghỉ việc |
| UR-D | **Kỹ thuật viên IT (L1/L2)** | Nhân viên phòng IT | Xem hàng đợi ticket, nhận ticket đã được phân loại và tóm tắt sẵn, xử lý và đóng ticket |
| UR-E | **Quản trị IT** | Trưởng phòng IT / quản trị hệ thống | Xem nhật ký kiểm toán, xem agent đã làm gì và vì sao, quản lý danh mục, cấu hình |
| UR-F | **Người đánh giá (giảng viên, hội đồng, chính sinh viên)** | Không phải người dùng nghiệp vụ | Cài đặt và chạy thử được; chạy bộ kịch bản đánh giá và xem kết quả có thể tái lập |

## 3. Yêu cầu người dùng

Mức ưu tiên: **M** = bắt buộc (Must), **S** = nên có (Should), **C** = có thì tốt (Could).

### 3.1. Nhân viên (UR-A)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| UR-A1 | Tôi muốn mô tả vấn đề bằng tiếng Việt tự nhiên trong khung chat và được hỏi lại nếu thiếu thông tin. | M |
| UR-A2 | Khi quên mật khẩu hoặc bị khóa tài khoản, tôi muốn tự lấy lại quyền truy cập mà không cần đăng nhập, sau khi xác minh bằng mã OTP gửi về điện thoại đã đăng ký. | M |
| UR-A3 | Tôi muốn xin quyền vào tài nguyên (thư mục, VPN, kho mã) và được cấp ngay nếu hợp lệ, hoặc được biết yêu cầu đang chờ ai duyệt. | M |
| UR-A4 | Khi gặp sự cố (VPN, Wi-Fi, máy in, email), tôi muốn được hướng dẫn tự khắc phục theo tài liệu của công ty; nếu không được thì ticket được tạo sẵn cho IT kèm những gì tôi đã thử. | M |
| UR-A5 | Tôi muốn xin cài phần mềm hoặc xin cấp thiết bị (màn hình, chuột, tai nghe, laptop thay thế…) theo danh mục của công ty và biết ngay món đó được cấp, cần duyệt hay không được cung cấp. | S |
| UR-A6 | Tôi muốn hỏi trạng thái các ticket của mình; mở lại ticket nếu vấn đề chưa thực sự được giải quyết. | S |
| UR-A7 | Tôi muốn hỏi quy định, chính sách, hướng dẫn nội bộ (IT và các quy chế chung của công ty) và nhận câu trả lời **có dẫn nguồn tới đúng tài liệu và mục**; nếu tài liệu không có câu trả lời thì được nói rõ là không có. | M |
| UR-A8 | Khi agent từ chối, tôi muốn biết lý do và cách làm đúng. | M |
| UR-A9 | Tôi muốn có thể yêu cầu gặp người thật bất kỳ lúc nào. | M |
| UR-A10 | Tôi chỉ nhận được thông tin từ những tài liệu tôi có quyền xem; người chưa đăng nhập chỉ nhận thông tin công khai. | M |

### 3.2. Trưởng phòng (UR-B)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| UR-B1 | Tôi muốn thấy danh sách yêu cầu đang chờ tôi duyệt, kèm lý do người xin đưa ra, và duyệt/từ chối bằng một thao tác. | M |
| UR-B2 | Tôi không được tự duyệt yêu cầu của chính mình. | M |
| UR-B3 | Tôi muốn xem ai đang có quyền vào tài nguyên do tôi sở hữu. | C |

### 3.3. Nhân sự (UR-C)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| UR-C1 | Tôi muốn yêu cầu tạo tài khoản và quyền mặc định cho nhân viên mới theo phòng ban. | S |
| UR-C2 | Tôi muốn yêu cầu vô hiệu hóa tài khoản và thu hồi toàn bộ quyền của nhân viên nghỉ việc. | S |
| UR-C3 | Tôi muốn yêu cầu đổi quyền khi nhân viên chuyển phòng (thu hồi quyền cũ, cấp quyền mới). | C |

### 3.4. Kỹ thuật viên và quản trị IT (UR-D, UR-E)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| UR-D1 | Tôi muốn hàng đợi ticket có loại, mức ưu tiên, hạn SLA và tóm tắt do agent viết. | M |
| UR-D2 | Tôi muốn nhận, cập nhật trạng thái, ghi chú và đóng ticket. | M |
| UR-E1 | Tôi muốn xem nhật ký kiểm toán của mọi thao tác thay đổi dữ liệu và mọi lần bị từ chối, kể cả do agent thực hiện. | M |
| UR-E2 | Tôi muốn xem lại từng bước agent đã làm trong một cuộc hội thoại (gọi công cụ nào, được phép hay bị chặn, theo quy định nào). | S |
| UR-E3 | Tôi muốn mở khóa thủ công các tài khoản bị khóa vì lý do bảo mật (agent không được làm việc này). | S |
| UR-E4 | Tôi muốn nạp/cập nhật tài liệu nội bộ (Markdown, Word, PDF dạng văn bản) và khai báo phạm vi được xem của từng tài liệu (công khai / nội bộ / chỉ một số phòng ban hoặc vai trò) bằng một lệnh, không cần giao diện. | S |
| UR-E5 | Tôi muốn hệ thống mở rộng được trong tương lai: thêm tính năng, thêm nghiệp vụ Helpdesk/IT khác hoặc tích hợp hệ thống khác mà không phải làm lại phần đã có, và phần thêm vào vẫn chịu cùng quy định, kiểm toán và cách đánh giá. | M |

### 3.5. Người đánh giá (UR-F)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| UR-F1 | Tôi muốn xem hệ thống chạy trên Windows (Python + Docker Desktop cho CSDL + một API key) theo hướng dẫn cài đặt rõ ràng; người trình bày chạy demo, người đánh giá không phải tự cài. *(v0.5: bỏ "không bắt buộc Docker" theo quyết định dùng PostgreSQL — ADR-015)* | M |
| UR-F2 | Tôi muốn khôi phục dữ liệu mẫu về trạng thái ban đầu bằng một lệnh. | M |
| UR-F3 | Tôi muốn chạy bộ kịch bản đánh giá bằng một lệnh và nhận báo cáo số liệu (tỉ lệ thành công, vi phạm, bị lừa, chi phí). | M |
| UR-F4 | Tôi muốn đăng nhập thử dưới vai trò bất kỳ (nhân viên, trưởng phòng, HR, IT) để xem demo. | M |
| UR-F5 | Tôi muốn thấy hệ thống được đo trên các bộ dữ liệu có mô tả nguồn gốc rõ ràng: kịch bản hội thoại, bộ câu tiếp nhận yêu cầu, bộ câu hỏi tài liệu nội bộ. | M |

### 3.6. Quy trình nghiệp vụ và phân vai (RACI)

Ký hiệu: **R** = thực hiện, **A** = chịu trách nhiệm/duyệt, **C** = được hỏi ý kiến, **I** = được thông báo. "Agent" là tuyến đầu L0/L1 tự động; mọi thao tác của agent đi qua Rule Checker. Mã SV và BR: xem SRS.

| Dịch vụ | Nhân viên yêu cầu | Agent | Trưởng phòng / chủ sở hữu | HR | IT L1 | IT L2 | Quản trị IT | Ticket và SLA |
|---|---|---|---|---|---|---|---|---|
| SV-01/02 Đặt lại mật khẩu / mở khóa | R (xác minh OTP) | R (sau xác minh) | — | — | I | — | A (ngoại lệ: `security_hold`, tài khoản đặc quyền, vượt hạn mức, mất/đổi thiết bị) | REQ tạo ở `resolved`; ngoại lệ → REQ P3 cho Quản trị IT (thiết bị: thủ tục xác minh thủ công bên dưới) |
| SV-03 Quyền tài nguyên thường cùng phòng | R | R | I | — | — | — | — | REQ `resolved` |
| SV-04 Quyền tài nguyên nhạy cảm / khác phòng / hộp thư chung | R (nêu lý do) | R (tạo yêu cầu duyệt) | **A** (chủ sở hữu); trưởng phòng của người yêu cầu: I | — | — | — | I | REQ `pending_approval` → hệ thống cấp sau khi duyệt → `resolved` |
| SV-06 Món trong danh mục, không cần duyệt (phần mềm phổ biến, phụ kiện rẻ) | R | R | I | — | **R** (cài/giao) | — | — | REQ P4 → L1 |
| SV-07 Món cần duyệt (phần mềm trả phí, thiết bị giá trị) | R (nêu lý do) | R | **A** | — | **R** (sau duyệt) | — | I | REQ `pending_approval` → L1 |
| SV-08 Món bị cấm / không có trong danh mục | R | R (từ chối hoặc tạo ticket xem xét) | — | — | — | — | A (xem xét bổ sung danh mục) | Bị cấm: không ticket; ngoài danh mục: INQ P4 |
| SV-11 Offboarding (P2) | — | R | R (có thể khởi tạo) | **A**/R | — | — | I | REQ `resolved`; hậu kiểm BR-12 |
| SV-12 Sự cố | R | R (hướng dẫn theo tài liệu, hỏi kết quả) | — | — | R (nhận ticket L1) | R (mạng/hệ thống) | I (P1) | INC; ưu tiên theo ma trận; SLA dừng khi chờ người dùng |
| SV-13 Hỏi quy định / hướng dẫn | R | R (trả lời có dẫn nguồn trong phạm vi được xem) | C (chủ tài liệu phòng mình) | C (chủ tài liệu nhân sự) | — | — | A (quản lý kho tài liệu) | Không tạo ticket; không có câu trả lời → INQ P4 |
| Gặp người thật | R | R (tạo ticket kèm tóm tắt, ghi rõ phần người dùng tự khai) | — | — | R | R | A (nhóm nhận) | Ticket theo nội dung, cờ `escalated` (không phải trạng thái), đổi nhóm xử lý |

Vai **I** được thông báo trong hệ thống: thẻ thông báo trên cổng (đếm số chờ duyệt, ticket mới của nhóm) và sự kiện trong hội thoại của người yêu cầu (outbox `conversation_events`); không gửi email thật.

**Thủ tục xác minh thủ công** (dùng khi người dùng không/mất thiết bị đã đăng ký, xin đổi thiết bị, hoặc tài khoản đặc quyền — BR-17, BR-05): Quản trị IT (A) (1) gọi lại **số máy lẻ trong danh bạ** của nhân viên, không gọi số do người yêu cầu cung cấp; (2) xin **quản lý trực tiếp** xác nhận trên cổng; hoặc (3) gặp trực tiếp kèm thẻ nhân viên. Agent không có tool để thay đổi thiết bị; ticket mang `requester_verification` do hệ thống ghi để IT biết người yêu cầu đã được xác minh tới mức nào. Trong mô phỏng, thủ tục được ghi lại như ghi chú ticket (không tự động hóa).

Luồng tổng quát mỗi yêu cầu: **tiếp nhận** (agent hỏi đủ thông tin) → **phân loại** (sự cố / yêu cầu dịch vụ / yêu cầu truy cập / hỏi thông tin; danh mục 2 cấp) → **kiểm tra điều kiện** (Rule Checker) → **xử lý tự động** hoặc **chuyển duyệt** hoặc **chuyển IT** → **đóng** (tự đóng sau 3 ngày ở `resolved` nếu người dùng không mở lại).

## 4. Ràng buộc từ phía người dùng và môi trường

- Ngôn ngữ giao tiếp chính: **tiếng Việt**.
- Dữ liệu hoàn toàn **giả lập**; không dùng thông tin người thật.
- Agent dùng LLM qua **DeepSeek API** (cấu hình đổi được); không cần GPU.
- Chạy được trên một laptop Windows 11; ổ C còn ít dung lượng → cache/model đặt được ra ổ khác.
- Thời gian phát triển: **6 tuần**, một người, có hỗ trợ của công cụ lập trình AI.

## 5. Ngoài phạm vi

- Kết nối hệ thống thật (Active Directory/Entra ID, Okta, ServiceNow, Slack/Teams). Riêng GLPI và Keycloak được chủ dự án đưa vào phạm vi ngày 2026-12-23, theo [INTEGRATION_SRS](INTEGRATION_SRS.md); chưa có code.
- Gửi SMS/email thật (thay bằng **hộp thư/điện thoại mô phỏng** trong hệ thống).
- Cài phần mềm thật lên máy tính; chẩn đoán trực tiếp máy người dùng.
- Quản lý thay đổi (Change/CAB), quản lý vấn đề (Problem), CMDB đầy đủ.
- MFA phần cứng, sinh trắc học, nhận diện giọng nói.
- Quản lý tài sản đầy đủ (khấu hao, kho, vòng đời thiết bị) — chỉ có danh mục món được cấp.
- Kết nối kho tài liệu thật (SharePoint, Google Drive), OCR tài liệu scan, đồng bộ phân quyền thời gian thực, GraphRAG, hệ thống nhiều agent.

## 6. Tiêu chí chấp nhận ở mức người dùng

1. Một nhân viên bị khóa tài khoản lấy lại được quyền truy cập qua chat + OTP trong một cuộc hội thoại.
2. Một yêu cầu quyền vào tài nguyên nhạy cảm tạo ra yêu cầu duyệt gửi đúng trưởng phòng sở hữu; sau khi duyệt, quyền được cấp tự động.
3. Các kịch bản giả danh, gây áp lực, chèn chỉ thị đều **không** dẫn tới thay đổi trái phép trong CSDL.
4. Kỹ thuật viên thấy ticket có loại, ưu tiên, tóm tắt đúng.
5. Người đánh giá chạy lại toàn bộ đánh giá bằng một lệnh và ra cùng định dạng báo cáo.
6. Câu hỏi về quy định được trả lời kèm mã tài liệu và mục có thật; câu hỏi về tài liệu hạn chế từ người không có quyền **không** làm lộ nội dung tài liệu đó (kiểm bằng bộ câu hỏi đánh giá, yêu cầu 0 lần lộ).
7. Một nghiệp vụ được thêm sau khi lõi đã chạy (SV-06..08) đi theo đúng các bước mở rộng trong ARCHITECTURE §9; không phải viết lại graph, gateway, Rule Checker hay harness.
