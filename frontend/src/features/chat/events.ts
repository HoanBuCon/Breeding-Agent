import type { StreamEvent } from "@/api/sse";
import { EXECUTION_FAILED_REASON } from "@/lib/labels";

export const OTP_INPUT = "otp_input";

export type Notice =
  | {
      key: string;
      kind: "approval";
      approvalNumber: string;
      ticketNumber: string | null;
      outcome: "executed" | "rejected" | "execution_failed" | "unknown";
      subject: string | null;
      detail: string | null;
      rejectionReason: string | null;
    }
  | {
      key: string;
      kind: "ticket_status";
      ticketNumber: string;
      /** null when the status did not move: then the note is the news, not the status. */
      toStatus: string | null;
      note: string | null;
    };

function text(value: unknown): string | null {
  return typeof value === "string" && value !== "" ? value : null;
}

/** A card for an outbox event (FR-CHAT-05, FR-APR-03); other events produce none. */
export function noticeFromEvent(event: StreamEvent): Notice | null {
  const key = event.id ?? `${event.name}-${JSON.stringify(event.data)}`;
  const data = event.data;
  if (event.name === "approval_decided") {
    const outcome =
      data.outcome === "executed" || data.outcome === "rejected" || data.outcome === "execution_failed"
        ? data.outcome
        : "unknown";
    return {
      key,
      kind: "approval",
      approvalNumber: text(data.approval_number) ?? "",
      ticketNumber: text(data.ticket_number),
      outcome,
      subject: text(data.item_name) ?? text(data.resource_name),
      detail: text(data.note) ?? (text(data.reason) && EXECUTION_FAILED_REASON),
      rejectionReason: outcome === "rejected" ? text(data.rejection_reason) : null,
    };
  }
  if (event.name === "ticket_status_changed") {
    const ticketNumber = text(data.ticket_number);
    const toStatus = text(data.to_status);
    if (!ticketNumber || !toStatus) return null;
    const moved = data.from_status !== toStatus;
    return { key, kind: "ticket_status", ticketNumber, toStatus: moved ? toStatus : null, note: text(data.note) };
  }
  return null;
}

/**
 * Where a newly opened stream starts. Events the agent has not reported yet must still arrive, so
 * start just before the oldest of them; with none waiting, start after everything already there (HO-013).
 */
export function streamStartAfter(conversation: {
  last_event_id: number;
  first_unreported_event_id: number | null;
}): number {
  return conversation.first_unreported_event_id === null
    ? conversation.last_event_id
    : conversation.first_unreported_event_id - 1;
}

export function wantsOtp(uiAction: unknown): boolean {
  return uiAction === OTP_INPUT;
}
