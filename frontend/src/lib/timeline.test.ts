import { describe, expect, it } from "vitest";
import { describeEvent } from "./timeline";

const event = (
  event_type: string,
  payload: Record<string, unknown> = {},
  actor_type: "agent" | "employee" | "staff" | "system" = "staff",
) => describeEvent({ event_type, actor_type, payload } as Parameters<typeof describeEvent>[0]);

describe("describeEvent", () => {
  it.each([
    ["agent", "Trợ lý AI"],
    ["employee", "Người yêu cầu"],
    ["staff", "IT"],
    ["system", "Hệ thống"],
  ] as const)("names the actor %s", (actor, label) => {
    expect(event("created", {}, actor).actor).toBe(label);
  });

  it("names the requester for a reply, even when that person works in IT", () => {
    expect(event("requester_reply", { text: "Vẫn lỗi" }, "staff").actor).toBe("Người yêu cầu");
  });

  it("names the approver, not the requester, for a decision", () => {
    expect(event("approval_decided", { outcome: "rejected" }, "employee").actor).toBe("Người duyệt");
    expect(event("status_changed", { from: "pending_approval", to: "rejected" }, "employee").actor).toBe("Người duyệt");
    expect(event("status_changed", { from: "pending_approval", to: "cancelled" }, "employee").actor).toBe(
      "Người yêu cầu",
    );
    expect(event("approval_decided", { outcome: "executed" }, "system").actor).toBe("Hệ thống");
    expect(event("approval_decided", { outcome: "rejected" }, "staff").actor).toBe("IT");
  });

  it("names the person the ticket was given to, and keeps the old sentence for an event that carries only an id", () => {
    expect(event("assigned", { assignee_id: 7, assignee_code: "NV0101", assignee_name: "Trần Văn An" }).sentence).toBe(
      "Người xử lý mới: Trần Văn An.",
    );
    expect(event("assigned", { assignee_id: 7 }).sentence).toBe("Nhận xử lý ticket.");
    expect(event("assigned", { assignee_id: 7, assignee_name: "  " }).sentence).toBe("Nhận xử lý ticket.");
  });

  it("writes a status change with the Vietnamese status names", () => {
    expect(event("status_changed", { from: "new", to: "in_progress" }).sentence).toBe(
      "Đổi trạng thái từ Mới sang Đang xử lý.",
    );
  });

  it("writes a priority change in words", () => {
    expect(event("priority_changed", { from: "P3", to: "P1" }).sentence).toBe(
      "Đổi ưu tiên từ P3 (trung bình) sang P1 (khẩn cấp).",
    );
  });

  it("writes a new ticket with its status and priority", () => {
    expect(event("created", { status: "new", priority: "P2" }).sentence).toBe(
      "Tạo ticket, trạng thái Mới, ưu tiên P2 (cao).",
    );
  });

  it("names the approval and its outcome", () => {
    expect(event("approval_decided", { approval_number: "APR-000045", outcome: "rejected" }).sentence).toBe(
      "Kết quả phê duyệt APR-000045: đã từ chối.",
    );
    expect(event("approval_requested", { approval_number: "APR-000045" }).sentence).toBe(
      "Gửi yêu cầu phê duyệt APR-000045.",
    );
  });

  it("counts the working days of an automatic close", () => {
    expect(
      event("auto_closed", { after_working_days: 3, deadline: "2026-12-20T08:00:00+07:00" }, "system").sentence,
    ).toBe("Tự động đóng ticket sau 3 ngày làm việc không có phản hồi.");
  });

  it("says how long the SLA clock was paused, in working hours, at least one", () => {
    expect(event("sla_resumed", { paused_working_seconds: 7200 }).sentence).toBe(
      "Tiếp tục đồng hồ SLA sau 2 giờ làm việc tạm dừng.",
    );
    expect(event("sla_resumed", { paused_working_seconds: 60 }).sentence).toContain("sau 1 giờ");
  });

  it("keeps what a person typed apart from the sentence, with what it is", () => {
    const entry = event("status_changed", {
      from: "in_progress",
      to: "resolved",
      note: "Đã cài lại VPN",
      public_note: "Hãy thử đăng nhập lại",
    });
    expect(entry.notes).toEqual([
      { kind: "Ghi chú nội bộ", text: "Đã cài lại VPN" },
      { kind: "Ghi chú gửi người yêu cầu", text: "Hãy thử đăng nhập lại" },
    ]);
    expect(entry.internal).toBe(true);
  });

  it("marks a comment as internal and shows its text", () => {
    const entry = event("comment", { text: "Đã gọi điện xác minh" });
    expect(entry.sentence).toBe("Thêm ghi chú nội bộ.");
    expect(entry.notes).toEqual([{ kind: "Nội dung", text: "Đã gọi điện xác minh" }]);
    expect(entry.internal).toBe(true);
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

  it("does not mark an entry that carries nothing internal", () => {
    expect(event("reopened", { reason: "Vẫn lỗi" }, "employee").internal).toBe(false);
  });

  it("never shows a key or a value it does not know", () => {
    const entry = event("brand_new_event", { secret_key: "kv-123", approval_number: 7 });
    expect(entry.sentence).toBe("Có thay đổi khác trên ticket.");
    expect(entry.notes).toEqual([]);
    expect(JSON.stringify(entry)).not.toContain("kv-123");
  });

  it("falls back to a plain sentence when the fields of a known type are missing", () => {
    expect(event("status_changed").sentence).toBe("Đổi trạng thái.");
    expect(event("created").sentence).toBe("Tạo ticket.");
    expect(event("approval_decided").sentence).toBe("Kết quả phê duyệt.");
  });
});

describe("a summary in the history", () => {
  it.each([
    ["agent", "Tóm tắt do AI tạo, chưa kiểm chứng"],
    ["staff", "Tóm tắt"],
    ["employee", "Tóm tắt"],
    ["system", "Tóm tắt"],
  ] as const)("written by %s is labelled %s", (actor, label) => {
    expect(event("created", { summary: "Người dùng không vào được VPN." }, actor).notes).toEqual([
      { kind: label, text: "Người dùng không vào được VPN." },
    ]);
  });
});
