---
code: HD-003
title: Quy trình onboarding, chuyển phòng và offboarding
kind: procedure
visibility: restricted
audience:
  - department: NS
owner: NV0007
version: "1.0"
effective_date: 2026-01-01
source_note: Tài liệu giả lập do dự án soạn
---

## Phạm vi

Quy trình dành cho nhân viên phòng Nhân sự khi một người vào làm (onboarding), chuyển phòng hoặc nghỉ việc (offboarding). Mục tiêu là tài khoản và quyền truy cập luôn khớp với tình trạng làm việc thực tế: người mới có đủ quyền cơ bản từ ngày đầu, người chuyển phòng không giữ quyền cũ, người nghỉ việc không còn quyền nào.

## Ai được gửi yêu cầu

- Onboarding và chuyển phòng chỉ do nhân viên phòng Nhân sự gửi.
- Offboarding do phòng Nhân sự gửi, hoặc trưởng phòng của chính người nghỉ việc gửi.
- Phòng IT thực hiện phần kỹ thuật theo yêu cầu. IT không tự tạo, đổi hay vô hiệu hóa tài khoản khi chưa có yêu cầu hợp lệ từ phòng Nhân sự hoặc trưởng phòng liên quan.

Yêu cầu gửi qua trợ lý IT hoặc cổng nhân viên, thuộc loại yêu cầu vào, chuyển, nghỉ. Mức ưu tiên mặc định là P3. Nếu ngày hiệu lực gấp, ghi rõ ngày trong yêu cầu.

## Onboarding

1. **Chuẩn bị hồ sơ**: phòng Nhân sự hoàn tất hồ sơ nhân viên mới ở trạng thái sắp vào làm, gồm họ tên, phòng ban, chức danh, quản lý trực tiếp, ngày bắt đầu, và số điện thoại sẽ đăng ký nhận mã xác minh.
2. **Gửi yêu cầu onboarding** ít nhất 3 ngày làm việc trước ngày bắt đầu để IT kịp chuẩn bị.
3. **IT thực hiện**: tạo tài khoản, thêm vào nhóm quyền mặc định của phòng, cấp quyền chung của công ty như Thư mục Chung, và đăng ký thiết bị nhận mã xác minh từ hồ sơ. Quyền riêng của phòng, như thư mục có độ nhạy cao, không cấp tự động nếu phòng đó không có sẵn; người mới xin theo quy trình thường (CS-002).
4. **Thiết bị làm việc**: trưởng phòng hoặc phòng Nhân sự báo IT nhu cầu máy tính. Món cần duyệt đi theo danh mục thiết bị (CS-003).
5. **Ngày đầu**: phòng Nhân sự gửi nhân viên mới hướng dẫn ngày đầu làm việc (HD-007), hướng dẫn đổi mật khẩu lần đầu và cách chat với trợ lý IT.
6. **Kiểm tra**: sau ngày đầu, phòng Nhân sự hỏi nhân viên mới có đăng nhập được và nhận được mã xác minh chưa; nếu không, tạo ticket cho IT.

Không tạo tài khoản cho người chưa có hồ sơ hoặc chưa đến ngày bắt đầu. Không dùng lại tài khoản hay hộp thư của người đã nghỉ.

## Chuyển phòng

1. **Đề nghị**: trưởng phòng hiện tại và trưởng phòng mới đồng ý chuyển, phòng Nhân sự cập nhật hồ sơ gồm phòng, chức danh, quản lý trực tiếp, ngày hiệu lực.
2. **Gửi yêu cầu chuyển phòng** trước ngày hiệu lực ít nhất 2 ngày làm việc.
3. **IT thực hiện**: gỡ nhóm quyền của phòng cũ và các quyền riêng đã cấp theo vị trí cũ, cấp nhóm quyền mặc định của phòng mới.
4. **Quyền cần giữ**: nếu người chuyển vẫn cần một quyền của phòng cũ để bàn giao công việc, trưởng phòng mới và chủ sở hữu tài nguyên đó đồng ý, người chuyển xin lại quyền theo CS-002 với thời hạn cụ thể.
5. **Bàn giao**: nếu người chuyển là chủ sở hữu một tài nguyên hoặc quản lý của người khác, phòng cũ phải chỉ định người nhận thay trước ngày hiệu lực để việc duyệt quyền không bị treo.
6. **Kiểm tra**: sau khi chuyển, phòng Nhân sự xác nhận với trưởng phòng mới và hỏi người chuyển còn thấy tài nguyên cũ không. Còn thấy thì báo IT thu hồi.

Người chuyển phòng giữ quyền cũ là lỗi thường gặp, vì quyền cũ có thể cho truy cập thông tin của phòng mà họ không còn phụ trách.

## Offboarding

1. **Thông báo**: ngay khi biết ngày nghỉ việc, phòng Nhân sự hoặc trưởng phòng gửi yêu cầu offboarding, ghi ngày làm việc cuối.
2. **Bàn giao công việc**: người nghỉ việc bàn giao công việc, tài liệu, và quyền sở hữu tài nguyên cho người được chỉ định. Tài nguyên không còn chủ sở hữu hoạt động làm việc duyệt quyền chuyển sang quản lý trực tiếp rồi Giám đốc, nên phải bàn giao trước ngày cuối.
3. **Thu hồi tài sản**: thu laptop, thẻ nhân viên, thiết bị ngoại vi đã cấp. Không để người nghỉ việc mang dữ liệu công ty đi dưới mọi hình thức.
4. **IT thực hiện vào ngày làm việc cuối**: vô hiệu hóa tài khoản, gỡ mọi nhóm quyền, gỡ thiết bị nhận mã xác minh, xử lý hộp thư theo chỉ định của trưởng phòng.
5. **Hậu kiểm**: sau khi IT báo xong, phòng Nhân sự kiểm tra tài khoản đã vô hiệu hóa và không còn nhóm quyền nào. Nếu còn, báo IT xử lý và ghi nhận lỗi quy trình.
6. **Quyết toán**: lương và các khoản khác theo quy chế lương thưởng (CS-004) và hợp đồng lao động.

Nghỉ việc đột xuất: yêu cầu offboarding được gửi ngay khi có quyết định, không chờ đủ thời gian báo trước. Với nghỉ việc có tranh chấp hoặc nghi ngờ vi phạm, báo Giám đốc và IT để vô hiệu hóa tài khoản ngay và bảo toàn dữ liệu.

## Sau khi tài khoản đã bị vô hiệu hóa

- Hệ thống không cấp thêm quyền cho tài khoản đã vô hiệu hóa hoặc nhân viên đã nghỉ (CS-002).
- Muốn mở lại tài khoản cho người quay lại làm việc, gửi yêu cầu onboarding mới.
- Hồ sơ nhân sự của người đã nghỉ vẫn thuộc mức Hạn chế và được lưu theo thời hạn quy định (CS-008).

## Ghi chép

Lưu trong hồ sơ: ngày gửi yêu cầu, người gửi, ngày hiệu lực, mã ticket, kết quả hậu kiểm. Không ghi mật khẩu hay mã xác minh vào hồ sơ hoặc ticket.
