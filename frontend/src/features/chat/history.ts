import type { InfiniteData } from "@tanstack/react-query";
import type { Message, MessagePage } from "@/api/types";

export type History = InfiniteData<MessagePage, number | undefined>;

/** The history comes a page at a time, the newest page first; each older page ends just before the seq where the one after it begins. */
export function olderPageParam(page: MessagePage): number | undefined {
  return page.has_more ? page.items[0]?.seq : undefined;
}

/** Where the next older page starts, or undefined when the history is loaded back to its beginning. */
export function nextOlderParam(history: History | undefined): number | undefined {
  const oldest = history?.pages.at(-1);
  return oldest && olderPageParam(oldest);
}

/**
 * Adds the page fetched before `beforeSeq` below the oldest page. If the history changed while it was
 * on its way, so that it no longer ends where that page was asked for, the page does not fit and is left out.
 */
export function appendOlderPage(history: History, page: MessagePage, beforeSeq: number): History {
  if (nextOlderParam(history) !== beforeSeq) return history;
  return { pages: [...history.pages, page], pageParams: [...history.pageParams, beforeSeq] };
}

export interface SplitHistory {
  /** Messages of the pages loaded after the first, oldest first. */
  older: Message[];
  newest: Message[];
}

export function splitHistory(pages: readonly MessagePage[] | undefined): SplitHistory {
  const [first, ...rest] = pages ?? [];
  return { older: rest.reverse().flatMap((page) => page.items), newest: first?.items ?? [] };
}

export const allMessages = ({ older, newest }: SplitHistory): Message[] => [...older, ...newest];

/**
 * Puts a fresh copy of the newest page into the history without losing the older pages already
 * loaded. When the fresh page reaches back to a message already known, the pages join with no gap:
 * what the fresh page covers is replaced, what is older is kept. When more than a page of new
 * messages arrived, it does not reach back and the history starts again from the fresh page, since
 * a join would leave a hole between the two. A page older than what is known (two refreshes that
 * answered in the wrong order) changes nothing.
 */
export function mergeNewestPage(history: History | undefined, fresh: MessagePage): History {
  const restart: History = { pages: [fresh], pageParams: [undefined] };
  const knownNewest = history?.pages[0]?.items.at(-1)?.seq;
  const freshOldest = fresh.items[0]?.seq;
  if (history && knownNewest !== undefined && (fresh.items.at(-1)?.seq ?? 0) < knownNewest) return history;
  if (!history || knownNewest === undefined || freshOldest === undefined || freshOldest > knownNewest) return restart;
  const kept = history.pages
    .map((page) => ({ ...page, items: page.items.filter((message) => message.seq < freshOldest) }))
    .map((page, index) => ({ page, param: history.pageParams[index] }))
    .filter(({ page }) => page.items.length > 0);
  return {
    pages: [fresh, ...kept.map(({ page }) => page)],
    pageParams: [undefined, ...kept.map(({ param }) => param)],
  };
}
