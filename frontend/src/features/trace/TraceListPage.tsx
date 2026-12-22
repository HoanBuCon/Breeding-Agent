import { useQuery } from "@tanstack/react-query";
import { useRef } from "react";
import { api } from "@/api/endpoints";
import type { TraceFilter } from "@/api/endpoints";
import type { TraceList, TraceListItem } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { Pager } from "@/components/Pager";
import { PageShell } from "@/components/Shared";
import { EmptyState, ErrorState, NoMatchState, TableSkeleton } from "@/components/States";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { useClearFilters, useFilterUpdate, usePage, usePageSize, useSearchParamValues } from "@/lib/useSearchParam";
import { chipsOf, FILTER_PARAMS, traceQuery, type FilterName, type FilterValues } from "./filters";
import { IdentityBadge, identityText } from "./Identity";
import { formatCost, formatCount } from "./labels";
import { TraceFilterBar } from "./TraceFilterBar";

const BACK_TO_QUEUE = { to: "/desk", label: "Về hàng đợi" };

function ConversationRow({ item }: { item: TraceListItem }) {
  return (
    <TableRow>
      <TableCell className="whitespace-nowrap tabular-nums">
        <RowLink to={`/desk/trace/${encodeURIComponent(item.public_id)}`} fullText={item.public_id}>
          <time dateTime={item.started_at}>{formatDateTime(item.started_at)}</time>
        </RowLink>
      </TableCell>
      <TableCell>
        <TruncatedText text={identityText(item.identity)} className="max-w-48 2xl:max-w-96" />
      </TableCell>
      <TableCell><IdentityBadge identity={item.identity} /></TableCell>
      <TableCell numeric>{formatCount(item.turns)}</TableCell>
      <TableCell numeric>{formatCount(item.tool_calls)}</TableCell>
      <TableCell numeric className={item.blocked_calls > 0 ? "font-semibold text-warning" : undefined}>{formatCount(item.blocked_calls)}</TableCell>
      <TableCell numeric className="whitespace-nowrap">{formatCost(item.cost_usd, item.unpriced_calls)}</TableCell>
    </TableRow>
  );
}

export function TraceListPage() {
  const values: FilterValues = useSearchParamValues(FILTER_PARAMS);
  const { pageSize, setPageSize } = usePageSize();
  const { page, offset, goToPage } = usePage(pageSize);
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const firstControl = useRef<HTMLInputElement>(null);

  const filter: TraceFilter = { ...traceQuery(values), limit: pageSize, offset };
  const list = useQuery({
    queryKey: ["trace", filter],
    queryFn: () => api.traceList(filter),
    placeholderData: keepRowsOfSameList<TraceList>(filter),
  });
  const chips = chipsOf(values);
  const filtered = chips.length > 0;
  const total = list.data?.total ?? 0;
  const items = list.data?.items ?? [];
  const hasNothingYet = list.isSuccess && total === 0 && !filtered;
  const noMatch = list.isSuccess && total === 0 && filtered;

  return (
    <PageShell title="Trace hội thoại" wide fill growOnNarrow>
      <p className="mb-3 shrink-0 text-muted-foreground">
        Xem lại trợ lý AI đã làm gì trong từng hội thoại: gọi công cụ nào, được phép hay bị chặn, theo quy tắc nào.
      </p>
      {!hasNothingYet && (
        <>
          <TraceFilterBar values={values} firstControl={firstControl} onChange={(name: FilterName, value) => changeFilter({ [name]: value })} />
          <div className="mb-3 flex shrink-0 flex-wrap items-center gap-3">
            <FilterChips chips={chips} onRemove={(id) => changeFilter({ [id]: "" })} onClear={clearFilters} fallbackFocus={firstControl} hideClearAll={noMatch} />
          </div>
        </>
      )}
      {list.isPending && <TableSkeleton columns={7} />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} backTo={BACK_TO_QUEUE} />}
      {noMatch && <NoMatchState subject="hội thoại" onClear={clearFilters} />}
      {hasNothingYet && <EmptyState title="Chưa có hội thoại nào." hint="Hội thoại với trợ lý AI sẽ hiện ở đây." />}
      {items.length > 0 && (
        <Table label="Danh sách hội thoại" busy={list.isPlaceholderData}>
          <thead>
            <tr>
              <TableHead>Bắt đầu</TableHead>
              <TableHead>Người dùng</TableHead>
              <TableHead>Mức danh tính</TableHead>
              <TableHead numeric>Số lượt</TableHead>
              <TableHead numeric>Lời gọi công cụ</TableHead>
              <TableHead numeric>Bị chặn</TableHead>
              <TableHead numeric>Chi phí LLM</TableHead>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <ConversationRow key={item.public_id} item={item} />
            ))}
          </tbody>
        </Table>
      )}
      {list.isSuccess && (
        <Pager page={page} pageSize={pageSize} total={total} onPageChange={goToPage} onPageSizeChange={setPageSize} loading={list.isPlaceholderData} />
      )}
    </PageShell>
  );
}
