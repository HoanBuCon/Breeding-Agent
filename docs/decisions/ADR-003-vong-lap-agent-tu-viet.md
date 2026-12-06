# ADR-003: Vòng lặp agent tự viết trên OpenAI SDK, không dùng framework agent

## Status
Superseded by ADR-016 (LangGraph, không dùng LangChain — 2026-12-07)

## Date
2026-12-06

## Context
Agent là một vòng lặp function-calling với ~15 tool, một tác nhân, có Rule Checker bên ngoài LLM. DeepSeek yêu cầu gửi lại `reasoning_content` khi bật thinking + tools (thiếu → HTTP 400); nhiều framework/SDK đã gặp lỗi làm rơi trường này. Cần kiểm soát chặt từng bước để ghi trace và để thí nghiệm có thể tái lập.

## Decision
Tự viết `AgentRunner` (~150–250 dòng) trên SDK `openai` với `base_url` cấu hình. Schema tool sinh từ Pydantic. Phê duyệt mô hình hóa ở tầng dữ liệu (ADR-007) nên không cần interrupt/checkpoint của framework.

## Alternatives Considered
### LangGraph
- Pros: interrupt + checkpointer chuẩn, hệ sinh thái tracing.
- Cons: thêm khái niệm graph/state/reducer; rủi ro tương thích DeepSeek reasoning; khó đọc với người mới.
- Rejected: không cần workflow nhiều nút; giữ làm hướng phát triển.
### PydanticAI
- Pros: validate tham số tốt, nhẹ.
- Cons: thêm một tầng trừu tượng; hỗ trợ DeepSeek qua "OpenAI-compatible" chưa kiểm chứng chi tiết.
- Rejected ở giai đoạn đầu; có thể chuyển nếu vòng lặp tự viết phình to.
### OpenAI Agents SDK
- Cons: mặc định dùng Responses API và gửi trace lên OpenAI; phải cấu hình lại cho Chat Completions.
- Rejected.

## Consequences
- Tự làm retry, đo token, trace — đã có trong thiết kế (`llm_calls`, `tool_invocations`).
- Báo cáo nêu rõ đây là lựa chọn có chủ đích (kiểm soát, tái lập), không phải do không biết framework.
- Test vòng lặp bằng `FakeProvider`, không cần mạng.
