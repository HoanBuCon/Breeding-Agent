import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { lazy, Suspense } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { conversationItem, deskSummary, deskTicket, messagePage, ticketPage } from "./fixtures";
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

  // How Chrome, Firefox and Safari word it
  it.each([
    "Failed to fetch dynamically imported module: /assets/Desk-abc.js",
    "error loading dynamically imported module",
    "Importing a module script failed.",
  ])("reloads once when the user retries, and not on its own: %s", async (message) => {
    const reload = fail(new TypeError(message));
    const user = userEvent.setup();
    expect(await screen.findByRole("alert")).toHaveTextContent("ứng dụng vừa được cập nhật");
    expect(reload).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(reload).toHaveBeenCalledTimes(1);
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

describe("narrow screens", () => {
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
});

describe("missing and forbidden pages", () => {
  it("answers 404 with its own block, a way back and no retry", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/NOPE-1": () => apiError(404, "not_found", "x"),
    });
    renderApp("/desk/NOPE-1");
    expect(await screen.findByRole("heading", { name: "Không tìm thấy" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Về hàng đợi" })).toHaveAttribute("href", "/desk");
    expect(screen.queryByRole("button", { name: "Thử lại" })).toBeNull();
    expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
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
});
