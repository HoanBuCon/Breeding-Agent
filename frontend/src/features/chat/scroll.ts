/** UI_DESIGN 5.3: the log follows new content only while the reader is close to its end. */
export const NEAR_BOTTOM_PX = 80;

export interface ScrollMetrics {
  scrollHeight: number;
  scrollTop: number;
  clientHeight: number;
}

export function isNearBottom({ scrollHeight, scrollTop, clientHeight }: ScrollMetrics): boolean {
  return scrollHeight - scrollTop - clientHeight <= NEAR_BOTTOM_PX;
}

export type ScrollAction = "follow" | "notify";

/** Own messages always go to the end; others only when the reader has not scrolled away. */
export function decideScroll({ ownMessage, nearBottom }: { ownMessage: boolean; nearBottom: boolean }): ScrollAction {
  return ownMessage || nearBottom ? "follow" : "notify";
}
