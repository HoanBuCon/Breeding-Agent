import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { deskSummary, ticketPage } from "./fixtures";
import { employee, type Handler, mockBackend, recordQueries, renderApp, staff } from "./harness";

beforeEach(() => window.localStorage.clear());

function gate() {
  let open!: () => void;
  const opened = new Promise<void>((resolve) => (open = resolve));
  return { opened, open };
}

describe("a list keeps focus and rows while the next page loads", () => {
  it.each([
    {
      name: "my tickets",
      path: "/tickets",
      api: "GET /api/tickets",
      user: employee,
      page: (items: unknown[]) => ticketPage(items, 40),
      oldRow: deskSummary({ subject: "Dòng của bộ lọc cũ" }),
      change: (user: ReturnType<typeof userEvent.setup>) =>
        user.selectOptions(screen.getByLabelText("Trạng thái"), "closed"),
      filtered: (url: URL) => url.searchParams.has("status"),
    },
  ])("$name: changing the filter never shows the rows of the old filter", async (list) => {
    const filtered = gate();
    mockBackend({
      "GET /api/auth/me": () => list.user,
      [list.api]: async ({ url }) => {
        if (list.filtered(url)) {
          await filtered.opened;
          return list.page([]);
        }
        return list.page([list.oldRow]);
      },
    });
    const user = userEvent.setup();
    renderApp(list.path);
    await screen.findByText("Dòng của bộ lọc cũ");
    await list.change(user);
    await waitFor(() => expect(screen.queryByText("Dòng của bộ lọc cũ")).toBeNull());
    expect(screen.queryByText(/trong tổng/)).toBeNull();
    filtered.open();
    await waitFor(() => expect(screen.queryByRole("status", { name: /Đang tải/ })).toBeNull());
  });
});

const deskBackend = (handler: Handler) =>
  mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": handler });

const myBackend = (handler: Handler) =>
  mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": handler });

const header = (name: string) => screen.getByRole("columnheader", { name });

describe("sorting a table", () => {
  it("goes from not sorted to ascending to descending and back, with aria-sort and an arrow only on that column", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 1));
    deskBackend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk");
    await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(queries.last().searchParams.has("sort")).toBe(false);
    for (const th of screen.getAllByRole("columnheader")) expect(th).not.toHaveAttribute("aria-sort");

    await user.click(within(header("Ưu tiên")).getByRole("button"));
    await waitFor(() => expect(header("Ưu tiên")).toHaveAttribute("aria-sort", "ascending"));
    expect(queries.last().searchParams.get("sort")).toBe("priority");
    expect(queries.last().searchParams.get("order")).toBe("asc");
    expect(header("Ưu tiên").querySelector("svg")).not.toBeNull();
    expect(header("Mã").querySelector("svg")).toBeNull();
    expect(header("Mã")).not.toHaveAttribute("aria-sort");

    await user.click(within(header("Ưu tiên")).getByRole("button"));
    await waitFor(() => expect(header("Ưu tiên")).toHaveAttribute("aria-sort", "descending"));
    expect(queries.last().searchParams.get("order")).toBe("desc");

    await user.click(within(header("Ưu tiên")).getByRole("button"));
    await waitFor(() => expect(header("Ưu tiên")).not.toHaveAttribute("aria-sort"));
    expect(queries.last().searchParams.has("sort")).toBe(false);
    expect(queries.last().searchParams.has("order")).toBe(false);
  });
});

describe("rows per page", () => {
  it.each([
    ["/desk", deskBackend],
    ["/tickets", myBackend],
  ] as const)("changes the page size of %s, in the address, and returns to page 1", async (path, backend) => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 120));
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp(`${path}?page=3`);
    await screen.findByText("51–75 trong tổng 120");
    const select = screen.getByLabelText("Số dòng mỗi trang");
    expect(
      within(select)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["25", "50", "100"]);
    await user.selectOptions(select, "100");
    await screen.findByText("1–100 trong tổng 120");
    expect(queries.last().searchParams.get("limit")).toBe("100");
    expect(queries.last().searchParams.get("offset")).toBe("0");
    expect(screen.getByLabelText("Số dòng mỗi trang")).toHaveFocus();
    await user.selectOptions(screen.getByLabelText("Số dòng mỗi trang"), "25");
    await screen.findByText("1–25 trong tổng 120");
    expect(queries.last().searchParams.get("limit")).toBe("25");
  });
});

describe("filters in force", () => {
  const FILTERED = "/desk?status=in_progress&priority=P1&group=L1&q=vpn&mine=1";

  it("removes only the filter of its chip and moves focus to a chip that stays", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 60));
    deskBackend(queries.handler);
    const user = userEvent.setup();
    renderApp(`${FILTERED}&page=2`);
    await screen.findByText("26–50 trong tổng 60");
    await user.click(screen.getByRole("button", { name: "Xóa bộ lọc Ưu tiên: P1 (khẩn cấp)" }));
    await waitFor(() => expect(queries.last().searchParams.has("priority")).toBe(false));
    expect(queries.last().searchParams.get("status")).toBe("in_progress");
    expect(queries.last().searchParams.get("q")).toBe("vpn");
    expect(queries.last().searchParams.get("offset")).toBe("0");
    expect(screen.getByRole("button", { name: "Xóa bộ lọc Nhóm: L1" })).toHaveFocus();
    expect(document.body).not.toHaveFocus();
  });
});
