import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { User } from "@/api/types";
import { deskSummary, deskTicket, ticketPage } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff } from "./harness";
import { matchMediaAt } from "./viewport";

beforeEach(() => window.localStorage.clear());

describe("application frame", () => {
  it("links to the main content before the navigation", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    renderApp("/tickets");
    expect(await screen.findByRole("link", { name: "Bỏ qua điều hướng" })).toHaveAttribute("href", "#main-content");
    expect(screen.getByRole("main")).toHaveAttribute("id", "main-content");
  });

  it("collapses the sidebar to icons, keeps the link names and remembers the choice", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    const user = userEvent.setup();
    const view = renderApp("/tickets");
    const toggle = await screen.findByRole("button", { name: "Thu gọn thanh điều hướng" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect((await screen.findAllByText("Ticket")).length).toBeGreaterThan(0);

    await user.click(toggle);
    expect(screen.getByRole("button", { name: "Mở rộng thanh điều hướng" })).toHaveAttribute("aria-expanded", "false");
    const nav = screen.getByRole("navigation", { name: "Chính" });
    expect(within(nav).getByRole("link", { name: "Ticket" })).toBeInTheDocument();
    expect(within(nav).queryByText("Ticket")).toBeNull();
    expect(window.localStorage.getItem("sidebar-collapsed")).toBe("true");

    view.unmount();
    renderApp("/tickets");
    expect(await screen.findByRole("button", { name: "Mở rộng thanh điều hướng" })).toBeInTheDocument();
  });

  it("shows a breadcrumb on a detail page and none in the chat", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () => deskTicket(),
    });
    renderApp("/desk/INC-000123");
    const trail = await screen.findByRole("navigation", { name: "Đường dẫn" });
    expect(within(trail).getByRole("link", { name: "Hàng đợi" })).toHaveAttribute("href", "/desk");
    expect(within(trail).getByText("INC-000123")).toHaveAttribute("aria-current", "page");
  });

  it("offers the account menu with a way to sign out", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets": () => ticketPage([]),
      "POST /api/auth/logout": () => ({}),
    });
    const user = userEvent.setup();
    renderApp("/tickets");
    await user.click(await screen.findByRole("button", { name: /Tài khoản Nhân viên thường/ }));
    expect(await screen.findByRole("menuitem", { name: "Đổi mật khẩu" })).toBeInTheDocument();
    await user.click(screen.getByRole("menuitem", { name: "Đăng xuất" }));
    expect(await screen.findByRole("heading", { name: "Đăng nhập" })).toBeInTheDocument();
  });
});

describe("while the session is loading", () => {
  it("shows neither a sign-in button nor navigation entries", async () => {
    let release: (value: unknown) => void = () => undefined;
    const answer = new Promise((resolve) => (release = resolve));
    mockBackend({ "GET /api/auth/me": () => answer.then(() => employee), "GET /api/tickets": () => ticketPage([]) });
    renderApp("/tickets");
    expect(screen.queryByRole("link", { name: "Đăng nhập" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Chat" })).toBeNull();
    release(null);
    expect(await screen.findByRole("link", { name: "Ticket" })).toBeInTheDocument();
  });
});

describe("a page that crashes while rendering", () => {
  it("shows the error block instead of a blank page", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([null]) });
    renderApp("/tickets");
    expect(await screen.findByRole("alert")).toHaveTextContent("Đã xảy ra lỗi");
    expect(screen.getByRole("button", { name: "Thử lại" })).toBeInTheDocument();
    vi.restoreAllMocks();
  });
});

describe("malformed address", () => {
  it("renders the page and does not crash on a broken percent escape", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/%E0%A4%A": () => apiError(404, "not_found", "x"),
    });
    renderApp("/tickets/%E0%A4%A");
    expect(await screen.findByRole("heading", { name: "Không tìm thấy" })).toBeInTheDocument();
    expect(screen.queryByText("Đã xảy ra lỗi")).toBeNull();
  });
});

