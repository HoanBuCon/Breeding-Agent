# HO-015 — Chat, form, hộp thoại xác nhận, toast, banner (giao diện)

> Ngày: 2026-12-19 · Commit: nhánh `feat/ui-chat-form` · Mốc ROADMAP: giao diện · Trạng thái: **Xong một phần** (xem mục 5)

## 1. Mục tiêu và truy vết
Hoàn thành các mục UI_DESIGN §7.3 (form), §7.5 (thông báo), §7.7 (chat) và hộp thoại xác nhận cho từ chối phê duyệt. Chỉ frontend, không đổi backend.
Truy vết: FR-CHAT-01..05, FR-APR-02, UI_DESIGN §7.1, §7.3, §7.5, §7.7, §8, §9.

## 2. Đã làm
| Thành phần | File chính | Ghi chú |
|---|---|---|
| Tự cuộn có điều kiện, nút "Tin mới" | `features/chat/scroll.ts`, `ConversationView.tsx` | Hàm thuần `isNearBottom` (80 px đúng, 81 px sai) và `decideScroll`; tin của chính người gửi luôn về cuối |
| Nút "Dừng chờ", tin đang xử lý, thử lại | `features/chat/useChatTurn.ts`, `TurnStatus.tsx` | Hủy bằng `AbortController`; giao diện nói máy chủ vẫn xử lý; không hiện lỗi, không trả chữ vào ô. Sự kiện SSE `reply` hoặc nút "Tải lại tin nhắn" xóa dòng này |
| Lỗi chat theo loại | `features/chat/chatErrors.ts` | Mất mạng (Thử lại), `conversation_busy` (giữ chữ), `turn_limit_reached` (Đăng nhập hoặc Mở hội thoại mới), 429 khác (thông điệp máy chủ), `conversation_closed`, còn lại thông điệp máy chủ |
| Thử lại không gửi trùng | `useChatTurn.ts` | Tải lại tin nhắn trước; nếu số tin của người dùng đã tăng thì coi máy chủ đã nhận và không gửi lại |
| Nhãn bước, chiều cao tối thiểu, `memo` | `Bubble.tsx`, `TurnStatus.tsx` | Trước nhãn đầu tiên: "Trợ lý đang đọc yêu cầu của bạn..." |
| Gửi rỗng | `ConversationView.tsx` | Không gọi API, báo tại ô, nút chỉ vô hiệu khi đang gửi |
| Hộp thoại | `components/ui/dialog.tsx`, `components/ConfirmDialog.tsx` | `@radix-ui/react-dialog` 1.3.6; trả focus về nút đã mở bằng `onCloseAutoFocus` (Radix chỉ trả về trigger của nó); đang gửi thì không đóng, không gửi hai lần |
| Từ chối phê duyệt | `features/approvals/ApprovalPage.tsx` | Thiếu lý do: báo tại ô như cũ, không mở hộp thoại. Có lý do: hộp thoại nhắc lại lý do, xác nhận mới gọi API. Câu chữ không hứa người yêu cầu đọc được lý do. Lỗi 422 hiện tại ô sau khi hộp thoại đóng. "Phê duyệt" không xác nhận (quyết định mặc định) |
| Toast | `components/ui/toast.tsx` | Vùng `aria-live="polite"` luôn có; 6 giây; dừng khi hover/focus; tối đa 3; có hành động thì không tự đóng; vị trí trên thanh điều hướng dưới ở màn hẹp. Dùng cho đổi mật khẩu và quyết định phê duyệt; `ToastProvider` ở `App.tsx` ngoài `ErrorBoundary` nên sống qua chuyển trang |
| Form đăng nhập, đổi mật khẩu | `features/auth/*`, `components/ui/form-field.tsx` | Kiểm khi blur và khi gửi, lỗi dưới trường, focus trường lỗi đầu; luật mật khẩu lấy từ `services/auth.py` (12 đến 128 ký tự, khác mật khẩu cũ); `weak_password` và `wrong_current_password` của máy chủ hiện tại đúng trường. `FormField` dùng ở hai form |
| Banner hệ thống | `components/SystemBanner.tsx`, `App.tsx` | Mất kết nối cập nhật (có nút "Tải lại tin nhắn") và chế độ demo (từ `GET /health` `demo_mode`, API có sẵn); một banner mỗi lúc, mất kết nối ưu tiên |
| Token | `index.css` | Thêm `--overlay` (cả hai chế độ) cho nền hộp thoại |

## 3. Quyết định trong lúc làm và chỗ lệch tài liệu
- Nhãn nút là "Dừng chờ" (không phải "Dừng") vì nút chỉ ngừng chờ, không hủy lượt của agent.
- Banner được gắn qua route layout `BannerLayout` đặt giữa `Layout` và các trang (không sửa `Layout`). Banner đo chiều cao thật của mình (ở màn hẹp nó xuống dòng) và ghi vào `--banner-height`; `--page-height` và trang chat trừ biến này nên không có thanh cuộn kép.
- Toast quyết định phê duyệt xuất hiện cùng dòng trạng thái cố định trên trang (giữ dòng đó để có bản ghi còn lại sau khi toast tắt).
- Mật khẩu không được chứa tên đăng nhập: chỉ máy chủ biết, giao diện hiện thông điệp máy chủ ở trường mật khẩu mới.
- Đã sửa tối thiểu test cũ: ba test từ chối phê duyệt (thêm bước xác nhận) và thông điệp `conversation_busy`.

