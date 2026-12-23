import { render, within } from "@testing-library/react";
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

  it("words why an approved request was not carried out, in the history and in the chat", () => {
    expect(event("approval_decided", "beneficiary_inactive")).toBe("Điều kiện thực hiện không còn hợp lệ.");
    const notice = noticeFromEvent({
      id: "1",
      name: "approval_decided",
      data: { approval_number: "APR-000045", outcome: "execution_failed", reason: "beneficiary_inactive" },
    });
    expect(notice).toMatchObject({ detail: "Điều kiện thực hiện không còn hợp lệ." });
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

  it("says nothing about a status that did not move, only the news", () => {
    const container = card({
      from_status: "cancelled",
      to_status: "cancelled",
      note: "Yêu cầu gốc đã được giải quyết.",
    });
    expect(container).toHaveTextContent("Cập nhật về INC-000001Yêu cầu gốc đã được giải quyết.");
    expect(container).not.toHaveTextContent("chuyển sang");
    expect(container).not.toHaveTextContent("Đã hủy");
    expect(within(container).getByRole("link", { name: "INC-000001" })).toHaveAttribute("href", "/tickets/INC-000001");
  });
});

describe("history entries written for the requester", () => {
  const entry = (event_type: Parameters<typeof describeEvent>[0]["event_type"], payload: Record<string, unknown>) =>
    describeEvent({ event_type, actor_type: "system", payload });

  it("titles a notice about the duplicated request", () => {
    const linked = entry("linked", { public_note: "Yêu cầu gốc đã đóng." });
    expect(linked.sentence).toBe("Cập nhật về yêu cầu trùng.");
    expect(linked.notes.map((note) => note.text)).toEqual(["Yêu cầu gốc đã đóng."]);
    expect(entry("linked", {}).sentence).toBe("Liên kết với ticket khác.");
  });

  it.each([
    { approval_number: "APR-000045", public_note: "Đã chuyển cho người duyệt khác." },
    { approval_number: "APR-000045", previous_approver_id: 7, approver_id: 9 },
  ])("titles a change of approver without showing ids: %o", (payload) => {
    const changed = entry("approval_requested", payload);
    expect(changed.sentence).toBe("Đổi người duyệt yêu cầu APR-000045.");
    expect(JSON.stringify(changed)).not.toMatch(/[79]\b/);
  });

  it("keeps a first request as it was", () => {
    expect(entry("approval_requested", { approval_number: "APR-000045" }).sentence).toBe(
      "Gửi yêu cầu phê duyệt APR-000045.",
    );
  });
});
