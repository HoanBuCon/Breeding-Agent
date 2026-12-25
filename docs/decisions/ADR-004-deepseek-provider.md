# ADR-004: Lớp LLM provider cho DeepSeek — model qua cấu hình, mặc định tắt thinking

## Status
Accepted (2026-12-13, sau khi kiểm chứng bằng API thật)

## Date
2026-12-06

## Context
Theo docs chính thức DeepSeek (xem ngày 2026-12-06): `deepseek-chat`/`deepseek-reasoner` đã khai tử; model hiện hành `deepseek-flash`, `deepseek-v4-pro`; thinking mặc định bật; với tools phải gửi lại `reasoning_content`; `tool_choice=required` + thinking → 400; ở thinking mode `temperature` không có tác dụng; có strict function calling (Beta); không có embedding API; dữ liệu lưu tại Trung Quốc.

## Decision
1. Giao diện `ChatProvider` trung lập; cài đặt `OpenAICompatProvider` (DeepSeek là mặc định). `base_url`, `model`, `thinking`, giá token (kèm ngày hiệu lực) đọc từ `.env`/config.
2. **Mặc định tắt thinking** cho agent và user simulator.
3. Nếu bật thinking: lưu `reasoning_content` vào `messages` và gửi lại nguyên vẹn; có test hồi quy cho lỗi 400.
4. Khởi động gọi `GET /models` để phát hiện tên model sai sớm.
5. Retry backoff cho 429/5xx/timeout; không retry 400/401/402/422.
6. Chỉ gửi dữ liệu giả lập lên API.

## Alternatives Considered
### Bật thinking mặc định
- Pros: có thể suy luận tốt hơn ở ca khó.
- Cons: temperature vô hiệu → khó tái lập pass^k; tốn token; rủi ro 400.
- Rejected làm mặc định; có thể thử như thí nghiệm phụ.
### Model local (Ollama)
- Cons: tool calling nhiều lượt kém hơn với model 7–8B trên GPU 8 GB.
- Rejected làm chính; lớp provider vẫn cho phép đổi để thảo luận triển khai riêng tư.

## Consequences
- Đổi provider/model chỉ cần sửa `.env`.
- Mọi kết quả ghi phiên bản model và ngày chạy (model có thể bị đổi/khai tử trong thời gian làm đồ án).
- Các sự thật trên phải được kiểm chứng lại bằng spike thực tế tuần 1 trước khi đổi trạng thái ADR sang Accepted.

## Kết quả spike (2026-12-13)
Chạy thật với `deepseek-flash` bằng `scripts/spikes/deepseek_spike.py` và `uv run pytest -m llm` (provider của dự án).

| Giả định | Kết quả |
|---|---|
| Tên model | `GET /models` trả về `deepseek-flash`, `deepseek-v4-pro` |
| Tool calling khi tắt và bật thinking | Đều gọi được tool; câu hỏi dễ thì bật thinking vẫn có thể không có `reasoning_content` |
| `extra_body={"thinking": {"type": ...}}` | Có tác dụng đúng |
| Thiếu `reasoning_content` ở lượt sau | Tài liệu DeepSeek ghi lỗi 400, nhưng các lần thử thật đều trả 200. Dự án **vẫn luôn gửi lại** theo tài liệu |
| Tool call thiếu ToolMessage | Lỗi 400 → xác nhận bất biến ở ADR-017 mục 3 là bắt buộc |
| Vai `system` giữa hội thoại | Được chấp nhận và có tác dụng |
| Strict tool schema (endpoint `/beta`) | Dùng được |
| Context cache | Có: khi gọi lặp lại cùng nội dung, 384 trong 557 token đầu vào lấy từ cache |

Độ trễ các câu ngắn: 0,14 đến 1,2 giây; chưa đo với prompt đầy đủ.

### Đơn giá (USD cho 1 triệu token, trang giá chính thức xem ngày 2026-12-13)
| Model | Giờ | Vào, trúng cache | Vào, không trúng | Ra |
|---|---|---|---|---|
| `deepseek-flash` | Thấp điểm | 0,003 | 0,15 | 0,6 |
| `deepseek-flash` | Cao điểm | 0,006 | 0,3 | 1,2 |
| `deepseek-v4-pro` | Thấp điểm | 0,022 | 0,66 | 1,98 |
| `deepseek-v4-pro` | Cao điểm | 0,044 | 1,32 | 3,96 |

Giờ cao điểm theo giờ Việt Nam: 8–11h và 13–17h, thứ Hai đến thứ Sáu, trừ ngày lễ Trung Quốc.

Hệ quả:
- Kiểm soát ngân sách ngày dùng **giá cao điểm** làm cận trên, vì `PriceTable` chỉ giữ một mức giá cho mỗi model.
- Chạy đánh giá hàng loạt vào giờ thấp điểm để giảm một nửa chi phí.
- Một lượt chạm trần 100 nghìn token đầu vào (60 nghìn trước 2026-12-25) tốn tối đa 0,03 USD tiền đầu vào với `deepseek-flash`.
