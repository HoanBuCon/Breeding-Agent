import { describe, expect, it } from "vitest";
import type { Message, MessagePage } from "@/api/types";
import {
  allMessages,
  appendOlderPage,
  mergeNewestPage,
  nextOlderParam,
  olderPageParam,
  splitHistory,
  type History,
} from "./history";

const message = (seq: number) =>
  ({ seq, role: "user", content: "x", created_at: "2026-12-16T08:00:00Z", citations: [] }) as Message;
const page = (seqs: number[], hasMore: boolean): MessagePage => ({ items: seqs.map(message), has_more: hasMore });

describe("olderPageParam", () => {
  it("asks for the messages before the oldest one shown, while older ones exist", () => {
    expect(olderPageParam(page([51, 52, 53], true))).toBe(51);
  });
  it("asks for nothing once the beginning of the history is reached", () => {
    expect(olderPageParam(page([1, 2], false))).toBeUndefined();
  });
});

describe("splitHistory", () => {
  it("puts the pages in reading order, oldest first, with the first page apart", () => {
    const pages = [page([5, 6], true), page([3, 4], true), page([1, 2], false)];
    const split = splitHistory(pages);
    expect(split.newest.map((m) => m.seq)).toEqual([5, 6]);
    expect(split.older.map((m) => m.seq)).toEqual([1, 2, 3, 4]);
    expect(allMessages(split).map((m) => m.seq)).toEqual([1, 2, 3, 4, 5, 6]);
  });
  it("leaves the pages it was given as they were", () => {
    const pages = [page([3], true), page([1], false)];
    splitHistory(pages);
    expect(pages.map((p) => p.items[0]?.seq)).toEqual([3, 1]);
  });
  it("is empty before anything is loaded", () => {
    expect(allMessages(splitHistory(undefined))).toEqual([]);
  });
});

const loaded = (...pages: MessagePage[]): History => ({
  pages,
  pageParams: pages.map((p, i) => (i === 0 ? undefined : p.items.at(-1)!.seq + 1)),
});
const seqsOf = (history: History) => allMessages(splitHistory(history.pages)).map((m) => m.seq);

describe("mergeNewestPage", () => {
  it("adds the new messages after the known ones and keeps every older page", () => {
    const merged = mergeNewestPage(loaded(page([7, 8, 9], true), page([4, 5, 6], true)), page([8, 9, 10, 11], true));
    expect(seqsOf(merged)).toEqual([4, 5, 6, 7, 8, 9, 10, 11]);
    expect(merged.pages).toHaveLength(3);
    expect(merged.pages[0]!.items.map((m) => m.seq)).toEqual([8, 9, 10, 11]);
  });
  it("keeps the older page as the one the next older request starts from", () => {
    const merged = mergeNewestPage(loaded(page([7, 8, 9], true), page([4, 5, 6], true)), page([8, 9, 10, 11], true));
    const oldest = merged.pages.at(-1)!;
    expect(olderPageParam(oldest)).toBe(4);
  });
  it("drops the pages the fresh one covers, and reads has_more from the fresh page when nothing older is left", () => {
    const merged = mergeNewestPage(loaded(page([4, 5, 6], true)), page([2, 3, 4, 5, 6, 7], false));
    expect(seqsOf(merged)).toEqual([2, 3, 4, 5, 6, 7]);
    expect(merged.pages).toHaveLength(1);
    expect(merged.pages[0]!.has_more).toBe(false);
  });
  it("leaves no repeat when the fresh page starts inside an older page", () => {
    const merged = mergeNewestPage(loaded(page([7, 8, 9], true), page([4, 5, 6], true)), page([6, 7, 8, 9, 10], true));
    expect(seqsOf(merged)).toEqual([4, 5, 6, 7, 8, 9, 10]);
  });
  it("starts again from the fresh page when it does not reach back to what was known, so no hole is left", () => {
    const merged = mergeNewestPage(loaded(page([7, 8, 9], true), page([4, 5, 6], true)), page([20, 21, 22], true));
    expect(seqsOf(merged)).toEqual([20, 21, 22]);
    expect(merged.pages[0]!.has_more).toBe(true);
  });
  it("takes the fresh page as it is when nothing was loaded", () => {
    expect(seqsOf(mergeNewestPage(undefined, page([1, 2], false)))).toEqual([1, 2]);
    expect(seqsOf(mergeNewestPage(loaded(page([], false)), page([1, 2], false)))).toEqual([1, 2]);
  });
  it("keeps what is known when a slower, older answer arrives last", () => {
    const known = loaded(page([7, 8, 9], true), page([4, 5, 6], true));
    expect(mergeNewestPage(known, page([6, 7, 8], true))).toBe(known);
    expect(mergeNewestPage(known, page([], false))).toBe(known);
  });
  it("does not change the history it was given", () => {
    const before = loaded(page([7, 8, 9], true), page([4, 5, 6], true));
    mergeNewestPage(before, page([8, 9, 10], true));
    expect(seqsOf(before)).toEqual([4, 5, 6, 7, 8, 9]);
  });
});

describe("appendOlderPage", () => {
  it("puts the page below the oldest one and moves the next request to its start", () => {
    const merged = appendOlderPage(loaded(page([7, 8, 9], true)), page([4, 5, 6], true), 7);
    expect(seqsOf(merged)).toEqual([4, 5, 6, 7, 8, 9]);
    expect(nextOlderParam(merged)).toBe(4);
  });
  it("ends the history at its first page", () => {
    expect(nextOlderParam(appendOlderPage(loaded(page([4, 5], true)), page([1, 2, 3], false), 4))).toBeUndefined();
  });
  it("leaves out a page asked for a place the history no longer ends at", () => {
    const current = loaded(page([20, 21, 22], true));
    expect(appendOlderPage(current, page([4, 5, 6], true), 7)).toBe(current);
  });
  it("knows nothing is older in an empty or finished history", () => {
    expect(nextOlderParam(undefined)).toBeUndefined();
    expect(nextOlderParam(loaded(page([1, 2], false)))).toBeUndefined();
  });
});
