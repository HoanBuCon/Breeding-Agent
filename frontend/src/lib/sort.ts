import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { useUpdateSearchParams } from "./useSearchParam";

export type SortOrder = "asc" | "desc";

export interface SortState<Key extends string> {
  key: Key;
  order: SortOrder;
}

const SORT_PARAM = "sort";
const ORDER_PARAM = "order";
const DESCENDING = "desc";

/** A key the list does not offer is ignored, so a stale or hand-edited address shows the default order. */
export function parseSort<Key extends string>(
  sort: string,
  order: string,
  allowed: readonly Key[],
): SortState<Key> | null {
  const key = allowed.find((candidate) => candidate === sort);
  return key === undefined ? null : { key, order: order === DESCENDING ? "desc" : "asc" };
}

/** Three states per column: not sorted, ascending, descending, then back to not sorted. */
export function nextSort<Key extends string>(current: SortState<Key> | null, key: Key): SortState<Key> | null {
  if (current?.key !== key) return { key, order: "asc" };
  return current.order === "asc" ? { key, order: "desc" } : null;
}

/** The sort of a list as it is kept in the URL; a change returns to the first page. */
export function useSort<Key extends string>(
  allowed: readonly Key[],
): { sort: SortState<Key> | null; toggle: (key: Key) => void } {
  const [params] = useSearchParams();
  const update = useUpdateSearchParams();
  const sort = parseSort(params.get(SORT_PARAM) ?? "", params.get(ORDER_PARAM) ?? "", allowed);
  const toggle = useCallback(
    (key: Key) => {
      const next = nextSort(sort, key);
      update({ [SORT_PARAM]: next?.key ?? "", [ORDER_PARAM]: next?.order === "desc" ? DESCENDING : "", page: "" });
    },
    [sort, update],
  );
  return { sort, toggle };
}
