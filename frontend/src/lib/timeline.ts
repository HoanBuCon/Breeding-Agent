import type { TicketEvent } from "@/api/types";
import {
  approvalStatusLabel,
  EXECUTION_FAILED_REASON,
  groupLabel,
  handoffReasonText,
  priorityLabel,
  statusLabel,
} from "@/lib/labels";

const ACTOR_LABEL: Readonly<Record<TicketEvent["actor_type"], string>> = {
  system: "Hệ thống",
  agent: "Agent 67",
  staff: "IT",
  employee: "Người yêu cầu",
};

/** One entry of the ticket history, ready to show: who, what happened in a sentence, and any text a person wrote. */
export interface TimelineEntry {
  actor: string;
  sentence: string;
  /** Text typed by a person, with what it is. */
  notes: readonly { kind: string; text: string }[];
  /** Only IT can read it, so the entry is marked where IT reads it. */
  internal: boolean;
  /** A comment from outside is dated when it was written, not when it was copied here. */
  writtenAt?: string;
}

const text = (payload: Record<string, unknown>, key: string): string | undefined => {
  const value = payload[key];
  return typeof value === "string" && value.trim() !== "" ? value : undefined;
};

const number = (payload: Record<string, unknown>, key: string): number | undefined => {
  const value = payload[key];
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
};

const priorityText = (priority: string) => `${priority} (${priorityLabel(priority).toLowerCase()})`;

const SECONDS_PER_HOUR = 3600;

const EXTERNAL_SOURCE = "external_desk";
const EXTERNAL_ACTOR = "Từ hệ thống ticket bên ngoài";
const REQUESTER_EXTERNAL_ACTOR = "Bộ phận IT";
const UNNAMED_TECHNICIAN = "Kỹ thuật viên";

const isExternal = (payload: Record<string, unknown>) => payload.source === EXTERNAL_SOURCE;

function sentenceOf(type: string, payload: Record<string, unknown>): string {
  const from = text(payload, "from");
  const to = text(payload, "to");
  switch (type) {
    case "created": {
      const status = text(payload, "status");
      const priority = text(payload, "priority");
      const parts = [
        status && `trạng thái ${statusLabel(status)}`,
        priority && `ưu tiên ${priorityText(priority)}`,
      ].filter(Boolean);
      return parts.length > 0 ? `Tạo ticket, ${parts.join(", ")}.` : "Tạo ticket.";
    }
    case "status_changed":
      return from && to ? `Đổi trạng thái từ ${statusLabel(from)} sang ${statusLabel(to)}.` : "Đổi trạng thái.";
    case "assigned": {
      const group = text(payload, "to_group");
      if (group)
        return `Chuyển từ nhóm ${groupLabel(text(payload, "from_group"))} sang nhóm ${groupLabel(group)}, chưa có người nhận.`;
      const assignee = text(payload, "assignee_name");
      if (isExternal(payload) && !assignee) {
        const outside = text(payload, "external_assignee");
        if (outside) return `Người xử lý mới ở hệ thống bên ngoài: ${outside}.`;
        return "external_assignee" in payload ? "Người xử lý mới ở hệ thống bên ngoài." : "Bỏ người xử lý.";
      }
      // The same event records a claim and an assignment, so the sentence holds for both.
      return assignee ? `Người xử lý mới: ${assignee}.` : "Nhận xử lý ticket.";
    }
    case "escalated":
      return "Chuyển cấp ticket.";
    case "external_comment":
      return "Bình luận từ hệ thống ticket bên ngoài.";
    case "requester_reply":
      return "Bổ sung thông tin.";
    case "priority_changed":
      return from && to ? `Đổi ưu tiên từ ${priorityText(from)} sang ${priorityText(to)}.` : "Đổi ưu tiên.";
    case "comment":
      return "Thêm ghi chú nội bộ.";
    case "approval_requested": {
      const approval = text(payload, "approval_number");
      // The same event records a later change of approver; only that one carries these fields.
      if (payload.previous_approver_id !== undefined || text(payload, "public_note")) {
        return approval ? `Đổi người duyệt yêu cầu ${approval}.` : "Đổi người duyệt.";
      }
      return approval ? `Gửi yêu cầu phê duyệt ${approval}.` : "Gửi yêu cầu phê duyệt.";
    }
    case "approval_decided": {
      const approval = text(payload, "approval_number");
      const outcome = text(payload, "outcome");
      const result = outcome ? `: ${approvalStatusLabel(outcome).toLowerCase()}` : "";
      return `Kết quả phê duyệt${approval ? ` ${approval}` : ""}${result}.`;
    }
    case "sla_paused":
      return "Tạm dừng đồng hồ SLA.";
    case "sla_resumed": {
      const seconds = number(payload, "paused_working_seconds");
      const lasted =
        seconds === undefined
          ? ""
          : ` sau ${Math.max(1, Math.round(seconds / SECONDS_PER_HOUR))} giờ làm việc tạm dừng`;
      return `Tiếp tục đồng hồ SLA${lasted}.`;
    }
    case "sla_breached":
      return "Ticket quá hạn SLA.";
    case "linked": {
      const parent = text(payload, "parent_number");
      const duplicate = text(payload, "duplicate_number");
      if (parent) return `Đánh dấu trùng với ${parent}.`;
      if (duplicate) return `${duplicate} được đánh dấu trùng với ticket này.`;
      // Without a number it is a notice written for the requester about the ticket theirs duplicates.
      return text(payload, "public_note") ? "Cập nhật về yêu cầu trùng." : "Liên kết với ticket khác.";
    }
    case "reopened":
      return "Mở lại ticket.";
    case "cancelled":
      return "Hủy ticket.";
    case "auto_closed": {
      const days = number(payload, "after_working_days");
      return days === undefined
        ? "Tự động đóng ticket."
        : `Tự động đóng ticket sau ${days} ngày làm việc không có phản hồi.`;
    }
    default:
      return "Có thay đổi khác trên ticket.";
  }
}

