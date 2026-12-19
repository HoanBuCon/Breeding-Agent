import type { TicketStatus } from "@/api/types";

export type SlaTone = "normal" | "warning" | "danger";
export type SlaKind = "running" | "overdue" | "paused" | "stopped";

export interface SlaReading {
  kind: SlaKind;
  text: string;
  tone: SlaTone;
}

export interface SlaInput {
  status: string;
  /** `sla_resolve_due`. */
  due: string;
  createdAt: string;
  breached: boolean;
}

const MINUTE_MS = 60_000;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;
/** UI_DESIGN 3.4: under a quarter of the time left is a warning. */
const WARNING_FRACTION = 0.25;

const STOPPED_STATUSES: readonly TicketStatus[] = ["resolved", "closed", "rejected", "cancelled"];
const PAUSED_STATUSES: readonly TicketStatus[] = ["pending_user", "pending_approval"];

function spanText(ms: number): string {
  if (ms < MINUTE_MS) return "dưới 1 phút";
  if (ms < HOUR_MS) return `${Math.floor(ms / MINUTE_MS)} phút`;
  if (ms < DAY_MS) return `${Math.floor(ms / HOUR_MS)} giờ`;
  return `${Math.floor(ms / DAY_MS)} ngày`;
}

/**
 * How the resolution deadline stands at `now`. The span is wall-clock time, while the server
 * counts the deadline in working hours, so it can differ from the working time that is left.
 */
export function readSla({ status, due, createdAt, breached }: SlaInput, now: Date): SlaReading {
  if (STOPPED_STATUSES.includes(status as TicketStatus)) return { kind: "stopped", text: "Đã dừng tính", tone: "normal" };
  if (PAUSED_STATUSES.includes(status as TicketStatus)) return { kind: "paused", text: "Tạm dừng", tone: "normal" };
  const dueAt = new Date(due).getTime();
  if (Number.isNaN(dueAt)) return { kind: "running", text: "Không rõ", tone: "normal" };
  const left = dueAt - now.getTime();
  if (left <= 0) return { kind: "overdue", text: `quá hạn ${spanText(-left)}`, tone: "danger" };
  if (breached) return { kind: "overdue", text: "quá hạn", tone: "danger" };
  const window = dueAt - new Date(createdAt).getTime();
  const tone = window > 0 && left < window * WARNING_FRACTION ? "warning" : "normal";
  return { kind: "running", text: `còn ${spanText(left)}`, tone };
}
