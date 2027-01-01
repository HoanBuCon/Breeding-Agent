# Hướng dẫn sử dụng

Ứng dụng là hệ thống helpdesk IT mô phỏng. Mọi nhân viên, tài khoản và dữ liệu đều là giả. Cài đặt: [INSTALL.md](INSTALL.md). Kịch bản trình diễn: [DEMO.md](DEMO.md).

## 1. Vai trò

| Vai trò | Làm được gì |
|---|---|
| Chưa đăng nhập | Trò chuyện: hỏi tài liệu công khai, đặt lại mật khẩu hoặc mở khóa bằng mã OTP |
| Nhân viên (`employee`, `hr`, `executive`) | Trò chuyện, xem, hủy và mở lại ticket của mình, đổi mật khẩu, trang **Phê duyệt** (yêu cầu được giao cho mình) |
| Người duyệt (ví dụ trưởng phòng `dept_head`) | Quyết định yêu cầu ở trang **Phê duyệt** |
| Kỹ thuật viên (`it_agent`) | Thêm **Hàng đợi** |
| Quản trị IT (`it_admin`) | Thêm **Nhật ký kiểm toán**, **Trace hội thoại** và **Tài khoản bị khóa**; đổi được người xử lý ticket của đồng nghiệp |

Ai duyệt yêu cầu nào do quy tắc BR-08 quyết định, không chỉ do vai trò.

## 2. Đăng nhập và tài khoản demo

Khi `DEMO_MODE=true`, trang đăng nhập liệt kê các nhân vật mẫu kèm mô tả, nút **Dùng tài khoản này** (đăng nhập ngay) và liên kết **Điện thoại mô phỏng**. Xem tên đăng nhập và mật khẩu chung của dữ liệu mẫu:

```
make demo-accounts
```

Muốn có sẵn ticket và phê duyệt để thử, chạy `make try` (database riêng, xem [INSTALL](INSTALL.md) mục 2). Ở dữ liệu ban đầu: NV0010 và NV0015 mỗi người có một yêu cầu chờ duyệt; NV0005 và NV0006 thấy hàng đợi, có một ticket quá hạn; NV0025 có ticket mở lại được; NV0030 có ticket đang chờ mình trả lời.

Một số nhân vật hay dùng:

| Mã | Tên đăng nhập | Vai trò | Dùng cho |
|---|---|---|---|
| NV0029 | chaulb | employee | Đặt lại mật khẩu bằng OTP |
| NV0012 | hanhdt | employee | Báo sự cố |
| NV0031 | phuocnh | employee | Xin quyền cần phê duyệt |
| NV0010 | nganltk | dept_head | Duyệt yêu cầu của phòng Kế toán |
| NV0005 | haint | it_agent | Hàng đợi |
| NV0004 | tuandv | it_admin | Hàng đợi và nhật ký |
| NV0007 | anhntl | hr | Tiếp nhận, chuyển phòng, cho nghỉ việc |

## 3. Trang chủ và trò chuyện

Ứng dụng (tên trên màn hình: **Agent 67**) mở ở **Trang chủ**; bấm tên ở góc trên bên trái để quay về. Ở đó có ô **Mô tả vấn đề hoặc yêu cầu**: bấm nút mũi tên **Gửi cho trợ lý** (hoặc Enter) để mở hội thoại mới và gửi ngay. Các gợi ý bên dưới chỉ điền sẵn câu vào ô, chưa gửi. Đã đăng nhập thì dưới các gợi ý có một dòng việc của bạn (yêu cầu chờ bạn duyệt, ticket đang mở và, với IT, số ticket chờ IT xử lý); bấm vào để mở danh sách tương ứng.

