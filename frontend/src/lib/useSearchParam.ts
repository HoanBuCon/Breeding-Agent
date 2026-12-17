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
