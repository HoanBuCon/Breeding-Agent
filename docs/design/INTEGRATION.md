# Tích hợp với hệ thống thực tế

> Phiên bản 1.1, 2026-12-23 (v1.1: hai ngoại lệ TH-08 đang chờ duyệt chi tiết, thêm Keycloak, thêm mục phải thử). Quy ước ở mục 2 và 3 **bắt buộc** với mọi việc liên quan đến tích hợp: khảo sát, thiết kế, viết code, sửa lỗi, review.
> Nguồn: TH-01 đến TH-03 theo quyết định của chủ dự án (2026-12-23); TH-04 đến TH-11 cụ thể hóa từ bất biến kiến trúc, ADR-018 và lần thử API thật, chủ dự án duyệt qua PR của tài liệu này.
> Trạng thái (2026-12-24): đã có adapter GLPI, đồng bộ hai chiều ([HO-038](../handover/HO-038-dong-bo-glpi.md)). Keycloak có adapter cho mở khóa, đặt lại mật khẩu, đổi nhóm, vòng đời nhân viên, đăng nhập cổng bằng OIDC và đối soát ([HO-042](../handover/HO-042-keycloak-oidc-doi-soat.md)).

## 1. Phạm vi
"Hệ thống ngoài" là phần mềm doanh nghiệp đã có sẵn mà Agent 67 nối vào: helpdesk hoặc ITSM (GLPI, Zammad, Jira Service Management...), kênh chat, thư mục người dùng, email. Nhà cung cấp LLM, embedding và reranker không thuộc tài liệu này (xem TECH_STACK).

## 2. Quy ước bắt buộc
| Mã | Quy ước |
|---|---|
| TH-01 | **Coi hệ thống ngoài là cố định.** Có lỗi khi tích hợp thì sửa phía Agent 67. Không sửa mã nguồn, không vá, không fork hệ thống ngoài, kể cả khi giấy phép cho phép. |
| TH-02 | **Chỉ sửa ở adapter và phần đồng bộ.** Graph, gateway, prompt, tool, Rule Checker và service nghiệp vụ không đổi theo một hệ thống cụ thể, không rẽ nhánh theo tên hệ thống. |
| TH-03 | Phía hệ thống ngoài chỉ thay đổi bằng **cấu hình** hoặc **cơ chế mở rộng chính thức** (plugin, app, webhook). Mỗi thay đổi ghi vào tài liệu cài đặt của adapter. |
| TH-04 | Chỉ đi qua **API công khai có tài liệu**. Không đọc, không ghi thẳng CSDL của hệ thống ngoài. |
| TH-05 | **Không nới quy tắc an toàn để chiều hệ thống ngoài.** Phê duyệt, OTP, phân quyền tài liệu và audit giữ nguyên. Hệ thống ngoài đòi điều trái với chúng thì bỏ tính năng đó. |
| TH-06 | Agent và tài khoản dịch vụ **không quyết phê duyệt**. Không cấp quyền duyệt cho tài khoản dịch vụ, không đưa MCP server của hãng thẳng vào bộ tool của agent vì sẽ đi vòng qua Rule Checker. |
| TH-07 | Tài khoản dịch vụ có **quyền tối thiểu**, không phải quản trị. Khóa và mật khẩu chỉ ở `.env`. Nới một lớp bảo mật của hệ thống ngoài phải được chủ dự án đồng ý trước. |
| TH-08 | CSDL của Agent 67 **giữ dữ liệu gốc** về ticket, phê duyệt, danh tính. Hệ thống ngoài nhận bản sao. |
| TH-09 | Hệ thống ngoài chậm hoặc tắt thì **agent vẫn phục vụ**. Không gọi hệ thống ngoài trong transaction nghiệp vụ. Tắt tích hợp thì hệ thống chạy y như khi chưa có. |
| TH-10 | Chỉ gửi dữ liệu cần thiết. Mặc định không gửi nội dung hội thoại, ghi chú nội bộ, lý do từ chối, OTP, mật khẩu. Dữ liệu nhận về là **đầu vào không tin cậy**. |
| TH-11 | Khả năng của hệ thống ngoài phải **kiểm bằng API thật** trước khi ghi là làm được. Chưa thử thì ghi "theo tài liệu, chưa kiểm chứng". |