## 4. Cách chạy và kiểm chứng
Trong `frontend/`: `npm run typecheck` sạch; `npm run lint` (eslint và check-ui-rules) sạch; `npx vitest run`: `34 passed (34)` file, `678 passed (678)` test; `npm run build` thành công (cảnh báo bundle lớn đã biết); `npm audit`: 0 vulnerabilities.
Test mới: `scroll`, `chatErrors`, `passwordRules`, `SystemBanner`, `toast` (kèm axe), `ConfirmDialog` (kèm axe), `chat-turn`, `chat-render`, `forms`.

Phép thử làm sai (đảo điều kiện, chạy test liên quan, khôi phục):
| Thay đổi cố ý | Kết quả |
|---|---|
| `<=` thành `<` ở ngưỡng 80 px | đỏ |
| Bỏ ưu tiên tin của chính người gửi | đỏ |
| Bỏ `abort()` khi dừng chờ | đỏ (sau khi thêm kiểm tra tín hiệu bị hủy) |
| Coi hủy như lỗi mạng | đỏ |
| Thử lại không kiểm tra máy chủ đã nhận | đỏ |
| Bỏ `onReply` xóa dòng "Đã ngừng chờ" | đỏ (sau khi thêm test phản hồi không lưu tin nhắn) |
| Trả chữ về ô khi dừng chờ | đỏ |
| Sai mã `turn_limit_reached`; nút gửi vô hiệu khi rỗng; bỏ báo ô rỗng | đỏ |
| Bỏ nút "Tin mới"; bỏ cuộn khi tự gửi; bỏ banner mất kết nối | đỏ |
| Bỏ `memo` của `Bubble` | đỏ |
| Banner: demo đè mất kết nối | đỏ |
| Toast: bỏ dừng khi hover, bỏ ngoại lệ có hành động, bỏ giới hạn 3 | đỏ |
| Hộp thoại: cho đóng khi đang gửi, bỏ trả focus, bỏ khóa nút khi gửi | đỏ |
| Từ chối không qua hộp thoại; không đóng hộp thoại sau khi xong; bỏ toast | đỏ |
| Form: bỏ kiểm khi blur, bỏ focus trường lỗi đầu, bỏ gỡ lỗi khi sửa, bỏ `aria-describedby` | đỏ |
| Luật mật khẩu: chặn dưới 5 thay vì mức tối thiểu | **xanh lần đầu** (test cũ dùng 4 ký tự); đã thêm `passwordRules.test.ts` kiểm hai biên, rồi đỏ |
| Luật mật khẩu mới trùng cũ; ánh xạ `weak_password`; toast đổi mật khẩu; xóa ô khi sai mật khẩu hiện tại; bỏ `ToastProvider` | đỏ |

**Chạy thật trên trình duyệt** (2026-12-19, backend + LLM thật, 1440x900 chế độ tối và 375x812 chế độ sáng): gửi câu hỏi, "Dừng chờ" rồi câu trả lời tự hiện, tự cuộn xuống cuối, tạo yêu cầu cần duyệt, từ chối qua hộp thoại, toast, thẻ kết quả ở chat của người yêu cầu. Năm lỗi test không thấy, đã sửa:
| Lỗi | Sửa | Test |
|---|---|---|
| Tin vừa gửi hiện hai lần khi máy chủ đã lưu | `useChatTurn` bỏ bong bóng tạm khi máy chủ đã có tin | có, đã thấy đỏ |
| Bấm link hoặc nút khi ô đang focus bị mất cú bấm (lỗi hiện ra đẩy nút đi) | `checkOnBlur` bỏ qua khi focus chuyển sang link hoặc nút | có, đã thấy đỏ |
| Banner làm trang tràn đúng chiều cao của nó (37 px, 57 px ở màn hẹp) | `--banner-height` | có (`banner.test.tsx`) |
| 375 px: ô nhập chat bị ép còn khoảng 25 px | Hai nút xuống dòng dưới ô nhập | không (jsdom không có layout) |
| 375 px: trang đăng nhập tràn ngang | Lưới một cột co được, nút tài khoản mẫu xuống dòng | không (như trên) |

Độ dài mật khẩu tối thiểu đổi từ 10 lên **12** ở cả backend và frontend: CS-001, KB-023 và trợ lý đều nói 12 ký tự, còn hệ thống nhận 10.

Phần **chưa kiểm chứng**: nút "Tin mới" khi đang đọc tin cũ, lỗi từng loại của chat và banner mất kết nối mới thử bằng test; chưa thử trình đọc màn hình; chưa chạy công cụ đo tương phản (Axe chạy với `color-contrast` tắt); chưa có review độc lập ngoài tech-lead.

## 5. Chưa làm, hạn chế, nợ kỹ thuật
- Máy chủ không hủy lượt: nếu SSE mất và người dùng không bấm "Tải lại tin nhắn" thì câu trả lời chỉ hiện sau lần tải sau.
- Form cổng IT (`features/desk`) và ô ghi chú quyết định chưa dùng `FormField`; chưa có cảnh báo rời trang khi có dữ liệu chưa lưu.
- Banner chế độ demo chưa hiện ở `/phone/...` (ngoài `Layout`).
- Chat vẫn chưa phân trang lịch sử tin nhắn.

## 6. Điểm cần chú ý cho người làm tiếp
- Mã OTP không đi qua `useChatTurn`, danh sách tin nhắn, cache hay URL; `OtpBox` giữ nguyên.
- `useChatTurn` so số tin của người dùng (`baseline`) để biết máy chủ đã lưu tin nhắn chưa; đổi cách đếm sẽ làm hỏng "thử lại không gửi trùng".
- Hộp thoại mở bằng state phải tự trả focus (đã có trong `ConfirmDialog`).

## 7. Bước tiếp theo đề xuất
- Review độc lập rồi mở PR vào `develop`.
