import { describe, expect, it } from "vitest";
import { noticeFromEvent, wantsOtp } from "./events";

describe("noticeFromEvent", () => {
  it("builds an approval card from the outbox event", () => {
    const notice = noticeFromEvent({
      name: "approval_decided",
      id: "5",
      data: { approval_number: "APR-000045", outcome: "executed", ticket_number: "INC-000123", item_name: "Chuột", note: "Đã duyệt" },
    });
    expect(notice).toMatchObject({ kind: "approval", outcome: "executed", subject: "Chuột", ticketNumber: "INC-000123", key: "5" });
  });

  it("does not make a card out of progress or reply events", () => {
    expect(noticeFromEvent({ name: "progress", id: null, data: { label: "Đang tra" } })).toBeNull();
    expect(noticeFromEvent({ name: "reply", id: null, data: { reply: "x" } })).toBeNull();
  });
});

describe("wantsOtp", () => {
  it("is true only for the otp_input action", () => {
    expect(wantsOtp("otp_input")).toBe(true);
    expect(wantsOtp(null)).toBe(false);
    expect(wantsOtp("something_else")).toBe(false);
  });
});
