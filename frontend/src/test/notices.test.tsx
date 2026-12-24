import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NoticeCard } from "@/features/chat/Notices";
import { noticeFromEvent } from "@/features/chat/events";
import { handoffReasonText } from "@/lib/labels";
import { describeEvent } from "@/lib/timeline";

afterEach(() => vi.restoreAllMocks());

describe("server codes are not shown to people", () => {
  const event = (event_type: Parameters<typeof describeEvent>[0]["event_type"], reason: string) =>
    describeEvent({ event_type, actor_type: "system", payload: { reason } }).notes[0]?.text;

  it("words the reason of a handoff, keeps a sentence and hides an unknown code", () => {
    expect(event("escalated", "llm_error")).toBe("Hệ thống AI gặp lỗi");
    expect(handoffReasonText("brand_new_code")).toBe("Không rõ");
    expect(event("escalated", "Người dùng cần người thật")).toBe("Người dùng cần người thật");
    expect(event("reopened", "still_broken")).toBe("still_broken");
  });
});

describe("a ticket status notice", () => {
  const card = (data: Record<string, unknown>) => {
    const notice = noticeFromEvent({
      id: "1",
      name: "ticket_status_changed",
      data: { ticket_number: "INC-000001", ...data },
    });
    return render(<MemoryRouter>{notice && <NoticeCard notice={notice} />}</MemoryRouter>).container;
  };

  it("shows the note under the new status, as plain text", () => {
    const container = card({ from_status: "triaged", to_status: "cancelled", note: "<b>Trùng</b> **yêu cầu**" });
    expect(container).toHaveTextContent("Ticket INC-000001 chuyển sang trạng thái Đã hủy.");
    expect(container).toHaveTextContent("<b>Trùng</b> **yêu cầu**");
    expect(container.querySelector("b")).toBeNull();
  });
});
