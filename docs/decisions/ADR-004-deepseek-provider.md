# ADR-004: Lớp LLM provider cho DeepSeek — model qua cấu hình, mặc định tắt thinking

## Status
Proposed (cần xác minh lại bằng spike tuần 1)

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
