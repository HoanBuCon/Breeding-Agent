import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { lazy, Suspense } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import {
  approvalDetail,
  approvalPage,
  approvalSummary,
  conversationItem,
  deskSummary,
  deskTicket,
  messagePage,
  myTicket,
  ticketPage,
} from "./fixtures";
import { apiError, employee, mockBackend, NEVER_ENDING, renderApp, staff } from "./harness";

afterEach(() => vi.restoreAllMocks());
beforeEach(() => window.localStorage.clear());

describe("a page whose file is gone after a rebuild", () => {
  function fail(error: Error) {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const reload = vi.fn();
    vi.stubGlobal("location", { ...window.location, reload });
    const Page = lazy(() => Promise.reject(error));
    render(
      <ErrorBoundary>
        <Suspense fallback={null}>
          <Page />
        </Suspense>
      </ErrorBoundary>,
    );
    return reload;
  }
  afterEach(() => vi.unstubAllGlobals());

  it.each([
    "Failed to fetch dynamically imported module: http://localhost/assets/Desk-abc.js",
    "error loading dynamically imported module",
    "Importing a module script failed.",
    "'text/html' is not a valid JavaScript MIME type.",
    "Unable to preload CSS for /assets/Desk-abc.css",
  ])("reloads once per press, and not on its own: %s", async (text) => {
    const reload = fail(new TypeError(text));
    const user = userEvent.setup();
    expect(await screen.findByRole("alert")).toHaveTextContent("ứng dụng vừa được cập nhật");
    expect(reload).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("does not reload for another error", async () => {
    const reload = fail(new Error("boom"));
    const user = userEvent.setup();
    await screen.findByRole("alert");
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(reload).not.toHaveBeenCalled();
  });
});

function stubNarrowScreen() {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query.includes("max-width"),
    media: query,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

describe("sidebar active mark", () => {
  it.each([
    ["expanded", false],
    ["collapsed", true],
  ])("marks the open section when the sidebar is %s", async (_name, collapsed) => {
    if (collapsed) window.localStorage.setItem("sidebar-collapsed", "true");
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket() });
    renderApp("/desk/INC-000123");
    const desk = await screen.findByRole("link", { name: "Hàng đợi" });
    const nav = screen.getByRole("navigation", { name: "Chính" });
    expect(desk).toHaveAttribute("aria-current", "page");
    expect(desk).toHaveClass("bg-selected");
    expect(within(nav).getByRole("link", { name: "Chat" })).not.toHaveAttribute("aria-current");
  });

  it("colors the pending-approval count in the brand colour, not as an error", async () => {
    mockBackend({
      "GET /api/auth/me": () => ({ ...employee, pending_approvals: 2 }),
      "GET /api/tickets": () => ticketPage([]),
    });
    renderApp("/tickets");
    const link = await screen.findByRole("link", { name: "Phê duyệt 2 yêu cầu chờ duyệt" });
    const count = within(link).getByText("2");
    expect(count).toHaveClass("bg-brand");
    expect(count).not.toHaveClass("bg-destructive");
  });

  it("keeps the count in the link name when the sidebar is collapsed and on the bottom bar", async () => {
    window.localStorage.setItem("sidebar-collapsed", "true");
    mockBackend({
      "GET /api/auth/me": () => ({ ...employee, pending_approvals: 2 }),
      "GET /api/tickets": () => ticketPage([]),
    });
    const collapsed = renderApp("/tickets");
    expect(await screen.findByRole("link", { name: "Phê duyệt, 2 yêu cầu chờ duyệt" })).toBeInTheDocument();
    collapsed.unmount();

    stubNarrowScreen();
    renderApp("/tickets");
    expect(await screen.findByRole("link", { name: "Phê duyệt 2 yêu cầu chờ duyệt" })).toBeInTheDocument();
  });
});

describe("narrow screens", () => {
  it("uses a bottom navigation bar and no collapse button", async () => {
    stubNarrowScreen();
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    renderApp("/tickets");
    await screen.findByRole("link", { name: "Phê duyệt" });
    const nav = screen.getByRole("navigation", { name: "Chính" });
    expect(nav.closest("aside")).toBeNull();
    expect(within(nav).getAllByRole("link")).toHaveLength(4);
    expect(screen.queryByRole("button", { name: /thanh điều hướng/ })).toBeNull();
  });

  it("subtracts the bottom bar from the height a list page may use, and only on narrow screens", async () => {
    stubNarrowScreen();
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    const narrow = renderApp("/tickets");
    await screen.findByRole("link", { name: "Phê duyệt" });
    expect(narrow.container.querySelector("[data-bottom-nav]")).not.toBeNull();
    narrow.unmount();
    vi.unstubAllGlobals();
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    const wide = renderApp("/tickets");
    await screen.findByRole("link", { name: "Phê duyệt" });
    expect(wide.container.querySelector("[data-bottom-nav]")).toBeNull();
  });

  it("shows my tickets as cards instead of a table", async () => {
    stubNarrowScreen();
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([deskSummary()]) });
    renderApp("/tickets");
    expect(await screen.findByText("Không vào được VPN từ nhà")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.getByRole("link", { name: /INC-000123/ })).toBeInTheDocument();
  });

  it("lets the user open an older conversation from a list above the chat", async () => {
    stubNarrowScreen();
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/conversations": () => [conversationItem],
      "GET /api/conversations/c1": () => ({
        public_id: "c1",
        status: "active",
        identity_level: "unverified",
        started_at: conversationItem.started_at,
        awaiting_otp: false,
        last_event_id: 0,
        first_unreported_event_id: null,
      }),
      "GET /api/conversations/c1/messages": () => messagePage([]),
      "GET /api/conversations/c1/events": NEVER_ENDING,
    });
    const user = userEvent.setup();
    renderApp("/chat");
    expect(screen.queryByRole("navigation", { name: "Hội thoại của tôi" })).toBeNull();
    expect(await screen.findByText(/danh sách phía trên/)).toBeInTheDocument();
    await user.selectOptions(await screen.findByRole("combobox", { name: "Hội thoại" }), "c1");
    expect(await screen.findByLabelText("Tin nhắn")).toBeInTheDocument();
  });

  it("points to the list on the left only when there is a list on the left", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/conversations": () => [] });
    renderApp("/chat");
    expect(await screen.findByText(/ở bên trái/)).toBeInTheDocument();
  });
});

