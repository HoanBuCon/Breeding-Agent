import type { DeskTicket } from "@/api/types";

/** What the page offers as its one primary action, so IT sees the next step without reading the forms. */
export type NextAction =
  | { kind: "claim"; label: string }
  | { kind: "start"; label: string }
  | { kind: "focus"; label: string; target: "triage-heading" | "status-heading" };

const ENDED_STATUSES = ["closed", "rejected", "cancelled"];

/**
 * The next valid step of a ticket: a new one is triaged first, a ticket nobody holds is claimed,
 * a triaged one is started, and from then on its status is updated. A ticket that ended, or that
 * waits for an approval (only the approver moves it), has none.
 */
export function nextDeskAction(ticket: Pick<DeskTicket, "status" | "assignee_code">): NextAction | null {
  if (ENDED_STATUSES.includes(ticket.status) || ticket.status === "pending_approval") return null;
  if (ticket.status === "new") return { kind: "focus", label: "Phân loại ticket", target: "triage-heading" };
  if (ticket.assignee_code === null) return { kind: "claim", label: "Nhận ticket" };
  if (ticket.status === "triaged") return { kind: "start", label: "Bắt đầu xử lý" };
  return { kind: "focus", label: "Cập nhật trạng thái", target: "status-heading" };
}