**Ngoại lệ** cho bất kỳ quy ước nào: cần chủ dự án đồng ý và một ADR nêu lý do, cách nâng cấp về sau, cách quay lại. Phiên làm việc không tự quyết ngoại lệ.

**Ngoại lệ TH-08 chủ dự án đã đồng ý (2026-12-23), có phạm vi:** trạng thái xử lý, người xử lý và ưu tiên của ticket theo GLPI, suy ra từ quyết định đồng bộ hai chiều ([ADR-020](../decisions/ADR-020-glpi-noi-xu-ly-ticket.md)); mật khẩu, trạng thái khóa và thành viên nhóm theo Keycloak ([ADR-021](../decisions/ADR-021-keycloak-va-thuc-thi-hai-buoc.md)). Phê duyệt, quy tắc và audit không có ngoại lệ. Yêu cầu và kế hoạch: [INTEGRATION_SRS](../requirements/INTEGRATION_SRS.md).

## 3. Gặp lỗi thì sửa ở đâu
Xác định loại lỗi trước khi sửa.

| Loại lỗi | Xử lý | Không được làm |
|---|---|---|
| Ta gọi sai hoặc hiểu sai API | Sửa adapter, thêm test tái hiện | Bắt lỗi rồi bỏ qua |
| Hệ thống ngoài hoạt động khác mong đợi | Adapter thích nghi, ghi chú lý do cạnh đoạn code | Sửa service nghiệp vụ cho khớp |
| Thiếu quyền hoặc cấu hình | Đổi cấu hình phía ngoài, ghi vào tài liệu cài đặt | Cấp quyền quản trị cho nhanh |
| Không có khái niệm tương ứng (ví dụ trạng thái) | Ghi trong bảng ánh xạ phần bị mất | Đổi enum của ta |
| Cần thêm tính năng phía ngoài | Plugin theo cơ chế chính thức, hoặc bỏ tính năng | Sửa mã nguồn |
| Lỗi của chính hệ thống ngoài | Né trong adapter, ghi phiên bản bị lỗi, báo hãng nếu chủ dự án đồng ý | Tự vá bản đang chạy |
| Lỗ hổng bảo mật của hệ thống ngoài | Giảm rủi ro bằng quyền và cấu hình; báo riêng cho chủ dự án | Ghi chi tiết vào repo public hoặc mở issue công khai |
| Lỗi thật trong lõi Agent 67, chỉ lộ ra nhờ tích hợp | Sửa như một lỗi bình thường, có test không phụ thuộc hệ thống ngoài | Giấu trong adapter |

## 4. Ba kiểu nối
| Kiểu | Mô tả | Đánh giá |
|---|---|---|
| K1. Đẩy một chiều | Người dùng làm việc với Agent 67, ticket được đẩy sang hệ thống ngoài | **Nên làm trước.** Không đụng agent, nên kết quả đánh giá đã có vẫn đại diện |
| K2. Thêm kênh | Agent trả lời ngay trong hệ thống ngoài hoặc kênh chat | Làm sau. Người gửi mặc định là ẩn danh, OTP nhập ở trang riêng. Nếu phải đổi prompt thì đo lại |
| K3. Hệ thống ngoài giữ dữ liệu gốc | Ticket, phê duyệt nằm bên ngoài | Không làm (TH-08): mất tính chất phê duyệt chỉ thực thi một lần và ghi thao tác cùng audit trong một transaction |

## 5. Thiết kế đang dùng cho hệ thống ticket
K1 cộng chiều về, theo INTEGRATION_SRS mục 3.

