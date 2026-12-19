import { useEffect, type RefObject } from "react";

const HEADER_HEIGHT_VAR = "var(--header-height)";

/**
 * A sticky header under the app header covers whatever the browser scrolls into view for the focus
 * (WCAG 2.4.11), so the scroll padding of the page grows by its height while it is sticky.
 */
export function useStickyScrollPadding(element: RefObject<HTMLElement | null>): void {
  useEffect(() => {
    const target = element.current;
    if (!target || typeof ResizeObserver === "undefined") return;
    const root = document.documentElement;
    const apply = () => {
      const sticky = window.getComputedStyle(target).position === "sticky";
      root.style.scrollPaddingTop = sticky ? `calc(${HEADER_HEIGHT_VAR} + ${target.offsetHeight}px)` : "";
    };
    const observer = new ResizeObserver(apply);
    observer.observe(target);
    apply();
    return () => {
      observer.disconnect();
      root.style.scrollPaddingTop = "";
    };
  }, [element]);
}
