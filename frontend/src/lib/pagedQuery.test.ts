import { describe, expect, it } from "vitest";
import { keepRowsOfSameList } from "./pagedQuery";

const rows = { items: ["a"], total: 60 };
const queryOf = (filter: object) => ({ queryKey: ["tickets", "mine", filter] as const });

describe("keepRowsOfSameList", () => {
  it("keeps the previous rows when only the offset changes", () => {
    const keep = keepRowsOfSameList<typeof rows>({ status: "new", limit: 25, offset: 25 });
    expect(keep(rows, queryOf({ status: "new", limit: 25, offset: 0 }))).toBe(rows);
  });

  it("keeps them while only the order or the page size changes, so the control just used stays on screen", () => {
    const keep = keepRowsOfSameList<typeof rows>({
      status: "new",
      limit: 50,
      offset: 0,
      sort: "priority",
      order: "desc",
    });
    expect(keep(rows, queryOf({ status: "new", limit: 25, offset: 50 }))).toBe(rows);
    expect(keep(rows, queryOf({ status: "new", limit: 50, offset: 0, sort: "subject" }))).toBe(rows);
  });

  it.each([
    [{ status: "closed", limit: 25, offset: 0 }],
    [{ status: "new", limit: 25, offset: 0, q: "vpn" }],
    [{ limit: 25, offset: 0 }],
  ])("drops them when the filter differs: %j", (previous) => {
    const keep = keepRowsOfSameList<typeof rows>({ status: "new", limit: 25, offset: 25 });
    expect(keep(rows, queryOf(previous))).toBeUndefined();
  });

  it("has nothing to keep before the first load", () => {
    const keep = keepRowsOfSameList<typeof rows>({ limit: 25, offset: 0 });
    expect(keep(undefined, undefined)).toBeUndefined();
  });
});
