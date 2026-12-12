# HO-003 — Lớp gọi LLM và spike LangGraph

> Ngày: 2026-12-13 · Commit: `834ffe0` · Mốc ROADMAP: M1 · Trạng thái: **Xong một phần** (chưa gọi LLM thật)

## 1. Mục tiêu và truy vết
Lớp gọi LLM độc lập nhà cung cấp và kiểm chứng các giả định về LangGraph trước khi dựng graph. Truy vết: ADR-004, ADR-015, ADR-016, ADR-017.

## 2. Đã làm
| Thành phần | File / module chính | Ghi chú |
|---|---|---|
| Hợp đồng | `agent/llm/provider.py` | `ChatProvider`, `LLMError.retryable` |
| Provider | `agent/llm/openai_compat.py`, `convert.py` | API tương thích OpenAI, giữ `reasoning_content` |
| Provider giả | `agent/llm/fake.py` | Dùng cho mọi test |
| Đơn giá | `agent/llm/pricing.py` | Model chưa có giá trả `None`, không tính là miễn phí |
| Spike | `scripts/spikes/langgraph_pg_spike.py`, `scripts/spikes/deepseek_spike.py` | |

## 3. Quyết định và chỗ lệch tài liệu
Kết quả spike LangGraph ghi trong ADR-015, 016, 017 (mục "Kết quả spike").

## 4. Cách chạy và kiểm chứng
```
cd backend
uv run pytest tests/unit/llm
uv run python ../scripts/spikes/langgraph_pg_spike.py
uv run python ../scripts/spikes/deepseek_spike.py
```
- Spike LangGraph đã chạy thật trên PostgreSQL, 12 câu hỏi, không giả định nào sai.
- **Chưa kiểm chứng**: toàn bộ hành vi DeepSeek. `deepseek_spike.py` chưa chạy vì chưa có `LLM_API_KEY`; provider mới được test bằng HTTP giả.

## 5. Chưa làm, hạn chế
- Bảng giá trống cho tới khi có số liệu từ spike DeepSeek, nên ngân sách USD chưa hoạt động.

## 6. Điểm cần chú ý
- Các quy tắc bắt buộc khi dựng graph nằm trong `CLAUDE.md`, mục bất biến "Graph LangGraph".

## 7. Bước tiếp theo
Đặt `LLM_API_KEY` trong `.env`, chạy spike DeepSeek, cập nhật ADR-004, rồi dựng graph `helpdesk_agent`.
