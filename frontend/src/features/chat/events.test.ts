import { describe, expect, it } from "vitest";
import { noticeFromEvent, streamStartAfter, wantsOtp } from "./events";

describe("noticeFromEvent", () => {
  it("builds an approval card from the outbox event", () => {
    const notice = noticeFromEvent({
      name: "approval_decided",
      id: "5",
      data: {
        approval_number: "APR-000045",
        outcome: "executed",
        ticket_number: "INC-000123",
        item_name: "Chuột",
        note: "Đã duyệt",
      },
    });
    expect(notice).toMatchObject({
      kind: "approval",
      outcome: "executed",
      subject: "Chuột",
      ticketNumber: "INC-000123",
      key: "5",
    });
  });

  it("carries the rejection reason as its own field, and only for a rejection", () => {
    const rejected = noticeFromEvent({
      name: "approval_decided",
      id: "6",
      data: {
        approval_number: "APR-000046",
        outcome: "rejected",
        ticket_number: "INC-000124",
        rejection_reason: "Không đúng phòng ban",
      },
    });
    expect(rejected).toMatchObject({ outcome: "rejected", rejectionReason: "Không đúng phòng ban" });
    const executed = noticeFromEvent({
      name: "approval_decided",
      id: "7",
      data: { approval_number: "APR-000047", outcome: "executed", rejection_reason: "không nên có" },
    });
    expect(executed).toMatchObject({ outcome: "executed", rejectionReason: null });
  });

  it("does not make a card out of progress or reply events", () => {
    expect(noticeFromEvent({ name: "progress", id: null, data: { label: "Đang tra" } })).toBeNull();
    expect(noticeFromEvent({ name: "reply", id: null, data: { reply: "x" } })).toBeNull();
  });
});

describe("streamStartAfter", () => {
  it("starts just before the oldest event the agent has not reported, so its card still arrives", () => {
    expect(streamStartAfter({ last_event_id: 9, first_unreported_event_id: 5 })).toBe(4);
    expect(streamStartAfter({ last_event_id: 9, first_unreported_event_id: 1 })).toBe(0);
  });

  it("starts after everything already there when nothing is waiting", () => {
    expect(streamStartAfter({ last_event_id: 9, first_unreported_event_id: null })).toBe(9);
    expect(streamStartAfter({ last_event_id: 0, first_unreported_event_id: null })).toBe(0);
  });
});

describe("wantsOtp", () => {
  it("is true only for the otp_input action", () => {
    expect(wantsOtp("otp_input")).toBe(true);
    expect(wantsOtp(null)).toBe(false);
    expect(wantsOtp("something_else")).toBe(false);
  });
});