Cũng có thể vào **Chat**, bấm **Bắt đầu hội thoại** hoặc **Hội thoại mới**, mô tả vấn đề bằng tiếng Việt. Nút **Gặp kỹ thuật viên** hỏi lại một lần rồi tạo ticket chuyển người, không cần trợ lý trả lời. Khi bạn làm theo hướng dẫn và xác nhận đã hết lỗi, trợ lý ghi một ticket ở trạng thái **Đã giải quyết** để lưu vết; lỗi bị lại thì mở lại ticket đó hoặc nhắn tiếp. Người chưa đăng nhập bị giới hạn số lượt, số hội thoại và số ticket theo giờ.

Trong danh sách hội thoại, bấm nút ⋯ (hoặc tên hội thoại ở đầu khung chat) để **Ghim** hoặc **Đặt lại tên**. Chế độ sáng, tối và **Hiệu ứng hạt** nằm trong mục **Giao diện** của menu ở tên của bạn, cuối thanh bên; trên điện thoại là nút hình mặt trời ở thanh trên.

**Tìm kiếm:** bấm nút kính lúp ở đầu thanh bên (hoặc Ctrl+K) rồi gõ từ hai ký tự, không cần dấu. Kết quả gồm ticket, hội thoại của bạn (theo tên và lời bạn đã nhắn), phê duyệt và nhân sự nếu bạn phụ trách, và các trang. Dùng mũi tên và Enter để mở. Câu trả lời của Agent 67 không nằm trong phạm vi tìm.

## 4. Mã OTP và điện thoại mô phỏng

Khi cần xác minh, khung chat hiện ô **Nhập mã xác minh (OTP)**. Bấm **Mở điện thoại** dưới ô chat để mở điện thoại mô phỏng của người đang được xác minh, đọc mã rồi nhập vào ô đó và bấm **Xác minh**. Bạn vẫn nhắn tin được trong lúc chờ: mã còn dùng được trong 5 phút. Không gõ mã hay mật khẩu vào khung chat. Mật khẩu tạm cũng được gửi tới điện thoại này; đăng nhập bằng mật khẩu tạm thì phải đổi ngay (tối thiểu 12 ký tự).

**Nút Demo** (chân thanh bên, hoặc thanh trên của trang đăng nhập; chỉ có ở chế độ demo) mở ba trang: **Danh sách điện thoại** của mọi nhân sự, **Tài liệu nội bộ**, và **Cây phân quyền** gồm quyền, mô tả và kịch bản nên thử của từng người.

## 5. Ticket

Xem trạng thái, hạn và lịch sử. Lý do từ chối phê duyệt hiện ở trang ticket. Ticket đã giải quyết được mở lại trong 3 ngày làm việc, sau đó tự đóng.

**Trả lời IT:** khi ticket còn mở, viết ở ô **Trả lời** trên trang ticket. Nếu IT đang chờ bạn, ticket tự quay lại cho IT. Không ghi mật khẩu hay mã OTP. Agent 67 không đọc phần trao đổi này.

Trong khung chat, bạn cũng có thể nói thêm thông tin về ticket vừa tạo (số phòng, giờ rảnh...) để trợ lý ghi nguyên văn vào ticket. Chưa đăng nhập thì chỉ làm được với ticket tạo trong chính hội thoại đó.

**Hủy ticket:** khi ticket còn ở trạng thái Mới, Đã phân loại hoặc Chờ phê duyệt, mở ticket, bấm **Hủy ticket** và xác nhận. Yêu cầu phê duyệt đang chờ và yêu cầu phần mềm, thiết bị đi kèm cũng bị hủy. Không hoàn tác được. Khi IT đã nhận xử lý thì không còn nút này; hãy nhắn trong khung chat.

## 6. Phê duyệt

Người duyệt vào **Phê duyệt**, mở yêu cầu, rồi **Phê duyệt yêu cầu** hoặc **Từ chối yêu cầu** (từ chối phải nêu lý do). Mục **Lời người yêu cầu trong hội thoại** là tin nhắn gốc; phần lý do và mô tả do Agent 67 ghi lại.

Tin nhắn dẫn tới một ticket hoặc yêu cầu phê duyệt được hiện cho IT và cho người duyệt yêu cầu đó.

