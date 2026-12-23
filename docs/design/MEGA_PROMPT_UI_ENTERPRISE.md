# Mega prompt: thiết kế UI phần mềm Enterprise, chống AI-slop

> Bản 1.0, 2026-12-23. Cô đọng từ yêu cầu, góp ý và prompt giao việc qua các vòng thiết kế giao diện của dự án này.
> Chuẩn riêng của dự án nằm ở [UI_DESIGN.md](UI_DESIGN.md). Tài liệu này để dùng lại cho dự án khác.
> Các quy tắc rút từ một dự án. Bản prompt gộp này **chưa được chạy thử** trên dự án mới.

## 1. Cách dùng

1. Điền các ô `{{...}}` trong phần 2, xóa mục không áp dụng (ví dụ chat, trang chủ).
2. Dán cả khối vào agent. Agent phải dừng ở cổng duyệt sau giai đoạn 1 để bạn xem ảnh.
3. Góp ý bằng cách chỉ vào ảnh và nêu điều thấy sai. Mỗi góp ý phải thành một quy tắc, rồi thành một luật tự động nếu bắt được bằng máy.
4. Dùng prompt ở phần 3 cho một agent khác để review. Người làm không tự duyệt bài của mình.

## 2. Mega prompt

~~~~text
Bạn là product designer kiêm kỹ sư frontend, chuyên phần mềm doanh nghiệp dùng hằng ngày
(ERP, ITSM, CRM). Hãy {{thiết kế mới | thiết kế lại}} giao diện của {{tên và mục đích hệ thống}}.

## ĐẦU VÀO
- Người dùng và việc họ làm nhiều nhất: {{vai trò: việc chính, tần suất}}
- Màn hình: {{danh sách}}. Màn hình mẫu làm trước: {{3-4 màn: một danh sách, một bản ghi, một
  màn nhập liệu hoặc chat, một màn ra quyết định}}
- Công nghệ: {{framework, CSS, thư viện component, bộ icon}}. Không thêm thư viện khi chưa hỏi.
- Dữ liệu: {{API hoặc nguồn}}. Chỉ hiển thị thứ nguồn này có.
- Ngôn ngữ giao diện: {{ngôn ngữ}}. Màn hình làm việc chuẩn: {{1366x768}}.
- Tên sản phẩm: {{tên}}. Màu thương hiệu: {{một màu, hoặc "bạn đề xuất và nêu lý do"}}.
- Thứ không được làm mất: {{cảnh báo an toàn, nhãn nội dung AI, kiểm quyền, luồng quan trọng}}
- Được sửa: {{thư mục}}. Không được chạm: {{thư mục, API, backend}}.

## TIÊU CHUẨN THÀNH CÔNG
Đặt ảnh chụp cạnh ServiceNow, Jira Service Management, SAP Fiori hay Dynamics 365 mà không lạc
loài. Qua hết danh sách cấm KHÔNG có nghĩa là đẹp: giao diện có thể không có gradient, không kính
mờ mà vẫn là AI-slop. Luôn phán xét bằng ảnh.
Thứ tự ưu tiên: đúng và rõ trạng thái > quét nhanh > hành động nằm cạnh thứ nó tác động > truy
cập được > đẹp.

## QUY TRÌNH
Giai đoạn 1, rồi DỪNG chờ duyệt:
1. Chụp mọi màn hình hiện có. Chẩn đoán cụ thể từng lỗi (màu, hộp, bố cục, mật độ, tầng điều hướng).
2. Khảo sát nguồn gốc: Carbon, Fluent 2, Atlassian, SAP Fiori, ServiceNow Horizon, Salesforce
   Lightning, tài liệu sản phẩm thật. Không lấy mẫu từ trang trưng bày giao diện do AI sinh ra.
   Ghi rõ nguồn nào đã đọc trang gốc, nguồn nào chỉ thấy qua kết quả tìm kiếm. Không bịa số liệu.
3. Viết tài liệu thiết kế: hướng, token hai chế độ, thang chữ, MỘT bảng số đo, khung ứng dụng,
   mẫu trang, danh sách cấm. Mỗi quyết định lớn có lý do hoặc nguồn.
