import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { deskSummary, deskTicket, myTicket, ticketPage } from "./fixtures";
import { apiError, employee, type Handler, json, mockBackend, recordQueries, renderApp, staff } from "./harness";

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

  it("hides the AI summary when it only repeats the description", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () =>
        myTicket({ agent_summary: "Đã thử khởi động lại máy nhưng vẫn báo lỗi xác thực." }),
    });
    renderApp("/tickets/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByLabelText("Tóm tắt do AI")).toBeNull();
  });

  it("shows a different AI summary with its label", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () =>
        myTicket({ agent_summary: "Người dùng nghi ngờ lỗi VPN", agent_summary_label: "AI tóm tắt, chưa kiểm chứng" }),
    });
    renderApp("/tickets/INC-000123");
    const summary = await screen.findByLabelText("Tóm tắt do AI");
    expect(summary).toHaveTextContent("AI tóm tắt, chưa kiểm chứng");
    expect(summary).toHaveClass("bg-muted");
  });

  it("shows every date as dd/MM/yyyy HH:mm", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets/INC-000123": () => myTicket() });
    renderApp("/tickets/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.getByRole("main")).toHaveTextContent("16/12/2026 15:00");
  });
});

describe("my tickets: pages and filter", () => {
  const backend = (handler: Handler) =>
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": handler });

  it("reads the tickets from items and asks for the page in the address", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 60));
    backend(queries.handler);
    renderApp("/tickets?page=3");
    expect(await screen.findByText("Không vào được VPN từ nhà")).toBeInTheDocument();
    expect(queries.last().searchParams.get("limit")).toBe("25");
    expect(queries.last().searchParams.get("offset")).toBe("50");
    expect(screen.getByText("51–60 trong tổng 60")).toBeInTheDocument();
  });

  it("goes to the next page and back from the pager", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 60));
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/tickets");
    await screen.findByText("1–25 trong tổng 60");
    await user.click(screen.getByRole("button", { name: "Trang sau" }));
    await screen.findByText("26–50 trong tổng 60");
    expect(queries.last().searchParams.get("offset")).toBe("25");
    await user.click(screen.getByRole("button", { name: "Trang trước" }));
    await screen.findByText("1–25 trong tổng 60");
    expect(queries.last().searchParams.get("offset")).toBe("0");
  });

  it("returns to page 1 when the status filter changes, and when the filter is cleared", async () => {
    const queries = recordQueries((url) =>
      url.searchParams.has("status") ? ticketPage([], 0) : ticketPage([deskSummary()], 60),
    );
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/tickets?page=3");
    await screen.findByText("51–60 trong tổng 60");
    await user.selectOptions(screen.getByLabelText("Trạng thái"), "closed");
    await screen.findByText("Không có ticket khớp bộ lọc.");
    expect(queries.last().searchParams.get("status")).toBe("closed");
    expect(queries.last().searchParams.get("offset")).toBe("0");
    await user.click(screen.getByRole("button", { name: "Xóa bộ lọc" }));
    await screen.findByText("1–25 trong tổng 60");
    expect(queries.last().searchParams.has("status")).toBe(false);
  });

  it.each(["abc", "0", "-4", "2.5", "1e3"])("shows the first page for the address page=%s", async (value) => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 60));
    backend(queries.handler);
    renderApp(`/tickets?page=${value}`);
    await screen.findByText("1–25 trong tổng 60");
    expect(queries.last().searchParams.get("offset")).toBe("0");
  });

  it("never sends an offset past what the server accepts", async () => {
    const queries = recordQueries(() => ticketPage([], 60));
    backend(queries.handler);
    renderApp("/tickets?page=99999999999999999999");
    await screen.findByText("Trang này không có dữ liệu (tổng 60).");
    expect(Number(queries.last().searchParams.get("offset"))).toBeLessThanOrEqual(1_000_000);
  });

  it("offers the way back from a page past the end, instead of an empty list", async () => {
    const queries = recordQueries((url) =>
      Number(url.searchParams.get("offset")) >= 50 ? ticketPage([], 40) : ticketPage([deskSummary()], 40),
    );
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/tickets?page=9");
    await user.click(await screen.findByRole("button", { name: "Về trang cuối" }));
    expect(await screen.findByText("26–40 trong tổng 40")).toBeInTheDocument();
    expect(queries.last().searchParams.get("offset")).toBe("25");
    expect(screen.queryByText("Bạn chưa có yêu cầu nào.")).toBeNull();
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

  it("offers the button only while the window is open", async () => {
    backendWith(() => resolved("2026-12-20T08:00:00Z"));
    renderApp("/tickets/INC-000123");
    expect(await screen.findByRole("button", { name: "Mở lại ticket" })).toBeInTheDocument();
  });

  it.each([
    ["no window", null],
    ["a window that has closed", "2026-12-18T07:59:00Z"],
    ["a window that closes now", "2026-12-18T08:00:00Z"],
  ])("does not offer it with %s", async (_name, until) => {
    backendWith(() => resolved(until));
    renderApp("/tickets/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", { name: "Mở lại ticket" })).toBeNull();
  });

  it("will not send without a reason, says why under the field, and moves focus there", async () => {
    const backend = backendWith(() => resolved("2026-12-20T08:00:00Z"));
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Mở lại ticket" }));
    const field = screen.getByLabelText("Lý do mở lại");
    await user.click(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" }));
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription("Hãy nhập lý do mở lại ticket.");
    expect(field).toHaveFocus();
    expect(backend.calls.some((call) => call.method === "POST")).toBe(false);
    await user.type(field, "  ");
    await user.click(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" }));
    expect(backend.calls.some((call) => call.method === "POST")).toBe(false);
    await user.type(field, "Vẫn lỗi");
    expect(field).not.toHaveAttribute("aria-invalid");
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

  it("shows the server's refusal in the form and keeps the text", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => resolved("2026-12-20T08:00:00Z"),
      "POST /api/tickets/INC-000123/reopen": () => apiError(409, "ticket_not_reopenable", "Ticket đã quá hạn mở lại."),
    });
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Mở lại ticket" }));
    await user.type(screen.getByLabelText("Lý do mở lại"), "Vẫn lỗi");
    await user.click(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ticket đã quá hạn mở lại.");
    expect(screen.getByLabelText("Lý do mở lại")).toHaveValue("Vẫn lỗi");
    expect(screen.getByRole("button", { name: "Gửi yêu cầu mở lại" })).toBeEnabled();
  });

  it("limits the reason to what the server accepts, closes without sending on Hủy, and has one primary button", async () => {
    const backend = backendWith(() => resolved("2026-12-20T08:00:00Z"));
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Mở lại ticket" }));
    expect(screen.getByLabelText("Lý do mở lại")).toHaveAttribute("maxlength", "300");
    const primary = within(screen.getByRole("main"))
      .getAllByRole("button")
      .filter((b) => b.classList.contains("bg-primary"));
    expect(primary.map((b) => b.textContent)).toEqual(["Gửi yêu cầu mở lại"]);
    await user.click(screen.getByRole("button", { name: "Hủy" }));
    expect(screen.queryByLabelText("Lý do mở lại")).toBeNull();
    expect(screen.getByRole("button", { name: "Mở lại ticket" })).toBeInTheDocument();
    expect(backend.calls.some((call) => call.method === "POST")).toBe(false);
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
