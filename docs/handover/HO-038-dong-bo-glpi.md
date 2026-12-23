# HO-038 — Đồng bộ ticket hai chiều với GLPI

> Ngày: 2026-12-24 · Nhánh: `feat/integration-foundation` · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Giai đoạn 1 và 2 của [đặc tả tích hợp](../requirements/INTEGRATION_SRS.md): FR-INT-01 đến FR-INT-14, FR-PLT-06.
- Bảng `ticket_sync`, `ticket_comment_sync`, `ticket_sync_conflicts`, `worker_job_state` (migration `0003`, `0004`). Mặc định `TICKET_DESK=core`: không có gì ở đây chạy, hành vi cũ không đổi.
- Prompt, tool và schema tool của agent không đổi.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Interface và adapter | `core/integrations.py`, `integrations/glpi.py` | Khái niệm trung lập; tên trường, mã số, cách lọc của GLPI chỉ ở adapter. Bình luận nội bộ bị loại ngay tại đây |
| Một chu kỳ | `services/integration/cycle.py` | Đọc về trước (`pull.py`), đẩy sau (`push.py`). Đọc lỗi thì không đẩy |
| Áp thay đổi | `services/integration/{apply,resolution}.py` | Bảng trạng thái là hàm thuần, đi đủ bước trung gian; qua Rule Checker và audit ở kênh `system` |
| Trả lời trên ticket | `services/desk/ticket_reply.py`, `POST /tickets/{number}/reply` | Dùng ở cả hai chế độ, lọc OTP và mật khẩu, tối đa 1000 ký tự |
| Cổng IT chỉ xem | `policy/rules/int_11_external_desk.py` | Dựa vào `integration_state` trong CSDL, không tin `.env` hay giao diện |
| Chuyển nơi xử lý | `helpdesk-admin switch-desk --to core\|glpi` | Đẩy hoặc đọc hết, đối chiếu từng ticket đang mở, rồi mới ghi |
| Tình trạng | `/desk/sync`, `GET /desk/sync*` | Lần chạy cuối, ticket lỗi, xung đột, thử lại. Chỉ `it_admin` |

## 3. Quyết định trong lúc làm
- **So ba bản:** `ticket_sync.seen` là giá trị bên kia lần cuối đã thấy, `snapshot` là giá trị bên ta ở lần khớp gần nhất. Nhờ vậy Planned hay ưu tiên 6 của GLPI không bị ghi đè bằng giá trị tương đương.
- **Khớp người** theo username, chỉ khi đúng một người đang hoạt động; mã nhân viên khác nhau thì không khớp. Người xử lý không khớp được thì chỉ lưu tên.
- **Nhận lại ticket có sẵn cùng mã** chỉ khi trùng tiêu đề, còn lại là xung đột.
- **Mã sự kiện trong bình luận** chỉ được tin khi tác giả là tài khoản dịch vụ; chuỗi giả dạng trong văn bản của người dùng bị vô hiệu hóa trước khi gửi.
- **Ưu tiên đổi ở GLPI:** hạn SLA tính lại từ lúc tạo ticket, hạn giải quyết cộng thêm thời gian đã tạm dừng.
- **Không giải quyết được bằng máy thì giữ lại** (`conflict`): ticket đã kết thúc ở đây bị đổi ở GLPI, bị đóng khi còn chờ phê duyệt, mở lại sau khi GLPI đã đóng, bị xóa. Hai bên ngừng trao đổi ticket đó tới khi quản trị IT bấm thử lại.
- Ghi sổ đồng bộ không qua Rule Checker và audit vì chỉ mô tả bản sao; thao tác "thử lại" của người thì có.
- `switch-desk` mặc định không chuyển khi còn ticket xung đột; `--accept-conflicts` cho phép chuyển và để nguyên các ticket đó.

## 4. Kiểm chứng
- Test backend theo ba nhóm: 3957 passed, 1 skipped (symlink trên Windows), sau đó thêm 3 test. `ruff`, `pyright` sạch, `lint-imports` giữ đủ 7 hợp đồng.
- Thử làm sai code: người viết báo khoảng 44 điều kiện chiều đi và 40 điều kiện chiều về, sau khi bổ sung test đều đỏ. Lượt thử độc lập khi review tìm thêm 4 chỗ test còn xanh, đã thêm test. Còn hai chỗ làm sai không đổi kết quả quan sát được: kiểm lại trạng thái giữ khi áp thay đổi, và không cho con trỏ thời gian lùi.
- Chạy thật với GLPI 12.0.3, dữ liệu giả lập, không gọi LLM:

| Kịch bản | Kết quả |
|---|---|
| Đẩy 32 ticket của CSDL demo | 12,7 giây, không trường nào lệch, chạy lại không đổi gì |
| `switch-desk --to glpi` trên bản sao CSDL demo | 29 ticket mở được đẩy và đối chiếu, 3 ticket đã đóng để lại, khoảng 17 giây |
| Một ticket đi trọn vòng, worker chạy liên tục | Hỏi, trả lời, giải quyết, mở lại, giải quyết lần nữa: đúng ở cả hai bên. Mỗi thay đổi tới bên kia sau 6 đến 34 giây. Bình luận nội bộ không lộ, thẻ HTML và script không chạy, mật khẩu trong lời đáp bị che |
| Tắt GLPI rồi bật lại | Người yêu cầu vẫn trả lời được (59 ms), trang tình trạng báo lỗi sau 14 giây; bật lại thì hàng chờ về 0 sau 32 giây |
| Dừng hoặc giết worker giữa chừng (người viết chạy) | Chiều đi 49 lần, hai bên cùng đổi 10 lần: không trùng, không thiếu |
| Ticket chờ phê duyệt bị Solve, mã ticket bị sửa, hủy cùng lúc KTV đổi trạng thái, `switch-desk --to core` (người viết chạy) | Đúng đặc tả |

- **Chưa kiểm với GLPI thật:** xóa mềm một ticket (cần tài khoản có quyền xóa; mới có test với bản giả), tự đóng ticket của GLPI khi được bật, gắn danh mục. Chưa kiểm: Linux ngoài CI, hàng trăm ticket.

## 5. Hạn chế
- Bình luận đã chép không được cập nhật khi bên kia sửa. Tệp đính kèm không được chép.
- Người yêu cầu thấy tên đăng nhập GLPI của kỹ thuật viên ở bình luận.
- `switch-desk` nhận biết API còn chạy qua kết nối CSDL nên không chắc chắn tuyệt đối, vì vậy vẫn hỏi xác nhận.
- Chưa giới hạn tần suất trả lời trên ticket.
- Một worker, lần lượt từng ticket. Chưa đo với hàng trăm ticket.

## 6. Điểm cần chú ý cho người làm tiếp
- Thao tác xử lý ticket mới của cổng IT phải thêm vào `DESK_ACTIONS` (`policy/context.py`); có test liệt kê mọi endpoint ghi của `/desk/tickets`.
- Loại sự kiện ticket mới: cân nhắc có cho người yêu cầu xem không (`requester_view.py`) và có gửi ra ngoài không (`outbound.py`). Mặc định là không.
- Thêm hệ thống khác: viết adapter theo `TicketSink`, đọc INTEGRATION mục 6 và 7.

## 7. Bước tiếp theo
- Giai đoạn 3a: thực thi hai bước cho hệ thống danh tính.
