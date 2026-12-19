import { describe, expect, it } from "vitest";
import { nextDeskAction } from "./nextAction";

const held = "NV0100";

describe("nextDeskAction", () => {
  it("triages a new ticket first, even when nobody holds it", () => {
    expect(nextDeskAction({ status: "new", assignee_code: null })).toEqual({ kind: "focus", label: "Phân loại ticket", target: "triage-heading" });
  });

  it("claims a ticket nobody holds", () => {
    expect(nextDeskAction({ status: "triaged", assignee_code: null })).toEqual({ kind: "claim", label: "Nhận ticket" });
    expect(nextDeskAction({ status: "in_progress", assignee_code: null })?.kind).toBe("claim");
  });

  it("starts a triaged ticket that is held", () => {
    expect(nextDeskAction({ status: "triaged", assignee_code: held })).toEqual({ kind: "start", label: "Bắt đầu xử lý" });
  });

  it.each(["in_progress", "pending_user", "resolved"])("goes on to the status of a %s ticket that is held", (status) => {
    expect(nextDeskAction({ status, assignee_code: held } as Parameters<typeof nextDeskAction>[0])).toEqual({
      kind: "focus",
      label: "Cập nhật trạng thái",
      target: "status-heading",
    });
  });

  it.each(["closed", "rejected", "cancelled", "pending_approval"])("has none for a %s ticket", (status) => {
    expect(nextDeskAction({ status, assignee_code: null } as Parameters<typeof nextDeskAction>[0])).toBeNull();
    expect(nextDeskAction({ status, assignee_code: held } as Parameters<typeof nextDeskAction>[0])).toBeNull();
  });
});
