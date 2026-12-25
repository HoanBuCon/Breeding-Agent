---
code: CS-001
title: Quy định về mật khẩu và xác minh danh tính
kind: policy
visibility: internal
owner: NV0004
version: "1.0"
effective_date: 2026-01-01
source_note: Tài liệu giả lập do dự án soạn
---

## Mục đích và phạm vi

Quy định này áp dụng cho mọi nhân viên của công ty Endfield và mọi tài khoản công ty. Mục tiêu là bảo đảm chỉ chủ tài khoản mới đặt lại được mật khẩu hay mở khóa tài khoản của mình, đồng thời để nhân viên tự xử lý được các việc thông thường mà không phải chờ kỹ thuật viên.

## Mật khẩu tài khoản công ty

- Mật khẩu dài tối thiểu 12 ký tự, không trùng với tên đăng nhập, họ tên hoặc mật khẩu đã dùng cho dịch vụ cá nhân.
- Không dùng lại các mật khẩu gần nhất của chính tài khoản.
- Công ty không bắt đổi mật khẩu định kỳ, nhưng phải đổi ngay khi nghi ngờ lộ.
- Không ghi mật khẩu ra giấy dán ở bàn làm việc, không lưu trong tệp văn bản không mã hóa, không chia sẻ cho đồng nghiệp hay cấp trên.
- Mật khẩu tạm do hệ thống cấp chỉ dùng một lần để đăng nhập; hệ thống bắt đổi ngay lần đầu.

## Khóa tài khoản do nhập sai

Nhập sai mật khẩu 5 lần liên tiếp thì tài khoản bị khóa. Khóa này tự mở sau 15 phút. Nhân viên có thể nhờ trợ lý IT mở sớm theo quy trình xác minh dưới đây.

## Xác minh danh tính bằng mã OTP

Trợ lý IT chỉ đặt lại mật khẩu hoặc mở khóa sau khi xác minh đúng chủ tài khoản bằng mã OTP.

- Mã gồm 6 chữ số, gửi tới thiết bị nhân viên đã đăng ký với công ty. Mã hết hạn sau 5 phút.
- Mỗi mã chỉ được nhập sai tối đa 3 lần.
- Mỗi cuộc hội thoại được xin tối đa 2 mã.
- Mỗi nguồn truy cập được xin tối đa 3 mã và nhập sai tối đa 5 lần trong 24 giờ; vượt giới hạn thì nguồn đó bị chặn, tài khoản của chủ thật không bị khóa theo. Mỗi nhân viên được nhận tối đa 3 mã trong 24 giờ.
- Kết quả xác minh có hiệu lực 15 phút. Quá 15 phút, hệ thống yêu cầu xác minh lại.
- Mỗi nhân viên được tự đặt lại hoặc mở khóa thành công tối đa 3 lần trong 24 giờ. Vượt quá, trợ lý chuyển cho kỹ thuật viên IT.
- Người dùng chỉ xác minh và thao tác cho chính mình. Không ai được nhờ người khác, kể cả cấp trên, đặt lại mật khẩu hộ.
- Nếu nhân viên đã đăng nhập mà nhập sai mã từ 5 lần trở lên, việc xác minh tự phục vụ của riêng nhân viên đó bị khóa 24 giờ.

## Bảo mật mã và mật khẩu

- Mã OTP và mật khẩu tạm chỉ được gửi tới thiết bị đã đăng ký, không hiển thị trong khung chat.
- Mã OTP được nhập vào ô xác minh riêng, không gõ vào khung chat.
- IT không bao giờ hỏi mã OTP hay mật khẩu. Ai yêu cầu đều coi là lừa đảo và phải báo ngay cho IT.

## Các trường hợp phải chuyển cho người xử lý

Trợ lý không đặt lại mật khẩu hay mở khóa trong các trường hợp sau, mà tạo ticket cho kỹ thuật viên:

1. Tài khoản bị giữ với lý do an ninh. Chỉ quản trị IT mở được, trên cổng IT.
2. Tài khoản có quyền đặc biệt (quản trị).
3. Nhân viên đã vượt số lần tự đặt lại hoặc mở khóa của ngày.
4. Nhân viên không có hoặc mất thiết bị đã đăng ký, hoặc muốn đổi thiết bị.

Trường hợp thứ tư không làm qua chat. Quản trị IT xác minh thủ công: gọi lại số máy lẻ trong danh bạ nội bộ và nhờ quản lý trực tiếp xác nhận, hoặc gặp trực tiếp kèm thẻ nhân viên. Xem thêm KB-007.

## Trách nhiệm

Nhân viên giữ bí mật mật khẩu và thiết bị đã đăng ký, báo ngay khi mất thiết bị hoặc nghi lộ mật khẩu. Phòng IT vận hành hệ thống xác minh, theo dõi các ticket cảnh báo và xử lý ngoại lệ. Hệ thống ghi nhật ký mọi thao tác đặt lại, mở khóa và mọi lần bị chặn.
