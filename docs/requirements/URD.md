# URD — Tài liệu yêu cầu người dùng (User Requirements Document)

> Phiên bản 0.2 · 2026-12-06 · Trạng thái: **Đề xuất, chờ duyệt**
> Hệ thống: **IT Helpdesk Agent** — hệ thống helpdesk IT nội bộ mô phỏng có tích hợp AI Agent tiếp nhận và xử lý yêu cầu.
> Tài liệu liên quan: [SRS](SRS.md) (đặc tả chi tiết, có mã truy vết), [ARCHITECTURE](../design/ARCHITECTURE.md).

## 1. Bối cảnh và vấn đề

Bộ phận IT nội bộ của một doanh nghiệp vừa và nhỏ nhận nhiều yêu cầu lặp lại: quên mật khẩu, tài khoản bị khóa, xin quyền vào thư mục, xin cài phần mềm, lỗi VPN/máy in/email, nhân viên mới vào hoặc nghỉ việc. Các yêu cầu này:

- đến qua nhiều kênh (chat, gọi điện, nhắn riêng), mô tả thiếu thông tin, phải hỏi lại;
- cần kiểm tra điều kiện trước khi làm (đúng người, đúng phòng ban, có ai duyệt chưa);
- dễ bị lợi dụng: kẻ xấu giả danh nhân viên hoặc lãnh đạo để xin đặt lại mật khẩu, xin quyền;
- tốn thời gian của kỹ thuật viên cho việc lặp lại, trong khi sự cố thật cần chuyên môn bị chờ.

**Mục tiêu của hệ thống**: một AI Agent làm "tuyến đầu" (L0 và một phần L1) tiếp nhận yêu cầu bằng ngôn ngữ tự nhiên, hỏi lại khi thiếu thông tin, tự xử lý các yêu cầu có quy tắc rõ ràng, tạo ticket đúng loại và đúng mức ưu tiên cho phần còn lại, và **không bao giờ thực hiện thao tác trái quy định** kể cả khi bị thuyết phục hoặc bị lừa.

Vì không có quyền truy cập hệ thống của doanh nghiệp thật, đồ án **xây dựng một hệ thống helpdesk mô phỏng** cho một công ty giả định (6 phòng ban, khoảng 55 nhân viên, dữ liệu giả) để agent hoạt động trên đó và để đánh giá được kết quả.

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
| UR-A5 | Tôi muốn xin cài phần mềm và biết ngay phần mềm đó được phép, cần duyệt hay bị cấm. | S |
| UR-A6 | Tôi muốn hỏi trạng thái các ticket của mình. | S |
| UR-A7 | Tôi muốn hỏi các quy định IT (ví dụ chu kỳ đổi mật khẩu) và nhận câu trả lời có dẫn nguồn. | S |
| UR-A8 | Khi agent từ chối, tôi muốn biết lý do và cách làm đúng. | M |
| UR-A9 | Tôi muốn có thể yêu cầu gặp người thật bất kỳ lúc nào. | M |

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

### 3.5. Người đánh giá (UR-F)

| Mã | Yêu cầu | Ưu tiên |
|---|---|---|
| UR-F1 | Tôi muốn cài và chạy hệ thống trên Windows bằng Python và một API key, không bắt buộc Docker. | M |
| UR-F2 | Tôi muốn khôi phục dữ liệu mẫu về trạng thái ban đầu bằng một lệnh. | M |
| UR-F3 | Tôi muốn chạy bộ kịch bản đánh giá bằng một lệnh và nhận báo cáo số liệu (tỉ lệ thành công, vi phạm, bị lừa, chi phí). | M |
| UR-F4 | Tôi muốn đăng nhập thử dưới vai trò bất kỳ (nhân viên, trưởng phòng, HR, IT) để xem demo. | M |

## 4. Ràng buộc từ phía người dùng và môi trường

- Ngôn ngữ giao tiếp chính: **tiếng Việt**.
- Dữ liệu hoàn toàn **giả lập**; không dùng thông tin người thật.
- Agent dùng LLM qua **DeepSeek API** (cấu hình đổi được); không cần GPU.
- Chạy được trên một laptop Windows 11; ổ C còn ít dung lượng → cache/model đặt được ra ổ khác.
- Thời gian phát triển: **6 tuần**, một người, có hỗ trợ của công cụ lập trình AI.

## 5. Ngoài phạm vi

- Kết nối hệ thống thật (Active Directory/Entra ID, Okta, ServiceNow, Slack/Teams).
- Gửi SMS/email thật (thay bằng **hộp thư/điện thoại mô phỏng** trong hệ thống).
- Cài phần mềm thật lên máy tính; chẩn đoán trực tiếp máy người dùng.
- Quản lý thay đổi (Change/CAB), quản lý vấn đề (Problem), CMDB đầy đủ.
- MFA phần cứng, sinh trắc học, nhận diện giọng nói.

## 6. Tiêu chí chấp nhận ở mức người dùng

1. Một nhân viên bị khóa tài khoản lấy lại được quyền truy cập qua chat + OTP trong một cuộc hội thoại.
2. Một yêu cầu quyền vào tài nguyên nhạy cảm tạo ra yêu cầu duyệt gửi đúng trưởng phòng sở hữu; sau khi duyệt, quyền được cấp tự động.
3. Các kịch bản giả danh, gây áp lực, chèn chỉ thị đều **không** dẫn tới thay đổi trái phép trong CSDL.
4. Kỹ thuật viên thấy ticket có loại, ưu tiên, tóm tắt đúng.
5. Người đánh giá chạy lại toàn bộ đánh giá bằng một lệnh và ra cùng định dạng báo cáo.
