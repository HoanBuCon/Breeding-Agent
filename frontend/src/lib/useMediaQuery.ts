import { useCallback, useSyncExternalStore } from "react";

/** A phone: the menu is a bar at the bottom. The limits are Tailwind's `md`, `lg` and `xl` (UI_DESIGN 4.2). */
export const NARROW_QUERY = "(max-width: 767px)";
/** A phone or a tablet: the side menu starts as icons. */
export const COMPACT_QUERY = "(max-width: 1023px)";
/** Too narrow for a table of seven columns or more beside the open menu: it is shown as a list. */
export const LIST_QUERY = "(max-width: 1279px)";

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
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia?.(query).matches ?? false,
    () => false,
  );
}
