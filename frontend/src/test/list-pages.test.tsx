import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { approvalPage, approvalSummary, deskSummary, ticketPage } from "./fixtures";
import { employee, type Handler, mockBackend, recordQueries, renderApp, staff } from "./harness";

beforeEach(() => window.localStorage.clear());

describe("filters on an empty list", () => {
  it("hides the filters of the IT queue while nothing exists, and shows them for a filter that matches nothing", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": () => ({ items: [], total: 0 }) });
    const first = renderApp("/desk");
    await screen.findByText("Hàng đợi trống.");
    expect(screen.queryByLabelText("Trạng thái")).toBeNull();
    first.unmount();

    renderApp("/desk?priority=P1");
    await screen.findByText("Không có ticket khớp bộ lọc.");
    expect(screen.getByLabelText("Ưu tiên")).toBeInTheDocument();
  });

  it("hides the status filter on my tickets while I have none", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) });
    renderApp("/tickets");
    await screen.findByText("Bạn chưa có yêu cầu nào.");
    expect(screen.queryByLabelText("Trạng thái")).toBeNull();
  });

  it("keeps the filter when tickets exist", async () => {
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([deskSummary()]) });
    renderApp("/tickets");
    await screen.findByText("Không vào được VPN từ nhà");
    expect(screen.getByLabelText("Trạng thái")).toBeInTheDocument();
  });
});

function gate() {
  let open!: () => void;
  const opened = new Promise<void>((resolve) => (open = resolve));
  return { opened, open };
}

