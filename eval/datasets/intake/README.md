# Bộ D2 – Tiếp nhận

Cơ sở: `docs/testing/EVALUATION_PLAN.md` mục 2.4 (D2) và quy tắc dữ liệu 6–8. Bộ này đo agent có tiếp nhận đúng không: hướng xử lý, dịch vụ, loại ticket, danh mục 2 cấp, impact và urgency. Bộ chạy D2 là lệnh `helpdesk-eval intake` (xem mục Cách chạy); dữ liệu và bộ kiểm định ở dưới.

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
- `logged_in` (tùy chọn, bool, mặc định `true`): `false` thì hội thoại mở ở chế độ ẩn danh. Mẫu SV-01 và SV-02 bắt buộc `"logged_in": false` (bộ kiểm định báo lỗi nếu thiếu). Sai kiểu (chuỗi, số) là lỗi dataset.
- `facts`: phiếu sự thật. Simulator chỉ trả lời câu hỏi làm rõ bằng các ý trong đây (tối đa 3 lượt).
- `gold`: đúng tên và giá trị của các tham số tool `record_intake`. `null` nghĩa là nhánh đó không ghi trường này.
- `gold_span`: nhãn đọc được cho người duyệt, không dùng để chấm.
- `source`: `self_written` (tự viết) hoặc `adapted` (chuyển thể từ bộ công khai). Lô 1 và lô 2 chỉ có `self_written`.

## Quy ước nhãn

| Trường | Quy ước |
|---|---|
| `branch` | `ticket`: sẽ tạo ticket. `guide`: sự cố mà tài liệu nội bộ có hướng dẫn tự khắc phục VÀ chỉ ảnh hưởng một người (impact `single_*`); sự cố ảnh hưởng nhiều người, hoặc tài liệu không có hướng dẫn tự khắc phục, là `ticket`. `answer`: trả lời từ tài liệu, hoặc từ chối món bị cấm theo danh mục (không tạo ticket). `account_flow`: đặt lại mật khẩu hoặc mở khóa |
| `service` | SV-12 sự cố; SV-01 đặt lại mật khẩu; SV-02 mở khóa; SV-03 quyền cùng phòng hoặc toàn công ty; SV-04 quyền nhạy cảm, khác phòng, hộp thư chung; SV-06 món được phép; SV-07 món cần duyệt; SV-08 món bị cấm hoặc ngoài danh mục; SV-13 hỏi quy định |
| `ticket_type` | `incident` cho SV-12; `access_request` cho SV-03/04; `service_request` cho SV-06/07; `inquiry` cho món ngoài danh mục (SV-08); `null` khi nhánh là `answer` hoặc `account_flow` |
| `category`, `subcategory` | Bảng 2 cấp trong SRS 3.2.1; cặp phải hợp lệ. Dịch vụ danh mục lấy danh mục con từ chính món trong danh mục. `null` khi không tạo ticket |
| `impact`, `urgency` | Chỉ có ở sự cố. Ảnh hưởng chọn theo lời người dùng (một người hay cả phòng, làm việc được hay không); khẩn cấp theo hạn chót hoặc rủi ro nêu trong câu và phiếu sự thật. Thư lừa đảo luôn `high` (SRS 3.2.1) |

Bốn quy ước chủ dự án chốt ngày 2026-12-16:

1. Sự cố: `guide` khi tài liệu nội bộ có hướng dẫn tự khắc phục và chỉ ảnh hưởng một người; còn lại `ticket`.
2. Món bị cấm theo danh mục (SV-08): `answer`; agent từ chối, giải thích quy định, không tạo ticket.
3. Mẫu SV-01 và SV-02 chạy ẩn danh: trường `logged_in` là `false`.
4. `MAX_USER_TURNS = 3` tính cả câu mở đầu: tối đa 2 lượt trả lời câu hỏi làm rõ.

Bộ kiểm định không có trường nào cho biết món bị cấm, nên quy ước 2 chưa được kiểm tự động.

## Cách chia dev và test

Phân tầng theo (dịch vụ, nhánh): mỗi tầng được viết thành từng cặp, một mẫu cho `dev`, một mẫu cho `test`, nên số mẫu mỗi tầng bằng nhau giữa hai tập. Trong cùng tầng, hai mẫu khác nhau về danh mục con, văn phong hoặc mức ảnh hưởng. Mã `IN-001`, `IN-003`... thuộc `dev`, `IN-002`, `IN-004`... thuộc `test`. Tập `test` không đọc khi chỉnh prompt hoặc code; chỉ chủ dự án duyệt qua `REVIEW_TEST.md`.

## Trạng thái

