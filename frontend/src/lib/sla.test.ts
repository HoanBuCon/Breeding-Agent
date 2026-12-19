import { describe, expect, it } from "vitest";
import { readSla } from "./sla";

const NOW = new Date("2026-12-18T08:00:00Z");
const CREATED = "2026-12-18T00:00:00Z";
const at = (hoursFromNow: number) => new Date(NOW.getTime() + hoursFromNow * 3_600_000).toISOString();
const read = (overrides: Partial<Parameters<typeof readSla>[0]> = {}) =>
  readSla({ status: "in_progress", due: at(2), createdAt: CREATED, breached: false, ...overrides }, NOW);

describe("readSla", () => {
  it("counts the time left in the largest whole unit", () => {
    expect(read({ due: at(2.5) }).text).toBe("còn 2 giờ");
    expect(read({ due: at(30) }).text).toBe("còn 1 ngày");
    expect(read({ due: at(24 * 4 + 5) }).text).toBe("còn 4 ngày");
    expect(read({ due: at(50 / 60) }).text).toBe("còn 50 phút");
    expect(read({ due: new Date(NOW.getTime() + 30_000).toISOString() }).text).toBe("còn dưới 1 phút");
  });

  it("counts the time past the deadline as overdue, in danger tone", () => {
    expect(read({ due: at(-26) })).toEqual({ kind: "overdue", text: "quá hạn 1 ngày", tone: "danger" });
    expect(read({ due: at(-3) }).text).toBe("quá hạn 3 giờ");
    expect(read({ due: at(0) }).kind).toBe("overdue");
  });

  it("is overdue when the server flagged the breach even if the deadline is ahead", () => {
    expect(read({ due: at(5), breached: true })).toEqual({ kind: "overdue", text: "quá hạn", tone: "danger" });
  });

  it("warns under a quarter of the time of the whole window", () => {
    expect(read({ due: at(1) }).tone).toBe("warning");
    expect(read({ due: at(3) }).tone).toBe("normal");
  });

  it.each(["resolved", "closed", "rejected", "cancelled"])("does not count a %s ticket", (status) => {
    expect(read({ status, due: at(-100) })).toEqual({ kind: "stopped", text: "Đã dừng tính", tone: "normal" });
  });

  it.each(["pending_user", "pending_approval"])("shows %s as paused, not as a countdown", (status) => {
    expect(read({ status, due: at(-100) })).toEqual({ kind: "paused", text: "Tạm dừng", tone: "normal" });
  });

  it("does not guess when the deadline is not a date", () => {
    expect(read({ due: "later" }).text).toBe("Không rõ");
  });
});
