import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { employee, mockBackend, recordQueries, renderApp, router } from "./harness";

beforeEach(() => window.localStorage.clear());

const NOTHING = { tickets: [], conversations: [], approvals: [], people: [] };
const FOUND = {
  ...NOTHING,
  tickets: [{ number: "INC-000123", subject: "Máy in kẹt giấy", status: "new" }],
  conversations: [
    { public_id: "c1", title: null, preview: "Chào bạn", excerpt: "máy in hỏng", started_at: "2026-12-25T10:00:00Z" },
  ],
};

describe("the search of the portal", () => {
  it("opens with Ctrl+K, groups what was found and opens the marked result", async () => {
    const queries = recordQueries(() => FOUND);
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/search": queries.handler });
    const user = userEvent.setup();
    renderApp("/access");
    await screen.findByRole("button", { name: "Tìm kiếm" });
    await user.keyboard("{Control>}k{/Control}");
    await user.type(screen.getByRole("combobox", { name: "Từ khóa" }), "may in");

    expect(await screen.findByRole("option", { name: /Máy in kẹt giấy/ })).toHaveAttribute("aria-selected", "true");
    const talks = screen.getByRole("group", { name: "Hội thoại" });
    expect(within(talks).getByRole("option")).toHaveTextContent("máy in hỏng");
    expect(queries.seen.map((url) => url.searchParams.get("q"))).toEqual(["may in"]);

    await user.keyboard("{ArrowDown}{Enter}");
    await waitFor(() => expect(router.location.pathname).toBe("/chat/c1"));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("finds only the pages the person has, marks left out", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/search": () => NOTHING });
    const user = userEvent.setup();
    renderApp("/access");
    await user.click(await screen.findByRole("button", { name: "Tìm kiếm" }));
    expect(screen.queryByRole("option", { name: "Hàng đợi" })).not.toBeInTheDocument();
    const home = screen.getByRole("option", { name: "Trang chủ" });
    await user.hover(home);
    expect(home).toHaveAttribute("aria-selected", "true");
    await user.hover(screen.getByRole("combobox", { name: "Từ khóa" }));
    expect(screen.queryByRole("option", { selected: true })).not.toBeInTheDocument();
    await user.type(screen.getByRole("combobox", { name: "Từ khóa" }), "phe duyet");
    await waitFor(() => expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Phê duyệt"]));
  });
});