Trưởng phòng có thêm tab **Của phòng tôi**: yêu cầu quyền của nhân viên trong phòng do người khác duyệt, chỉ để nắm thông tin. Trang chủ báo số yêu cầu đang chờ.

Người sở hữu tài nguyên có thêm tab **Người đang có quyền**: ai đang có quyền vào tài nguyên của mình, cấp từ đâu, ngày cấp và hạn; lọc theo từng tài nguyên. Trang này chỉ để xem, cần gỡ quyền của ai thì báo bộ phận IT.

## 7. Hàng đợi (nhân viên IT)

- **Hàng đợi:** lọc theo trạng thái, ưu tiên, nhóm, "Của tôi"; tìm theo mã hoặc tiêu đề bằng ô tìm kiếm (mục đầu tiên là **Lọc hàng đợi**). Bấm mã hoặc bấm đúp vào hàng để mở.
- **Mô tả** giữ nguyên như lúc tạo ticket. Người yêu cầu nói thêm thì ngay bên dưới hiện lời mới nhất và tóm tắt hiện trạng do Agent 67 viết (chưa kiểm chứng). Bấm **Đọc lời người yêu cầu** để xem nguyên văn mọi tin dẫn tới ticket và mọi lần bổ sung.
- **Ticket mới:** xác nhận hoặc sửa ưu tiên ở mục **Phân loại và xác nhận ưu tiên**. Không còn cần thì dùng **Hủy ticket** (lý do tùy chọn, có hộp xác nhận, không mở lại được).
- **Ticket trùng:** ở mục **Đánh dấu trùng**, nhập số ticket gốc (ticket còn mở và bản thân không phải ticket trùng) rồi xác nhận. Ticket này chuyển sang Đã hủy, yêu cầu phần mềm, thiết bị đi kèm cũng bị hủy; không mở lại được. Trang ticket gốc liệt kê các ticket trùng. Người yêu cầu được biết ticket trùng, và chỉ thấy số ticket gốc khi ticket đó cũng của họ.
- **Chuyển nhóm xử lý:** chọn nhóm mới (L1, L2, Quản trị IT) và ghi lý do. Sau khi chuyển, ticket chưa có người nhận. Ticket đồng nghiệp đang giữ thì chỉ quản trị IT chuyển được.
- **Xử lý:** **Nhận ticket**, hoặc giao cho người khác; **Bắt đầu xử lý**; chọn trạng thái mới rồi **Cập nhật**. Đóng và hủy phải xác nhận.
- **Ghi chú nội bộ:** người yêu cầu không thấy.
- Ticket đang chờ phê duyệt chỉ đổi qua kết quả phê duyệt.
- Khi công ty dùng GLPI làm nơi xử lý ticket, trang này chỉ để xem, có liên kết mở ticket bên GLPI. Phê duyệt và tài khoản vẫn làm ở đây. Quản trị IT theo dõi việc chép ticket ở trang **Đồng bộ**.

## 8. Nhật ký kiểm toán

Chỉ `it_admin`. Lọc theo thời gian, hành động và kết quả; **Thêm bộ lọc** mở loại tác nhân, mã tác nhân, kênh, mã quy tắc, ticket, hội thoại; **Tải CSV** xuất theo bộ lọc hiện tại, có giới hạn số dòng. Nhật ký chỉ ghi thêm. Ở phần chi tiết của một dòng, mã hội thoại dẫn sang trang trace.

**Trace hội thoại** (chỉ `it_admin`): danh sách hội thoại, mới nhất trước, lọc theo mã ticket, mã nhân viên, mã hội thoại hoặc chỉ hội thoại có lời gọi bị chặn (mở thẳng được bằng `/desk/trace?ticket=INC-000001`). Trang của một hội thoại hiện theo từng lượt: tin nhắn, lời gọi công cụ (được phép hay bị chặn, theo quy tắc nào), lời gọi LLM và chi phí, sự kiện hệ thống, ticket phát sinh. Nội dung thuộc tài liệu bạn không có quyền đọc bị ẩn, kể cả câu trả lời của trợ lý sau lần tra cứu đó.