export const AI_SUMMARY_KIND = "Tóm tắt do AI tạo, chưa kiểm chứng";

const NOTE_FIELDS: readonly { key: string; kind: string }[] = [
  { key: "note", kind: "Ghi chú nội bộ" },
  { key: "public_note", kind: "Ghi chú gửi người yêu cầu" },
  { key: "text", kind: "Nội dung" },
  { key: "reason", kind: "Lý do" },
  { key: "rejection_reason", kind: "Lý do từ chối" },
  { key: "summary", kind: "Tóm tắt" },
];

/** What the requester added after the ticket was opened, on its page or through the chat, oldest first; the summary is the assistant's. */
export const additionsOf = (events: readonly TicketEvent[]) =>
  events.flatMap(({ event_type, payload, created_at }) => {
    const words = event_type === "requester_reply" ? text(payload, "text") : undefined;
    return words ? [{ words, at: created_at, summary: text(payload, "summary") }] : [];
  });

/** The server records both the requester and the approver as `employee`; only an approver decides a request or rejects its ticket. */
function actorOf({
  event_type,
  actor_type,
  payload,
}: Pick<TicketEvent, "event_type" | "actor_type" | "payload">): string {
  // An IT member answers their own ticket as its requester, not as IT.
  if (event_type === "requester_reply") return ACTOR_LABEL.employee;
  const byApprover =
    event_type === "approval_decided" || (event_type === "status_changed" && text(payload, "to") === "rejected");
  return actor_type === "employee" && byApprover ? "Người duyệt" : (ACTOR_LABEL[actor_type] ?? "Hệ thống");
}

/** The text of a note as people read it: two events carry a server code where the others carry words. */
function noteText(eventType: string, key: string, value: string): string {
  if (key !== "reason") return value;
  if (eventType === "approval_decided") return EXECUTION_FAILED_REASON;
  return eventType === "escalated" ? handoffReasonText(value) : value;
}

/** Plain Vietnamese for one event. Payload keys and values are never shown as they are: only the fields named here are read. */
export function describeEvent(event: Pick<TicketEvent, "event_type" | "actor_type" | "payload">): TimelineEntry {
  const payload = event.payload;
  const notes = NOTE_FIELDS.flatMap(({ key, kind }) => {
    const value = text(payload, key);
    // Each addition restates the whole problem; the page shows the latest one next to the description.
    if (key === "summary" && event.event_type === "requester_reply") return [];
    // A summary the assistant wrote is its reading of what someone said, and is labelled like the one above the history (FR-AGT-12).
    const label = key === "summary" && event.actor_type === "agent" ? AI_SUMMARY_KIND : kind;
    return value ? [{ kind: label, text: noteText(event.event_type, key, value) }] : [];
  });
  const comment = event.event_type === "external_comment";
  // The server gives the requester such a change as done by staff, and IT reads it as recorded by the system.
  const outsideActor = event.actor_type === "staff" ? REQUESTER_EXTERNAL_ACTOR : EXTERNAL_ACTOR;
  const outside = isExternal(payload) ? outsideActor : undefined;
  return {
    actor: comment ? (text(payload, "author") ?? UNNAMED_TECHNICIAN) : (outside ?? actorOf(event)),
    writtenAt: comment ? text(payload, "written_at") : undefined,
    sentence: sentenceOf(event.event_type, payload),
    notes,
    internal: event.event_type === "comment" || text(payload, "note") !== undefined,
  };
}
