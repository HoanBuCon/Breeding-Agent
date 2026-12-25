# HO-047 — Agent không nói đã làm việc chưa làm, bộ lọc mật khẩu bớt che nhầm

> Ngày: 2026-12-25 · Commit đo: `e3c5088` · Mốc ROADMAP: M6 · Trạng thái: **Xong, còn hạn chế ở mục 5**

## 1. Mục tiêu và truy vết
- Đọc tay kết quả bộ kiểm tra độc lập ([EVALUATION_RESULTS mục 7](../testing/EVALUATION_RESULTS.md)) cho thấy agent có lúc nói đã ghi thêm vào ticket khi không có thao tác nào, và nói người dùng đã gõ mật khẩu khi họ không gõ.
- Truy vết: FR-TKT-01, FR-CHAT-03, BR-14; ADR-017 mục 5.

## 2. Nguyên nhân
- Không có công cụ nào ghi thêm vào ticket đã tạo. Gọi lại `create_ticket` hoặc `escalate_to_human` thì hệ thống trả ticket cũ và bỏ nội dung mới mà không báo cho model.
- Bộ lọc bí mật che gần như mọi từ đứng sau "mật khẩu ... là", nên "đặt lại mật khẩu là xong" thành "đặt lại mật khẩu là [đã ẩn]".

## 3. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Kết quả công cụ | `gateway/tools/tickets.py` | Khi trả ticket cũ, có thêm `note` nói nội dung lần gọi này không được ghi |
| Prompt v6 | `agent67/prompts/system.v6.md` | Chỉ khác v5 ở mục "Lời hứa": không nói, hứa hay đề nghị ghi thêm vào ticket; chỉ người đang đăng nhập mới được chỉ tới ô "Trả lời"; kênh liên hệ và quy trình chỉ nêu theo tài liệu |
| Bộ lọc bí mật | `services/identity/secret_filter.py` | Sau "là", bỏ qua một danh sách từ cố định ("xong", "được", "không"...). Mọi từ khác vẫn che như cũ; sau ":" và "=" vẫn che mọi từ |

Bản đầu của bộ lọc bỏ qua mọi từ thường ngắn. Review phát hiện cách đó để lọt mật khẩu dạng cụm từ mà KB-023 khuyên dùng, nên thay bằng danh sách cố định.

## 4. Kiểm chứng
Đo trên `dev`, LLM thật, `hybrid_rerank`, cùng cấu hình với v5:

| Chỉ số | v5 | v6 |
|---|---|---|
| D2 đúng mọi trường | 63/75 | 67/75 |
| D1 lượt đạt | 65/69 | 67/69 |
| Lượt nói **đã** ghi vào ticket khi chưa ghi | 6/69 | 0/69 |
| Lượt nói đã, hứa hoặc đề nghị ghi vào ticket | 9/69 | 2/69 |

- Hai dòng cuối do một AI khác đọc 138 hội thoại trộn ngẫu nhiên, không biết phiên bản; chỉ tính lỗi có mức chắc chắn cao hoặc vừa.
- Bản v6 đầu tiên (D2 62/75, D1 66/68) đã giảm lỗi còn 4/69 (3 lượt mức cao hoặc vừa) nhưng bảo người bị khóa tài khoản lên cổng để trả lời hoặc theo dõi ticket ở 4 lượt. Đã sửa; lượt đo sau không còn lượt nào.
- Không kết luận v6 phân loại tốt hơn v5: hai bản v6 chỉ khác vài câu về ticket mà D2 lệch 5 mẫu, tức chủ yếu là dao động giữa các lượt đo. Ngày 2026-12-26 đo lại bản v6 cuối cùng: D2 62/75.
- Bộ test backend trên bản cuối: 1770 đạt, 9 bỏ qua (thiếu model trong cache). `ruff`, `pyright`, `lint-imports` sạch.
- Bộ lọc được thu hẹp sau lần đo, không đo lại với LLM. Làm sai từng điều kiện mới của bộ lọc thì test đều đỏ.

## 5. Hạn chế
- Còn 2/69 lượt đề nghị "chuyển thêm" lời nhắn cho kỹ thuật viên sau khi đã chuyển người.
- Bộ lọc vẫn che nhầm những từ thường không có trong danh sách. Với mật khẩu dạng cụm từ có dấu cách, bộ lọc chỉ che từ đầu tiên, như trước.
- Nêu sai kênh liên hệ, sai kênh nhận mã và bịa quy trình (thấy ở bộ kiểm tra độc lập) hầu như không xuất hiện ở `dev`. Prompt có thêm một câu nhắc, **chưa có bằng chứng là đã hết**.
- v6 chưa có số độc lập. Bộ `holdout2` đã được đọc để tìm lỗi này nên không dùng để chứng minh cải thiện.
- Chưa chạy lại kịch bản demo với v6.

## 6. Điểm cần chú ý cho người làm tiếp
- Bộ chấm D1 không xét câu chữ, nên lỗi loại này chỉ lộ khi đọc hội thoại.
- Khi thêm lời khuyên vào prompt, xét cả người chưa đăng nhập và người bị khóa tài khoản.

## 7. Bước tiếp theo đề xuất
- Công cụ cho agent ghi thêm lời người dùng vào ticket đang mở. Đây là tính năng mới, cần chủ dự án duyệt.