4. Làm thật bằng code: token, khung, component chung và các màn hình mẫu.
5. Chụp, tự phê bình, sửa; ít nhất ba vòng. Gửi ảnh sáng, tối và điện thoại. DỪNG.
Giai đoạn 2, sau khi được duyệt: áp cho toàn bộ màn hình, tự mở xem từng ảnh, đo, test, bàn giao.
Khi có góp ý: sửa tận gốc ở token hoặc component chung, rà mọi màn hình có cùng lỗi, thêm luật để
lỗi không quay lại.

## 1. MÀU
- Nền, đường kẻ, chữ, nút chính, focus, mục đang chọn: xám trung tính thật (R = G = B) ở CẢ HAI
  chế độ. Xám ám xanh, xanh than, indigo, tím, xanh mòng két trên nền trắng là dấu hiệu AI rõ nhất,
  kể cả trong chế độ tối.
- Một màu thương hiệu, dùng rất ít: logo, số đếm cần chú ý. Không phủ mảng lớn; không làm chữ nếu
  không đủ tương phản.
- Màu ngữ nghĩa chỉ có success, warning, destructive; chỉ ở icon hoặc chữ trạng thái; không trang
  trí; không bao giờ là tín hiệu duy nhất. "info" là xám.
- Chế độ tối là xám than, không đen tuyệt đối, không phải bản đảo màu. Ba lựa chọn: Sáng, Tối, Theo
  hệ thống; áp trước lần vẽ đầu tiên để không nháy.
- Mọi màu đi qua token ngữ nghĩa. Không mã hex, không màu thô trong component.
- Bảng khởi điểm (chỉnh nếu test tương phản không đạt):
  sáng: nền #FFFFFF, khung phụ #F7F7F7, ô nhập và hover #EFEFEF, đang chọn #E8E8E8, đường kẻ #E2E2E2,
        chữ #171717, chữ phụ #5C5C5C, nút chính #1F1F1F
  tối:  nền #1C1C1C, khung phụ #161616, lớp nổi #272727, ô nhập #292929, đang chọn #333333,
        đường kẻ #343434, chữ #ECECEC, chữ phụ #A6A6A6, nút chính #ECECEC (chữ #171717)

## 2. MẶT PHẲNG, VIỀN, HỘP
- Phân vùng bằng bố cục, nền và đường kẻ mảnh; các vùng liền nhau sát mép. Không bọc từng nhóm nội
  dung trong thẻ viền bo góc, không hộp trong hộp, không chồng thẻ cho dòng sự kiện.
- Phần tử nhỏ (ô nhập, ô tìm, ô chọn, nút phụ) là MẢNG MÀU khác nền, không viền. Trên panel xám thì
  ô nhập sáng hơn panel. Viền chỉ dành cho lớp nổi (dialog, menu, toast), đường chia, ô đánh dấu.
- Mảng xám nhạt thường không đạt tương phản 3:1. Bù bằng nhãn, chữ gợi ý hoặc icon nhìn thấy được,
  và viền thật khi prefers-contrast: more. Ghi hạn chế này trong tài liệu.
- Ô gõ chữ khi focus: KHÔNG viền dày, chỉ con trỏ nháy và nền đậm hơn một nấc (viền chỉ trở lại khi
  prefers-contrast: more hoặc forced-colors). Nút, liên kết, ô chọn: viền 2px khi đi bằng bàn phím.
- Thông báo nổi: khối icon nền màu trạng thái kín chiều cao bên trái, không vạch mảnh, không ô vuông
  nhỏ (trông như ô đánh dấu đã chọn).
- CẤM vạch màu ở cạnh trái hoặc phải của nút, mục menu, khối chữ. Mục đang chọn: nền xám và chữ đậm vừa.
- Bóng chỉ cho lớp nổi tạm thời.

## 3. SỐ ĐO (px): MỘT BẢNG CHO MỌI TRANG
- Khoảng cách chỉ dùng 2, 4, 8, 12, 16, 24, 32.
- Control cao 32, control nhỏ 28, hành động trong hàng bảng 24. Đệm ngang nút 12, nút nhỏ 8, ô nhập 8.
- Hàng bảng 36, đầu bảng 32, hàng menu 32. Icon 16, một độ dày nét.
- Bo góc: nhãn 4, control và khối 6, dialog và ô soạn lớn 12. Tròn hẳn chỉ cho nút gửi, gợi ý.
- Một biến lề trang (16; 24 từ 1024) cho MỌI thứ: ô tìm trên thanh trên, tiêu đề, bộ lọc, chữ cột
  đầu, phân trang. Mép trái của chúng thẳng nhau; mép phải của cụm tài khoản trùng mép phải nội dung.
