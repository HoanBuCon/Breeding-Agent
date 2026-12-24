import { describe, expect, it } from "vitest";
import { describeEvent } from "./timeline";

const event = (
  event_type: string,
  payload: Record<string, unknown> = {},
  actor_type: "agent" | "employee" | "staff" | "system" = "staff",
) => describeEvent({ event_type, actor_type, payload } as Parameters<typeof describeEvent>[0]);

describe("describeEvent", () => {
  it("names the approver, not the requester, for a decision", () => {
    expect(event("approval_decided", { outcome: "rejected" }, "employee").actor).toBe("Người duyệt");
    expect(event("status_changed", { from: "pending_approval", to: "rejected" }, "employee").actor).toBe("Người duyệt");
    expect(event("status_changed", { from: "pending_approval", to: "cancelled" }, "employee").actor).toBe(
      "Người yêu cầu",
    );
    expect(event("approval_decided", { outcome: "executed" }, "system").actor).toBe("Hệ thống");
    expect(event("approval_decided", { outcome: "rejected" }, "staff").actor).toBe("IT");
  });

  it("shows the rejection reason as a note of the requester's own history, not as internal", () => {
    const entry = event("approval_decided", {
      approval_number: "APR-000046",
      outcome: "rejected",
      rejection_reason: "Không đúng phòng ban",
    });
    expect(entry.notes).toEqual([{ kind: "Lý do từ chối", text: "Không đúng phòng ban" }]);
    expect(entry.internal).toBe(false);
  });

  it("never shows a key or a value it does not know", () => {
    const entry = event("brand_new_event", { secret_key: "kv-123", approval_number: 7 });
    expect(entry.sentence).toBe("Có thay đổi khác trên ticket.");
    expect(entry.notes).toEqual([]);
    expect(JSON.stringify(entry)).not.toContain("kv-123");
  });
});

describe("changes made at the external ticket desk", () => {
  it("names the IT department to the requester and the outside system to IT", () => {
    const payload = { from: "new", to: "in_progress", source: "external_desk" };

    expect(event("status_changed", payload, "staff").actor).toBe("Bộ phận IT");
    expect(event("status_changed", payload, "system").actor).toBe("Từ hệ thống ticket bên ngoài");
  });
});
