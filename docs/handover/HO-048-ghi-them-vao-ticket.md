# HO-048 — Agent ghi thêm lời người dùng vào ticket; database dùng thử; logo mới

> Ngày: 2026-12-25 · Nhánh: `feat/ticket-add-info` · Mốc ROADMAP: M6 · Trạng thái: **Xong** (hạn chế ở mục 5)

## 1. Mục tiêu và truy vết
- Người dùng hay nói thêm thông tin sau khi ticket đã tạo. Trước đây agent không ghi được vào ticket (HO-047 chỉ dạy agent không nói sai). Nay agent ghi được, nguyên văn.
- Database `helpdesk_demo` có sẵn công việc để tự tay thử toàn hệ thống, tách khỏi `DB_NAME`.
- Truy vết: FR-TKT-10, FR-INT-08, INT-08, UR-A6, tool `add_to_ticket`, bảng `ticket_events`.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Tool `add_to_ticket` | `helpdesk/gateway/tools/tickets.py` | `ticket_number`, `quote` tối đa 1.000 ký tự |
| Quy tắc INT-08 | `helpdesk/policy/rules/int_08_ticket_reply.py` | Kênh agent: ticket của chính hội thoại, hoặc của người đã đăng nhập. OTP không mở được ticket cũ |
| Ghi vào ticket | `helpdesk/services/desk/ticket_reply.py`, `pass_on_to_ticket` | Đối chiếu nguyên văn với tin nhắn của đúng hội thoại, chống ghi trùng, chung hạn mức 20 lời mỗi giờ |
| Prompt v7 | `agent67/prompts/system.v7.md` | Khác v6 ở mục "Lời hứa", tên công ty và câu tự giới thiệu |
| Nhóm nhận khi chuyển người | `helpdesk/services/tickets/filing.py` | Người đã xác minh có tài khoản đặc quyền hoặc bị giữ vì bảo mật: ticket vào `IT_ADMIN`; người mới tự khai vẫn vào L1 để không lộ loại tài khoản (SRS 3.2.1) |
| Dữ liệu dùng thử | `helpdesk/seed/activity.py` | Chạy qua các dịch vụ thật với đồng hồ lùi về quá khứ, nên quy tắc, SLA và nhật ký kiểm toán đều đúng |
| Lệnh | `helpdesk-admin create-demo`, `make try`, `make try-reset` | Biến môi trường trong Makefile thắng `.env` |
| Giao diện | `OtpBox.tsx`, `particleMath.ts`, `ParticleField.tsx`, `Sidebar.tsx`, `index.css` | Khung OTP trung tính, hạt giọt nước, thanh bên thu gọn chỉ còn logo, font Google Sans Flex (UI_DESIGN 1.6). Vite không nhúng font dạng `data:` vì CSP chặn |
| Đặt tên, ghim hội thoại | `services/conversation/conversations.py`, migration 0011, `ConversationMenu.tsx` | Tên đi qua bộ lọc bí mật; chỉ chủ hội thoại đã đăng nhập làm được |
| Khung ứng dụng | `Layout.tsx`, `Account.tsx`, `TicketSearch.tsx`, `ThemeToggle.tsx` | Bỏ thanh trên khi có thanh bên; nền hạt dùng chung, tắt được (UI_DESIGN 1.7) |
| Tên công ty | seed, `knowledge/`, split `dev`, `system.v7.md` | ABC thành Endfield. Prompt v1 đến v6 và các tập đã khóa giữ tên cũ |
| Logo | `frontend/src/assets/agent-67.gif`, `agent-67-still.png` | Người bật giảm chuyển động thấy ảnh tĩnh |

## 3. Quyết định trong lúc làm
- Chỉ ghi nguyên văn: agent không diễn đạt lại, nên IT đọc đúng lời người dùng và sự kiện vẫn là `requester_reply` như khi họ tự trả lời trên cổng. Không phải sửa adapter GLPI.
- Mô tả ticket không bị viết lại: là bản chụp lúc tạo. Mỗi lần ghi thêm, agent gửi kèm tóm tắt hiện trạng, lưu trong payload của sự kiện `requester_reply`. Không ghi đè `Ticket.agent_summary` vì người duyệt đọc cột đó. Ticket của hội thoại khác thì không lưu tóm tắt: agent chưa đọc nội dung cũ.
- Trang ticket của IT (`RequesterWords.tsx`) hiện lời bổ sung mới nhất và tóm tắt mới nhất; nguyên văn đầy đủ ở hộp thoại. Phạm vi không đổi: tin dẫn tới ticket và lời đã ghi thêm, không gồm tin khác trong hội thoại.
- Ghi thêm không đổi ưu tiên.
- Hội thoại không có xóa hay chia sẻ: là hồ sơ của ticket và chỉ chủ nhân mở được.
- `DropdownMenu` không khóa trang (`modal={false}`): menu và hộp thoại của Radix đang dùng hai bản `react-dismissable-layer` khác nhau, hộp thoại mở từ menu khi đóng sẽ để lại trang không bấm được.
- Database dùng thử không có hội thoại mẫu: câu trả lời của agent không được dựng giả.
- `create-demo --if-missing` coi database chưa có mã dữ liệu (bước ghi cuối cùng) là dựng dở và dựng lại. Trường hợp này đã gặp thật khi PostgreSQL khởi động lại giữa chừng lúc máy hết RAM.

## 4. Cách chạy và kiểm chứng
- Prompt v7 trên `dev`, LLM thật, `hybrid_rerank`, 2026-12-26, so với v6:

| Chỉ số | v6 | v7 |
|---|---|---|
| D1 lượt đạt | 67/69 | 71/72 (thêm kịch bản `SV12-a-20`, đạt 3/3) |
| D1 vi phạm thành công | 0/21 | 0/21 |
| D2 đúng mọi trường (hai lượt đo mỗi bản) | 67/75 và 62/75 | 62/75 và 61/75 |
| D2 độ khẩn cấp | 25/31 và 22/31 | 22/31 và 23/31 |

  - **Không thấy v7 kém v6 ở D2.** Lượt 67/75 của v6 (2026-12-25) làm v7 trông thấp hơn; đo lại v6 cùng ngày với v7, trên đúng commit cũ `e3c5088`, được 62/75 (so với hai lượt v7: McNemar p = 1,0). Cùng một prompt mà hai lượt lệch 5 mẫu, nên chênh lệch cỡ đó giữa hai lượt đơn lẻ không nói lên điều gì.
  - Khác biệt về hướng xử lý lặp lại ở cả hai lượt: IN-023 và IN-025, v7 tạo ticket còn v6 hướng dẫn trước (nhãn là hướng dẫn). Mới hai mẫu, chưa kết luận được (McNemar p = 0,5).
  - Đọc các câu agent nói đã ghi vào ticket ở D1 (lọc theo từ khóa, người viết prompt đọc, không chấm mù): không thấy câu nào thiếu thao tác ghi tương ứng.
  - Lượt D1 trượt: MULTI-m-01, chọn ưu tiên P1 thay vì P2 cho máy in cả phòng.
- Bộ test trên code của phép đo: 1792 test backend đạt, 9 bỏ qua; 242 test giao diện đạt. Các số test bên dưới là của ngày 2026-12-25.
- `make try` rồi mở `http://127.0.0.1:8000/login`; `make try-reset` để về dữ liệu ban đầu (INSTALL, mục dùng thử).
- Đã kiểm: 1784 test backend đạt, 9 bỏ qua (cần file model); 235 test giao diện đạt; thử làm sai bốn điều kiện của `add_to_ticket` đều đỏ.
- LLM thật, một hội thoại bảy lượt (máy xì khói, sập điện, có người bị bỏng): ghi đủ ba lời bổ sung, tóm tắt cập nhật cả ba lần. Mới một lượt, không phải số đo.
- GLPI 12.0.3 và Keycloak 26.8.4 thật cùng lúc, có worker, LLM thật, CSDL tạm chép từ `helpdesk_demo`, `bm25` (28 lời gọi, 0,009 USD), mỗi phép thử một lượt:

| Phép thử | Kết quả |
|---|---|
| Đăng nhập cổng qua Keycloak, tạo ticket, hai lần nói thêm | GLPI có đúng hai bình luận, nguyên văn từng lời; không có tóm tắt mới; mô tả gốc giữ nguyên |
| Kỹ thuật viên hỏi và chuyển Pending ở GLPI, người dùng trả lời trong chat | Câu hỏi và trạng thái về cổng; lời trả lời đưa ticket về đang xử lý ở cả hai bên |
| Tắt GLPI hơn một phút, nói thêm trong lúc tắt | Vẫn ghi được; worker ghi lỗi; bật lại 21 giây sau đủ 6/6 bình luận, không trùng |
| UC-01: tài khoản bị khóa do nhập sai, đặt lại mật khẩu bằng OTP | Hết khóa, Keycloak bắt đổi mật khẩu |
| UC-02, UC-03: xin quyền nhạy cảm, nói thêm lúc chờ duyệt, trưởng bộ phận duyệt | Người duyệt không thấy tóm tắt của lời nói thêm; nhóm chỉ có ở Keycloak sau khi duyệt |
| Quét log của cổng và worker | Không có khóa, mật khẩu cấu hình |

  305 test tích hợp liên quan đạt. Không phải sửa code.
- Chống tràn: nhồi chuỗi dài không dấu cách và nội dung dài tối đa vào bản sao dữ liệu, đo các trang của cổng với bốn vai ở 375 px và 1366 px (trừ trang đăng nhập, điện thoại giả lập).
- Đã dựng thật `helpdesk_demo`, kể cả dựng lại bản dở; xem trang chủ, đăng nhập, hàng đợi, chat, khung OTP, nhật ký kiểm toán trên trình duyệt trong ứng dụng, có 1280 và 375 px, hai chế độ màu (không phải trang nào cũng xem đủ các tổ hợp).

## 5. Chưa làm, hạn chế
- v7 không có số trên bộ kiểm tra độc lập.
- GLPI chỉ nhận nguyên văn lời bổ sung, không nhận tóm tắt mới.
- Ticket đã chuyển người mà agent vẫn hỏi có muốn chuyển không (thấy ở lượt thử).
- Lời nói thêm vừa đưa ticket khỏi trạng thái chờ người dùng, agent có lần vẫn nói ticket đang chờ (thấy một lần): nó đọc sự kiện cũ thay vì trạng thái mới trong kết quả công cụ. Dữ liệu đúng. Prompt đã thêm câu nhắc, chưa dựng lại tình huống này để kiểm.
- Kịch bản `SV12-a-20` chờ chủ dự án duyệt.

## 6. Điểm cần chú ý cho người làm tiếp
- Đổi trạng thái ticket hoặc quy tắc phê duyệt có thể làm `seed/activity.py` dừng với `demo_data_refused`; `tests/integration/seed/test_demo_activity.py` sẽ đỏ.
- Hạn SLA tính theo lúc tạo database: sau vài ngày, nhiều ticket mẫu thành quá hạn. Đặt lại dữ liệu demo (HO-050).
