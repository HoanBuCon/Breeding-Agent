import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "@/api/endpoints";
import type { TicketEvent, TicketStatus } from "@/api/types";
import { Empty, ErrorBox, Loading } from "@/components/States";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { formatDateTime, STATUSES, statusLabel, statusTone } from "@/lib/format";
import { useSearchParam } from "@/lib/useSearchParam";
import { AiSummary, EventList, PageShell } from "@/components/Shared";

export function MyTicketsPage() {
  const [status, setStatus] = useSearchParam("status");
  const tickets = useQuery({
    queryKey: ["tickets", "mine", status],
    queryFn: () => api.myTickets((status || undefined) as TicketStatus | undefined),
  });
  return (
    <PageShell title="Ticket của tôi">
      <label className="mb-3 flex items-center gap-2 text-sm">
        Trạng thái
        <Select className="w-52" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Tất cả</option>
          {STATUSES.map((value) => (
            <option key={value} value={value}>
              {statusLabel(value)}
            </option>
          ))}
        </Select>
      </label>
      {tickets.isPending && <Loading />}
      {tickets.isError && <ErrorBox error={tickets.error} onRetry={() => void tickets.refetch()} />}
      {tickets.data?.length === 0 && <Empty>Không có ticket nào.</Empty>}
      {tickets.data && tickets.data.length > 0 && (
        <Card>
          <ul>
            {tickets.data.map((ticket) => (
              <li key={ticket.number} className="border-b border-border last:border-b-0">
                <Link to={`/tickets/${ticket.number}`} className="flex flex-wrap items-center gap-3 p-3 hover:bg-muted">
                  <span className="w-28 font-mono text-sm">{ticket.number}</span>
                  <span className="min-w-0 flex-1 truncate text-sm">{ticket.subject}</span>
                  <Badge tone={statusTone(ticket.status)}>{statusLabel(ticket.status)}</Badge>
                  <Badge>{ticket.priority}</Badge>
                  {ticket.sla_breached && <Badge tone="danger">Quá hạn SLA</Badge>}
                  <span className="text-xs text-muted-foreground">{formatDateTime(ticket.updated_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </PageShell>
  );
}

export function MyTicketPage() {
  const { number = "" } = useParams();
  const ticket = useQuery({ queryKey: ["tickets", "mine", number], queryFn: () => api.myTicket(number) });
  return (
    <PageShell title={`Ticket ${number}`} back={{ to: "/tickets", label: "Danh sách ticket" }}>
      {ticket.isPending && <Loading />}
      {ticket.isError && <ErrorBox error={ticket.error} onRetry={() => void ticket.refetch()} />}
      {ticket.data && (
        <div className="space-y-4">
          <Card>
            <CardHeader className="flex flex-wrap items-center gap-2">
              <CardTitle className="flex-1">{ticket.data.subject}</CardTitle>
              <Badge tone={statusTone(ticket.data.status)}>{statusLabel(ticket.data.status)}</Badge>
              <Badge>{ticket.data.priority}</Badge>
              {ticket.data.sla_breached && <Badge tone="danger">Quá hạn SLA</Badge>}
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <p className="whitespace-pre-wrap">{ticket.data.description}</p>
              <dl className="grid grid-cols-2 gap-2 text-muted-foreground">
                <dt>Phân loại</dt>
                <dd>{ticket.data.category} / {ticket.data.subcategory}</dd>
                <dt>Nhóm xử lý</dt>
                <dd>{ticket.data.assigned_group}</dd>
                <dt>Hạn xử lý</dt>
                <dd>{formatDateTime(ticket.data.sla_resolve_due)}</dd>
                <dt>Tạo lúc</dt>
                <dd>{formatDateTime(ticket.data.created_at)}</dd>
                <dt>Xác minh người yêu cầu</dt>
                <dd>{ticket.data.requester_verification}</dd>
              </dl>
              <AiSummary text={ticket.data.agent_summary} label={ticket.data.agent_summary_label} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Lịch sử</CardTitle>
            </CardHeader>
            <CardContent>
              <EventList events={ticket.data.events as TicketEvent[]} />
            </CardContent>
          </Card>
        </div>
      )}
    </PageShell>
  );
}
