import type { TicketStatus } from "@/api/types";

/** Nothing leaves these statuses. A resolved ticket is not here: its requester can still reopen it. */
export const ENDED_STATUSES: readonly TicketStatus[] = ["closed", "rejected", "cancelled"];

/** IT has nothing left to do, so the SLA clock has stopped and the ticket no longer counts as open. */
export const SLA_STOPPED_STATUSES: readonly TicketStatus[] = ["resolved", ...ENDED_STATUSES];
