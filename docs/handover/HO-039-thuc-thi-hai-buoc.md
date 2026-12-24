# HO-039 — Thực thi hai bước cho hệ thống tài khoản bên ngoài

> Ngày: 2026-12-24 · Nhánh: `feat/identity-keycloak` · Mốc ROADMAP: M6 · Trạng thái: **Xong phần khung, chưa nối Keycloak**

## 1. Mục tiêu và truy vết
- Giai đoạn 3a của [đặc tả tích hợp](../requirements/INTEGRATION_SRS.md): FR-EXE-01 đến FR-EXE-07, ADR-021.
- Áp dụng cho SV-01, SV-02, SV-03 và bước thực thi của SV-04. Bảng `external_operations` (migration `0005`).
- Mặc định `IDENTITY_PROVIDER=simulated`: vẫn một transaction như trước. Prompt, schema tool, graph và Rule Checker không đổi.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Interface | `core/directory.py` | `DirectoryAdapter`, ba lớp lỗi, mỗi lời gọi tối đa 5 giây |
| Khung hai bước | `services/integration/identity_operations.py` | Đọc, ghi thao tác chờ, gọi lệnh, đọc lại, ghi kết quả; worker làm tiếp |
| Phần riêng từng thao tác | `services/integration/identity_steps.py` | Lệnh cần gửi, cách nhận biết đã xong, việc ghi lại |
| Bản sao tài khoản và nhóm | `services/integration/identity_copy.py` | Chép trạng thái vừa đọc trước khi hỏi quy tắc |
| Nơi gọi | `agent/gateway.py`, `api/routers/approvals.py`, `worker.py` | Chỉ biết "tại chỗ" hay "ra ngoài", không biết tên hệ thống |

Thứ tự: đọc tài khoản (không có transaction) → khóa, chép bản sao, hỏi quy tắc, ghi `pending`, commit → gọi lệnh → đọc lại → ghi kết quả, ticket, audit, commit. SV-01: đặt mật khẩu, xóa bộ đếm, ngắt phiên, đọc lại, rồi mới gửi tới thiết bị.

## 3. Quyết định trong lúc làm
- **Giữ việc bằng thời hạn:** người ghi thao tác giữ nó 60 giây; quá hạn thì worker nhận bằng một câu UPDATE có điều kiện và tăng `attempts`. Mọi lần ghi đều so `attempts`, nên người đã bị thay không ghi được gì.
- **Làm tiếp thì hỏi lại quy tắc** (kể cả OTP còn hạn), trừ hai trường hợp đã gửi lệnh: SV-01 phải làm cho xong bằng mật khẩu mới; thay đổi đã thấy ở hệ thống ngoài thì chỉ còn việc ghi lại. Khóa bảo mật đặt giữa chừng luôn thắng.
- **Hạn mức BR-06** tính cả thao tác đang chờ, trừ chính loại đang xét, để thao tác không tự chặn mình.
- **Bị hệ thống ngoài từ chối** thì dừng ngay, không thử đủ 5 lần. Lỗi tạm thời thì chờ 30 giây, sau đó gấp đôi mỗi lần.
- Lần đọc cũ không xóa quyền được ghi sau lúc đọc.
- `granted_via=directory`: nhóm có ở hệ thống ngoài mà Core không có căn cứ cấp.

## 4. Kiểm chứng
- Backend 4245 passed, 1 skipped (symlink trên Windows); `ruff`, `pyright` sạch, `lint-imports` giữ đủ 7 hợp đồng.
- Dừng giữa chừng ở mọi lời gọi ra ngoài và mọi commit, cho bốn thao tác, cả lần đầu lẫn khi worker làm tiếp: không trùng, không thiếu, không ai mất cả hai mật khẩu.
- Có test cho: hai luồng cùng xin một thao tác, không giữ khóa nào khi gọi ra ngoài, quét mọi bảng và log tìm mật khẩu tạm.
- Thử làm sai 42 điều kiện: 41 đỏ sau khi bổ sung test. Điều kiện còn xanh là bộ lọc thời gian khi chọn việc, vì câu UPDATE nhận việc kiểm lại đúng điều kiện đó.
- Review tìm thêm ba lỗi, viết test đỏ trước rồi sửa: mở khóa xóa mất khóa bảo mật vừa đặt; lần đọc cũ xóa quyền vừa cấp; API phê duyệt trả 500 dù quyết định đã lưu.
- **Chưa kiểm:** Keycloak thật, LLM thật, giết tiến trình thật. Mọi kết quả trên là với bản giả.

## 5. Chưa làm, hạn chế
- Chưa có adapter, nên `IDENTITY_PROVIDER=keycloak` bị từ chối khi khởi động. Mở khóa từ cổng IT, tự gỡ quyền, vòng đời nhân viên, đăng nhập và đổi mật khẩu trên cổng trả lỗi rõ ràng khi tài khoản do hệ thống ngoài giữ.
- `get_my_account_status` vẫn đọc bản sao.
- Một tiến trình đứng hơn 60 giây đúng giữa lúc kiểm quyền giữ việc và lúc gửi lệnh đặt mật khẩu có thể ghi đè mật khẩu worker vừa gửi cho người dùng. Người dùng phải yêu cầu lại. Chưa có gì chặn trường hợp này.

## 6. Điểm cần chú ý cho người làm tiếp
- Thao tác mới: thêm một mục vào `STEPS` và một giá trị `ExternalOperationKind` (cần migration). Lệnh gửi đi phải vô hại khi lặp lại.
- Service nhận `external` thì gọi nó ngay sau khi khóa và trước `policy.check`, rồi trả `PendingChange` thay vì tự ghi.
- Không gọi `DirectoryAdapter` khi đang mở transaction.

## 7. Bước tiếp theo
- Giai đoạn 3b: adapter Keycloak, các thao tác còn lại, đăng nhập OIDC, đối soát.