describe("a list keeps focus and rows while the next page loads", () => {
  const lists = [
    {
      name: "my tickets",
      path: "/tickets",
      api: "GET /api/tickets",
      user: employee,
      page: (items: unknown[], total: number) => ticketPage(items, total),
      row: (n: number) => deskSummary({ number: `INC-0001${n}0`, subject: `Ticket số ${n}` }),
      region: "Danh sách ticket của tôi",
    },
    {
      name: "approvals",
      path: "/approvals",
      api: "GET /api/approvals",
      user: employee,
      page: (items: unknown[], total: number) => approvalPage(items, total),
      row: (n: number) => ({ ...approvalSummary, approval_number: `APR-0001${n}0`, ticket_subject: `Ticket số ${n}` }),
      region: "Danh sách yêu cầu: chờ duyệt",
    },
    {
      name: "IT queue",
      path: "/desk",
      api: "GET /api/desk/tickets",
      user: staff,
      page: (items: unknown[], total: number) => ({ items, total }),
      row: (n: number) => deskSummary({ number: `INC-0001${n}0`, subject: `Ticket số ${n}` }),
      region: "Danh sách ticket trong hàng đợi",
    },
  ];

  it.each(lists)(
    "$name: the pager button keeps focus, the old rows stay, and the range waits for the new page",
    async (list) => {
      const second = gate();
      mockBackend({
        "GET /api/auth/me": () => list.user,
        [list.api]: async ({ url }) => {
          if (url.searchParams.get("offset") === "25") {
            await second.opened;
            return list.page([list.row(2)], 50);
          }
          return list.page([list.row(1)], 50);
        },
      });
      const user = userEvent.setup();
      renderApp(list.path);
      await screen.findByText("Ticket số 1");
      const next = screen.getByRole("button", { name: "Trang sau" });
      await user.click(next);
      expect(screen.getByText("Đang tải...")).toBeInTheDocument();
      expect(screen.queryByText(/trong tổng/)).toBeNull();
      expect(screen.getByText("Ticket số 1")).toBeInTheDocument();
      expect(screen.getByRole("region", { name: list.region })).toHaveAttribute("aria-busy", "true");
      expect(screen.getByRole("button", { name: "Trang sau" })).toBe(next);
      expect(document.activeElement).toBe(next);

      second.open();
      expect(await screen.findByText("Ticket số 2")).toBeInTheDocument();
      expect(screen.queryByText("Ticket số 1")).toBeNull();
      expect(screen.getByText("26–50 trong tổng 50")).toBeInTheDocument();
      expect(screen.getByRole("region", { name: list.region })).not.toHaveAttribute("aria-busy");
      expect(next).toHaveAttribute("aria-disabled", "true");
      expect(document.activeElement).toBe(next);
    },
  );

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
    {
      name: "IT queue, priority",
      path: "/desk",
      api: "GET /api/desk/tickets",
      user: staff,
      page: (items: unknown[]) => ({ items, total: 40 }),
      oldRow: deskSummary({ subject: "Dòng của bộ lọc cũ" }),
      change: (user: ReturnType<typeof userEvent.setup>) => user.selectOptions(screen.getByLabelText("Ưu tiên"), "P1"),
      filtered: (url: URL) => url.searchParams.has("priority"),
    },
    {
      name: "IT queue, mine",
      path: "/desk",
      api: "GET /api/desk/tickets",
      user: staff,
      page: (items: unknown[]) => ({ items, total: 40 }),
      oldRow: deskSummary({ subject: "Dòng của bộ lọc cũ" }),
      change: (user: ReturnType<typeof userEvent.setup>) =>
        user.click(screen.getByRole("checkbox", { name: "Của tôi" })),
      filtered: (url: URL) => url.searchParams.has("mine"),
    },
    {
      name: "approvals, tab",
      path: "/approvals",
      api: "GET /api/approvals",
      user: employee,
      page: (items: unknown[]) => approvalPage(items, 40),
      oldRow: { ...approvalSummary, ticket_subject: "Dòng của bộ lọc cũ" },
      change: (user: ReturnType<typeof userEvent.setup>) => user.click(screen.getByRole("tab", { name: "Đã xử lý" })),
      filtered: (url: URL) => !url.searchParams.getAll("status").includes("pending"),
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

describe("the scroll area of a table", () => {
  it("is the containing block of the hidden text in its rows, so that text cannot stretch the page", async () => {
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({ items: [deskSummary()], total: 1 }),
    });
    renderApp("/desk");
    const region = await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(region.querySelector(".sr-only")).not.toBeNull();
    expect(region).toHaveClass("relative", "overflow-auto");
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

  it("starts the next column in ascending order and returns to the first page", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 90));
    deskBackend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk?page=3&sort=priority&order=desc");
    await screen.findByText("51–75 trong tổng 90");
    expect(queries.last().searchParams.get("offset")).toBe("50");
    await user.click(within(header("Cập nhật")).getByRole("button"));
    await screen.findByText("1–25 trong tổng 90");
    expect(queries.last().searchParams.get("sort")).toBe("updated_at");
    expect(queries.last().searchParams.get("order")).toBe("asc");
    expect(queries.last().searchParams.get("offset")).toBe("0");
  });

  it.each(["sort=assignee_name&order=desc", "sort=constructor", "sort=id%3Bdrop", "order=desc"])(
    "ignores %s in the address",
    async (query) => {
      const queries = recordQueries(() => ticketPage([deskSummary()], 1));
      deskBackend(queries.handler);
      renderApp(`/desk?${query}`);
      await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
      expect(queries.last().searchParams.has("sort")).toBe(false);
      expect(queries.last().searchParams.has("order")).toBe(false);
    },
  );

  it("keeps the table and the focus on the header button while the sorted rows are on their way", async () => {
    let release: (() => void) | undefined;
    const sorted = new Promise<void>((resolve) => (release = resolve));
    const queries = recordQueries((url) =>
      url.searchParams.has("sort")
        ? sorted.then(() => ticketPage([deskSummary({ number: "INC-000999" })], 1))
        : ticketPage([deskSummary()], 1),
    );
    deskBackend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk");
    const region = await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    const button = within(header("Trạng thái")).getByRole("button");
    await user.click(button);
    await waitFor(() => expect(queries.seen).toHaveLength(2));
    expect(screen.getByRole("region", { name: "Danh sách ticket trong hàng đợi" })).toBe(region);
    expect(region).toHaveAttribute("aria-busy", "true");
    expect(within(header("Trạng thái")).getByRole("button")).toBe(button);
    expect(button).toHaveFocus();
    release!();
    await screen.findByRole("link", { name: "INC-000999" });
    expect(region).not.toHaveAttribute("aria-busy");
    expect(button).toHaveFocus();
  });

  it("sorts the tickets of the employee by the columns they have", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 1));
    myBackend(queries.handler);
    const user = userEvent.setup();
    renderApp("/tickets");
    await screen.findByRole("region", { name: "Danh sách ticket của tôi" });
    expect(screen.getAllByRole("columnheader").map((th) => th.textContent)).toEqual([
      "Mã",
      "Tiêu đề",
      "Trạng thái",
      "Ưu tiên",
      "Cập nhật",
    ]);
    await user.click(within(header("Tiêu đề")).getByRole("button"));
    await waitFor(() => expect(header("Tiêu đề")).toHaveAttribute("aria-sort", "ascending"));
    expect(queries.last().searchParams.get("sort")).toBe("subject");
  });

  it("does not offer a sort on the approvals", async () => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals": () => approvalPage([approvalSummary], 1),
    });
    renderApp("/approvals");
    await screen.findByRole("region", { name: /Danh sách yêu cầu/ });
    expect(screen.queryAllByRole("columnheader").flatMap((th) => within(th).queryAllByRole("button"))).toHaveLength(0);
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

  it.each(["size=7", "size=1000", "size=abc", "size=-25"])(
    "asks for 25 rows when the address says %s",
    async (query) => {
      const queries = recordQueries(() => ticketPage([deskSummary()], 60));
      deskBackend(queries.handler);
      renderApp(`/desk?${query}`);
      await screen.findByText("1–25 trong tổng 60");
      expect(queries.last().searchParams.get("limit")).toBe("25");
    },
  );

  it("is offered on the approvals too", async () => {
    const queries = recordQueries(() => approvalPage([approvalSummary], 80));
    mockBackend({ "GET /api/auth/me": () => employee, "GET /api/approvals": queries.handler });
    const user = userEvent.setup();
    renderApp("/approvals");
    await screen.findByText("1–25 trong tổng 80");
    await user.selectOptions(screen.getByLabelText("Số dòng mỗi trang"), "50");
    await screen.findByText("1–50 trong tổng 80");
    expect(queries.last().searchParams.get("limit")).toBe("50");
  });
});

