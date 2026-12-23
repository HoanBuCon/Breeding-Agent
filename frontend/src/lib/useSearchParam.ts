import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { PAGE_MAX_OFFSET } from "./limits";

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

/** Several query-string values at once, each empty when absent. */
export function useSearchParamValues<Name extends string>(names: readonly Name[]): Record<Name, string> {
  const [params] = useSearchParams();
  return Object.fromEntries(names.map((name) => [name, params.get(name) ?? ""])) as Record<Name, string>;
}

const PAGE_PARAM = "page";

/** The URL counts pages from 1. Anything but plain digits means the first page, and a huge number stops where the server still accepts the offset. */
export function parsePage(param: string, pageSize: number): number {
  if (!/^\d+$/.test(param)) return 0;
  const lastAcceptedPage = Math.floor(PAGE_MAX_OFFSET / pageSize);
  return Math.min(Math.max(Number(param) - 1, 0), lastAcceptedPage);
}

/** The sizes a list offers; the server accepts at most 100 (HO-013). */
export const PAGE_SIZES = [25, 50, 100] as const;
export const DEFAULT_PAGE_SIZE = PAGE_SIZES[0];
const SIZE_PARAM = "size";

/** Any value but one of the offered sizes means the default, so a hand-edited address cannot ask for more than the server gives. */
export function parsePageSize(param: string): number {
  return PAGE_SIZES.find((size) => String(size) === param) ?? DEFAULT_PAGE_SIZE;
}

/** The rows per page of a list, kept in the URL; a change returns to the first page. */
export function usePageSize(): { pageSize: number; setPageSize: (size: number) => void } {
  const [param] = useSearchParam(SIZE_PARAM);
  const update = useUpdateSearchParams();
  const setPageSize = useCallback(
    (size: number) => update({ [SIZE_PARAM]: size === DEFAULT_PAGE_SIZE ? "" : String(size), [PAGE_PARAM]: "" }),
    [update],
  );
  return { pageSize: parsePageSize(param), setPageSize };
}

/** The page of a list as a zero-based number kept in the URL, with the offset the API wants. */
export function usePage(pageSize: number): { page: number; offset: number; goToPage: (page: number) => void } {
  const [param] = useSearchParam(PAGE_PARAM);
  const update = useUpdateSearchParams();
  const page = parsePage(param, pageSize);
  const goToPage = useCallback(
    (target: number) => update({ [PAGE_PARAM]: target <= 0 ? "" : String(target + 1) }),
    [update],
  );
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
  return useCallback(
    () => update(Object.fromEntries([...names, PAGE_PARAM].map((name) => [name, ""]))),
    [names, update],
  );
}

/** Which part of a list is on screen, all of it in the URL. */
export function useListPaging() {
  const { pageSize, setPageSize } = usePageSize();
  return { pageSize, setPageSize, ...usePage(pageSize) };
}
export type ListPaging = ReturnType<typeof useListPaging>;
