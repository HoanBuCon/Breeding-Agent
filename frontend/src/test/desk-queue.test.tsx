import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { deskSummary, ticketPage } from "./fixtures";
import { type Handler, mockBackend, recordQueries, renderApp, router, staff } from "./harness";

beforeEach(() => window.localStorage.clear());

describe("IT queue: search, mine and pages", () => {
  const backend = (handler: Handler) =>
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": handler });
  const queue = (url: URL) =>
    url.searchParams.has("q") || url.searchParams.has("mine")
      ? { items: [], total: 0 }
      : { items: [deskSummary()], total: 60 };

  it("does not search on every key, only when the form is submitted", async () => {
    const queries = recordQueries(() => ({ items: [deskSummary()], total: 1 }));
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk");
    await screen.findByText("Không vào được VPN từ nhà");
    const before = queries.seen.length;
    await user.click(screen.getByRole("button", { name: "Tìm ticket" }));
    await user.type(screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" }), "vpn");
    expect(queries.seen).toHaveLength(before);
    await user.keyboard("{Enter}");
    await waitFor(() => expect(queries.last().searchParams.get("q")).toBe("vpn"));
  });

  it("never sends a control character, even one that came from the address", async () => {
    const queries = recordQueries(() => ({ items: [deskSummary()], total: 1 }));
    backend(queries.handler);
    renderApp("/desk?q=vpn%00l%1Ferror%0A");
    await screen.findByText("Không vào được VPN từ nhà");
    const sent = queries.last().searchParams.get("q")!;
    expect(sent).toBe("vpn l error");
    expect(sent).not.toMatch(/\p{Cc}/u);
  });

  it("sends mine=true for the switch, keeps it in the address and returns to page 1", async () => {
    const queries = recordQueries((url) => queue(url));
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk?page=3");
    await screen.findByText("51–60 trong tổng 60");
    expect(queries.last().searchParams.has("mine")).toBe(false);
    await user.click(screen.getByRole("checkbox", { name: "Của tôi" }));
    await screen.findByText("Không có ticket khớp bộ lọc.");
    expect(queries.last().searchParams.get("mine")).toBe("true");
    expect(queries.last().searchParams.get("offset")).toBe("0");
    expect(screen.getByRole("checkbox", { name: "Của tôi" })).toBeChecked();
  });
});

const deskBackend = (handler: Handler) =>
  mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": handler });

describe("the columns of the IT queue", () => {
  it("shows the time left as text, flags a late ticket, and does not count a resolved one", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-16T20:00:00Z"));
    deskBackend(() =>
      ticketPage(
        [
          deskSummary({
            number: "INC-000001",
            sla_resolve_due: "2026-12-17T08:00:00Z",
            created_at: "2026-12-16T08:00:00Z",
          }),
          deskSummary({ number: "INC-000002", sla_resolve_due: "2026-12-16T08:00:00Z", sla_breached: true }),
          deskSummary({ number: "INC-000003", status: "resolved", sla_resolve_due: "2026-12-10T08:00:00Z" }),
          deskSummary({ number: "INC-000004", status: "pending_user", sla_resolve_due: "2026-12-10T08:00:00Z" }),
        ],
        4,
      ),
    );
    renderApp("/desk");
    const row = async (number: string) => (await screen.findByRole("link", { name: number })).closest("tr")!;
    expect(within(await row("INC-000001")).getByText(/còn 12 giờ/)).toBeInTheDocument();
    expect(within(await row("INC-000002")).getByText(/quá hạn 12 giờ/)).toBeInTheDocument();
    expect(within(await row("INC-000003")).getByText("Đã dừng tính")).toBeInTheDocument();
    expect(within(await row("INC-000004")).getByText("Tạm dừng")).toBeInTheDocument();
    expect(within(await row("INC-000001")).getByText(/hạn xử lý 17\/12\/2026 15:00/)).toBeInTheDocument();
  });
});

describe("a row of the queue", () => {
  it("opens the ticket on a double click", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ticketPage([deskSummary()], 1),
    });
    const user = userEvent.setup();
    renderApp("/desk");
    await user.dblClick(await screen.findByText("Không vào được VPN từ nhà"));
    await waitFor(() => expect(router.location.pathname).toBe("/desk/INC-000123"));
  });
});

describe("the search in the sidebar", () => {
  it("opens the queue with the search from another page of the portal", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 1));
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/tickets": () => ticketPage([deskSummary()], 1),
      "GET /api/desk/tickets": queries.handler,
    });
    const user = userEvent.setup();
    renderApp("/tickets");
    await user.click(await screen.findByRole("button", { name: "Tìm ticket" }));
    await user.type(screen.getByRole("searchbox"), "máy in{Enter}");
    await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(queries.last().searchParams.get("q")).toBe("máy in");
  });
});
