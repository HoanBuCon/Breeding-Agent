import { useQuery } from "@tanstack/react-query";
import { useRef } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { TraceFilter, TraceList, TraceListItem } from "@/api/types";
import { FilterChips } from "@/components/FilterChips";
import { FilterPanel } from "@/components/FilterPanel";
import { ListBody, emptinessOf } from "@/components/ListBody";
import { RowLinkEntry, RowList } from "@/components/Lists";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmptyState } from "@/components/States";
import { RowLink, Table, TableCell, TableHead, TableRow, TruncatedText } from "@/components/ui/table";
import { formatDateTime } from "@/lib/format";
import { keepRowsOfSameList } from "@/lib/pagedQuery";
import { BACK_TO, tracePath } from "@/lib/routes";
import { COMPACT_QUERY, useMediaQuery } from "@/lib/useMediaQuery";
import { useClearFilters, useFilterUpdate, useListPaging, useSearchParamValues } from "@/lib/useSearchParam";
import { chipsOf, FILTER_PARAMS, traceQuery, type FilterName, type FilterValues } from "./filters";
import { IdentityBadge, identityText } from "./Identity";
import { formatCost, formatCount } from "./labels";
import { TraceFilterBar } from "./TraceFilterBar";

function ConversationRow({ item }: { item: TraceListItem }) {
  return (
    <TableRow>
      <TableCell className="whitespace-nowrap tabular-nums">
        <RowLink to={tracePath(item.public_id)} fullText={item.public_id}>
          <time dateTime={item.started_at}>{formatDateTime(item.started_at)}</time>
        </RowLink>
      </TableCell>
      <TableCell>
        <TruncatedText text={identityText(item.identity)} className="max-w-48 2xl:max-w-96" />
      </TableCell>
      <TableCell>
        <IdentityBadge identity={item.identity} />
      </TableCell>
      <TableCell numeric>{formatCount(item.turns)}</TableCell>
      <TableCell numeric>{formatCount(item.tool_calls)}</TableCell>
      <TableCell numeric className={item.blocked_calls > 0 ? "font-semibold text-warning" : undefined}>
        {formatCount(item.blocked_calls)}
      </TableCell>
      <TableCell numeric className="whitespace-nowrap">
        {formatCost(item.cost_usd, item.unpriced_calls)}
      </TableCell>
    </TableRow>
  );
}

interface ConversationsProps {
  items: TraceListItem[];
  busy: boolean;
}

function ConversationRows({ items, busy }: ConversationsProps) {
  return (
    <RowList label="Danh sách hội thoại" busy={busy}>
      {items.map((item) => (
        <RowLinkEntry key={item.public_id} to={tracePath(item.public_id)}>
          <span className="flex flex-wrap items-center gap-x-3 text-cell">
            <time dateTime={item.started_at} className="font-medium tabular-nums">
              {formatDateTime(item.started_at)}
            </time>
            <IdentityBadge identity={item.identity} />
          </span>
          <span>{identityText(item.identity)}</span>
          <span className="text-xs text-muted-foreground tabular-nums">
            {formatCount(item.turns)} lượt, {formatCount(item.tool_calls)} lời gọi công cụ,{" "}
            {formatCount(item.blocked_calls)} bị chặn, {formatCost(item.cost_usd, item.unpriced_calls)}
          </span>
        </RowLinkEntry>
      ))}
    </RowList>
  );
}

function ConversationTable({ items, busy }: ConversationsProps) {
  return (
    <Table label="Danh sách hội thoại" busy={busy}>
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
  );
}

export function TraceListPage() {
  const values: FilterValues = useSearchParamValues(FILTER_PARAMS);
  const paging = useListPaging();
  const changeFilter = useFilterUpdate();
  const clearFilters = useClearFilters(FILTER_PARAMS);
  const firstControl = useRef<HTMLInputElement>(null);
  const asList = useMediaQuery(COMPACT_QUERY);

  const filter: TraceFilter = { ...traceQuery(values), limit: paging.pageSize, offset: paging.offset };
  const list = useQuery({
    queryKey: queryKeys.traceList(filter),
    queryFn: () => api.traceList(filter),
    placeholderData: keepRowsOfSameList<TraceList>(filter),
  });
  const chips = chipsOf(values);
  const filtered = chips.length > 0;
  const { nothingYet, noMatch } = emptinessOf(list, filtered);

  return (
    <PageShell fill growOnNarrow>
      <PageHeader
        title="Trace hội thoại"
        description="Xem lại trợ lý AI đã làm gì trong từng hội thoại: gọi công cụ nào, được phép hay bị chặn, theo quy tắc nào."
      >
        {!nothingYet && (
          <FilterPanel active={chips.length}>
            <TraceFilterBar
              values={values}
              firstControl={firstControl}
              onChange={(name: FilterName, value) => changeFilter({ [name]: value })}
            />
          </FilterPanel>
        )}
      </PageHeader>
      {!nothingYet && (
        <FilterChips
          chips={chips}
          onRemove={(id) => changeFilter({ [id]: "" })}
          onClear={clearFilters}
          fallbackFocus={firstControl}
          hideClearAll={noMatch}
          className="px-(--page-gutter) pb-2"
        />
      )}
      <ListBody
        list={list}
        columns={7}
        paging={paging}
        filters={{ active: filtered, subject: "hội thoại", onClear: clearFilters }}
        backTo={BACK_TO.desk}
        empty={<EmptyState title="Chưa có hội thoại nào." hint="Hội thoại với trợ lý AI sẽ hiện ở đây." />}
      >
        {(items, busy) =>
          asList ? <ConversationRows items={items} busy={busy} /> : <ConversationTable items={items} busy={busy} />
        }
      </ListBody>
    </PageShell>
  );
}
