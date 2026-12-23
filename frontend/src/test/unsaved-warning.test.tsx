import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { approvalDetail, deskTicket } from "./fixtures";
import { employee, mockBackend, renderApp, staff } from "./harness";

afterEach(() => vi.restoreAllMocks());

/** True when the browser would ask before closing the tab. */
function closingIsBlocked(): boolean {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

describe("leaving with something typed and not sent", () => {
  // The desk page is loaded on first visit, which can take more than the default second on a busy machine.
  const onDesk = (label: string | RegExp) => screen.findByLabelText(label, {}, { timeout: 4000 });
  const desk = (overrides: Record<string, unknown> = {}) =>
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket(overrides),
      "GET /api/desk/staff": () => [{ code: "NV0101", name: "Trần Văn An", role: "it_agent" }],
      "POST /api/desk/tickets/INC-000123/notes": () => ({ ticket_number: "INC-000123", status: "in_progress" }),
    });

  it.each([
    ["Nội dung ghi chú", {}],
    [/Ghi chú đổi trạng thái/, {}],
    ["Lý do chuyển nhóm", {}],
    ["Số ticket gốc", {}],
    [/Ghi chú phân loại/, { status: "new", next_statuses: ["cancelled"] }],
  ])("warns for the text field %s of a desk ticket, until it is emptied", async (label, overrides) => {
    desk(overrides);
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const field = await onDesk(label);
    expect(closingIsBlocked()).toBe(false);
    await user.type(field, "abc");
    expect(closingIsBlocked()).toBe(true);
    await user.clear(field);
    expect(closingIsBlocked()).toBe(false);
  });

  it("warns for a person chosen but not yet assigned", async () => {
    desk();
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.selectOptions(await onDesk("Giao cho"), "NV0101");
    expect(closingIsBlocked()).toBe(true);
  });

  it("warns for a priority changed but not confirmed", async () => {
    desk({ status: "new", next_statuses: ["cancelled"] });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    const field = await onDesk("Ưu tiên");
    expect(closingIsBlocked()).toBe(false);
    await user.selectOptions(field, "P1");
    expect(closingIsBlocked()).toBe(true);
  });

  it("stops warning once the note is sent", async () => {
    desk();
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await onDesk("Nội dung ghi chú"), "abc");
    await user.click(screen.getByRole("button", { name: "Thêm ghi chú nội bộ" }));
    await waitFor(() => expect(closingIsBlocked()).toBe(false));
  });

  it("warns for a decision note, and not after the decision is recorded", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => approvalDetail,
      "POST /api/approvals/APR-000045/decision": () => ({
        approval_status: "executed",
        ticket_number: "INC-000123",
        ticket_status: "triaged",
      }),
    });
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    const note = await screen.findByLabelText(/Ghi chú quyết định/);
    expect(closingIsBlocked()).toBe(false);
    await user.type(note, "Đồng ý");
    expect(closingIsBlocked()).toBe(true);
    await user.click(within(screen.getByRole("main")).getByRole("button", { name: "Phê duyệt yêu cầu" }));
    await screen.findByText(/Đã ghi quyết định:/);
    expect(closingIsBlocked()).toBe(false);
  });
});
