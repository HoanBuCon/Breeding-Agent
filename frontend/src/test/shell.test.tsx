import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { User } from "@/api/types";
import { deskSummary, ticketPage } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff } from "./harness";
import { matchMediaAt } from "./viewport";

beforeEach(() => window.localStorage.clear());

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

describe("list states", () => {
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
});

describe("ticket search on a phone", () => {
  it("opens from a button across the header and closes with Escape", async () => {
    vi.stubGlobal("matchMedia", matchMediaAt(375));
    mockBackend({ "GET /api/auth/me": () => staff });
    const user = userEvent.setup();
    renderApp("/approvals");
    await user.click(await screen.findByRole("button", { name: "Tìm ticket" }));
    expect(screen.getByRole("searchbox")).toHaveFocus();
    expect(screen.queryByRole("button", { name: /^Tài khoản/ })).not.toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("searchbox")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tìm ticket" })).toHaveFocus();
    expect(screen.getByRole("button", { name: /^Tài khoản/ })).toBeInTheDocument();
  });
});