## 9. Tài khoản bị khóa

Chỉ `it_admin`. Trang **Tài khoản bị khóa** liệt kê hai loại, phân biệt ở cột **Lý do khóa**.

**Khóa vì bảo mật** (`security_hold`): Agent 67 không mở được. Xác minh đúng người trước (gặp trực tiếp, gọi số đã đăng ký...), bấm **Mở khóa**, ghi **Cách đã xác minh danh tính** (bắt buộc) rồi xác nhận. Ô **Đặt lại mật khẩu** bật sẵn: mật khẩu cũ hết hiệu lực, mật khẩu tạm gửi tới thiết bị đã đăng ký. Bỏ chọn thì người dùng đăng nhập bằng mật khẩu hiện tại (ai biết mật khẩu này cũng đăng nhập được trước họ). Người chưa đăng ký thiết bị chỉ mở khóa được, không đặt lại được. Cả hai cách đều buộc đổi mật khẩu ở lần đăng nhập kế tiếp và đóng các phiên đăng nhập cũ. Nội dung đã ghi nằm trong nhật ký kiểm toán, không ghi mật khẩu hay mã OTP vào đó.

**Khóa do nhập sai mật khẩu:** tự mở vào giờ ghi trong bảng. Mở sớm cũng theo các bước trên, nhưng ô **Đặt lại mật khẩu** không bật sẵn; không chọn thì người dùng giữ mật khẩu và các phiên đang có.

## 10. Nhân sự

Mục **Nhân sự** trên thanh điều hướng chỉ hiện với phòng Nhân sự (`hr`) và trưởng phòng có nhân viên thao tác được (trưởng phòng IT không có, vì nhân viên IT do quản trị IT xử lý). HR tiếp nhận, chuyển phòng, cho nghỉ việc; trưởng phòng chỉ cho nhân viên phòng mình nghỉ. Mỗi thao tác có hộp xác nhận và tạo một ticket đã giải quyết để lưu vết.

- **Tiếp nhận** (hồ sơ chưa vào làm): kích hoạt tài khoản, thêm nhóm mặc định, gửi mật khẩu tạm tới thiết bị đã đăng ký. Hồ sơ chưa có thiết bị thì hộp thoại hỏi **Số điện thoại nhận mật khẩu tạm** (di động Việt Nam, ví dụ 0912 345 678) và đăng ký số đó. Hồ sơ đã có thiết bị thì không đổi được số ở đây. Ở chế độ demo, sau khi tiếp nhận, trang đăng nhập có liên kết **Điện thoại mô phỏng** của người mới.
- **Chuyển phòng**: gỡ quyền thuộc phòng cũ, thêm nhóm mặc định của phòng mới; quyền toàn công ty được giữ.
- **Cho nghỉ việc**: vô hiệu hóa tài khoản, gỡ mọi quyền, ngừng thiết bị đã đăng ký, đóng phiên đăng nhập. Không hoàn tác được trên cổng. Người còn là trưởng phòng, chủ sở hữu tài nguyên hoặc người duyệt một món trong danh mục phải bàn giao trước. Yêu cầu phê duyệt của người đã nghỉ được duyệt sau đó sẽ không được thực thi.

## 11. Quyền của tôi

Mở menu tài khoản ở góc trên, chọn **Quyền của tôi** để xem nhóm và tài nguyên đang có. **Gỡ quyền** bỏ quyền của chính bạn với một tài nguyên (có xác nhận, tạo ticket); cần lại thì xin lại trong khung chat. Nhóm mặc định của phòng và toàn công ty không gỡ được.

## 12. Giao diện

Nút ở góc trên đổi Sáng, Tối hoặc Theo hệ thống. Trên màn hình hẹp, thanh điều hướng nằm ở cuối trang, các mục không đủ chỗ nằm trong **Thêm**, và bộ lọc của danh sách nằm sau nút **Bộ lọc**.
