import type { BadgeTone } from "@/components/ui/badge";
import { labelFrom, type LabelTable } from "@/lib/labels";

const IDENTITY_LEVEL: LabelTable = {
  authenticated: "Đã đăng nhập",
  verified: "Đã xác minh OTP",
  claimed: "Tự khai",
  anonymous: "Ẩn danh",
};

const IDENTITY_TONE: Record<string, BadgeTone> = {
  authenticated: "success",
  verified: "info",
  claimed: "warning",
  anonymous: "neutral",
};

const DECISION: LabelTable = {
  allow: "Cho phép",
  denied: "Bị chặn",
  needs_verification: "Cần xác minh",
  needs_approval: "Cần phê duyệt",
  invalid_args: "Tham số sai",
  error: "Lỗi",
};

const DECISION_TONE: Record<string, BadgeTone> = {
  allow: "success",
  denied: "warning",
  needs_verification: "warning",
  needs_approval: "info",
  invalid_args: "danger",
  error: "danger",
};

const CONVERSATION_STATUS: LabelTable = { active: "Đang mở", closed: "Đã đóng", handed_off: "Đã chuyển người" };

const PURPOSE: LabelTable = {
  agent: "Trợ lý chính",
  doc_qa_decompose: "Tách câu hỏi tài liệu",
  doc_qa_rewrite: "Viết lại truy vấn",
  doc_qa_generate: "Soạn trả lời từ tài liệu",
};

const EVENT: LabelTable = { approval_decided: "Có kết quả phê duyệt", ticket_status_changed: "Ticket đổi trạng thái" };

export const identityLabel = (level: string) => labelFrom(IDENTITY_LEVEL, level, level);
export const identityTone = (level: string): BadgeTone => IDENTITY_TONE[level] ?? "neutral";
export const decisionLabel = (value: string) => labelFrom(DECISION, value, value);
export const decisionTone = (value: string): BadgeTone => DECISION_TONE[value] ?? "neutral";
export const conversationStatusLabel = (value: string) => labelFrom(CONVERSATION_STATUS, value, value);
export const purposeLabel = (value: string) => labelFrom(PURPOSE, value, value);
export const eventLabel = (value: string) => labelFrom(EVENT, value, value);

const usd = new Intl.NumberFormat("vi-VN", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const count = new Intl.NumberFormat("vi-VN");

export const formatCount = (value: number) => count.format(value);

/** A cost that was not recorded for some calls is a lower bound, and must not read as the whole. */
export function formatCost(cost: number, unpriced = 0): string {
  const known = `${usd.format(cost)} USD`;
  return unpriced > 0 ? `${known} (thiếu giá ${formatCount(unpriced)} lời gọi)` : known;
}
