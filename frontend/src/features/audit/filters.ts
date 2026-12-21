import type { AuditFilter } from "@/api/endpoints";
import { channelLabel } from "@/lib/format";
import { actionGroupLabel, actorTypeLabel, outcomeLabel } from "./labels";

export const FILTER_PARAMS = ["from", "to", "actor_type", "actor", "channel", "action", "outcome", "rule", "ticket", "conversation"] as const;
export type FilterName = (typeof FILTER_PARAMS)[number];
export type FilterValues = Record<FilterName, string>;

const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
/** Same characters the server accepts for a code, number or id (GET /desk/audit). */
const CODE_PATTERN = /^[A-Za-z0-9._-]{1,64}$/;
const ACTOR_TYPES = ["agent", "employee", "system"] as const;
const CHANNELS = ["agent", "portal", "system"] as const;
const OUTCOMES = ["success", "denied", "error"] as const;
const START_OF_DAY = "T00:00:00";
const ONE_DAY_MS = 24 * 60 * 60 * 1000;

export const isCode = (text: string) => CODE_PATTERN.test(text);

const isDate = (text: string) => DATE_PATTERN.test(text) && !Number.isNaN(Date.parse(text));

/** The day after `day` (yyyy-MM-dd), so that "to" includes the whole last day. */
function nextDay(day: string): string {
  return new Date(Date.parse(day) + ONE_DAY_MS).toISOString().slice(0, 10);
}

function oneOf<Value extends string>(allowed: readonly Value[], text: string): Value | undefined {
  return allowed.find((candidate) => candidate === text);
}

/**
 * The query the server takes, from what the address holds. A value the server would refuse (a date
 * that is not one, a code with other characters) is left out, so a hand-edited address shows the
 * unfiltered log instead of an error. Dates are Vietnam time: the server reads a time without a zone so.
 */
export function auditQuery(values: FilterValues): Omit<AuditFilter, "order" | "limit" | "offset"> {
  const code = (text: string) => (isCode(text) ? text : undefined);
  return {
    from: isDate(values.from) ? values.from + START_OF_DAY : undefined,
    to: isDate(values.to) ? nextDay(values.to) + START_OF_DAY : undefined,
    actor_type: oneOf(ACTOR_TYPES, values.actor_type),
    actor: code(values.actor),
    channel: oneOf(CHANNELS, values.channel),
    action: /^[a-z0-9_.]{1,64}$/.test(values.action) ? values.action : undefined,
    outcome: oneOf(OUTCOMES, values.outcome),
    rule_id: code(values.rule),
    ticket: code(values.ticket),
    conversation: code(values.conversation),
  };
}

export interface ChipSpec {
  id: FilterName;
  label: string;
}

export function chipsOf(values: FilterValues): ChipSpec[] {
  const query = auditQuery(values);
  const chips: ChipSpec[] = [];
  const add = (id: FilterName, applied: unknown, label: string) => {
    if (applied !== undefined) chips.push({ id, label });
  };
  add("from", query.from, `Từ ngày: ${values.from}`);
  add("to", query.to, `Đến ngày: ${values.to}`);
  add("actor_type", query.actor_type, `Loại tác nhân: ${actorTypeLabel(values.actor_type)}`);
  add("actor", query.actor, `Người thực hiện: ${values.actor}`);
  add("channel", query.channel, `Kênh: ${channelLabel(values.channel)}`);
  add("action", query.action, `Hành động: ${actionGroupLabel(values.action)}`);
  add("outcome", query.outcome, `Kết quả: ${outcomeLabel(values.outcome)}`);
  add("rule", query.rule_id, `Quy tắc: ${values.rule}`);
  add("ticket", query.ticket, `Ticket: ${values.ticket}`);
  add("conversation", query.conversation, `Hội thoại: ${values.conversation}`);
  return chips;
}
