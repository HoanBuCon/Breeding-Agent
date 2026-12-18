import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

/** Several query-string values in one update; an empty string removes the key. Separate setters would overwrite each other. */
export function useUpdateSearchParams(): (updates: Readonly<Record<string, string>>) => void {
  const [, setParams] = useSearchParams();
  return useCallback(
    (updates) =>
      setParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          for (const [name, value] of Object.entries(updates)) {
            if (value) next.set(name, value);
            else next.delete(name);
          }
          return next;
        },
        { replace: true },
      ),
    [setParams],
  );
}

/** One query-string value as state, so a filter survives reload and can be linked. */
export function useSearchParam(name: string): [string, (value: string) => void] {
  const [params] = useSearchParams();
  const update = useUpdateSearchParams();
  const set = useCallback((value: string) => update({ [name]: value }), [name, update]);
  return [params.get(name) ?? "", set];
}

export function useClearSearchParams(names: readonly string[]): () => void {
  const update = useUpdateSearchParams();
  return useCallback(() => update(Object.fromEntries(names.map((name) => [name, ""]))), [names, update]);
}

const PAGE_PARAM = "page";
/** The server refuses a larger `offset` (HO-013). */
export const MAX_PAGE_OFFSET = 1_000_000;

/** The URL counts pages from 1. Anything but plain digits means the first page, and a huge number stops where the server still accepts the offset. */
export function parsePage(param: string, pageSize: number): number {
  if (!/^\d+$/.test(param)) return 0;
  const lastAcceptedPage = Math.floor(MAX_PAGE_OFFSET / pageSize);
  return Math.min(Math.max(Number(param) - 1, 0), lastAcceptedPage);
}

/** The page of a list as a zero-based number kept in the URL, with the offset the API wants. */
export function usePage(pageSize: number): { page: number; offset: number; goToPage: (page: number) => void } {
  const [param] = useSearchParam(PAGE_PARAM);
  const update = useUpdateSearchParams();
  const page = parsePage(param, pageSize);
  const goToPage = useCallback((target: number) => update({ [PAGE_PARAM]: target <= 0 ? "" : String(target + 1) }), [update]);
  return { page, offset: page * pageSize, goToPage };
}

/** Changing a filter must not leave the user on a page the new result does not have. */
export function useFilterUpdate(): (updates: Readonly<Record<string, string>>) => void {
  const update = useUpdateSearchParams();
  return useCallback((updates) => update({ ...updates, [PAGE_PARAM]: "" }), [update]);
}

/** Clears the filters and returns to the first page in one URL update. */
export function useClearFilters(names: readonly string[]): () => void {
  const update = useUpdateSearchParams();
  return useCallback(() => update(Object.fromEntries([...names, PAGE_PARAM].map((name) => [name, ""]))), [names, update]);
}
