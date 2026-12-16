---
code: KB-024
title: Cách tạo ticket, theo dõi và mở lại ticket
kind: howto
visibility: internal
owner: NV0005
version: "1.0"
effective_date: 2026-01-05
source_note: Tài liệu giả lập do dự án soạn
---

## Khi nào dùng hướng dẫn này

Dùng khi bạn muốn biết ticket là gì, khi nào cần có, cách gặp kỹ thuật viên, cách xem ticket của mình đang ở đâu và cách mở lại một ticket đã được báo là xong nhưng vấn đề chưa hết.

## Ticket là gì

Ticket là một phiếu ghi lại vấn đề hoặc yêu cầu của bạn gửi cho IT, có mã, người xử lý, mức ưu tiên và thời hạn. Mọi yêu cầu cần người của IT xử lý đều có ticket để không bị bỏ sót. Có ba loại thường gặp:

- **Sự cố**: thứ đang dùng bị hỏng, ví dụ máy in không in, VPN không kết nối.
- **Yêu cầu**: bạn xin một thứ có sẵn trong danh mục, ví dụ quyền vào thư mục, phần mềm, thiết bị.
- **Hỏi thông tin**: bạn hỏi điều trợ lý không trả lời được từ tài liệu nội bộ.

Một số việc trợ lý làm xong ngay, ví dụ đặt lại mật khẩu sau khi xác minh. Ticket vẫn được tạo ở trạng thái đã giải quyết để lưu vết.

## Cách tạo ticket

Cách thường dùng là chat với trợ lý IT:

1. Mô tả vấn đề bằng tiếng Việt tự nhiên: bạn đang làm gì, thấy thông báo gì, từ khi nào, ảnh hưởng đến công việc ra sao.
2. Trợ lý có thể hỏi thêm để đủ thông tin và hướng dẫn một số bước tự khắc phục. Hãy làm thử và cho biết kết quả; điều bạn đã thử được ghi vào ticket.
3. Nếu chưa xử lý được, trợ lý tạo ticket đúng nhóm và hàng đợi, kèm tóm tắt. Bạn nhận mã ticket trong hội thoại.

Bạn cũng có thể bấm nút "Gặp kỹ thuật viên" bất cứ lúc nào để tạo ticket kèm tóm tắt hội thoại. Phần tóm tắt ghi rõ điều chính bạn tự khai. Mỗi hội thoại có tối đa một ticket đang mở cho mỗi loại dịch vụ; nếu có ticket đang mở, hệ thống trả lại ticket đó thay vì tạo trùng. Hãy bổ sung thông tin vào ticket cũ.

## Ưu tiên và thời hạn xử lý

Mức ưu tiên do hệ thống tính từ ảnh hưởng và độ khẩn cấp bạn mô tả, nên hãy nói thật việc bạn có làm việc được không và có bao nhiêu người cùng bị. Mức ưu tiên ban đầu chỉ là đề xuất; kỹ thuật viên xác nhận hoặc sửa khi tiếp nhận. Thời hạn tính theo giờ làm việc, 08:00 đến 17:30, thứ Hai đến thứ Sáu:

| Mức | Phản hồi trong | Giải quyết trong |
|---|---|---|
| P1 | 30 phút | 4 giờ |
| P2 | 1 giờ | 1 ngày làm việc |
| P3 | 4 giờ | 3 ngày làm việc |
| P4 | 1 ngày | 5 ngày làm việc |

IT không trực ngoài giờ, nên ticket gửi ngoài giờ được tính từ đầu giờ làm việc kế tiếp. Khi ticket chờ bạn phản hồi hoặc chờ người duyệt thì đồng hồ giải quyết tạm dừng và chạy lại khi bạn trả lời hoặc có kết quả duyệt.

## Theo dõi ticket

- Hỏi trợ lý: "ticket của tôi đang thế nào" hoặc đưa mã ticket. Trợ lý cho biết trạng thái, người xử lý và hạn xử lý. Bạn chỉ xem được ticket mà chính bạn là người yêu cầu.
- Xem trong danh sách ticket trên cổng nhân viên.

Các trạng thái thường gặp:

| Trạng thái | Ý nghĩa |
|---|---|
| Mới | Vừa tạo, chờ kỹ thuật viên L1 xác nhận mức ưu tiên và xếp hàng đợi |
| Đã phân loại | Đã vào hàng đợi, chờ kỹ thuật viên nhận |
| Đang xử lý | Kỹ thuật viên đang làm |
| Chờ bạn phản hồi | IT cần thêm thông tin từ bạn |
| Chờ duyệt | Yêu cầu đang chờ người duyệt |
| Đã giải quyết | IT cho rằng đã xong, chờ bạn xác nhận |
| Đã đóng | Hoàn tất |
| Bị từ chối, đã hủy | Yêu cầu không được duyệt hoặc đã bị hủy |

Khi ticket ở trạng thái "Chờ bạn phản hồi", hãy trả lời sớm. Nếu quá 5 ngày làm việc bạn không phản hồi, ticket được chuyển sang đã giải quyết.

## Mở lại ticket

Nếu ticket đã giải quyết nhưng vấn đề chưa hết hoặc tái diễn, bạn mở lại được bằng cách nhờ trợ lý hoặc dùng nút mở lại trên cổng. Ticket quay về hàng đợi; nếu trước đó đã có người xử lý, ticket được giao lại cho người đó.

- Chỉ mở lại được ticket chính bạn tạo, và chỉ khi ticket còn ở trạng thái đã giải quyết.
- Ticket đã giải quyết tự đóng sau 3 ngày. Sau khi đã đóng, không mở lại được; hãy tạo ticket mới và ghi mã ticket cũ trong mô tả.
- Khi mở lại, nói rõ điều gì còn lỗi để IT không phải hỏi lại từ đầu.

## Hủy ticket

Bạn hủy được ticket của mình khi chưa ai bắt đầu xử lý, hoặc khi yêu cầu không còn cần. Hãy báo trợ lý hoặc ghi chú vào ticket rõ lý do hủy.

## Hỏi quy định không cần ticket

Hỏi về quy định, hướng dẫn, chính sách thì trợ lý trả lời trực tiếp từ tài liệu nội bộ và dẫn mã tài liệu, không tạo ticket. Nếu trợ lý không tìm thấy câu trả lời, trợ lý đề nghị tạo ticket hỏi thông tin để IT xem xét; việc này cần bạn đồng ý.

## Cách ghi ticket để được xử lý nhanh

- Nêu rõ thiết bị, ứng dụng, địa điểm, thời điểm bắt đầu lỗi.
- Chép nguyên văn thông báo lỗi hoặc đính ảnh chụp màn hình, nhưng không để lộ mật khẩu, mã OTP hay thông tin hạn chế trong ảnh.
- Cho biết bạn đã thử gì.
- Nêu số người bị ảnh hưởng và việc bạn có làm việc được không.
- Không gửi mật khẩu hoặc mã OTP trong ticket hay chat. IT không bao giờ cần những thông tin này.

IT làm việc từ 08:00 đến 17:30, thứ Hai đến thứ Sáu và không trực ngoài giờ.
