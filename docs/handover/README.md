# Tài liệu bàn giao theo tính năng

Mỗi khi hoàn thành một tính năng, coding agent (hoặc người) viết một bản bàn giao theo [mẫu](_TEMPLATE.md) — xem "Định nghĩa xong" trong `CLAUDE.md` của repo. Mục đích: phiên làm việc sau (hoặc người khác) tiếp tục được mà không phải đọc lại toàn bộ lịch sử, và báo cáo đồ án có bằng chứng về những gì đã làm và đã kiểm chứng.

Quy ước:
- Tên file `HO-<số 3 chữ số>-<tên-ngắn>.md`, đánh số tăng dần, không sửa số cũ.
- Bản bàn giao là ảnh chụp tại thời điểm xong; khi tính năng được sửa lớn về sau, viết bản mới và ghi "thay thế HO-xxx" thay vì viết đè.
- Repo public: không ghi thông tin cá nhân, khóa API, nội dung khảo sát.

| Mã | Tính năng | Ngày | Mốc | Trạng thái |
|---|---|---|---|---|
| [HO-001](HO-001-nen-csdl-seed.md) | Nền CSDL, dữ liệu mẫu, lệnh quản trị | 2026-12-13 | M1 | Xong |
| [HO-002](HO-002-rule-checker-tool-gateway.md) | Rule Checker và Tool Gateway | 2026-12-13 | M1 | Xong một phần |
| [HO-003](HO-003-llm-provider-spike-graph.md) | Lớp gọi LLM và spike LangGraph, DeepSeek | 2026-12-13 | M1 | Xong |
| [HO-004](HO-004-services-agent-graph.md) | Nghiệp vụ lõi và graph hội thoại | 2026-12-14 | M2 | Xong, đã review phần nghiệp vụ và graph; phần cập nhật ở đầu HO-004 |
| [HO-005](HO-005-danh-muc-phan-mem-thiet-bi.md) | Yêu cầu phần mềm, thiết bị; phê duyệt theo loại | 2026-12-15 | M2 | Xong một phần |
| [HO-006](HO-006-harness-danh-gia.md) | Harness chạy kịch bản và chấm điểm | 2026-12-15 | M2 | Xong một phần |
| [HO-007](HO-007-api-fastapi.md) | REST API FastAPI: đăng nhập, hội thoại, SSE, ticket, phê duyệt, cổng IT, điện thoại mô phỏng | 2026-12-16 | M3 | Xong phần backend, đã review |
| [HO-008](HO-008-d2-probe.md) | Runner D2 (tiếp nhận) chế độ probe | 2026-12-16 | M2 | Xong một phần (đã chạy `dev` với LLM thật) |
| [HO-009](HO-009-d3-truy-xuat.md) | Bộ kiểm tra D3 và đánh giá mức truy xuất | 2026-12-16 | M2 | Xong một phần |
| [HO-010](HO-010-giao-dien-web.md) | Giao diện web React (cổng nhân viên, cổng IT); yêu cầu thiết kế ở `docs/design/UI_DESIGN.md` | 2026-12-17 | M3 | Xong bản đầu, đã review; chưa làm lại theo UI_DESIGN |
| [HO-011](HO-011-tu-dong-dong-va-mo-lai-ticket.md) | Tự đóng ticket sau 3 ngày làm việc, tự giải quyết khi chờ người dùng quá 5 ngày, mở lại ticket | 2026-12-17 | M3 | Xong, đã review |
| [HO-012](HO-012-nen-giao-dien-erp.md) | Nền giao diện chuẩn ERP: token sáng/tối, Inter, khung ứng dụng, badge, khối trạng thái, script kiểm luật, test tương phản, axe | 2026-12-18 | M3 | Xong một phần (bước 1-2 của UI_DESIGN §11; danh sách chưa đạt ở mục 5) |
| [HO-013](HO-013-api-cho-giao-dien.md) | API cho giao diện: trích dẫn có cấu trúc, enum, SSE trong OpenAPI, lịch sử phê duyệt, tìm kiếm và phân trang | 2026-12-18 | M3 | Xong, chưa review |
| [HO-014](HO-014-bang-va-chi-tiet-ticket.md) | Bảng danh sách (sắp xếp, chip bộ lọc, số dòng), trang chi tiết ticket (header tóm tắt, dòng thời gian, mở lại), ô tìm ở header | 2026-12-19 | M3 | Xong một phần, đã review và chạy trên trình duyệt |
| [HO-015](HO-015-chat-form-thong-bao.md) | Chat (dừng chờ, tự cuộn, lỗi theo loại), form có kiểm lỗi, hộp thoại xác nhận, toast, banner hệ thống | 2026-12-19 | M3 | Xong một phần, đã review và chạy trên trình duyệt |
| [HO-016](HO-016-makefile-dong-bo-env.md) | Makefile khởi động nhanh và đồng bộ `.env` an toàn | 2026-12-19 | Bổ sung | Xong, đã review |
| [HO-017](HO-017-prompt-v2-tiep-nhan.md) | Prompt v2, `record_intake` chặt hơn, định tuyến IT_ADMIN | 2026-12-19 | M3 | Xong một phần (chỉ đo trên `dev`) |
| [HO-018](HO-018-ly-do-tu-choi.md) | Người yêu cầu thấy lý do từ chối; agent không đọc lý do | 2026-12-19 | M3 | Xong |
| [HO-019](HO-019-hoan-thien-cong-it-va-chat.md) | Giao việc cho nhân viên IT, xác nhận khi đóng, phân trang chat, bảng hàng đợi vừa khung | 2026-12-20 | M3 | Xong |
| [HO-020](HO-020-truy-xuat-lai-va-reranker.md) | Truy xuất lai BM25 + embedding và reranker, chạy local bằng ONNX Runtime | 2026-12-20 | T5 | Xong (chỉ đo trên `dev`) |
| [HO-021](HO-021-nap-docx-pdf.md) | Nạp tài liệu Word (.docx) và PDF dạng văn bản, metadata trong `knowledge/_catalog.yaml` | 2026-12-21 | T5 | Xong (PDF thật mới thử một file in từ Edge) |
| [HO-022](HO-022-trang-audit-log.md) | Trang nhật ký kiểm toán cho quản trị IT: lọc, phân trang, xuất CSV | 2026-12-21 | T5 | Xong |
| [HO-023](HO-023-thong-ke-danh-gia.md) | Khoảng tin cậy bootstrap, paired bootstrap, McNemar chính xác; lệnh `helpdesk-eval compare` | 2026-12-21 | T5 | Xong (chưa gồm LLM-as-judge) |
| [HO-024](HO-024-doc-qa-agentic.md) | `doc_qa` agentic: tách ý, chấm chứng cứ, viết lại truy vấn, lấy trọn mục; ba chế độ cho E5 | 2026-12-22 | T5 | Xong một phần (mới kiểm với LLM giả) |
| [HO-025](HO-025-danh-gia-docqa-dau-cuoi.md) | Đánh giá D3 đầu-cuối (E5), khung LLM-judge, kiểm tay, chỉ số vi phạm D1 | 2026-12-22 | T5 | Xong một phần (đã đo `dev`, chưa chọn model judge) |
| [HO-026](HO-026-dong-goi-va-huong-dan.md) | Chạy một tiến trình (`make demo`), CSP, tách bundle, hủy ticket mới, sửa bong bóng trùng, hướng dẫn cài đặt, sử dụng và demo | 2026-12-22 | M6 | Xong một phần (chưa thử hết trên Linux) |
| [HO-027](HO-027-mo-khoa-bao-mat-huy-ticket.md) | Quản trị IT mở khóa tài khoản `security_hold`, người yêu cầu hủy ticket, yêu cầu danh mục đi theo ticket; ticket trùng, chuyển nhóm | 2026-12-22 | M6 | Xong |
| [HO-028](HO-028-luu-vet-su-co-tu-khac-phuc.md) | Agent lưu vết sự cố người dùng tự khắc phục (FR-TKT-06), prompt v4 | 2026-12-22 | M6 | Xong |
| [HO-029](HO-029-giu-ma-otp-khi-nhan-tin.md) | Mã OTP vẫn dùng được khi người dùng nhắn tin trong lúc chờ | 2026-12-22 | M6 | Xong |
| [HO-030](HO-030-loi-goc-nguoi-yeu-cau.md) | Người duyệt và IT đọc lời gốc của người yêu cầu cạnh phần AI ghi lại | 2026-12-22 | M6 | Xong |
| [HO-031](HO-031-vong-doi-nhan-vien.md) | Tiếp nhận, chuyển phòng, cho nghỉ việc (SV-09..11) và tự gỡ quyền (SV-05) trên cổng web | 2026-12-22 | M6 | Xong (chưa có tool cho agent) |
| [HO-032](HO-032-trang-trace.md) | Trang trace hội thoại cho quản trị IT (FR-AUD-03 phần P2, UR-E2) | 2026-12-22 | M6 | Xong |
| [HO-033](HO-033-xu-ly-van-de-ton.md) | Xử lý vấn đề tồn: yêu cầu danh mục, ticket trùng, quét phê duyệt, kiểm tên model, giao diện chat và Cổng IT | 2026-12-22 | M6 | Xong |
| [HO-034](HO-034-thiet-ke-lai-giao-dien.md) | Thiết kế lại giao diện web, tên "Agent 67", trang chủ gửi câu đầu sang chat | 2026-12-22 | M6 | Xong |
| [HO-035](HO-035-log-va-qua-han-sla.md) | Log có mã yêu cầu, đánh dấu ticket quá hạn SLA, hai test chặn (quy tắc, prompt và schema tool) | 2026-12-23 | M6 | Xong |
| [HO-036](HO-036-khoa-dang-nhap-va-yeu-cau-cua-phong.md) | Mở sớm khóa đăng nhập, trưởng phòng theo dõi yêu cầu quyền của phòng, số phiên bản | 2026-12-23 | M6 | Xong |
| [HO-037](HO-037-nen-tich-hop.md) | Nền tích hợp: Alembic và `upgrade-db`, chọn hệ thống bằng cấu hình, worker, `integration-check` | 2026-12-23 | M6 | Xong |
| [HO-038](HO-038-dong-bo-glpi.md) | Đồng bộ ticket hai chiều với GLPI, trả lời trên ticket, cổng IT chỉ xem, `switch-desk` | 2026-12-24 | M6 | Xong |
| [HO-039](HO-039-thuc-thi-hai-buoc.md) | Thực thi hai bước cho hệ thống tài khoản bên ngoài: thao tác chờ, worker làm tiếp, chưa nối Keycloak | 2026-12-24 | M6 | Xong phần khung |
| [HO-040](HO-040-adapter-keycloak.md) | Adapter Keycloak cho mở khóa, mật khẩu, quyền; tự gỡ quyền hai bước; `verify-keycloak-permissions` | 2026-12-24 | M6 | Xong một phần |
| [HO-041](HO-041-keycloak-vong-doi-chuyen-doi.md) | Keycloak: vòng đời nhân viên, mở khóa trên cổng IT, việc làm tay có xác nhận, `switch-identity` | 2026-12-24 | M6 | Xong một phần |
| [HO-042](HO-042-keycloak-oidc-doi-soat.md) | Keycloak: đăng nhập cổng bằng OIDC, phiên theo Keycloak, đối soát quyền (FR-IDP-08..12) | 2026-12-24 | M6 | Xong một phần |
| [HO-043](HO-043-dang-nhap-chung-glpi.md) | Đăng nhập chung GLPI bằng Keycloak qua plugin samlSSO (FR-INT-15); nghiệm thu giai đoạn 3 | 2026-12-24 | M6 | Xong |
| [HO-044](HO-044-tach-service.md) | Tách Agent 67 thành service: gói riêng, bản HTTP có mã lượt, hai CSDL, Docker Compose (FR-SVC-01..10) | 2026-12-24 | M6 | Xong |
| [HO-045](HO-045-xu-ly-van-de-ton.md) | Xử lý vấn đề tồn: địa chỉ nguồn, đổi thiết bị OTP, quyền hết hạn, trace, ngân sách hội thoại, giao diện | 2026-12-24 | M6 | Xong |
| [HO-046](HO-046-prompt-v5.md) | Prompt v5: hỏi đủ ý trước khi phân loại, độ khẩn cấp, xưng hô, tóm tắt cho người duyệt; giới hạn token mỗi lượt | 2026-12-25 | M6 | Xong |
| [HO-047](HO-047-loi-noi-sai-cua-agent.md) | Agent không nói đã ghi vào ticket khi chưa ghi (prompt v6); bộ lọc mật khẩu bớt che nhầm | 2026-12-25 | M6 | Xong |
| [HO-048](HO-048-ghi-them-vao-ticket.md) | Agent ghi thêm nguyên văn lời người dùng vào ticket (prompt v7); database dùng thử `make try`; logo mới | 2026-12-25 | M6 | Xong |
| [HO-049](HO-049-o-tim-chung.md) | Ô tìm chung: ticket, hội thoại, phê duyệt, nhân sự, trang | 2026-12-25 | M6 | Xong |
| [HO-050](HO-050-trang-demo.md) | Nút Demo: điện thoại, tài liệu nội bộ, cây phân quyền kèm kịch bản; đặt lại dữ liệu demo | 2026-12-25 | M6 | Xong |
| [HO-051](HO-051-nguoi-dang-co-quyen.md) | Chủ sở hữu tài nguyên xem ai đang có quyền | 2027-01-01 | M6 | Xong |