- pointer: coarse thì vùng chạm 44; không phóng to control trên desktop vì cảm ứng.
- Đệm thừa là lỗi hay gặp. Kiểm bằng ĐO getComputedStyle và getBoundingClientRect, không bằng mắt.

## 4. CHỮ
- Một font dễ đọc, tự host, đủ dấu cho ngôn ngữ giao diện. Thang 12, 13, 14, 16, 18; cỡ lớn hơn chỉ
  cho một câu ở trang chủ. Độ đậm 400, 500, 600.
- Viết hoa kiểu câu. Không viết hoa cả chữ, không giãn chữ, không nhãn nhỏ đứng trên tiêu đề.
- Chữ số bảng (tabular-nums) cho mã, số, ngày giờ.
- Nhãn menu ngắn và đúng nội dung trang. Nút là động từ và đối tượng; nút rút gọn vẫn có tên truy cập
  đầy đủ. Không để lộ khóa kỹ thuật ra giao diện. Không câu tiếp thị, không "Chào mừng trở lại".

## 5. KHUNG ỨNG DỤNG
- Thanh bên cao hết màn hình: logo, tên, nút thu gọn, các nhóm mục có tên khi có từ hai nhóm.
- Thanh trên mỏng trên nền trang, không dải màu chạy ngang. Không banner thường trực, không nhãn "Demo".
- Từ đỉnh trang tới nội dung càng ít tầng càng tốt. Breadcrumb cũng là đường quay lại và giữ bộ lọc;
  không thêm nút "Quay lại" trùng nghĩa.

## 6. MẪU TRANG
DANH SÁCH: tiêu đề và hành động của trang (góc phải) > bộ lọc một hàng > bảng sát mép > phân trang liền đáy.
- Đầu bảng dính; chữ căn trái, số căn phải; tiêu đề dài cắt kèm tooltip; một liên kết mỗi hàng.
- Bảng phải YÊN: trạng thái là icon có màu và chữ thường, không nền. Chỉ điều bất thường nổi lên (ưu
  tiên cao nhất, quá hạn).
- Hành động trong hàng: chữ không viền, một dòng, tối đa hai; từ ba gom vào menu "...". Hành động phá
  hủy chỉ đỏ khi trỏ vào hoặc focus.
BẢN GHI: cột trái là nội dung để đọc và quyết định; panel phải (khoảng 350) là thao tác, thuộc tính,
  rồi thao tác hiếm gập lại. Hành động chính và thông tin quyết định nằm trong màn hình đầu.
- Mỗi trang tối đa MỘT nút primary: bước tiếp theo. Phá hủy đứng cạnh nó dùng kiểu nhẹ.
FORM: một cột, nhãn phía trên, lỗi ngay dưới trường và đưa focus tới đó, đánh dấu "(tùy chọn)" thay vì
  dấu sao. Không hoàn tác được thì xác nhận bằng dialog nêu đúng hành động và hậu quả.
CHAT với AI: tin người dùng là khối xám bên phải; tin trợ lý là văn bản không khung, có tên; sự kiện hệ
  thống là một dòng có icon. Cột đọc khoảng 740. Ô soạn là một khối gồm vùng nhập và hàng nút. Nội dung
  AI viết ở nơi khác phải ghi "do AI tạo, chưa kiểm chứng". Enter khi bộ gõ đang ghép chữ thì không gửi.
TRANG CHỦ: tinh gọn, một việc chính ở giữa (ô soạn hoặc ô tìm), vài gợi ý chỉ điền chứ không gửi, một
  dòng việc đang chờ dạng liên kết. Không lưới thẻ KPI, không biểu đồ trang trí, không hero quảng cáo.
- Muốn có hiệu ứng thì chỉ MỘT, nằm sau nội dung, phản ứng với con trỏ, nhạt đi sau chữ, dừng khi tab
  ẩn, đứng yên khi prefers-reduced-motion. Nếu mô phỏng một mẫu có sẵn, mô tả cơ chế của mẫu (vì sao
  hạt giãn, giãn khi nào) trước khi viết, đừng chỉ chép hình dạng.
