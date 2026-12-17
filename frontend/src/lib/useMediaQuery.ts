import { useCallback, useSyncExternalStore } from "react";

export const NARROW_QUERY = "(max-width: 767px)";

/** False where the browser cannot answer, so tests and old browsers get the wide layout. */
export function useMediaQuery(query: string): boolean {
  const subscribe = useCallback(
    (notify: () => void) => {
      const list = window.matchMedia?.(query);
      list?.addEventListener("change", notify);
      return () => list?.removeEventListener("change", notify);
    },
    [query],
  );
  return useSyncExternalStore(subscribe, () => window.matchMedia?.(query).matches ?? false, () => false);
}