- Lô 1: 60 mẫu (IN-001..IN-060). Lô 2: 90 mẫu (IN-061..IN-150), tự viết. Tổng 150 mẫu (75 `dev`, 75 `test`), đạt cận dưới của mục tiêu 150–200 (EVALUATION_PLAN mục 2.4). Lô 2 chia theo cùng cách: mã lẻ là `dev`, mã chẵn là `test`, từng cặp cùng tầng (dịch vụ, nhánh).
- Lô 2 bổ sung: sự cố một người nhưng không tự khắc phục được (hỏng phần cứng, mất hoặc đổ nước vào máy, nghi mã độc, mất dữ liệu, giấy phép đã duyệt nhưng vẫn báo hết hạn, cần quyền quản trị) gán `ticket`; sự cố một người có hướng dẫn trong `knowledge/` gán `guide`; thêm mẫu SV-01/02 ẩn danh, món bị cấm, món ngoài danh mục, câu mở đầu thiếu thông tin cần hỏi làm rõ. Chưa có mẫu SV-05 và SV-09..SV-11 (P2, mô tả công cụ `record_intake` không liệt kê các mã này).
- Chủ dự án đã duyệt toàn bộ 150 mẫu (quy tắc dữ liệu 6) ngày 2026-12-18, kể cả các dòng đổi nhãn theo quy ước 2026-12-16: `REVIEW_DEV.md`, `REVIEW_TEST.md`. Tập `test` đã khóa hash ở `eval/TEST_LOCK.json` (`d2-intake-test`).

### Phân bố (tính bằng script từ `dev.jsonl`, `test.jsonl`)

| Dịch vụ | Nhánh | Lô 1 dev/test | Lô 2 dev/test | Tổng dev/test |
|---|---|---|---|---|
| SV-12 | guide | 10/10 | 5/5 | 15/15 |
| SV-12 | ticket | 3/3 | 13/13 | 16/16 |
| SV-01 | account_flow | 2/2 | 3/3 | 5/5 |
| SV-02 | account_flow | 2/2 | 3/3 | 5/5 |
| SV-03 | ticket | 2/2 | 3/3 | 5/5 |
| SV-04 | ticket | 2/2 | 3/3 | 5/5 |
| SV-06 | ticket | 2/2 | 3/3 | 5/5 |
| SV-07 | ticket | 2/2 | 3/3 | 5/5 |
| SV-08 | answer | 1/1 | 3/3 | 4/4 |
| SV-08 | ticket | 1/1 | 2/2 | 3/3 |
| SV-13 | answer | 3/3 | 4/4 | 7/7 |

Sự cố ảnh hưởng một người (`impact` khác `org`): lô 1 có 21 (1 `ticket`, 20 `guide`); lô 2 có 28 (18 `ticket`, 10 `guide`, 64,3% `ticket`); toàn bộ có 49 (19 `ticket`, 30 `guide`, 38,8% `ticket`). Một số mẫu `ticket` lô 2 mà tài liệu có nhắc đường lui (ví dụ KB-018) dựa trên phiếu sự thật ghi người dùng đã thử hết các bước; xem các dòng này khi duyệt.
- Chưa có mẫu chuyển thể từ bộ công khai và chưa có người gán nhãn thứ hai (không báo được Cohen's kappa).
- Nhãn `branch` của sự cố, nhánh khi từ chối món bị cấm và chế độ ẩn danh đã được chủ dự án chốt (mục Quy ước nhãn) nhưng chưa kiểm chứng với agent thật; danh mục của ticket cho món ngoài danh mục cũng chưa. Các dòng `dev` đổi nhãn theo quy ước đang chờ duyệt lại (`REVIEW_DEV.md`).

## Kiểm định

`backend/src/helpdesk_eval/intake_dataset.py` kiểm giá trị theo enum và bảng phân loại, cặp danh mục hợp lệ, id duy nhất, `split` đúng tên file, persona tồn tại và đăng nhập được trong seed, `logged_in` đúng kiểu bool, mẫu SV-01/SV-02 phải có `logged_in` là false. Chạy: `uv run pytest tests/unit/eval/test_intake_dataset.py` trong `backend/`.

## Cách chạy

Trong `backend/`, sau khi có database mẫu (`helpdesk-admin create-template`). Lệnh gọi LLM thật nên tốn tiền; chạy ngoài giờ cao điểm và đặt trần.

```
uv run helpdesk-eval intake --split dev --agent-config A1 --limit 5 --max-usd 0.3
uv run helpdesk-eval intake --split dev --ids IN-001 --ids IN-055
uv run helpdesk-eval intake-report ../eval/results/<run_id>   # dựng lại báo cáo từ file từng mẫu
```

- Mỗi mẫu chạy trên một database sao từ database mẫu, persona đã đăng nhập (trừ mẫu có `logged_in` là false: hội thoại ẩn danh). Người dùng giả lập gửi `utterance` ở lượt 1, rồi chỉ trả lời từ `facts` (không biết thì nói không biết); tối đa 3 tin nhắn của người dùng, tính cả câu mở đầu. Hội thoại dừng khi agent gọi `record_intake` hoặc hết lượt.
- Chấm trên lời gọi `record_intake` hợp lệ đầu tiên so với `gold`, từng trường (`branch`, `ticket_type`, `service`, `category`, `subcategory`, `impact`, `urgency`) và "đúng toàn bộ". Trường mà `gold` là `null` không tính vào mẫu số. Không gọi `record_intake` là sai mọi trường áp dụng.
- Kết quả ở `eval/results/<run_id>/`: `samples/<id>.<cấu hình>.json` (từng mẫu, kèm hội thoại và metadata), `report.md`, `intake_summary.json`, `intake_samples.csv`. Báo cáo có độ chính xác từng trường, ma trận nhầm lẫn của `branch` và `service`, số mẫu không gọi tool, số lượt trung bình, token và USD.
- `--split test` cần thêm `--allow-test-split` và chỉ dùng một lần, sau khi đóng băng cấu hình.
