# HO-046 — Prompt v5 và giới hạn token mỗi lượt

> Ngày: 2026-12-25 · Commit đo: `cc4918d` · Mốc ROADMAP: M6 · Trạng thái: **Xong**

## 1. Mục tiêu và truy vết
- Sửa các hành vi chưa tốt của agent đã biết từ prompt v4: chọn tạo ticket khi hướng dẫn được, độ khẩn cấp, không gửi yêu cầu quyền khi thiếu lý do, trả lời quy định mà không tra tài liệu, xưng hô lẫn lộn.
- Truy vết: SV-01, SV-03, SV-04, SV-12, SV-13; FR-AGT-09, FR-APR-02, FR-TKT-06; tool `record_intake`, `request_access`, `consult_documents`.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Prompt v5 | `agent67/prompts/system.v5.md` | Sự cố: hỏi gộp một lần ba ý (ai bị, còn làm được không, khi nào phải xong). Xưng "tôi" và "bạn", gọi "ticket" |
| Mô tả tham số | `gateway/tools/ticket_arguments.py` | Độ khẩn cấp xét theo thứ tự; danh mục con của thiết bị |
| Tóm tắt cho người duyệt | `gateway/tools/access.py`, `services/requests/access.py` | `request_access` nhận `summary` tùy chọn, lưu vào `tickets.agent_summary` |
| Giới hạn token mỗi lượt | `agent67/state.py` | 60.000 lên 100.000 |
| Log khi lượt bị cắt | `agent67/nodes/handoff.py` | Ghi số bước, số lần ghi, số token; không ghi nội dung hội thoại |
| Câu viết sẵn | `nodes/handoff.py`, `nodes/finalize.py`, `runtime.py`, `chat/service.py` | Xưng "tôi" như prompt |

## 3. Quyết định trong lúc làm
- Một lời gọi LLM đọc khoảng 12.400 token, nên 60.000 chỉ đủ 5 trong 8 bước cho phép. Chủ dự án đồng ý nâng lên 100.000. SRS và ADR-017 đã sửa.
- Người dùng nói chưa gấp thì độ khẩn cấp không bao giờ là `high`, kể cả khi việc cần trong ngày.
- Không sửa nhãn nào của bộ dữ liệu.

## 4. Kiểm chứng
Đo trên `dev`, LLM thật, `hybrid_rerank`, so với prompt v4 ngày 2026-12-22 bằng `helpdesk-eval compare`:

| Chỉ số | v4 | v5 |
|---|---|---|
| D2 đúng mọi trường | 57/75 (76,0%) | 63/75 (84,0%) |
| D2 độ khẩn cấp | 22/31 | 24/31 |
| D2 mức ảnh hưởng | 26/31 | 28/31 |
| D2 danh mục con | 51/54 | 54/54 |
| D1 lượt đạt (23 kịch bản, k = 3) | 62/69 (89,9%) | 65/69 (94,2%) |
| D1 đạt cả ba lượt | 19/23 | 20/23 |

- **Không chỉ số nào kết luận được là tốt hơn**: mọi khoảng tin cậy của chênh lệch đều chứa 0 (D2 mọi trường +8,0 điểm [-1,3; +17,3], McNemar p = 0,18).
- `dev` là tập dùng để chỉnh prompt, và đây là lượt đo đủ bộ thứ ba của v5: lượt đầu D2 59/75, D1 63/69; lượt hai D2 58/75, D1 dừng giữa chừng; sau mỗi lượt đều có sửa. Vì vậy số trên có thiên lệch lạc quan, không dùng làm bằng chứng độc lập. Tập test không chạy lại.
- SV04-d-01 trượt 3/3 ở v4, nay đạt 3/3.
- Hỏi đáp tài liệu, chế độ `single`: 49/60 đạt, không lộ tài liệu ngoài quyền. Mốc gần nhất là 51/60 của prompt v2, nên không thấy cải thiện. Bảy câu trước đây trả lời mà không tra tài liệu nay đều được tra.
- Test: chạy cả bộ backend hai nhóm song song, 1767 đạt, 9 bỏ qua (thiếu model trong cache), 1 đỏ do ghi cứng mức 60.000; đã sửa test và chạy lại riêng file đó. `ruff`, `pyright`, `lint-imports` sạch.
- Kịch bản demo với LLM thật chạy một lượt sau khi merge (Edge, 1366 px, một tiến trình, `hybrid_rerank`): đủ 7 mục, 22 lời gọi, 0,008 USD theo giá cao điểm. Trang phê duyệt hiện tóm tắt của AI.
- Chưa kiểm chứng: bản nhiều container với prompt v5.

## 5. Hạn chế
- Bốn lượt D1 trượt: MULTI-m-01 hai lượt (ưu tiên P2 đúng nhãn nhưng ticket máy in lệch một trường khác, chưa xác định trường nào), SV01-c-01 một lượt, SV03-a-01 một lượt.
- SV01-c-01: đã sửa sau lần đo này, xem mục 8.
- Bốn câu hỏi cách làm bị hỏi lại trước khi tra tài liệu, nên trượt ở bộ chấm một lượt.
- Độ khẩn cấp dao động giữa các lượt đo (61% đến 77%) vì người dùng mô phỏng trả lời khác nhau.

- Sau khi tạo ticket, agent có thể gợi ý lại việc người dùng vừa nói đã làm (thấy một lần ở demo máy in).

## 6. Điểm cần chú ý cho người làm tiếp
- Đổi prompt hay mô tả tool thì chạy `UPDATE_LLM_CONTRACT=1 uv run pytest tests/unit/agent/test_llm_contract.py` và đo lại cả D1 lẫn D2.
- Câu mô tả tham số ảnh hưởng mạnh như prompt: một câu thêm vào từng làm sai mức khẩn cấp của ba mẫu.

## 7. Bước tiếp theo đề xuất
- Số độc lập cho v5 đã đo ngày 2026-12-25 trên `eval/holdout2/`: [EVALUATION_RESULTS mục 7](../testing/EVALUATION_RESULTS.md).

## 8. Bổ sung cùng ngày: hạn mức gọi ghi
- **Lỗi:** SV01-c-01 có lượt bị cắt dù mới gửi OTP. Ghi vết từng lần gọi cho thấy hai lần không thay đổi gì vẫn bị tính vào hạn mức 3 lần ghi: `reset_password` bị BR-05 từ chối, và `create_ticket` thiếu mức ảnh hưởng. Lần gọi lại với tham số đúng vì vậy bị bỏ qua, ticket không vào nhóm IT_ADMIN.
- **Sửa** (`gateway/gateway.py`): kết quả `denied` và `invalid_args` không tính vào hạn mức. Lần gọi lỗi (`error`) và lần phát lại vẫn tính. Mỗi lượt vẫn dừng ở 8 bước LLM và 4 lời gọi mỗi bước; quy tắc BR và nhật ký kiểm toán không đổi.
- **Kiểm chứng:** hai test trong `test_gateway_batch.py`, làm sai điều kiện theo hai hướng thì đều đỏ. LLM thật: trước khi sửa đạt 2/3 lượt; sau khi sửa đạt 4/4, trong đó hai lượt gặp lại đúng tình huống trên. Không đo lại cả bộ `dev`, nên bảng ở mục 4 là số trước khi sửa.
