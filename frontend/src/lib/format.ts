import type { ApprovalActionType, ApprovalStatus, Priority, TicketStatus } from "@/api/types";

export const UNKNOWN_LABEL = "Không rõ";

export type LabelTable = Readonly<Record<string, string>>;

/** Own keys only, so a value such as "constructor" never resolves to something from Object.prototype. */
export function labelFrom(table: LabelTable, value: string | null | undefined, fallback = UNKNOWN_LABEL): string {
  return value && Object.hasOwn(table, value) ? table[value]! : fallback;
}

export const STATUS_LABEL: Record<TicketStatus, string> = {
  new: "Mới",
  triaged: "Đã phân loại",
  in_progress: "Đang xử lý",
  pending_approval: "Chờ phê duyệt",
  pending_user: "Chờ người yêu cầu",
  resolved: "Đã giải quyết",
  closed: "Đã đóng",
  rejected: "Bị từ chối",
  cancelled: "Đã hủy",
};

export const PRIORITY_LABEL: Record<Priority, string> = {
  P1: "Khẩn cấp",
  P2: "Cao",
  P3: "Trung bình",
  P4: "Thấp",
};

export const PRIORITIES: readonly Priority[] = ["P1", "P2", "P3", "P4"];
export const STATUSES = Object.keys(STATUS_LABEL) as TicketStatus[];

export const GROUP_LABEL: Record<string, string> = {
  L1: "L1",
  L2_NETWORK: "L2 mạng",
  L2_SYSTEM: "L2 hệ thống",
  IT_ADMIN: "Quản trị IT",
};

const VERIFICATION_LABEL: LabelTable = {
  none: "Chưa xác minh",
  claimed: "Tự khai",
  otp: "Xác minh bằng OTP",
  session: "Đã đăng nhập",
};

const CATEGORY_LABEL: LabelTable = {
  account: "Tài khoản",
  access: "Quyền truy cập",
  software: "Phần mềm",
  network: "Mạng",
  email: "Email",
  printer: "Máy in",
  hardware: "Thiết bị",
  other: "Khác",
};

const SUBCATEGORY_LABEL: LabelTable = {
  password: "Mật khẩu",
  lockout: "Khóa tài khoản",
  mfa_device: "Thiết bị xác thực hai lớp",
  file_share: "Thư mục dùng chung",
  application: "Ứng dụng",
  vpn: "VPN",
  repository: "Kho mã nguồn",
  shared_mailbox: "Hộp thư dùng chung",
  vpn_connect: "Kết nối VPN",
  wifi: "Wi-Fi",
  internet: "Internet",
  send_receive: "Gửi và nhận thư",
  outlook_client: "Ứng dụng Outlook",
  spam_phishing: "Thư rác và lừa đảo",
  print_fail: "Không in được",
  scan: "Quét tài liệu",
  driver: "Trình điều khiển",
  laptop: "Máy tính xách tay",
  monitor: "Màn hình",
  peripheral: "Thiết bị ngoại vi",
  request_new: "Xin cấp thiết bị mới",
  install_request: "Yêu cầu cài đặt",
  app_error: "Lỗi ứng dụng",
  license: "Bản quyền",
  other: "Khác",
};

export const CHANNEL_LABEL: LabelTable = { agent: "Trợ lý AI", portal: "Cổng thông tin", system: "Hệ thống" };

const IMPACT_LABEL: LabelTable = {
  org: "Cả phòng, nhiều người",
  single_blocked: "Một người, bị chặn việc",
  single_degraded: "Một người, làm việc chậm",
};

const URGENCY_LABEL: LabelTable = { high: "Cao", medium: "Trung bình", low: "Thấp" };

const ROLE_LABEL: LabelTable = {
  employee: "Nhân viên",
  dept_head: "Trưởng phòng",
  hr: "Nhân sự",
  executive: "Ban giám đốc",
  it_agent: "Kỹ thuật viên IT",
  it_admin: "Quản trị IT",
};

export const APPROVAL_STATUS_LABEL: Record<ApprovalStatus, string> = {
  pending: "Chờ duyệt",
  approved: "Đã duyệt",
  executed: "Đã duyệt và thực hiện",
  rejected: "Đã từ chối",
  expired: "Hết hạn",
  execution_failed: "Đã duyệt, thực hiện lỗi",
};