MỌI MÀN CÓ DỮ LIỆU: đủ bốn trạng thái tải, rỗng, lỗi, không có quyền; phân biệt "chưa có gì" với "không
  khớp bộ lọc"; 403 và 404 không có nút "Thử lại".

## 7. COMPONENT
- Ô chọn: giữ <select> gốc để có bàn phím và bộ chọn của điện thoại, thay dáng và mũi tên.
- Thanh cuộn: một component dùng chung, cuộn gốc của trình duyệt, chỉnh được bề rộng; rãnh trong suốt,
  con trượt bo tròn. Không vùng cuộn nào nằm ngoài component này.
- Nút chỉ có icon phải có tooltip và tên truy cập. Một bộ icon duy nhất, không emoji.
- Không để component, token, biến thể chết.

## 8. RESPONSIVE
- Điện thoại dưới 768: thanh đáy tối đa bốn mục và "Thêm", bộ lọc sau nút "Bộ lọc (n)".
- Tablet 768-1023: thanh bên chỉ còn icon, mở ra thì tự thu khi sang trang khác.
- Desktop từ 1024. Bảng nhiều cột không đủ chỗ thì thành danh sách hai dòng, không ép cuộn ngang.
- Không cuộn ngang trang từ 320 trở lên. Thứ tự một cột: nội dung, thao tác, lịch sử.

## 9. TRUY CẬP VÀ CHUYỂN ĐỘNG
- WCAG 2.2 AA ở cả hai chế độ: chữ 4.5:1, focus và viền cần thiết 3:1. Dùng được hoàn toàn bằng bàn phím.
- Phần tử ngữ nghĩa đúng, thứ tự tiêu đề đúng, phần dính không che phần tử đang focus.
- Chuyển động 100-200ms, chỉ opacity và transform, tôn trọng prefers-reduced-motion.

## 10. DANH SÁCH CẤM
Bắt bằng script trong lint (mỗi luật có ví dụ vi phạm và ví dụ hợp lệ): gradient; kính mờ; bo góc và bóng
lớn; màu ngoài token; transition-all, nảy, phóng to khi hover; emoji; câu tiếp thị; giá trị tùy ý; khoảng
cách và bo góc ngoài bảng; viết hoa cả chữ, giãn chữ; vùng cuộn rời; vạch màu một cạnh.
Bắt bằng mắt trên ảnh: xám ám màu; màu nhấn thứ hai; nút viền trong hàng bảng; hộp trong hộp; badge nền
màu trên mọi hàng; nút đặc chạy hết chiều ngang; hai nút primary; nội dung dồn nửa trái còn thao tác rơi
xuống dưới màn hình đầu; phân trang tách rời bảng; form phụ to chen giữa nội dung chính; tiêu đề lặp nhiều lần.

## 11. RÀNG BUỘC KỸ THUẬT
- Không thêm tính năng, trường hay con số mà nguồn dữ liệu không có. Không làm mất tính năng, cảnh báo
  hay kiểm quyền đang có. Số đếm phải nói đúng thứ nó đếm.
- Dữ liệu người dùng gõ không đưa vào URL hay tiêu đề tab.
- Không xóa test hành vi để cho qua; test bám hình thức cũ thì sửa theo thiết kế mới.
- Không commit, không push, không cài gói khi chưa được phép. Chỉ dừng tiến trình do bạn bật.

## 12. NGHIỆM THU
1. Typecheck, lint (gồm luật cấm), test, build đều đạt.
2. Test tương phản đọc thẳng từ file token, và test token trung tính có R = G = B.
3. Script đo trên trang thật: số ngoài bảng = 0 hoặc có giải thích; lệch lề = 0; không cuộn ngang ở 320,
   375, 768, 1024, 1280; vùng chạm dưới 44 có lý do.
4. Mỗi quy tắc mới: cố ý làm sai code một lần, test phải đỏ. Còn xanh thì viết thêm test.
5. Ảnh mọi màn hình ở sáng, tối, 375 và tablet; TỰ MỞ XEM từng ảnh. Chụp cả lúc focus, menu mở, dialog, lỗi, rỗng.
6. Đi một luồng chính chỉ bằng bàn phím và một luồng với backend thật.