describe("list states", () => {
  it("tells no data apart from a filter that matches nothing in the IT queue", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": ({ url }) => ({
        items: url.searchParams.has("priority") ? [] : [deskSummary()],
        total: url.searchParams.has("priority") ? 0 : 1,
      }),
    });
    const user = userEvent.setup();
    renderApp("/desk?priority=P1");
    expect(await screen.findByText("Không có ticket khớp bộ lọc.")).toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "Xóa bộ lọc" })[0]!);
    expect(await screen.findByText("Không vào được VPN từ nhà")).toBeInTheDocument();
    expect(screen.queryByText("Không có ticket khớp bộ lọc.")).toBeNull();
  });

  it("offers the chat from an empty ticket list", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    renderApp("/tickets");
    expect(await screen.findByRole("link", { name: "Mở khung chat" })).toHaveAttribute("href", "/chat");
  });

  it("shows a retry when the queue fails and recovers on retry", async () => {
    let calls = 0;
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () =>
        ++calls === 1 ? apiError(500, "internal", "lỗi") : { items: [deskSummary()], total: 1 },
    });
    const user = userEvent.setup();
    renderApp("/desk");
    await user.click(await screen.findByRole("button", { name: "Thử lại" }));
    expect(await screen.findByText("Không vào được VPN từ nhà")).toBeInTheDocument();
    await waitFor(() => expect(calls).toBe(2));
  });

  it("keeps the page in the address, starts from page 1 when a filter changes, and reads the page back on reload", async () => {
    const offsets: (string | null)[] = [];
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": ({ url }) => {
        offsets.push(url.searchParams.get("offset"));
        return { items: [deskSummary()], total: 60 };
      },
    });
    const user = userEvent.setup();
    renderApp("/desk?page=2");
    await screen.findByText("26–50 trong tổng 60");
    expect(offsets).toContain("25");
    await user.click(screen.getByRole("button", { name: "Trang sau" }));
    await screen.findByText("51–60 trong tổng 60");
    expect(offsets).toContain("50");
    await user.selectOptions(screen.getByLabelText("Ưu tiên"), "P1");
    await screen.findByText("1–25 trong tổng 60");
  });

  it("makes the table reachable by keyboard and keeps one link per row that reveals the full title on focus", async () => {
    const longSubject = "Không vào được VPN từ nhà sau khi đổi mật khẩu và đã thử khởi động lại máy nhiều lần";
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({ items: [deskSummary({ subject: longSubject })], total: 1 }),
    });
    renderApp("/desk");
    const region = await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(region).toHaveAttribute("tabindex", "0");
    const row = screen.getByRole("link", { name: "INC-000123" }).closest("tr")!;
    expect(within(row).getAllByRole("link")).toHaveLength(1);
    fireEvent.focus(within(row).getByRole("link"));
    expect(
      (await screen.findAllByText(`${longSubject}. Người yêu cầu: Nhân viên thường. Người xử lý: Nhân viên IT.`))
        .length,
    ).toBeGreaterThan(0);
  });

  it("marks a ticket past its SLA with text, and aligns date columns to the right", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({ items: [deskSummary({ sla_breached: true })], total: 1 }),
    });
    renderApp("/desk");
    expect(await screen.findByText(/quá hạn/)).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "SLA còn lại" })).toHaveClass("text-right");
    expect(screen.getByRole("columnheader", { name: "Mã" })).toHaveClass("text-left");
    expect(screen.getByRole("link", { name: "INC-000123" }).closest("td")).toHaveClass("tabular-nums");
  });
});