export const APPROVAL_STATUSES = Object.keys(APPROVAL_STATUS_LABEL) as ApprovalStatus[];
export const PROCESSED_APPROVAL_STATUSES = APPROVAL_STATUSES.filter((status) => status !== "pending");

export const APPROVAL_ACTION_LABEL: Record<ApprovalActionType, string> = {
  grant_access: "Cấp quyền truy cập",
  fulfil_catalog_item: "Cấp phát hạng mục từ danh mục",
};

/** Notes the system writes itself (ERD 2.4); any other note is what an approver typed. */
const SYSTEM_DECISION_NOTE_LABEL: LabelTable = {
  withdrawn_by_requester: "Người yêu cầu đã rút yêu cầu",
};

const APPROVAL_DETAIL_LABEL: LabelTable = {
  resource_code: "Mã tài nguyên",
  resource_name: "Tài nguyên",
  item_code: "Mã hạng mục",
  item_name: "Hạng mục",
};

const DETAIL_FALLBACK_LABEL = "Thông tin thêm";

// Reason codes of a handoff to IT (agent/nodes/handoff.py); the same field also holds sentences.
const HANDOFF_REASON_LABEL: LabelTable = {
  budget_exceeded: "Trợ lý vượt giới hạn số bước xử lý",
  llm_error: "Hệ thống AI gặp lỗi",
  llm_budget: "Đã hết ngân sách gọi hệ thống AI",
  recursion_limit: "Trợ lý xử lý quá số bước cho phép",
  interrupted: "Lượt xử lý trước bị gián đoạn",
  user_requested: "Người dùng yêu cầu gặp nhân viên IT",
};
const REASON_CODE = /^[a-z]+(_[a-z]+)+$/;

/** A sentence stays as written; a code the table does not know is not shown to people. */
export const handoffReasonText = (reason: string) =>
  labelFrom(HANDOFF_REASON_LABEL, reason, REASON_CODE.test(reason) ? UNKNOWN_LABEL : reason);

/** Why an approved request was not carried out. The server sends a rule code, which the audit log keeps. */
export const EXECUTION_FAILED_REASON = "Điều kiện thực hiện không còn hợp lệ.";

export const statusLabel = (status: string | null | undefined) => labelFrom(STATUS_LABEL, status);
export const verificationLabel = (value: string | null | undefined) => labelFrom(VERIFICATION_LABEL, value);
export const categoryLabel = (value: string | null | undefined) => labelFrom(CATEGORY_LABEL, value);
export const subcategoryLabel = (value: string | null | undefined) => labelFrom(SUBCATEGORY_LABEL, value);
export const channelLabel = (value: string | null | undefined) => labelFrom(CHANNEL_LABEL, value);
export const impactLabel = (value: string | null | undefined) => labelFrom(IMPACT_LABEL, value);
export const urgencyLabel = (value: string | null | undefined) => labelFrom(URGENCY_LABEL, value);
export const roleLabel = (value: string | null | undefined) => labelFrom(ROLE_LABEL, value);
export const groupLabel = (value: string | null | undefined) => labelFrom(GROUP_LABEL, value);
export const approvalStatusLabel = (value: string | null | undefined) => labelFrom(APPROVAL_STATUS_LABEL, value);
export const priorityLabel = (value: string | null | undefined) => labelFrom(PRIORITY_LABEL, value);
export const approvalActionLabel = (value: string | null | undefined) => labelFrom(APPROVAL_ACTION_LABEL, value);
export const decisionNoteText = (note: string) => labelFrom(SYSTEM_DECISION_NOTE_LABEL, note, note);
export const approvalDetailLabel = (key: string) => labelFrom(APPROVAL_DETAIL_LABEL, key, DETAIL_FALLBACK_LABEL);

export function categoryText(category: string | null | undefined, subcategory: string | null | undefined): string {
  return `${categoryLabel(category)} / ${subcategoryLabel(subcategory)}`;
}

const dateTimeParts = new Intl.DateTimeFormat("vi-VN", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: "Asia/Ho_Chi_Minh",
});

/** dd/MM/yyyy HH:mm in Vietnam time. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const part = Object.fromEntries(dateTimeParts.formatToParts(date).map(({ type, value: text }) => [type, text]));
  return `${part.day}/${part.month}/${part.year} ${part.hour}:${part.minute}`;
}

export function errorFieldText(value: unknown): string {
  if (value === null || value === undefined) return "";
  return typeof value === "string" ? value : JSON.stringify(value);
}
