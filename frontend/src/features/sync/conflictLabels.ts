import type { SyncConflictKind } from "@/api/types";
import { labelFrom, priorityLabel, PRIORITIES, statusLabel } from "@/lib/labels";

export const CONFLICT_KIND_LABEL: Record<SyncConflictKind, string> = {
  both_changed: "Hai bên cùng đổi, lấy theo bên ngoài",
  reopened_here_wins: "Người yêu cầu đã mở lại, giữ bản ở đây",
  ended_here_wins: "Đã kết thúc ở đây, giữ bản ở đây",
  changed_after_end: "Bên ngoài đổi sau khi ticket đã kết thúc",
  waiting_for_approval: "Đang chờ phê duyệt, không nhận thay đổi bên ngoài",
  closed_before_decision: "Bị đóng ở bên ngoài khi chưa phê duyệt xong",
  deleted_over_there: "Bị xóa ở hệ thống bên ngoài",
};

/** The statuses the external system is read in, said with the words used for the same step here. */
const EXTERNAL_STATUS: Readonly<Record<string, string>> = {
  new: statusLabel("new"),
  working: statusLabel("in_progress"),
  waiting: statusLabel("pending_user"),
  solved: statusLabel("resolved"),
  closed: statusLabel("closed"),
};

const isPriority = (value: string) => (PRIORITIES as readonly string[]).includes(value);
const priorityText = (value: string) => `${value} (${priorityLabel(value).toLowerCase()})`;

/** A status or a priority as recorded on either side of a conflict. */
export function conflictValue(value: string | null, side: "core" | "external"): string {
  if (!value) return "Không có";
  if (isPriority(value)) return priorityText(value);
  return side === "core" ? statusLabel(value) : labelFrom(EXTERNAL_STATUS, value);
}
