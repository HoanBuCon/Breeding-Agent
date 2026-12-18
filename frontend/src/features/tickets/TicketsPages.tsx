import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api, type MyTicketsFilter } from "@/api/endpoints";
import type { TicketPage, TicketStatus, TicketSummary } from "@/api/types";
import { AiSummary, DetailHeader, EventList, FieldHeading, PageShell } from "@/components/Shared";
import { Pager } from "@/components/Pager";
import { DetailSkeleton, EmptyState, ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { PriorityBadge, SlaBreachedBadge, StatusBadge } from "@/components/TicketBadges";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { categoryText, formatDateTime, groupLabel, STATUSES, statusLabel, verificationLabel } from "@/lib/format";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useClearFilters, useFilterUpdate, usePage, useSearchParam } from "@/lib/useSearchParam";

const BACK_TO_LIST = { to: "/tickets", label: "Về danh sách ticket" };
const PAGE_SIZE = 25;
const FILTER_PARAMS = ["status"];

function TicketTable({ tickets, busy }: { tickets: readonly TicketSummary[]; busy: boolean }) {
  return (
    <Table label="Danh sách ticket của tôi" busy={busy}>
      <thead>
        <tr>
          <TableHead>Mã</TableHead>
          <TableHead>Tiêu đề</TableHead>
          <TableHead>Trạng thái</TableHead>
          <TableHead>Ưu tiên</TableHead>
          <TableHead numeric>Cập nhật</TableHead>
        </tr>
      </thead>
      <tbody>
        {tickets.map((ticket) => (
          <TableRow key={ticket.number}>
            <TableCell className="whitespace-nowrap tabular-nums">
              <RowLink to={`/tickets/${ticket.number}`} fullText={ticket.subject}>{ticket.number}</RowLink>
            </TableCell>
            <TableCell className="w-full min-w-48 max-w-0">
              <TruncatedText text={ticket.subject} />
            </TableCell>
            <TableCell>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={ticket.status} />
                {ticket.sla_breached && <SlaBreachedBadge />}
              </div>
            </TableCell>
            <TableCell><PriorityBadge priority={ticket.priority} /></TableCell>
            <TableCell numeric className="whitespace-nowrap">{formatDateTime(ticket.updated_at)}</TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

function TicketCards({ tickets }: { tickets: readonly TicketSummary[] }) {
  return (
    <ul className="relative flex min-h-0 flex-col gap-3 overflow-y-auto">
      {tickets.map((ticket) => (
        <li key={ticket.number}>
          <Link to={`/tickets/${ticket.number}`} className="flex flex-col gap-2 rounded-md border border-border bg-card p-3">
            <span className="flex flex-wrap items-center gap-2">
              <span className="font-medium text-primary tabular-nums">{ticket.number}</span>
              <StatusBadge status={ticket.status} />
              <PriorityBadge priority={ticket.priority} />
              {ticket.sla_breached && <SlaBreachedBadge />}
            </span>
            <span className="font-medium">{ticket.subject}</span>
            <span className="text-muted-foreground tabular-nums">Cập nhật {formatDateTime(ticket.updated_at)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function MyTicketsPage() {
  const [status] = useSearchParam("status");
  const { page, offset, goToPage } = usePage(PAGE_SIZE);
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const narrow = useMediaQuery(NARROW_QUERY);
  const filter: MyTicketsFilter = { status: (status || undefined) as TicketStatus | undefined, limit: PAGE_SIZE, offset };
  const tickets = useQuery({ queryKey: ["tickets", "mine", filter], queryFn: () => api.myTickets(filter),
    placeholderData: keepRowsOfSameList<TicketPage>(filter),
  });
  const total = tickets.data?.total ?? 0;
  const items = tickets.data?.items ?? [];
  const hasNothingYet = tickets.isSuccess && total === 0 && !status;
  return (
    <PageShell title="Ticket của tôi" fill>
      {!hasNothingYet && (
        <label className="mb-3 flex shrink-0 items-center gap-2">
          Trạng thái
          <Select className="w-52" value={status} onChange={(e) => changeFilter({ status: e.target.value })}>
            <option value="">Tất cả</option>
            {STATUSES.map((value) => (
              <option key={value} value={value}>
                {statusLabel(value)}
              </option>
            ))}
          </Select>
        </label>
      )}
      {tickets.isPending && <TableSkeleton columns={5} />}
      {tickets.isError && <ErrorState error={tickets.error} onRetry={() => void tickets.refetch()} backTo={BACK_TO_LIST} />}
      {tickets.isSuccess && total === 0 &&
        (status ? (
          <NoMatchState subject="ticket" onClear={clearFilters} />
        ) : (
          <EmptyState
            title="Bạn chưa có yêu cầu nào."
            hint="Hãy mô tả vấn đề trong khung chat để bắt đầu."
            action={
              <Button asChild>
                <Link to="/chat">Mở khung chat</Link>
              </Button>
            }
          />
        ))}
      {items.length > 0 && (narrow ? <TicketCards tickets={items} /> : <TicketTable tickets={items} busy={tickets.isPlaceholderData} />)}
      {tickets.isSuccess && <Pager page={page} pageSize={PAGE_SIZE} total={total} onPageChange={goToPage} loading={tickets.isPlaceholderData} />}
    </PageShell>
  );
}

export function MyTicketPage() {
  const { number = "" } = useParams();
  const ticket = useQuery({ queryKey: ["tickets", "mine", number], queryFn: () => api.myTicket(number) });
  const data = ticket.data;
  return (
    <PageShell>
      {ticket.isPending && <DetailSkeleton />}
      {ticket.isError && <ErrorState error={ticket.error} onRetry={() => void ticket.refetch()} backTo={BACK_TO_LIST} />}
      {data && (
        <>
          <DetailHeader
            number={data.number}
            subject={data.subject}
            badges={
              <>
                <StatusBadge status={data.status} />
                <PriorityBadge priority={data.priority} />
                {data.sla_breached && <SlaBreachedBadge />}
              </>
            }
          />
          <div className="flex flex-col gap-4">
            <Card>
              <CardContent className="flex flex-col gap-4">
                <div>
                  <FieldHeading>Mô tả</FieldHeading>
                  <p className="whitespace-pre-wrap">{data.description}</p>
                </div>
                <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
                  <dt className="text-muted-foreground">Phân loại</dt>
                  <dd>{categoryText(data.category, data.subcategory)}</dd>
                  <dt className="text-muted-foreground">Nhóm xử lý</dt>
                  <dd>{groupLabel(data.assigned_group)}</dd>
                  <dt className="text-muted-foreground">Hạn xử lý</dt>
                  <dd className="tabular-nums">{formatDateTime(data.sla_resolve_due)}</dd>
                  <dt className="text-muted-foreground">Tạo lúc</dt>
                  <dd className="tabular-nums">{formatDateTime(data.created_at)}</dd>
                  <dt className="text-muted-foreground">Xác minh người yêu cầu</dt>
                  <dd>{verificationLabel(data.requester_verification)}</dd>
                </dl>
                <AiSummary text={data.agent_summary} label={data.agent_summary_label} unlessSameAs={data.description} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Lịch sử</CardTitle>
              </CardHeader>
              <CardContent>
                <EventList events={data.events} />
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </PageShell>
  );
}
