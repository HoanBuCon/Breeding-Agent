import { describe, expect, it } from "vitest";
import type { Message, MessagePage } from "@/api/types";
import { appendOlderPage, mergeNewestPage, type History } from "./history";

const message = (seq: number) =>
  ({ seq, role: "user", content: "x", created_at: "2026-12-16T08:00:00Z", citations: [] }) as Message;
const page = (seqs: number[], hasMore: boolean): MessagePage => ({ items: seqs.map(message), has_more: hasMore });

const loaded = (...pages: MessagePage[]): History => ({
  pages,
  pageParams: pages.map((p, i) => (i === 0 ? undefined : p.items.at(-1)!.seq + 1)),
});

describe("mergeNewestPage", () => {
  it("keeps what is known when a slower, older answer arrives last", () => {
    const known = loaded(page([7, 8, 9], true), page([4, 5, 6], true));
    expect(mergeNewestPage(known, page([6, 7, 8], true))).toBe(known);
    expect(mergeNewestPage(known, page([], false))).toBe(known);
  });
});

describe("appendOlderPage", () => {
  it("leaves out a page asked for a place the history no longer ends at", () => {
    const current = loaded(page([20, 21, 22], true));
    expect(appendOlderPage(current, page([4, 5, 6], true), 7)).toBe(current);
  });
});