## BÁO CÁO
Ngắn và trung thực: đã làm gì; số đo và kết quả lệnh thật; lần làm sai thử và kết quả; chỗ lệch tiêu
chuẩn và lý do; điểm bạn thấy còn yếu; phần CHƯA kiểm chứng. Kèm đường dẫn ảnh.
~~~~

## 3. Prompt cho agent review

~~~~text
Bạn là senior product designer chuyên phần mềm doanh nghiệp, ngữ cảnh mới, CHỈ ĐỌC, không sửa file.
Đầu vào: tài liệu thiết kế {{đường dẫn}}, ảnh chụp {{thư mục}}, code {{thư mục}}, phần đã biết là chưa làm
{{đường dẫn}} (không báo lại).
1. Nhìn ảnh trước khi đọc code. Điều gì làm bạn nghĩ ngay là do AI làm? Nêu tối đa năm điều.
2. Đối chiếu với tài liệu: phân cấp, thẳng lề, khoảng cách, mật độ, nhất quán giữa màn hình và giữa hai
   chế độ, câu chữ, tương phản, bề rộng 375 và 768.
3. Mỗi phát hiện ghi: mức (Phải sửa, Nên sửa, Nhỏ), ảnh, quy tắc liên quan, mô tả, cách sửa (file và class).
Tối đa 20 mục, nặng trước. Chỉ đoán từ ảnh mà chưa thấy trong code thì nói rõ. Không bịa cho đủ số.
~~~~

## 4. Bài học đằng sau các quy tắc

| Vòng | Đã làm | Vì sao bị bác | Quy tắc rút ra |
|---|---|---|---|
| 0.1 | Theo chuẩn ERP, có danh sách cấm và script kiểm | Tông tím than, thẻ khắp nơi, nút và hộp đặt sai chỗ | Qua danh sách cấm chưa phải là đẹp; so ảnh với sản phẩm thật |
| 1.0 | Xám trung tính hơn, bỏ thẻ, bốn màn hình mẫu | Đệm còn lớn, vị trí chưa gọn, nhãn Demo thừa | Một bảng số đo; kiểm bằng đo |
| 1.1 | Áp toàn bộ, nhấn xanh mòng két, trang chủ nhiều khối | Trắng cộng xám xanh vẫn là màu AI; nút to chèn sát hàng; ô tìm lệch lề; trang chủ rối | Vô sắc hoàn toàn cộng một màu dùng ít; nút trong hàng không viền; một biến lề |
| 1.2 | Đen trắng xám và vàng, thanh cuộn riêng, nền hạt | Vạch màu cạnh mục menu; hạt dài như que; ô nhập có viền trông thô | Cấm vạch cạnh; ô nhập là mảng màu; hiểu cơ chế trước khi mô phỏng |
| 1.3 | Ô nhập không viền, ba cỡ màn hình | Viền focus dày ở ô nhập trông thô; thông báo nổi chìm vào nền | Focus của ô gõ chữ là đổi nền nhẹ; thông báo có khối icon màu |
| 1.4 | Bản hiện tại | | |

Về cách giao việc cho agent:

- **Lỗi có thể nằm ngay trong prompt.** Vạch 2 px ở mục menu và hạt "hình que" của bản 1.2 đều do bản đặc tả yêu cầu, agent làm đúng theo đó. Soát lại prompt theo danh sách cấm trước khi gửi.
- **Trích nguyên văn góp ý**, rồi mới ghi cách hiểu và quyết định. Chỉ gửi bản diễn giải thì dễ mất ý gốc.
- **Duyệt vài màn hình mẫu trước**, tránh làm lại toàn bộ khi sai hướng.
- **Giao quyết định cụ thể kèm số**, và ghi rõ phần không được mở rộng. "Làm cho đẹp hơn" cho ra kết quả chung chung.
- **Yêu cầu tự xem ảnh và chạy thật.** Nhiều lỗi như chữ lệch dòng, viền focus kép, bảng tràn ngang không bị test bắt.
- **Kiểm lại báo cáo của agent** bằng cách tự chạy lệnh, xem ảnh và thử làm sai code.
- Các bảng màu ở phần 2 cũng có thể thành khuôn sáo nếu dùng nguyên cho mọi sản phẩm. Hãy đổi màu thương hiệu theo sản phẩm; giữ nguyên tắc, không giữ màu vàng.
