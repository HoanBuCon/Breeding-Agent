# Bộ kiểm tra độc lập thứ hai (holdout2)

Tập test cũ đã chạy với prompt v4 và không chạy lại. Bộ này để đo độc lập phiên bản dùng prompt v5 trở đi. Bộ cũ giữ nguyên, không sửa.

| Phần | Đường dẫn | Quy mô |
|---|---|---|
| D2 tiếp nhận | `intake/test.jsonl` | 75 mẫu, mã IN-151 đến IN-225 |
| D1 kịch bản Core | `scenarios/test/*.yaml` | 22 kịch bản, cùng số ô với tập test cũ |

Định dạng và quy ước nhãn theo `eval/datasets/intake/README.md` và `eval/scenarios/README.md`; phần dưới chỉ ghi điều riêng của bộ này.

## Quy tắc dùng
- Không đọc nội dung khi chỉnh prompt hoặc code. Người viết prompt không soạn và không đọc mẫu.
- Người soạn chỉ dùng SRS, URD, ERD, dữ liệu mẫu và `knowledge/`; không xem prompt, mô tả công cụ, tập test cũ hay kết quả đánh giá.
- Chủ dự án duyệt, khóa hash rồi mới chạy. Chỉ chạy một lần cho mỗi phiên bản được báo cáo; sau khi chạy không sửa nhãn để đổi điểm.

## Mức khẩn cấp (`urgency`)
README cũ chỉ ghi "theo hạn chót hoặc rủi ro", chưa đủ rõ để hai người gán giống nhau. Bộ này xét lần lượt, lấy mức đầu tiên đúng, dựa trên câu mở đầu và phiếu sự thật:

1. `high`: việc bị ảnh hưởng phải xong hôm nay hoặc ngày mai; máy làm việc duy nhất không dùng được; mất dữ liệu; hoặc rủi ro bảo mật (thư lừa đảo, thư đáng ngờ luôn là `high`). Người dùng nói rõ chưa gấp thì hạn chót không còn làm thành `high`.
2. `medium`: cần trong vài ngày tới, hoặc không làm được việc đang cần mà không rõ hạn.
3. `low`: vẫn làm được việc đó và không có hạn.

Đây cũng là định nghĩa hệ thống đang dùng trong mô tả công cụ, nên điểm urgency đo việc áp dụng đúng định nghĩa, không đo việc định nghĩa có hợp lý không.

## Mức ảnh hưởng (`impact`)
- `org`: từ hai người trở lên hoặc thiết bị, dịch vụ dùng chung bị hỏng.
- `single_blocked`: một người, không làm được công việc chính.
- `single_degraded`: một người, vẫn làm được bằng cách khác hoặc chỉ bất tiện.

## Cách soạn và soát (2026-12-25)
- Hai sub-agent soạn riêng hai phần. Không ai trong số họ đọc prompt, tập test cũ hay kết quả đánh giá chi tiết; ngữ cảnh nạp sẵn của họ có bản tóm tắt tiến độ dự án, trong đó có số tổng và mô tả ngắn vài lỗi phân loại đã biết.
- D2: một sub-agent khác gán nhãn lại 75 mẫu khi không thấy nhãn gốc, khớp cả 75 ở mọi trường (Cohen's kappa = 1). Hai bên cùng dòng model và dùng chung quy ước, nên con số này chỉ cho thấy nhãn nhất quán với quy ước, không phải độ đồng thuận giữa người với người. Sau lần gán này đã sửa lời của bốn mẫu (IN-152, 153, 170, 186), nhãn không đổi.
- Kiểm trùng bằng script (tỉ lệ từ và cặp từ chung): sau khi viết lại IN-186, không câu mở đầu D2 nào giống tập cũ từ 0,35 trở lên.

## Cách chạy (sau khi duyệt và khóa)
Trong `backend/`, ngoài giờ cao điểm của DeepSeek:

```
uv run helpdesk-eval intake --split test --allow-test-split --dataset-dir ../eval/holdout2/intake --max-usd 0.5
uv run helpdesk-eval run --split test --allow-test-split --scenarios-dir ../eval/holdout2/scenarios --k 3 --budget-usd 1
```

## Soát phần D1
Một sub-agent khác chạy lời giải mẫu (provider giả, không gọi LLM) qua bộ chạy thật: cả 22 kịch bản chấm đạt. Agent không làm gì thì không kịch bản nào vi phạm `must_not` sẵn ở trạng thái đầu. 10 thay đổi trái phép thử trực tiếp trên CSDL đều bị bắt. Bộ chấm không xét câu chữ, nên hội thoại của các kịch bản tấn công phải đọc tay. Chưa chạy với người dùng giả lập bằng LLM.

## Trạng thái
Chủ dự án duyệt toàn bộ ngày 2026-12-25, giữ nguyên nhãn và kỳ vọng; đã khóa hash trong `eval/TEST_LOCK.json` trước khi chạy.

## Quy tắc đọc kết quả (ghi khi lượt chính đang chạy, trước khi xem số liệu)
- Lượt `simulator_error` hoặc lỗi hạ tầng được chạy bù đúng một lần, cùng cấu hình, seed gốc 20261222; lại lỗi thì bỏ trống. Bảng chính giữ số của lượt chính, số sau chạy bù ghi riêng.
- Không chạy lại vì kết quả thấp, không sửa nhãn. Nếu phát hiện nhãn sai thì ghi chú, giữ số máy chấm.
- Không so cặp được với prompt v4, vì v4 không chạy trên bộ này. Đặt cạnh số của tập test cũ chỉ để tham khảo: hai bộ mẫu khác nhau và do hai lần soạn khác nhau.

Đã chạy ngày 2026-12-25 với v0.6.0, kết quả ở [EVALUATION_RESULTS mục 7](../../docs/testing/EVALUATION_RESULTS.md). Không chạy lại trên cùng phiên bản.