- `core/integrations.py`: interface `TicketSink` (tìm theo số ticket, tạo, cập nhật, bình luận, đọc thay đổi) và dữ liệu được phép gửi ra ngoài.
- `helpdesk/integrations/<tên>.py`: adapter. Chỉ phụ thuộc `core`; `services`, `policy`, `models` không import gói này (`import-linter` kiểm).
- Bảng `ticket_sync`: mã bên ngoài, giá trị hai bên ở lần khớp gần nhất, sự kiện đã đẩy, số lần thử, lỗi gần nhất.
- Worker riêng (`helpdesk-admin run-worker`): mỗi chu kỳ đọc thay đổi về trước, đẩy sau, thử lại với thời gian chờ tăng dần. Một thời điểm chỉ một worker hoạt động.
- Chỉ `worker.py` và `cli.py` được lắp adapter cụ thể; service nhận nó qua interface.
- Số ticket của ta là khóa đối chiếu. Luôn tìm trước khi tạo.

## 6. Các bước nối một hệ thống mới
1. Đọc mục 2 và 3. Chọn kiểu nối, ghim phiên bản của hệ thống ngoài.
2. Dựng môi trường thử riêng với dữ liệu giả lập. Tải phần mềm, tạo tài khoản hoặc gửi dữ liệu ra dịch vụ ngoài phải được chủ dự án đồng ý.
3. Thử bằng script theo danh sách ở mục 7, trước khi viết adapter.
4. Viết bảng ánh xạ trường, trạng thái, ưu tiên; ghi rõ phần bị mất.
5. Viết ADR, cập nhật SRS, ERD, ARCHITECTURE §9 và phạm vi trong URD §5.
6. Viết adapter cùng bản giả cho test. Test tự động không gọi hệ thống thật.
7. Chạy thật một lượt, rồi viết bàn giao HO-xxx: phiên bản đã thử, quyền đã cấp, cấu hình đã đổi, phần chưa kiểm.

## 7. Danh sách phải thử với API thật
- [ ] Tạo rồi đọc lại: so **từng trường**. Có API nhận giá trị nhưng tự tính lại mà không báo.
- [ ] Tìm theo mã của ta ra đúng một kết quả. Thử cả tên trường sai: có API bỏ qua bộ lọc sai và trả về mọi bản ghi, nên luôn so lại mã.
- [ ] Hệ thống ngoài có chặn trùng mã không; hai tiến trình cùng tạo thì sao.
- [ ] Dừng ở giữa từng bước rồi chạy lại nhiều lần: không trùng, không thiếu.
- [ ] Tắt hệ thống ngoài khi đang đẩy, bật lại: đẩy bù đủ.
- [ ] Mọi trạng thái, gồm sửa và bình luận trên ticket đã đóng.
- [ ] Tiếng Việt có dấu, xuống dòng, thẻ HTML và script.
- [ ] Người yêu cầu và người không liên quan: không đọc được bình luận nội bộ hay ticket của người khác, thử qua **từng** đường dẫn API.
- [ ] Tài khoản dịch vụ bị từ chối khi duyệt, xóa, tạo người dùng.
- [ ] Đọc thay đổi theo thời gian: múi giờ, độ phân giải, phân trang ổn định, có nhận lại thay đổi do chính ta ghi không.
- [ ] Tài khoản dịch vụ không tác động được tài khoản đặc quyền và không tự nới quyền; có phép thử đối chứng để chắc rằng đúng lớp đó đang chặn.
- [ ] Lời gọi lỗi trả về trong thời gian ngắn, không treo.

## 8. Tình trạng từng hệ thống
| Hệ thống | Kiểu | Đã làm | Chưa làm |
|---|---|---|---|
| GLPI 12.0.3 | K1 và chiều về | Adapter, worker, `switch-desk`; chạy thật với dữ liệu giả lập (HO-038 mục 4) | Đăng nhập chung qua samlSSO; tải lớn |
| Keycloak 26.8.4 | Thực thi danh tính, đăng nhập | Adapter, ba tài khoản dịch vụ, vòng đời, `switch-identity`, đăng nhập OIDC, đối soát; chạy thật với dữ liệu giả lập (HO-040 đến HO-042) | HTTPS và chế độ chạy thật; đăng nhập chung với GLPI; tải lớn |

Hệ thống khác chưa được thử bằng API thật.