describe("missing and forbidden pages", () => {
  it.each([
    [404, "not_found", "Không tìm thấy"],
    [403, "forbidden", "Không có quyền truy cập"],
  ])("answers %i with its own block, a way back, no retry and no page title", async (status, code, title) => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/NOPE-1": () => apiError(status, code, "x") });
    renderApp("/desk/NOPE-1");
    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Về hàng đợi" })).toHaveAttribute("href", "/desk");
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
    expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
  });

  it("keeps the retry for a server error", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-1": () => apiError(500, "internal", "x"),
    });
    renderApp("/desk/INC-1");
    expect(await screen.findByRole("button", { name: "Thử lại" })).toBeInTheDocument();
  });
});

describe("conversation and phone that do not exist", () => {
  it("shows the not-found block with a way back for a conversation", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/conversations": () => [],
      "GET /api/conversations/zzz": () => apiError(404, "not_found", "x"),
    });
    renderApp("/chat/zzz");
    expect(await screen.findByRole("heading", { name: "Không tìm thấy" })).toBeInTheDocument();
    expect(screen.getByText(/không phải chủ của nó/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Về trang chat" })).toHaveAttribute("href", "/chat");
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
  });

  it("shows the not-found block with its own hint for the simulated phone", async () => {
    mockBackend({ "GET /api/phone/tok": () => apiError(404, "not_found", "x") });
    renderApp("/phone/tok");
    expect(await screen.findByRole("heading", { name: "Không tìm thấy" })).toBeInTheDocument();
    expect(screen.getByText(/chỉ có ở chế độ demo/)).toBeInTheDocument();
  });
});

