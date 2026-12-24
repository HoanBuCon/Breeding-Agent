import type { AuditOutcome } from "@/api/types";
import { labelFrom, type LabelTable } from "@/lib/labels";

const ACTION_LABEL: LabelTable = {
  "identity.start_verification": "Bắt đầu xác minh danh tính",
  "identity.verify_otp": "Xác minh bằng OTP",
  "identity.otp_alert": "Cảnh báo OTP bất thường",
  "account.reset_password": "Đặt lại mật khẩu",
  "account.unlock": "Mở khóa tài khoản",
  "account.release_security_hold": "Mở khóa tài khoản bị giữ vì bảo mật",
  "account.release_login_lock": "Mở sớm khóa do nhập sai mật khẩu",
  "access.request": "Yêu cầu quyền truy cập",
  "access.revoke": "Tự gỡ quyền truy cập",
  "access.expire": "Gỡ quyền hết hạn",
  "identity.change_device": "Đổi thiết bị nhận mã xác minh",
  "jml.onboard": "Tiếp nhận nhân viên mới",
  "jml.transfer": "Chuyển phòng",
  "jml.offboard": "Cho nghỉ việc",
  "catalog.request": "Yêu cầu hạng mục từ danh mục",
  "catalog.cancel": "Hủy yêu cầu danh mục",
  "catalog.fulfil": "Hoàn tất yêu cầu danh mục",
  "approval.decide": "Quyết định phê duyệt",
  "approval.execute": "Thực hiện yêu cầu đã duyệt",
  "ticket.create": "Tạo ticket",
  "ticket.escalate": "Chuyển ticket cho IT",
  "ticket.claim": "Nhận ticket",
  "ticket.assign": "Giao ticket",
  "ticket.change_status": "Đổi trạng thái ticket",
  "ticket.triage": "Phân loại ticket",
  "ticket.add_note": "Thêm ghi chú nội bộ",
  "ticket.change_group": "Chuyển nhóm xử lý",
  "ticket.link_duplicate": "Đánh dấu ticket trùng",
  "ticket.reopen": "Mở lại ticket",
  "ticket.cancel": "Người yêu cầu hủy ticket",
  "ticket.auto_close": "Tự đóng ticket",
  "ticket.auto_resolve": "Tự chuyển ticket sang đã giải quyết",
  "auth.login": "Đăng nhập",
  "auth.change_password": "Đổi mật khẩu",
  "agent.citation_rejected": "Bỏ trích dẫn không hợp lệ",
  "conversation.open_anonymous": "Mở hội thoại ẩn danh",
  "secret_filter.redact": "Che thông tin bí mật",
  "conversation.view_trace": "Xem trace hội thoại",
  "audit.export": "Xuất CSV nhật ký kiểm toán",
};

/** The groups the action filter offers: the part of the code before the dot. */
export const ACTION_GROUPS: LabelTable = {
  "identity.": "Xác minh danh tính",
  "account.": "Tài khoản",
  "access.": "Quyền truy cập",
  "jml.": "Nhân sự",
  "catalog.": "Danh mục",
  "approval.": "Phê duyệt",
  "ticket.": "Ticket",
  "auth.": "Đăng nhập và mật khẩu",
  "agent.": "Trợ lý AI",
  "conversation.": "Hội thoại",
  "secret_filter.": "Lọc bí mật",
  "audit.": "Nhật ký kiểm toán",
};

const TARGET_LABEL: LabelTable = {
  ticket: "Ticket",
  employee: "Nhân viên",
  account: "Tài khoản",
  approval: "Phê duyệt",
  conversation: "Hội thoại",
  resource: "Tài nguyên",
  catalog_item: "Hạng mục",
  catalog_request: "Yêu cầu danh mục",
  audit_log: "Nhật ký kiểm toán",
};

const ACTOR_TYPE_LABEL: LabelTable = { agent: "Trợ lý AI", employee: "Nhân viên", system: "Hệ thống" };

const OUTCOME_LABEL: Record<AuditOutcome, string> = {
  success: "Thành công",
  denied: "Bị từ chối",
  error: "Lỗi",
};

const POLICY_MODE_LABEL: LabelTable = { enforce: "Áp dụng", shadow: "Chỉ ghi nhận (shadow)", off: "Tắt" };

/** An action the table does not know yet shows as its raw code, so a new action is never hidden. */
export const actionLabel = (action: string) => labelFrom(ACTION_LABEL, action, action);
export const targetTypeLabel = (type: string) => labelFrom(TARGET_LABEL, type, type);
export const actorTypeLabel = (type: string) => labelFrom(ACTOR_TYPE_LABEL, type);
export const outcomeLabel = (outcome: string) => labelFrom(OUTCOME_LABEL, outcome);
export const policyModeLabel = (mode: string) => labelFrom(POLICY_MODE_LABEL, mode, mode);
export const actionGroupLabel = (prefix: string) => labelFrom(ACTION_GROUPS, prefix, prefix);

export function detailText(value: unknown): string {
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}
