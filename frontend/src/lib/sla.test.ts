import { expect, it } from "vitest";
import { readSla } from "./sla";

const NOW = new Date("2026-12-18T08:00:00Z");
const CREATED = "2026-12-18T00:00:00Z";
const at = (hoursFromNow: number) => new Date(NOW.getTime() + hoursFromNow * 3_600_000).toISOString();
const read = (overrides: Partial<Parameters<typeof readSla>[0]> = {}) =>
  readSla({ status: "in_progress", due: at(2), createdAt: CREATED, breached: false, ...overrides }, NOW);

it("counts the time left, and warns under a quarter of the window", () => {
  expect(read({ due: at(3) })).toMatchObject({ text: "còn 3 giờ", tone: "normal" });
  expect(read({ due: at(1) }).tone).toBe("warning");
});

it("is overdue past the deadline, or as soon as the server says so", () => {
  expect(read({ due: at(-26) })).toEqual({ kind: "overdue", text: "quá hạn 1 ngày", tone: "danger" });
  expect(read({ due: at(5), breached: true }).kind).toBe("overdue");
});

it("does not count a ticket that ended or waits for somebody else", () => {
  expect(read({ status: "resolved", due: at(-100) }).kind).toBe("stopped");
  expect(read({ status: "pending_user", due: at(-100) }).kind).toBe("paused");
});
