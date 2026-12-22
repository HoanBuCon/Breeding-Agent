import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { TicketStatus, User } from "@/api/types";
import { InlineError, Loading } from "@/components/States";
import { SlaText, StatusBadge } from "@/components/TicketBadges";
import { approvalActionLabel, formatDateTime } from "@/lib/format";
import { useNow } from "@/lib/useNow";

const SHOWN = 5;
/** The list is asked newest first and the finished ones dropped here: the API filters one status at a time. */
const RECENT = 50;
const FINISHED: readonly TicketStatus[] = ["resolved", "closed", "rejected", "cancelled"];
/** Statuses where IT is the one to move; the clock stands still while a ticket waits for someone else. */
const WITH_IT: TicketStatus[] = ["new", "triaged", "in_progress"];

interface SectionProps {
  title: string;
  to: string;
  allLabel: string;
  query: { isPending: boolean; isError: boolean; error: unknown };
  /** Said when there is nothing. */
  empty: string;
  count: number;
  children: ReactNode;
}

function Section({ title, to, allLabel, query, empty, count, children }: SectionProps) {
  return (
    <section aria-label={title} className="flex min-w-0 flex-col">
      <div className="flex items-baseline justify-between gap-3 border-b border-border-strong pb-1">
        <h2 className="text-sm font-semibold">{title}</h2>
        <Link to={to} className="inline-flex min-h-6 items-center text-cell text-primary hover:underline">
          {allLabel}
        </Link>
      </div>
      {query.isPending && <Loading />}
      {query.isError && <InlineError error={query.error} />}
      {!query.isPending && !query.isError && count === 0 && <p className="py-2 text-muted-foreground">{empty}</p>}
      {count > 0 && <ul>{children}</ul>}
    </section>
  );
}

function Entry({ to, number, subject, meta }: { to: string; number: string; subject: string; meta: ReactNode }) {
  return (
    <li className="border-b border-border">
      <Link to={to} className="flex flex-col gap-1 py-2 hover:bg-accent">
        <span className="truncate">{subject}</span>
        <span className="flex flex-wrap items-center gap-x-3 text-xs text-muted-foreground">
          <span className="text-primary tabular-nums">{number}</span>
          {meta}
        </span>
      </Link>
    </li>
  );
}

/** What waits for the signed-in person: their open tickets, the decisions asked of them and, for IT, the queue. */
export function MyWork({ me, className }: { me: User; className: string }) {
  const now = useNow();
  const tickets = useQuery({
    queryKey: ["tickets", "mine", "home"],
    queryFn: () => api.myTickets({ sort: "updated_at", order: "desc", limit: RECENT, offset: 0 }),
  });
  const hasApprovals = me.pending_approvals > 0;
  const approvals = useQuery({
    queryKey: ["approvals", "list", "home"],
    queryFn: () => api.approvals({ status: ["pending"], limit: SHOWN, offset: 0 }),
    enabled: hasApprovals,
  });
  const queue = useQuery({
    queryKey: ["desk", "queue", "home"],
    queryFn: () => api.deskQueue({ status: WITH_IT, sort: "sla_resolve_due", order: "asc", limit: SHOWN, offset: 0 }),
    enabled: me.is_it_staff,
  });
  const open = (tickets.data?.items ?? []).filter((ticket) => !FINISHED.includes(ticket.status)).slice(0, SHOWN);

  return (
    <div className={className}>
      {hasApprovals && (
        <Section title="Chờ bạn duyệt" to="/approvals" allLabel="Tất cả yêu cầu" query={approvals} empty="Không còn yêu cầu nào chờ bạn." count={approvals.data?.items.length ?? 0}>
          {approvals.data?.items.map((item) => (
            <Entry
              key={item.approval_number}
              to={`/approvals/${item.approval_number}`}
              number={item.approval_number}
              subject={item.ticket_subject}
              meta={
                <>
                  <span>{approvalActionLabel(item.action_type)}</span>
                  <span>{item.requester_name}</span>
                  <span className="tabular-nums">Hết hạn {formatDateTime(item.expires_at)}</span>
                </>
              }
            />
          ))}
        </Section>
      )}
      {me.is_it_staff && (
        <Section title="Hàng đợi sắp tới hạn" to="/desk" allLabel="Mở hàng đợi" query={queue} empty="Không có ticket nào đang chờ IT xử lý." count={queue.data?.items.length ?? 0}>
          {queue.data?.items.map((ticket) => (
            <Entry
              key={ticket.number}
              to={`/desk/${ticket.number}`}
              number={ticket.number}
              subject={ticket.subject}
              meta={
                <>
                  <StatusBadge status={ticket.status} />
                  <SlaText label="Hạn" status={ticket.status} due={ticket.sla_resolve_due} createdAt={ticket.created_at} breached={ticket.sla_breached} now={now} />
                </>
              }
            />
          ))}
        </Section>
      )}
      <Section title="Ticket đang mở của tôi" to="/tickets" allLabel="Tất cả ticket" query={tickets} empty="Bạn không có ticket nào đang mở." count={open.length}>
        {open.map((ticket) => (
          <Entry
            key={ticket.number}
            to={`/tickets/${ticket.number}`}
            number={ticket.number}
            subject={ticket.subject}
            meta={
              <>
                <StatusBadge status={ticket.status} />
                <SlaText label="Hạn" status={ticket.status} due={ticket.sla_resolve_due} createdAt={ticket.created_at} breached={ticket.sla_breached} now={now} />
              </>
            }
          />
        ))}
      </Section>
    </div>
  );
}
