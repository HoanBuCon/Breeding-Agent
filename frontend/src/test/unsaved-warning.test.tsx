import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { approvalDetail, deskTicket } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, router, staff } from "./harness";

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

  it("asks before another page of the app is opened, and keeps the words when the person stays", async () => {
    desk();
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await onDesk("Nội dung ghi chú"), "abc");
    await act(() => router.navigate("/tickets"));
    const dialog = await screen.findByRole("dialog", { name: "Rời trang này?" });
    expect(within(dialog).getByRole("button", { name: "Ở lại" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(router.location.pathname).toBe("/desk/INC-000123");
    expect(screen.getByLabelText("Nội dung ghi chú")).toHaveValue("abc");

    await act(() => router.navigate("/tickets"));
    await user.click(await screen.findByRole("button", { name: "Rời trang" }));
    await waitFor(() => expect(router.location.pathname).toBe("/tickets"));
  });

  it("does not ask once the words are sent", async () => {
    desk();
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await onDesk("Nội dung ghi chú"), "abc");
    await user.click(screen.getByRole("button", { name: "Thêm ghi chú nội bộ" }));
    await waitFor(() => expect(screen.getByLabelText("Nội dung ghi chú")).toHaveValue(""));
    await act(() => router.navigate("/tickets"));
    expect(router.location.pathname).toBe("/tickets");
  });

  it.each([
    ["expires", "Thêm ghi chú nội bộ"],
    ["is logged out", "Đăng xuất"],
  ])("does not ask when the session %s and the app goes to sign-in", async (_how, action) => {
    let signedIn = true;
    const end = () => {
      signedIn = false;
      return apiError(401, "unauthorized", "Hết phiên");
    };
    mockBackend({
      "GET /api/auth/me": () => (signedIn ? staff : apiError(401, "unauthorized", "Hết phiên")),
      "GET /api/desk/tickets/INC-000123": () => deskTicket(),
      "GET /api/desk/staff": () => [],
      "POST /api/desk/tickets/INC-000123/notes": end,
      "POST /api/auth/logout": () => ((signedIn = false), {}),
    });
    const user = userEvent.setup();
    renderApp("/desk/INC-000123");
    await user.type(await onDesk("Nội dung ghi chú"), "abc");
    if (action === "Đăng xuất") {
      await user.click(screen.getByRole("button", { name: /^Tài khoản/ }));
      await user.click(await screen.findByRole("menuitem", { name: action }));
    } else {
      await user.click(screen.getByRole("button", { name: action }));
    }
    await waitFor(() => expect(router.location.pathname).toBe("/login"));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
