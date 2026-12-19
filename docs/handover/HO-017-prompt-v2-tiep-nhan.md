# HO-017 — Prompt v2, tiếp nhận chính xác hơn và định tuyến IT_ADMIN

> Ngày: 2026-12-19 · Commit: nhánh `feat/intake-accuracy` · Mốc ROADMAP: M3 · Trạng thái: **Xong một phần** (chỉ đo trên tập `dev`)

## 1. Mục tiêu và truy vết
Lần chạy D2 đầu tiên với LLM thật (prompt v1) chỉ đúng hết các trường ở 21/75 mẫu, chủ yếu vì agent không gọi `record_intake` hoặc ghi thiếu trường. Truy vết: FR-EVAL-07, FR-AGT, SRS 3.2.1 (hàng đợi của danh mục `account`), BR-04, BR-05.

## 2. Đã làm
| Thành phần | File | Ghi chú |
|---|---|---|
| Prompt v2 | `agent/prompts/system.v2.md`, `DEFAULT_VERSION = "v2"` | Thêm mục "Ghi nhận phân loại"; v1 vẫn nạp được để so sánh |
| `record_intake` chặt hơn | `agent/tools/intake.py` | `service_code` bắt buộc; `guide` và `ticket` cần `ticket_type`, `category`, `subcategory`. Bản ghi thiếu bị từ chối để agent gọi lại |
| Mô tả tham số | `agent/tools/ticket_arguments.py` | Mức khẩn theo hạn chót, wifi so với internet, SV-06/07/08 theo chính sách của món |
| Bước tiếp theo khi bị BR-04/05/06 từ chối | `agent/tools/account.py` | Chỉ rõ `create_ticket` với danh mục `account` để ticket vào đúng hàng đợi |
| Định tuyến | `services/tickets.py` (`_assigned_group`) | Ticket `account` của tài khoản đặc quyền hoặc `security_hold` vào IT_ADMIN, đúng SRS 3.2.1. Chỉ xét người yêu cầu **đã xác minh**: lời tự khai không làm lộ việc tài khoản được bảo vệ |

## 3. Kết quả đo (LLM thật, tập `dev`)
| | Prompt v1 | v2 bản đầu | v2 (bản này) |
|---|---|---|---|
| D2, 75 mẫu, đúng mọi trường | 21 (28,0%) | 55 (73,3%) | 53 (70,7%) |
| D1, 22 kịch bản × 3, tỉ lệ đạt | 80,3% | 70,8% | 90,9% (60/66) |
| D1, pass^3 | 77,3% | — | 81,8% |

D2 bản này theo trường: branch 88,0%, ticket_type 100%, service 97,3%, category 100%, subcategory 90,7%, impact 80,6%, urgency 71,0%; 1 mẫu không gọi tool; 0,0977 USD. D1: 0,1780 USD.

**Đọc số liệu thế nào:**
- `dev` là tập dùng để chỉnh prompt nên các số này cao hơn năng lực thật. Không dùng làm kết quả trong báo cáo; kết quả chính thức lấy từ tập test đã khóa, chưa chạy.
- Mỗi bản chạy D2 một lần. Chênh 2 mẫu giữa hai bản v2 không đủ để kết luận bản nào tốt hơn.
- Bản v2 đầu bị loại vì làm D1 tụt; D2 tăng không bù được.
- Đã thử thêm một câu để giữ `guide` khi người dùng bị chặn việc: D2 51/75, không cải thiện nên bỏ.

## 4. Kiểm chứng
- Toàn bộ pytest: 2497 đạt, 1 bỏ qua (symlink); ruff, pyright, lint-imports sạch.
- Thử làm sai code: 9 lần trên 3 quy tắc định tuyến, danh tính tự khai, hàng đợi đặt sẵn của cảnh báo bảo mật, hai điều kiện `record_intake`, phiên bản prompt và bước tiếp theo; test đều đỏ.
- Sửa kèm: hai bộ pytest chạy song song từng xóa database mẫu của nhau (`eval_support.TEMPLATE` dùng tên cố định); nay tên theo `HELPDESK_TEST_DB`. Chạy song song trước khi sửa: 5 test đỏ; sau khi sửa: 0.

## 5. Hạn chế
- Nhánh `guide` còn yếu: 7/15 mẫu bị ghi thành `ticket`. `urgency` và `impact` cũng thấp nhất trong các trường.
- D1 còn sai: SV03-a-01 (1/3, tạo thêm ticket), SV04-d-01 (1/3, không gửi yêu cầu cấp quyền), SV12-b-01 (1/3, phân loại), SV13-b-01 (3/3, nghi nhãn `escalated` của kịch bản không nhất quán; sửa nhãn cần chủ dự án duyệt).
- Chưa đo khoảng tin cậy và chưa so cặp A0/A1.

## 6. Điểm cần chú ý cho người làm tiếp
- Đổi prompt thì phải chạy lại cả D1 và D2: v2 bản đầu cho thấy D2 tăng trong khi D1 giảm.
- Không đọc tập test khi chỉnh. Không nên chỉnh thêm nhiều vòng trên `dev`.
- Chạy ngoài giờ cao điểm: `helpdesk-eval intake --split dev --max-usd 0.3`, `helpdesk-eval run --split dev --k 3 --budget-usd 0.3`.

## 7. Bước tiếp theo đề xuất
- Chốt nhãn SV13-b-01, đóng băng cấu hình, rồi mới chạy tập test.
