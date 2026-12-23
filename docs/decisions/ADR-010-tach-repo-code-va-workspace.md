# ADR-010: Tách repo mã nguồn (public) và workspace đồ án (private)

## Status
Accepted (chủ dự án xác nhận 2026-12-23)

## Date
2026-12-06

## Context
Repo mã nguồn `Breeding-Agent` trên GitHub đang ở chế độ public. Đồ án còn có tài liệu không nên công khai: thông tin cá nhân phục vụ báo cáo, ghi chú khảo sát, tiến độ, đề cương. Người làm có thể cài lại Windows giữa chừng → mọi trạng thái làm việc phải nằm ngoài ổ C và có bản sao trên mạng.

## Decision
- `helpdesk-agent/` (repo public): mã nguồn + tài liệu kỹ thuật (URD, SRS, kiến trúc, ERD, ADR, kế hoạch đánh giá). **Không** chứa thông tin cá nhân, ghi chú khảo sát, khóa API.
- Thư mục cha `DoAnTotNghiep/` (repo private riêng, `helpdesk-agent/` bị gitignore): tiến độ, roadmap, research notes, thông tin báo cáo, đề cương, cấu hình Claude Code sao lưu, auto-memory.

## Consequences
- Tài liệu kỹ thuật đi cùng code → phiên làm việc trong repo luôn có đặc tả.
- Phiên làm việc trong `helpdesk-agent/` vẫn đọc được `CLAUDE.md` của thư mục cha (Claude Code nạp CLAUDE.md của các thư mục tổ tiên).
- Cần hai lần commit/push khi thay đổi cả hai phía.
