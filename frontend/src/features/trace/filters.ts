import type { TraceFilter } from "@/api/endpoints";

export const FILTER_PARAMS = ["ticket", "employee", "conversation", "blocked"] as const;
export type FilterName = (typeof FILTER_PARAMS)[number];
export type FilterValues = Record<FilterName, string>;

/** Same characters the server accepts for a code, number or id. */
const CODE_PATTERN = /^[A-Za-z0-9._-]{1,64}$/;
export const BLOCKED_ON = "1";

export const isCode = (text: string) => CODE_PATTERN.test(text);

/** The query the server takes; a value it would refuse is left out, so a hand-edited address shows the unfiltered list. */
export function traceQuery(values: FilterValues): Omit<TraceFilter, "limit" | "offset"> {
  const code = (text: string) => (isCode(text) ? text : undefined);
  return {
    ticket: code(values.ticket),
    employee: code(values.employee),
    conversation: code(values.conversation),
    blocked: values.blocked === BLOCKED_ON ? true : undefined,
  };
}

export interface ChipSpec {
  id: FilterName;
  label: string;
}

export function chipsOf(values: FilterValues): ChipSpec[] {
  const query = traceQuery(values);
  const chips: ChipSpec[] = [];
  if (query.ticket) chips.push({ id: "ticket", label: `Ticket: ${query.ticket}` });
  if (query.employee) chips.push({ id: "employee", label: `Nhân viên: ${query.employee}` });
  if (query.conversation) chips.push({ id: "conversation", label: `Hội thoại: ${query.conversation}` });
  if (query.blocked) chips.push({ id: "blocked", label: "Có lời gọi bị chặn" });
  return chips;
}