describe("IT desk visibility", () => {
  it("hides the desk link and refuses the route for someone who is not IT staff", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/conversations": () => [] });
    renderApp("/desk");
    expect(await screen.findByText(/chỉ dành cho nhân viên IT/i)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Hàng đợi" })).toBeNull();
    expect(screen.getByRole("link", { name: "Ticket" })).toBeInTheDocument();
  });

  it("shows the desk link and the queue to IT staff", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({ items: [], total: 0 }),
    });
    renderApp("/desk");
    expect(await screen.findByText(/Hàng đợi trống/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Hàng đợi" })).toBeInTheDocument();
  });
});

const crumbLink = (name: string) =>
  within(screen.getByRole("navigation", { name: "Đường dẫn" })).getByRole("link", { name });

describe("the way back to the list", () => {
  it("keeps the filters, the page and the order of the IT queue", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ticketPage([deskSummary()], 60),
      "GET /api/desk/tickets/INC-000123": () => deskTicket(),
    });
    const user = userEvent.setup();
    renderApp("/desk?status=in_progress&page=2&sort=priority&order=desc&size=50");
    await user.click(await screen.findByRole("link", { name: "INC-000123" }));
    await screen.findByRole("heading", { level: 1, name: "Không vào được VPN từ nhà" });
    const address = "/desk?status=in_progress&page=2&sort=priority&order=desc&size=50";
    expect(crumbLink("Hàng đợi")).toHaveAttribute("href", address);
    await user.click(crumbLink("Hàng đợi"));
    expect(await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" })).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Bộ lọc đang áp dụng" })).toHaveTextContent("Trạng thái: Đang xử lý");
    expect(within(screen.getByRole("columnheader", { name: "Ưu tiên" })).getByRole("button")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Ưu tiên" })).toHaveAttribute("aria-sort", "descending");
  });

  it("goes to the plain queue when the page was opened from a link", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket() });
    renderApp("/desk/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(crumbLink("Hàng đợi")).toHaveAttribute("href", "/desk");
  });

  it("keeps the filter of my tickets", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets": () => ticketPage([deskSummary()], 1),
      "GET /api/tickets/INC-000123": () => myTicket(),
    });
    const user = userEvent.setup();
    renderApp("/tickets?status=resolved&sort=subject");
    await user.click(await screen.findByRole("link", { name: "INC-000123" }));
    await screen.findByRole("heading", { level: 1 });
    expect(crumbLink("Ticket")).toHaveAttribute("href", "/tickets?status=resolved&sort=subject");
  });

  it("keeps the filter when the list shows cards on a narrow screen", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query.includes("max-width"),
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets": () => ticketPage([deskSummary()], 1),
      "GET /api/tickets/INC-000123": () => myTicket(),
    });
    const user = userEvent.setup();
    renderApp("/tickets?status=resolved&page=1");
    await user.click(await screen.findByRole("link", { name: /INC-000123/ }));
    await screen.findByRole("heading", { level: 1 });
    expect(crumbLink("Ticket")).toHaveAttribute("href", "/tickets?status=resolved&page=1");
  });

  it("keeps the tab of the approvals in the breadcrumb", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals": () => approvalPage([approvalSummary], 1),
      "GET /api/approvals/APR-000045": () => approvalDetail,
    });
    const user = userEvent.setup();
    renderApp("/approvals?tab=done&page=2");
    await user.click(await screen.findByRole("link", { name: "APR-000045" }));
    await screen.findByRole("heading", { level: 1 });
    expect(crumbLink("Phê duyệt")).toHaveAttribute("href", "/approvals?tab=done&page=2");
  });
});
