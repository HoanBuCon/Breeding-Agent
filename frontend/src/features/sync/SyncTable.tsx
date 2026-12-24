import type { SyncTicket } from "@/api/types";
import { StatusMark } from "@/components/TicketBadges";
import { Button } from "@/components/ui/button";
import { RowLink, Table, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { deskTicketPath } from "@/lib/routes";
import { SYNC_STATE } from "./states";

const WIDE_ONLY = "max-xl:hidden";

/**
 * A retry means something for a failed or conflicting ticket, and for a waiting one only after an
 * attempt: the server refuses it for a ticket that was never tried or only has new changes, and both
 * are copied in the next cycle anyway.
 */
function canRetry({ state, attempts }: SyncTicket): boolean {
  return state === "failed" || state === "conflict" || (state === "pending" && attempts > 0);
}

function StateMark({ state }: { state: SyncTicket["state"] }) {
  const { label, appearance } = SYNC_STATE[state];
  return <StatusMark appearance={appearance}>{label}</StatusMark>;
}

const syncedText = (ticket: SyncTicket) => (ticket.synced_at ? formatDateTime(ticket.synced_at) : "Chưa lần nào");

interface SyncTableProps {
  items: SyncTicket[];
  busy: boolean;
  /** The ticket whose retry is on its way; no other retry starts meanwhile. */
  retrying: string | null;
  onRetry: (number: string) => void;
}

export function SyncTable({ items, busy, retrying, onRetry }: SyncTableProps) {
  return (
    <Table label="Ticket đồng bộ" busy={busy}>
      <thead>
        <tr>
          <TableHead>Số ticket</TableHead>
          <TableHead>Tiêu đề</TableHead>
          <TableHead className={WIDE_ONLY}>Trạng thái</TableHead>
          <TableHead className={WIDE_ONLY}>Lỗi gần nhất</TableHead>
          <TableHead className={WIDE_ONLY} numeric>
            Số lần thử
          </TableHead>
          <TableHead className={WIDE_ONLY} numeric>
            Đồng bộ lần cuối
          </TableHead>
          <TableHead>Thao tác</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((ticket) => (
          <TableRow key={ticket.ticket_number}>
            <TableCell className="whitespace-nowrap tabular-nums">
              <RowLink to={deskTicketPath(ticket.ticket_number)} fullText={ticket.subject}>
                {ticket.ticket_number}
              </RowLink>
            </TableCell>
            <TableCell className="w-1/3 min-w-40 py-1 break-words max-xl:w-full">
              {ticket.subject}
              <span className="flex flex-col text-xs text-muted-foreground xl:hidden">
                <StateMark state={ticket.state} />
                {ticket.last_error && <span className="wrap-anywhere">{ticket.last_error}</span>}
                <span className="tabular-nums">
                  {ticket.attempts} lần thử, đồng bộ lần cuối: {syncedText(ticket).toLowerCase()}
                </span>
              </span>
            </TableCell>
            <TableCell className={WIDE_ONLY}>
              <StateMark state={ticket.state} />
            </TableCell>
            <TableCell className={`${WIDE_ONLY} min-w-48 py-1 break-words`}>{ticket.last_error}</TableCell>
            <TableCell className={WIDE_ONLY} numeric>
              {ticket.attempts}
            </TableCell>
            <TableCell className={`${WIDE_ONLY} whitespace-nowrap`} numeric>
              {syncedText(ticket)}
            </TableCell>
            <TableCell className="whitespace-nowrap">
              {canRetry(ticket) && (
                <Button
                  variant="ghost"
                  size="row"
                  aria-label={`Thử lại ticket ${ticket.ticket_number}`}
                  aria-disabled={retrying !== null}
                  onClick={() => retrying === null && onRetry(ticket.ticket_number)}
                >
                  {retrying === ticket.ticket_number ? "Đang gửi..." : "Thử lại"}
                </Button>
              )}
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}
