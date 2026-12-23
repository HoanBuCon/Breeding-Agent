# ADR-020: GLPI là nơi xử lý ticket, đồng bộ hai chiều, chọn bằng cấu hình

## Status
Accepted. Chủ dự án chốt hướng và duyệt đặc tả ngày 2026-12-23: dùng GLPI, đồng bộ hai chiều, chọn được một trong hai nơi xử lý. Chi tiết ở [đặc tả tích hợp](../requirements/INTEGRATION_SRS.md); tiến độ code theo các HO từ HO-037.

## Date
2026-12-23

## Context
Cổng IT tự xây và GLPI trùng chức năng xử lý ticket. Doanh nghiệp đã có GLPI muốn IT tiếp tục làm việc ở đó, còn Core cần trạng thái đúng để agent trả lời. TH-08 quy định Core giữ dữ liệu gốc, trong khi đồng bộ hai chiều nghĩa là GLPI quyết trạng thái xử lý.

## Decision
1. `TICKET_DESK=core|glpi`. Mỗi thời điểm một nơi xử lý; chọn GLPI thì cổng IT chỉ xem, chặn ở service.
2. **Chia theo trường, không chia theo ticket.** Core giữ số ticket, người yêu cầu, phê duyệt, hủy, mở lại. GLPI giữ trạng thái xử lý, người xử lý, ưu tiên.
3. Worker riêng, mỗi chu kỳ đọc về rồi mới đẩy đi, so với ảnh chụp lần trước. Đọc định kỳ thay cho webhook.
4. Trạng thái nhận về đi qua máy trạng thái hiện có của Core.
5. Bình luận nội bộ của GLPI không nhận về; bình luận công khai không vào ngữ cảnh của agent.

**Ngoại lệ TH-08 (có phạm vi):** trạng thái xử lý, người xử lý và ưu tiên của ticket lấy theo GLPI khi `TICKET_DESK=glpi`. Phê duyệt không thuộc ngoại lệ. Nâng cấp: phần mềm khác thì thêm adapter và bảng ánh xạ. Quay lại: lệnh `switch-desk --to core`.

## Alternatives Considered
### Chỉ đẩy một chiều
- Đơn giản, đã thử đạt. Loại vì IT làm trên GLPI thì Core không biết trạng thái, agent trả lời sai. Vẫn là giai đoạn 1 của kế hoạch.
### Cả hai nơi cùng xử lý
- Loại: hai người sửa cùng một ticket ở hai nơi, luật xử lý xung đột phức tạp mà ít lợi ích.
### GLPI giữ toàn bộ ticket và phê duyệt
- Loại: mất phê duyệt thực thi đúng một lần và audit cùng giao dịch.
### Webhook
- Nhanh hơn. Loại vì phải mở GLPI gọi vào mạng nội bộ, và vẫn cần đọc định kỳ để bù phần mất.

## Consequences
- Trạng thái ở Core trễ tối đa khoảng một phút.
- Cần Alembic, worker và trang tình trạng đồng bộ.
- Người yêu cầu phải trả lời được trên ticket; trước đây chưa có.
