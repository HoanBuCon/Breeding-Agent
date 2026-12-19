import type { DeskTicket, StaffMember, User } from "@/api/types";

type Holder = Pick<DeskTicket, "assignee_code" | "assignee_name">;
type Person = Pick<User, "employee_code" | "role">;

/**
 * Who may give a ticket to someone: anyone in IT when nobody holds it or they hold it themselves;
 * a ticket held by a colleague only the IT admin moves. The server decides again; this only keeps
 * the form from offering what it would refuse.
 */
export function canAssign(ticket: Holder, me: Person): boolean {
  return ticket.assignee_code === null || ticket.assignee_code === me.employee_code || me.role === "it_admin";
}

/** The option of one person in the list: marks the signed-in user and the current holder. */
export function staffOptionLabel(member: StaffMember, holderCode: string | null, myCode: string): string {
  const marks = [member.code === myCode && "bạn", member.code === holderCode && "đang giữ"].filter(Boolean).join(", ");
  return `${member.name} (${member.code})${marks ? ` - ${marks}` : ""}`;
}