describe("filters in force", () => {
  const FILTERED = "/desk?status=in_progress&priority=P1&group=L1&q=vpn&mine=1";

  it("shows one chip for each filter, with a remove button named after it", async () => {
    deskBackend(() => ticketPage([deskSummary()], 1));
    renderApp(FILTERED);
    const chips = await screen.findByRole("list", { name: "Bộ lọc đang áp dụng" });
    expect(
      within(chips)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["Trạng thái: Đang xử lý", "Ưu tiên: P1 (khẩn cấp)", "Nhóm: L1", "Từ khóa: vpn", "Của tôi"]);
    for (const name of ["Trạng thái: Đang xử lý", "Ưu tiên: P1 (khẩn cấp)", "Nhóm: L1", "Từ khóa: vpn", "Của tôi"]) {
      expect(within(chips).getByRole("button", { name: `Xóa bộ lọc ${name}` })).toBeInTheDocument();
    }
  });

  it("shows no chip and no clear button without filters", async () => {
    deskBackend(() => ticketPage([deskSummary()], 1));
    renderApp("/desk");
    await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(screen.queryByRole("list", { name: "Bộ lọc đang áp dụng" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Xóa bộ lọc" })).toBeNull();
  });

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

  it("moves focus to the previous chip when the last one goes", async () => {
    deskBackend(() => ticketPage([deskSummary()], 1));
    const user = userEvent.setup();
    renderApp(FILTERED);
    await screen.findByRole("list", { name: "Bộ lọc đang áp dụng" });
    await user.click(screen.getByRole("button", { name: "Xóa bộ lọc Của tôi" }));
    expect(screen.getByRole("button", { name: "Xóa bộ lọc Từ khóa: vpn" })).toHaveFocus();
  });

  it("keeps focus inside the page when the only chip goes, and again after Xóa bộ lọc", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 1));
    deskBackend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk?priority=P2");
    await user.click(await screen.findByRole("button", { name: "Xóa bộ lọc Ưu tiên: P2 (cao)" }));
    await waitFor(() => expect(screen.queryByRole("list", { name: "Bộ lọc đang áp dụng" })).toBeNull());
    expect(screen.getByLabelText("Trạng thái")).toHaveFocus();
  });

  it("clears every filter, the page too, and focus stays on a control", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 60));
    deskBackend(queries.handler);
    const user = userEvent.setup();
    renderApp(`${FILTERED}&page=2&sort=priority`);
    await screen.findByText("26–50 trong tổng 60");
    await user.click(screen.getByRole("button", { name: "Xóa bộ lọc" }));
    await waitFor(() => expect(queries.last().searchParams.has("status")).toBe(false));
    for (const name of ["priority", "group", "q", "mine"]) expect(queries.last().searchParams.has(name)).toBe(false);
    expect(queries.last().searchParams.get("offset")).toBe("0");
    expect(queries.last().searchParams.get("sort")).toBe("priority");
    expect(screen.getByLabelText("Trạng thái")).toHaveFocus();
  });

  it("has a chip for the status of my tickets too", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 1));
    myBackend(queries.handler);
    const user = userEvent.setup();
    renderApp("/tickets?status=resolved");
    await user.click(await screen.findByRole("button", { name: "Xóa bộ lọc Trạng thái: Đã giải quyết" }));
    await waitFor(() => expect(queries.last().searchParams.has("status")).toBe(false));
    expect(screen.getByLabelText("Trạng thái")).toHaveFocus();
  });

  it("does not repeat the clear button of the empty-result block", async () => {
    deskBackend(() => ticketPage([], 0));
    renderApp("/desk?priority=P1");
    await screen.findByText("Không có ticket khớp bộ lọc.");
    expect(screen.getAllByRole("button", { name: "Xóa bộ lọc" })).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Xóa bộ lọc Ưu tiên: P1 (khẩn cấp)" })).toBeInTheDocument();
  });
});
