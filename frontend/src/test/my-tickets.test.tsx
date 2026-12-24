import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { deskTicket, myTicket } from "./fixtures";
import { employee, json, mockBackend, renderApp, staff } from "./harness";

beforeEach(() => window.localStorage.clear());

describe("ticket detail pages", () => {
  it("shows no raw system values and puts code, title and badges in one header", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () =>
        deskTicket({
          requester_verification: "session",
          category: "other",
          subcategory: "other",
          assigned_group: "L2_NETWORK",
          channel: "portal",
        }),
    });
    renderApp("/desk/INC-000123");
    const title = await screen.findByRole("heading", { level: 1, name: "Không vào được VPN từ nhà" });
    const header = title.closest("header")!;
    expect(within(header).getByText("INC-000123")).toBeInTheDocument();
    expect(within(header).getByText("Đang xử lý")).toBeInTheDocument();
    const page = screen.getByRole("main");
    for (const raw of ["session", "other / other", "L2_NETWORK", "portal"]) {
      expect(page).not.toHaveTextContent(raw);
    }
    expect(page).toHaveTextContent("Đã đăng nhập");
    expect(page).toHaveTextContent("Khác / Khác");
    expect(page).toHaveTextContent("L2 mạng");
    expect(page).toHaveTextContent("Cổng thông tin");
  });
});

describe("a rejected request on the requester's ticket", () => {
  it("shows the reason whole, and breaks a word longer than the line", async () => {
    const reason = `Xem quy định tại https://intranet.example/${"a".repeat(200)}`;
    const decided = {
      event_type: "approval_decided" as const,
      actor_type: "employee" as const,
      created_at: "2026-12-16T08:00:00Z",
      payload: { approval_number: "APR-000046", outcome: "rejected", rejection_reason: reason },
    };
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => myTicket({ status: "rejected", events: [decided] }),
    });
    renderApp("/tickets/INC-000123");
    const note = (await screen.findByText("Lý do từ chối:")).closest("p");
    expect(note).toHaveTextContent(reason);
    expect(note).toHaveClass("break-words", "whitespace-pre-wrap");
  });
});

describe("reopening my ticket", () => {
  const resolved = (until: string | null) => myTicket({ status: "resolved", reopen_until: until });
  const backendWith = (ticket: () => unknown) =>
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": ticket,
      "POST /api/tickets/INC-000123/reopen": () => ({ ticket_number: "INC-000123", status: "triaged" }),
    });

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-18T08:00:00Z"));
  });

  it.each([
    ["no window", null],
    ["a window that has closed", "2026-12-18T07:59:00Z"],
  ])("does not offer it with %s", async (_name, until) => {
    backendWith(() => resolved(until));
    renderApp("/tickets/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", { name: "Mở lại ticket" })).toBeNull();
  });

  it("sends the trimmed reason, refreshes the ticket and says it is reopened", async () => {
    let status = "resolved";
    const backend = mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () =>
        myTicket({ status, reopen_until: status === "resolved" ? "2026-12-20T08:00:00Z" : null }),
      "POST /api/tickets/INC-000123/reopen": () => {
        status = "triaged";
        return { ticket_number: "INC-000123", status };
      },
    });
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Mở lại ticket" }));
    await user.type(screen.getByLabelText("Lý do mở lại"), "  Vẫn lỗi sau khi cài lại  ");
    await user.click(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" }));
    await screen.findByText(/Đã mở lại ticket/);
    expect(backend.calls.find((call) => call.method === "POST")?.body).toEqual({ reason: "Vẫn lỗi sau khi cài lại" });
    await waitFor(() => expect(screen.queryByLabelText("Lý do mở lại")).toBeNull());
    expect(screen.queryByRole("button", { name: "Mở lại ticket" })).toBeNull();
    expect(screen.getByRole("heading", { level: 1 }).closest("header")).toHaveTextContent("Đã phân loại");
  });
});

const releases = (calls: { method: string; path: string }[]) => calls.filter((call) => call.method === "POST");

describe("cancelling a ticket", () => {
  function backend(canCancel: boolean) {
    let ticket = myTicket({ status: "new", can_cancel: canCancel });
    return mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => json(ticket),
      "POST /api/tickets/INC-000123/cancel": () => {
        ticket = myTicket({ status: "cancelled", can_cancel: false });
        return { ticket_number: "INC-000123", status: "cancelled", priority: "P3", assigned_group: "L1" };
      },
    });
  }

  it("cancels only after the confirmation and refreshes the page", async () => {
    const { calls } = backend(true);
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Hủy ticket" }));
    const dialog = await screen.findByRole("dialog");
    expect(releases(calls)).toHaveLength(0);

    await user.click(within(dialog).getByRole("button", { name: "Hủy ticket INC-000123" }));

    await waitFor(() => expect(screen.queryByRole("button", { name: "Hủy ticket" })).toBeNull());
    expect(releases(calls)).toHaveLength(1);
    expect(screen.getByRole("region", { name: "Thông báo" })).toHaveTextContent("Đã hủy ticket INC-000123.");
    expect(screen.getByText("Đã hủy")).toBeInTheDocument();
  });

  it("offers no cancel button when the server says it cannot be cancelled", async () => {
    backend(false);
    renderApp("/tickets/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", { name: "Hủy ticket" })).toBeNull();
  });
});
