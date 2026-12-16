---
code: CS-002
title: Quy định cấp quyền truy cập tài nguyên
kind: policy
visibility: internal
owner: NV0004
version: "1.0"
effective_date: 2026-01-01
source_note: Tài liệu giả lập do dự án soạn
---

## Mục đích và phạm vi

Quy định này nêu khi nào một nhân viên được cấp quyền vào thư mục chung, hộp thư chung, kho mã nguồn, VPN và các tài nguyên tương tự, và ai có quyền duyệt. Nguyên tắc chung là cấp đủ để làm việc, không hơn.

## Chủ sở hữu tài nguyên

Mỗi tài nguyên có một chủ sở hữu. Mặc định, chủ sở hữu là trưởng phòng của phòng sở hữu tài nguyên. Tài nguyên dùng chung toàn công ty như VPN và Thư mục Chung không thuộc phòng nào, chủ sở hữu là trưởng phòng IT. Chủ sở hữu quyết định ai được truy cập tài nguyên của mình.

## Khi nào được cấp ngay

Quyền được cấp ngay, không cần duyệt, khi đồng thời thỏa:

- Tài nguyên có độ nhạy bình thường.
- Tài nguyên thuộc phòng của người xin, hoặc là tài nguyên toàn công ty.
- Tài khoản của người xin đang hoạt động.

Ví dụ: nhân viên phòng Kế toán xin vào Thư mục Chứng từ Kế toán được cấp ngay; mọi nhân viên xin quyền VPN hoặc Thư mục Chung được cấp ngay.

## Khi nào cần chủ sở hữu duyệt

Cần chủ sở hữu duyệt khi tài nguyên rơi vào một trong các trường hợp:

- Có độ nhạy cao, như Thư mục Bảng lương, Thư mục Hồ sơ nhân sự, Thư mục Hợp đồng Kinh doanh và Kho mã nguồn.
- Thuộc phòng khác với phòng của người xin.
- Là hộp thư chung, dù độ nhạy bình thường.

Người xin phải nêu lý do cụ thể. Trưởng phòng của người xin được thông báo về yêu cầu để nắm tình hình. Sau khi duyệt, hệ thống cấp quyền tự động; không cần nhân viên IT làm thủ công.

## Ai được duyệt

Người duyệt không được là chính người xin và phải đang hoạt động. Thứ tự chọn người duyệt:

1. Chủ sở hữu tài nguyên.
2. Nếu chủ sở hữu là chính người xin hoặc không còn hoạt động: quản lý trực tiếp của người xin.
3. Nếu quản lý trực tiếp cũng không có hoặc không hoạt động: Giám đốc.
4. Nếu người xin chính là Giám đốc: trưởng phòng IT.

Quyền duyệt dựa trên chức vụ trưởng phòng được khai báo trong hồ sơ phòng ban, không dựa trên vai trò trong hệ thống. Nhân viên phòng Nhân sự có vai trò nhân sự không vì thế mà có quyền duyệt quyền truy cập của phòng khác.

## Ràng buộc khi thực thi

- Một lần duyệt chỉ áp dụng cho đúng một yêu cầu và đúng người xin. Không dùng lại để cấp quyền khác hay cho người khác.
- Quyền chỉ được cấp một lần; yêu cầu đã thực hiện không chạy lại.
- Trước khi cấp, hệ thống kiểm tra lại: người duyệt còn hợp lệ, tài nguyên còn tồn tại, tài khoản người xin chưa bị vô hiệu hóa.

## Tài khoản và nhân sự đã nghỉ

Không cấp quyền cho tài khoản đã bị vô hiệu hóa hoặc nhân viên đã nghỉ việc. Khi nhân viên chuyển phòng, quyền của phòng cũ được thu hồi và cấp quyền mặc định của phòng mới. Khi nghỉ việc, mọi nhóm quyền bị gỡ.

## Trách nhiệm của trưởng phòng

Trưởng phòng và chủ sở hữu rà soát định kỳ danh sách người có quyền vào tài nguyên mình sở hữu và đề nghị IT thu hồi quyền không còn cần. Nếu chủ sở hữu tài nguyên nghỉ việc, trưởng phòng phải bàn giao quyền sở hữu cho người khác cho kịp thời.

## Khi nào cần ticket

Yêu cầu quyền thường được tạo qua chat với trợ lý IT. Chọn "Gặp kỹ thuật viên" nếu tài nguyên không có trong danh sách hoặc bạn cho rằng việc cấp quyền bị từ chối nhầm. Ghi rõ tên tài nguyên, lý do công việc và thời gian cần dùng.
