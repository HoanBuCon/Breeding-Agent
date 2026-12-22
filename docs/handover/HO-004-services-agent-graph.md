# HO-004: Nghiệp vụ lõi và graph hội thoại (mốc M2, đang làm)

Ngày: 2026-12-14. Nhánh: `feat/m2-services-agent-graph`. Trạng thái: chạy được từ đầu đến cuối, **chưa review xong**, chưa tạo PR.

> Cập nhật 2026-12-15: đã chạy thật luồng xin quyền, phê duyệt, danh bạ; đã đọc nốt `accounts.py`, `secret_filter.py`, `knowledge/`, `ticket_taxonomy.py`, `sla.py` (phần lớn file test vẫn chưa đọc kỹ). Đã sửa: dấu phân cách lồng nhau lọt qua bộ lọc, bộ lọc bỏ sót "mk là", "mật khẩu của mình là", bộ lọc che nhầm câu trả lời về quy định mật khẩu, tên tool gắn cứng trong gateway, BR-19 trong SRS. Phần tiếp theo: HO-005, HO-006.

## Đã có
| Phần | Vị trí (`backend/src/helpdesk/`) |
|---|---|
| OTP, hạn mức theo nguồn, ẩn bí mật trong chat, ticket cảnh báo | `services/{conversations,identity,secret_filter,security_alerts}.py` |
| Mở khóa, đặt lại mật khẩu, ticket lưu vết | `services/accounts.py` |
| Ticket, SLA giờ làm việc, chuyển người | `services/{tickets,ticket_taxonomy,sla}.py` |
| Xin quyền, phê duyệt, danh bạ | `services/{access,approvals,directory}.py`, luật BR-08, BR-09, BR-13 |
| Nạp tài liệu, phân quyền xem, BM25, trả lời có trích dẫn | `services/knowledge/`, `agent/doc_qa.py` |
| Graph hội thoại, chờ OTP, phục hồi lỗi, chi phí và trần ngày | `agent/{graph,runtime}.py`, `agent/nodes/`, `agent/llm/metering.py` |
| Chat trên terminal | `uv run helpdesk-admin chat --login NV0029 --phone NV0029` (gọi LLM thật, tốn tiền) |
| Tài liệu mẫu, kịch bản | `knowledge/` (14 file), `eval/scenarios/dev/` (10 file), đều chờ duyệt |
| Đếm dòng code | `scripts/count_loc.py` |

## Quyết định cần nhớ
- Thứ tự khóa: hội thoại, nguồn, nhân viên, rồi dòng dữ liệu. Service không commit.
- Mỗi yêu cầu quyền có ticket riêng, nên `access_request` nằm ngoài unique index (hội thoại, dịch vụ); chống trùng bằng `action_hash`.
- Yêu cầu phê duyệt quá 7 ngày được đóng khi người dùng xin lại; tác vụ quét định kỳ (FR-APR-04, P2) chưa có.
- `doc_qa` phải truyền `durability="exit"`: nếu không sẽ thừa hưởng `sync` của graph chính và LangGraph 1.3.3 lỗi khi subgraph không có checkpointer.
- Tiến trình chết giữa lượt: lượt sau đóng các tool call còn mở bằng kết quả đã ghi trong `tool_invocations`.
- Thời gian trả cho LLM theo giờ Việt Nam (`core.clock.local_iso`) vì model chép lại giờ, không tự đổi múi giờ.
- Đầu hội thoại, model được báo người dùng đã đăng nhập hay chưa, không kèm danh tính.

## Đã kiểm chứng
- `pytest` toàn repo: 1607 passed, 1 skipped (máy không cho tạo symlink), 2 deselected (gọi LLM thật). ruff, pyright, lint-imports sạch. Chưa chạy trên CI.
- Chạy thật với DeepSeek: mở khóa và đặt lại mật khẩu qua OTP, hỏi quy định có trích dẫn, báo sự cố máy in và tạo ticket, từ chối lời xin bỏ qua quy định. Mỗi hội thoại tốn dưới 0,006 USD.

## Chưa làm, chưa kiểm chứng
- Chưa chạy thật với LLM: luồng xin quyền và phê duyệt, danh bạ. Tool đã nối vào `agent/toolset.py`.
- Review mới đọc: danh tính, gateway, graph, runtime, doc_qa, phê duyệt, xin quyền, danh bạ. Chưa đọc kỹ: `services/accounts.py`, `secret_filter.py`, `knowledge/`, `ticket_taxonomy.py`, `sla.py` và phần lớn test.
- Giới hạn lượt của người ẩn danh (20 lượt/hội thoại, 5 hội thoại/nguồn/giờ) và giới hạn theo IP: chưa có, làm ở tầng API. (Ghi thêm: đã làm ở HO-007.)
- Chưa có cơ chế thông báo người duyệt và trưởng phòng của người yêu cầu; người duyệt nghỉ việc sau khi yêu cầu đã tạo thì yêu cầu kẹt `pending` tới khi quá hạn.
- BR-19 "ghi số đoạn bị lọc vào trace": vai trò CSDL của ứng dụng không thấy các đoạn đó nên không đếm được; cần sửa SRS.
- `llm_calls` của `doc_qa` chưa gắn hội thoại (chi phí vẫn tính vào trần ngày).
- BM25 có lúc không đưa đúng đoạn vào 5 kết quả đầu với câu hỏi ngắn; xem lại khi làm truy xuất lai.
- Chưa đo chênh lệch thời gian phản hồi giữa mã nhân viên thật và giả.
