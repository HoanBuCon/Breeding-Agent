import { useQuery } from "@tanstack/react-query";
import { useRef } from "react";
import { Link } from "react-router-dom";
import { api, type MyTicketsFilter } from "@/api/endpoints";
import type { MySortKey, TicketPage, TicketStatus, TicketSummary } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { Pager } from "@/components/Pager";
import { RowLinkEntry, RowList } from "@/components/Lists";
import { PageHeader, PageShell } from "@/components/Shared";
import { EmptyState, ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { PriorityBadge, SlaBreachedBadge, StatusBadge } from "@/components/TicketBadges";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { RowLink, SortableTableHead, Table, TableCell, TableRow, TruncatedText } from "@/components/ui/table";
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

function TicketRows({ tickets, busy }: { tickets: readonly TicketSummary[]; busy: boolean }) {
  return (
    <RowList label="Danh sách ticket của tôi" busy={busy}>
      {tickets.map((ticket) => (
        <RowLinkEntry key={ticket.number} to={`/tickets/${ticket.number}`}>
          <span className="flex flex-wrap items-center gap-x-3 text-cell">
            <span className="font-medium tabular-nums">{ticket.number}</span>
            <PriorityBadge priority={ticket.priority} />
            <StatusBadge status={ticket.status} />
            {ticket.sla_breached && <SlaBreachedBadge />}
          </span>
          <span className="line-clamp-2">{ticket.subject}</span>
          <span className="text-xs text-muted-foreground tabular-nums">Cập nhật {formatDateTime(ticket.updated_at)}</span>
        </RowLinkEntry>
      ))}
    </RowList>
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
    <PageShell fill>
      <PageHeader title="Ticket">
        {!hasNothingYet && (
          <label className="flex items-center gap-2 text-cell">
            Trạng thái
            <Select ref={statusSelect} value={status} onChange={(e) => changeFilter({ status: e.target.value })}>
              <option value="">Tất cả</option>
              {STATUSES.map((value) => (
                <option key={value} value={value}>
                  {statusLabel(value)}
                </option>
              ))}
            </Select>
          </label>
        )}
      </PageHeader>
      {!hasNothingYet && (
        <FilterChips
          chips={status ? [{ id: "status", label: `Trạng thái: ${statusLabel(status)}` }] : []}
          onRemove={() => changeFilter({ status: "" })}
          onClear={clearFilters}
          fallbackFocus={statusSelect}
          hideClearAll={noMatch}
          className="px-(--page-gutter) pb-2"
        />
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
        (narrow ? <TicketRows tickets={items} busy={tickets.isPlaceholderData} /> : <TicketTable tickets={items} busy={tickets.isPlaceholderData} sort={sort} onSort={toggle} />)}
      {tickets.isSuccess && (
        <Pager page={page} pageSize={pageSize} total={total} onPageChange={goToPage} onPageSizeChange={setPageSize} loading={tickets.isPlaceholderData} className="mt-auto" />
      )}
    </PageShell>
  );
}
