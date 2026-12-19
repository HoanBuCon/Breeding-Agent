import { useQuery } from "@tanstack/react-query";
import { useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import { api, type MyTicketsFilter } from "@/api/endpoints";
import type { MySortKey, TicketPage, TicketStatus, TicketSummary } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { Pager } from "@/components/Pager";
import { PageShell } from "@/components/Shared";
import { EmptyState, ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { PriorityBadge, SlaBreachedBadge, StatusBadge } from "@/components/TicketBadges";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { RowLink, SortableTableHead, Table, TableCell, TableRow, TruncatedText } from "@/components/ui/table";
import type { ListReturnState } from "@/lib/breadcrumb";
import { formatDateTime, STATUSES, statusLabel } from "@/lib/format";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { useSort, type SortState } from "@/lib/sort";
import { NARROW_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useClearFilters, useFilterUpdate, usePage, usePageSize, useSearchParam } from "@/lib/useSearchParam";
import { BACK_TO_LIST } from "./paths";

const FILTER_PARAMS = ["status"];
const SORT_KEYS = ["number", "subject", "status", "priority", "updated_at"] as const satisfies readonly MySortKey[];

interface TicketTableProps {
  tickets: readonly TicketSummary[];
  busy: boolean;
  sort: SortState<MySortKey> | null;
  onSort: (key: MySortKey) => void;
}

function TicketTable({ tickets, busy, sort, onSort }: TicketTableProps) {
  const head = (key: MySortKey, title: string, numeric?: boolean) => (
    <SortableTableHead direction={sort?.key === key ? sort.order : null} onSort={() => onSort(key)} numeric={numeric}>
      {title}
    </SortableTableHead>
  );
  return (
    <Table label="Danh sách ticket của tôi" busy={busy}>
      <thead>
        <tr>
          {head("number", "Mã")}
          {head("subject", "Tiêu đề")}
          {head("status", "Trạng thái")}
          {head("priority", "Ưu tiên")}
          {head("updated_at", "Cập nhật", true)}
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
  const { pathname, search } = useLocation();
  const state: ListReturnState = { from: pathname + search };
  return (
    <ul className="relative flex min-h-0 flex-col gap-3 overflow-y-auto">
      {tickets.map((ticket) => (
        <li key={ticket.number}>
          <Link to={`/tickets/${ticket.number}`} state={state} className="flex flex-col gap-2 rounded-md border border-border bg-card p-3">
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
  const { pageSize, setPageSize } = usePageSize();
  const { page, offset, goToPage } = usePage(pageSize);
  const { sort, toggle } = useSort(SORT_KEYS);
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const narrow = useMediaQuery(NARROW_QUERY);
  const statusSelect = useRef<HTMLSelectElement>(null);
  const filter: MyTicketsFilter = {
    status: (status || undefined) as TicketStatus | undefined,
    sort: sort?.key,
    order: sort?.order,
    limit: pageSize,
    offset,
  };
  const tickets = useQuery({
    queryKey: ["tickets", "mine", filter],
    queryFn: () => api.myTickets(filter),
    placeholderData: keepRowsOfSameList<TicketPage>(filter),
  });
  const total = tickets.data?.total ?? 0;
  const items = tickets.data?.items ?? [];
  const hasNothingYet = tickets.isSuccess && total === 0 && !status;
  const noMatch = tickets.isSuccess && total === 0 && Boolean(status);
  return (
    <PageShell title="Ticket của tôi" fill>
      {!hasNothingYet && (
        <>
          <label className="mb-3 flex shrink-0 items-center gap-2">
            Trạng thái
            <Select ref={statusSelect} className="w-52" value={status} onChange={(e) => changeFilter({ status: e.target.value })}>
              <option value="">Tất cả</option>
              {STATUSES.map((value) => (
                <option key={value} value={value}>
                  {statusLabel(value)}
                </option>
              ))}
            </Select>
          </label>
          <FilterChips
            chips={status ? [{ id: "status", label: `Trạng thái: ${statusLabel(status)}` }] : []}
            onRemove={() => changeFilter({ status: "" })}
            onClear={clearFilters}
            fallbackFocus={statusSelect}
            hideClearAll={noMatch}
          />
        </>
      )}
      {tickets.isPending && <TableSkeleton columns={5} />}
      {tickets.isError && <ErrorState error={tickets.error} onRetry={() => void tickets.refetch()} backTo={BACK_TO_LIST} />}
      {noMatch && <NoMatchState subject="ticket" onClear={clearFilters} />}
      {hasNothingYet && (
        <EmptyState
          title="Bạn chưa có yêu cầu nào."
          hint="Hãy mô tả vấn đề trong khung chat để bắt đầu."
          action={
            <Button asChild>
              <Link to="/chat">Mở khung chat</Link>
            </Button>
          }
        />
      )}
      {items.length > 0 &&
        (narrow ? <TicketCards tickets={items} /> : <TicketTable tickets={items} busy={tickets.isPlaceholderData} sort={sort} onSort={toggle} />)}
      {tickets.isSuccess && (
        <Pager page={page} pageSize={pageSize} total={total} onPageChange={goToPage} onPageSizeChange={setPageSize} loading={tickets.isPlaceholderData} />
      )}
    </PageShell>
  );
}
