# HO-003 — Lớp gọi LLM và spike LangGraph

> Ngày: 2026-12-13 · Commit: `834ffe0` · Mốc ROADMAP: M1 · Trạng thái: **Xong** (bảng giá chưa nối vào ngân sách)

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
- Spike DeepSeek đã chạy thật: 8 phép thử đạt, kết quả trong ADR-004.
- `uv run pytest -m llm`: 2 passed, gọi API thật bằng provider của dự án với tool thật và tiếng Việt (tốn tiền, mặc định không chạy).
- **Chưa kiểm chứng**: streaming, prompt dài, hội thoại nhiều lượt.

## 5. Chưa làm, hạn chế
- Đơn giá đã có trong ADR-004 nhưng chưa nạp vào cấu hình, nên trần `LLM_DAILY_BUDGET_USD` **chưa có tác dụng**. Làm cùng phần ghi `llm_calls` ở T2.

## 6. Điểm cần chú ý
- Các quy tắc bắt buộc khi dựng graph nằm trong `CLAUDE.md`, mục bất biến "Graph LangGraph".

## 7. Bước tiếp theo
Nạp bảng giá, ghi `llm_calls`, chặn theo ngân sách ngày; dựng graph `helpdesk_agent`.