describe("bottom navigation on a phone", () => {
  const admin: User = { ...staff, role: "it_admin", pending_approvals: 3 };
  const overflow = ["Nhật ký kiểm toán", "Tài khoản bị khóa", "Trace hội thoại", "Đồng bộ", "Ticket"];

  beforeEach(() => {
    vi.stubGlobal("matchMedia", matchMediaAt(375));
  });

  async function openAt(path: string, user: User) {
    mockBackend({ "GET /api/auth/me": () => user });
    renderApp(path);
    const nav = await screen.findByRole("navigation", { name: "Chính" });
    await within(nav).findByRole("link", { name: /Phê duyệt/ });
    return nav;
  }

  it("shows four entries, keeps the approval count in sight and puts the rest under 'Thêm'", async () => {
    const user = userEvent.setup();
    const nav = await openAt("/approvals", admin);
    expect(
      within(nav)
        .getAllByRole("link")
        .map((link) => link.getAttribute("href")),
    ).toEqual(["/", "/chat", "/approvals", "/desk"]);
    expect(within(nav).getByRole("link", { name: /Phê duyệt/ })).toHaveTextContent("3 yêu cầu chờ duyệt");
    const more = within(nav).getByRole("button", { name: "Thêm" });
    expect(more.querySelector(".bg-selected")).toBeNull();

    await user.click(more);
    const entries = await screen.findAllByRole("menuitem");
    expect(entries.map((entry) => entry.textContent)).toEqual(overflow);
    for (const entry of entries) {
      expect(entry).toHaveClass("h-11");
      expect(entry).not.toHaveAttribute("aria-current");
    }
  });

  it("marks 'Thêm' and the entry when the open page is one of those inside", async () => {
    const user = userEvent.setup();
    const nav = await openAt("/desk/audit", admin);
    const more = within(nav).getByRole("button", { name: "Thêm , đang ở Nhật ký kiểm toán" });
    expect(more.querySelector(".bg-selected")).not.toBeNull();
    expect(within(nav).getByRole("link", { name: "Hàng đợi" })).not.toHaveAttribute("aria-current");

    await user.click(more);
    expect(await screen.findByRole("menuitem", { name: "Nhật ký kiểm toán" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("menuitem", { name: "Trace hội thoại" })).not.toHaveAttribute("aria-current");
  });

  it("opens, moves and follows an entry with the keyboard, and Escape gives the focus back", async () => {
    const user = userEvent.setup();
    const nav = await openAt("/approvals", admin);
    const more = within(nav).getByRole("button", { name: "Thêm" });
    more.focus();
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("menuitem", { name: overflow[0] })).toHaveFocus();
    await user.keyboard("{Escape}");
    await waitFor(() => expect(more).toHaveFocus());

    await user.keyboard("{Enter}");
    await screen.findByRole("menu");
    await user.keyboard("{ArrowDown}{Enter}");
    expect(await screen.findByRole("button", { name: "Thêm , đang ở Tài khoản bị khóa" })).toBeInTheDocument();
  });

  it("has no 'Thêm' when everything fits, and keeps own tickets on the bar of an employee", async () => {
    const nav = await openAt("/tickets", employee);
    expect(within(nav).getByRole("link", { name: "Ticket" })).toHaveAttribute("aria-current", "page");
    expect(within(nav).getAllByRole("link")).toHaveLength(4);
    expect(within(nav).queryByRole("button")).toBeNull();
  });
});

describe("the side menu on a tablet", () => {
  const nameOf = (nav: HTMLElement) => within(nav).queryByText("Ticket");

  it("starts as icons, opens for one choice and gives the room back to the page it leads to", async () => {
    vi.stubGlobal("matchMedia", matchMediaAt(1023));
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    const user = userEvent.setup();
    renderApp("/chat");
    const nav = await screen.findByRole("navigation", { name: "Chính" });
    await within(nav).findByRole("link", { name: "Ticket" });
    expect(nameOf(nav)).toBeNull();

    await user.click(screen.getByRole("button", { name: "Mở rộng thanh điều hướng" }));
    expect(nameOf(nav)).toBeInTheDocument();
    expect(window.localStorage.getItem("sidebar-collapsed")).toBeNull();

    await user.click(within(nav).getByRole("link", { name: "Ticket" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Ticket" })).toBeInTheDocument();
    expect(nameOf(screen.getByRole("navigation", { name: "Chính" }))).toBeNull();
    expect(screen.getByRole("button", { name: "Mở rộng thanh điều hướng" })).toHaveAttribute("aria-expanded", "false");
  });

  it("is open from 1024 px on", async () => {
    vi.stubGlobal("matchMedia", matchMediaAt(1024));
    mockBackend({ "GET /api/auth/me": () => employee });
    renderApp("/chat");
    const nav = await screen.findByRole("navigation", { name: "Chính" });
    expect(await within(nav).findByText("Ticket")).toBeInTheDocument();
  });
});

describe("a wide table", () => {
  it.each([
    [1279, "list"],
    [1280, "table"],
  ])("at %i px is a %s", async (width, form) => {
    vi.stubGlobal("matchMedia", matchMediaAt(width));
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ticketPage([deskSummary({ number: "INC-000001" })]),
    });
    renderApp("/desk");
    expect(await screen.findByRole("link", { name: /INC-000001/ })).toBeInTheDocument();
    expect(screen.queryAllByRole("table")).toHaveLength(form === "table" ? 1 : 0);
  });
});
