import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { TicketStatus, User } from "@/api/types";
import { InlineError } from "@/components/States";
import { ROUTES } from "@/lib/routes";
import { SLA_STOPPED_STATUSES } from "@/lib/ticketStatus";

/** The list is asked newest first and the finished ones dropped here: the API filters one status at a time. */
const RECENT = 50;
/** Statuses where IT is the one to move. */
const WITH_IT: TicketStatus[] = ["new", "triaged", "in_progress"];

/** One line of what waits for the signed-in person, each part a way to it; a part with nothing is left out. */
export function WorkSummary({ me }: { me: User }) {
  const tickets = useQuery({
    queryKey: queryKeys.myTicketsOnHome,
    queryFn: () => api.myTickets({ sort: "updated_at", order: "desc", limit: RECENT, offset: 0 }),
  });
  const queue = useQuery({
    queryKey: queryKeys.deskQueueOnHome,
    queryFn: () => api.deskQueue({ status: WITH_IT, limit: 1, offset: 0 }),
    enabled: me.is_it_staff,
  });
  const open = (tickets.data?.items ?? []).filter((ticket) => !SLA_STOPPED_STATUSES.includes(ticket.status)).length;
  const parts = [
    { to: ROUTES.approvals, count: me.pending_approvals, words: "yêu cầu chờ duyệt" },
    {
      to: `${ROUTES.approvals}?tab=department`,
      count: me.department_pending ?? 0,
      words: "yêu cầu quyền của phòng chờ người khác duyệt",
    },
    { to: ROUTES.desk, count: queue.data?.total ?? 0, words: "ticket chờ IT xử lý" },
    { to: ROUTES.tickets, count: open, words: "ticket đang mở" },
  ].filter((part) => part.count > 0);
  const error = tickets.error ?? queue.error;

  return (
    <div className="flex flex-col items-center gap-1 text-cell">
      {parts.length > 0 && (
        <ul aria-label="Việc đang chờ" className="flex flex-wrap justify-center gap-x-4 gap-y-1">
          {parts.map((part) => (
            <li key={part.to}>
              <Link to={part.to} className="link inline-flex min-h-6 items-center tabular-nums pointer-coarse:min-h-11">
                {part.count} {part.words}
              </Link>
            </li>
          ))}
        </ul>
      )}
      <InlineError error={error} />
    </div>
  );
}
