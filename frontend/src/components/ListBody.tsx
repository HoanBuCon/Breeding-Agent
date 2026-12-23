import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Pager } from "@/components/Pager";
import { ErrorState, NoMatchState, TableSkeleton, type BackTo } from "@/components/States";
import type { ListPaging } from "@/lib/useSearchParam";

interface ListPage<Item> {
  items: Item[];
  total: number;
}

type ListQuery<Item> = UseQueryResult<ListPage<Item>>;

/** Why a loaded list shows no row: there is nothing at all, so filters have no use, or the filters match nothing. */
export function emptinessOf(list: ListQuery<unknown>, filtered: boolean) {
  const empty = list.isSuccess && list.data.total === 0;
  return { nothingYet: empty && !filtered, noMatch: empty && filtered };
}

interface ListBodyProps<Item> {
  list: ListQuery<Item>;
  /** Of the loading skeleton. */
  columns: number;
  paging: ListPaging;
  /** Left out by a list with no filter to clear. */
  filters?: {
    active: boolean;
    /** What the list holds, as in "Không có ticket nào khớp". */
    subject: string;
    onClear: () => void;
  };
  /** Where a list the person may not see leads back to. */
  backTo?: BackTo;
  /** Shown when there is nothing at all. */
  empty: ReactNode;
  children: (items: Item[], busy: boolean) => ReactNode;
}

/** What is under the filters of a list page: the skeleton, an error, an empty state or the rows, then the pager. */
export function ListBody<Item>({ list, columns, paging, filters, backTo, empty, children }: ListBodyProps<Item>) {
  const { nothingYet, noMatch } = emptinessOf(list, filters?.active ?? false);
  const items = list.data?.items ?? [];
  return (
    <>
      {list.isPending && <TableSkeleton columns={columns} />}
      {list.isError && <ErrorState error={list.error} onRetry={() => void list.refetch()} backTo={backTo} />}
      {noMatch && filters && <NoMatchState subject={filters.subject} onClear={filters.onClear} />}
      {nothingYet && empty}
      {items.length > 0 && children(items, list.isPlaceholderData)}
      {list.isSuccess && (
        <Pager
          page={paging.page}
          pageSize={paging.pageSize}
          total={list.data.total}
          onPageChange={paging.goToPage}
          onPageSizeChange={paging.setPageSize}
          loading={list.isPlaceholderData}
          className="mt-auto"
        />
      )}
    </>
  );
}
