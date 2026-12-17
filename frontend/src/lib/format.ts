import type { Priority, TicketStatus } from "@/api/types";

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

export const PRIORITIES: readonly Priority[] = ["P1", "P2", "P3", "P4"];
export const STATUSES = Object.keys(STATUS_LABEL) as TicketStatus[];

export const GROUP_LABEL: Record<string, string> = {
  L1: "L1",
  L2_NETWORK: "L2 mạng",
  L2_SYSTEM: "L2 hệ thống",
  IT_ADMIN: "Quản trị IT",
};

export function statusLabel(status: string): string {
  return STATUS_LABEL[status as TicketStatus] ?? status;
}

export function statusTone(status: string): "neutral" | "info" | "success" | "warning" | "danger" {
  switch (status) {
    case "new":
    case "triaged":
      return "info";
    case "in_progress":
      return "info";
    case "pending_approval":
    case "pending_user":
      return "warning";
    case "resolved":
    case "closed":
      return "success";
    case "rejected":
    case "cancelled":
      return "danger";
    default:
      return "neutral";
  }
}

const dateTime = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : dateTime.format(date);
}

export function errorFieldText(value: unknown): string {
  if (value === null || value === undefined) return "";
  return typeof value === "string" ? value : JSON.stringify(value);
}
