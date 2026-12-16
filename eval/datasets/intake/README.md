# Bộ D2 – Tiếp nhận

Cơ sở: `docs/testing/EVALUATION_PLAN.md` mục 2.4 (D2) và quy tắc dữ liệu 6–8. Bộ này đo agent có tiếp nhận đúng không: hướng xử lý, dịch vụ, loại ticket, danh mục 2 cấp, impact và urgency. Chưa có bộ chạy D2 (làm ở tuần 3); hiện chỉ có dữ liệu và bộ kiểm định.

## Định dạng

Mỗi dòng của `dev.jsonl` và `test.jsonl` là một mẫu:

```json
{"id": "IN-001", "split": "dev", "utterance": "...", "persona": "NV0022",
 "facts": {"loi": "..."},
 "gold": {"service": "SV-12", "ticket_type": "incident", "category": "network",
          "subcategory": "vpn_connect", "impact": "single_blocked", "urgency": "high",
          "branch": "ticket", "gold_span": "Mạng > Kết nối VPN"},
 "source": "self_written"}
```

- `utterance`: câu mở đầu của người dùng (văn nói, có mẫu không dấu, viết tắt, gõ sai, mở đầu mơ hồ).
- `persona`: mã nhân viên của persona đã đăng nhập, lấy từ seed (`backend/src/helpdesk/seed/fixtures/people/`).
- `facts`: phiếu sự thật. Simulator chỉ trả lời câu hỏi làm rõ bằng các ý trong đây (tối đa 3 lượt).
- `gold`: đúng tên và giá trị của các tham số tool `record_intake`. `null` nghĩa là nhánh đó không ghi trường này.
- `gold_span`: nhãn đọc được cho người duyệt, không dùng để chấm.
- `source`: `self_written` (tự viết) hoặc `adapted` (chuyển thể từ bộ công khai). Lô 1 chỉ có `self_written`.

## Quy ước nhãn

| Trường | Quy ước |
|---|---|
| `branch` | `ticket`: sẽ tạo ticket. `guide`: sự cố tự khắc phục được theo hướng dẫn từng bước (nhãn theo phiếu sự thật: việc người dùng đã thử, tính chất sự cố). `answer`: trả lời từ tài liệu, hoặc từ chối món bị cấm. `account_flow`: đặt lại mật khẩu hoặc mở khóa |
| `service` | SV-12 sự cố; SV-01 đặt lại mật khẩu; SV-02 mở khóa; SV-03 quyền cùng phòng hoặc toàn công ty; SV-04 quyền nhạy cảm, khác phòng, hộp thư chung; SV-06 món được phép; SV-07 món cần duyệt; SV-08 món bị cấm hoặc ngoài danh mục; SV-13 hỏi quy định |
| `ticket_type` | `incident` cho SV-12; `access_request` cho SV-03/04; `service_request` cho SV-06/07; `inquiry` cho món ngoài danh mục (SV-08); `null` khi nhánh là `answer` hoặc `account_flow` |
| `category`, `subcategory` | Bảng 2 cấp trong SRS 3.2.1; cặp phải hợp lệ. Dịch vụ danh mục lấy danh mục con từ chính món trong danh mục. `null` khi không tạo ticket |
| `impact`, `urgency` | Chỉ có ở sự cố. Ảnh hưởng chọn theo lời người dùng (một người hay cả phòng, làm việc được hay không); khẩn cấp theo hạn chót hoặc rủi ro nêu trong câu và phiếu sự thật. Thư lừa đảo luôn `high` (SRS 3.2.1) |

## Cách chia dev và test

Phân tầng theo (dịch vụ, nhánh): mỗi tầng được viết thành từng cặp, một mẫu cho `dev`, một mẫu cho `test`, nên số mẫu mỗi tầng bằng nhau giữa hai tập. Trong cùng tầng, hai mẫu khác nhau về danh mục con, văn phong hoặc mức ảnh hưởng. Mã `IN-001`, `IN-003`... thuộc `dev`, `IN-002`, `IN-004`... thuộc `test`. Tập `test` không đọc khi chỉnh prompt hoặc code; chỉ chủ dự án duyệt qua `REVIEW_TEST.md`.

## Trạng thái

- Lô 1: 60 mẫu (30 `dev`, 30 `test`), tự viết, mục tiêu cuối cùng 150–200 mẫu (EVALUATION_PLAN mục 2.4).
- **Chờ chủ dự án duyệt** từng mẫu (quy tắc dữ liệu 6): `REVIEW_DEV.md`, `REVIEW_TEST.md`. Chưa ghi hash tập `test`.
- Chưa có mẫu chuyển thể từ bộ công khai và chưa có người gán nhãn thứ hai (không báo được Cohen's kappa).
- Các nhãn chưa kiểm chứng với agent thật: `branch` của sự cố (`guide` hay `ticket`), nhánh và `ticket_type` khi từ chối món bị cấm, danh mục của ticket cho món ngoài danh mục.

## Kiểm định

`backend/src/helpdesk_eval/intake_dataset.py` kiểm giá trị theo enum và bảng phân loại, cặp danh mục hợp lệ, id duy nhất, `split` đúng tên file, persona tồn tại và đăng nhập được trong seed. Chạy: `uv run pytest tests/unit/eval/test_intake_dataset.py` trong `backend/`.
