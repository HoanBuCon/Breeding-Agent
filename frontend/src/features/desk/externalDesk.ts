import { useMe } from "@/features/auth/session";

export const EXTERNAL_DESK_NOTICE = "Ticket được xử lý ở hệ thống ticket bên ngoài, ở đây chỉ để xem.";

/** While another system is the ticket desk the server refuses every change to a ticket here (FR-INT-11). */
export function useExternalDesk(): boolean {
  const me = useMe().data;
  return Boolean(me) && me?.ticket_desk !== "core";
}
