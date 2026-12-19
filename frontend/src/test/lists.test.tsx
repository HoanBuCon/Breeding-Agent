import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { approvalDetail, approvalPage, approvalSummary, deskSummary, ticketPage } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff, type Handler } from "./harness";

beforeEach(() => window.localStorage.clear());

function recordQueries(body: (url: URL) => unknown) {
  const seen: URL[] = [];
  const handler: Handler = ({ url }) => {
    seen.push(url);
    return body(url);
  };
  return { seen, handler, last: () => seen[seen.length - 1]! };
}

describe("my tickets: pages and filter", () => {
  const backend = (handler: Handler) => mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": handler });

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

describe("approvals: pending and processed", () => {
  const processed = [
    { ...approvalSummary, approval_number: "APR-000040", status: "rejected", action_type: "fulfil_catalog_item", ticket_subject: "Xin cấp chuột" },
    { ...approvalSummary, approval_number: "APR-000041", status: "execution_failed" },
  ];

  const backend = (handler: Handler) =>
    mockBackend({ "GET /api/auth/me": () => ({ ...employee, pending_approvals: 1 }), "GET /api/approvals": handler });

  it("asks for pending requests only on the first tab and labels every column in Vietnamese", async () => {
    const queries = recordQueries(() => approvalPage([approvalSummary], 1, 1));
    backend(queries.handler);
    renderApp("/approvals");
    const row = (await screen.findByRole("link", { name: "APR-000045" })).closest("tr")!;
    expect(queries.last().searchParams.getAll("status")).toEqual(["pending"]);
    expect(within(row).getByText("Cấp quyền truy cập")).toBeInTheDocument();
    expect(within(row).getByText("Xin quyền thư mục Kế toán")).toBeInTheDocument();
    expect(within(row).getByText("Chờ duyệt")).toBeInTheDocument();
    expect(row).not.toHaveTextContent(/grant_access|pending/);
    expect(screen.getByRole("tab", { name: "Chờ duyệt" })).toHaveAttribute("aria-selected", "true");
  });

  it("sends every status except pending on the processed tab, and goes back to page 1 when the tab changes", async () => {
    const queries = recordQueries((url) =>
      url.searchParams.getAll("status").includes("approved") ? approvalPage(processed, 60) : approvalPage([approvalSummary], 60, 1),
    );
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/approvals?page=3");
    await screen.findByText("51–60 trong tổng 60");
    await user.click(screen.getByRole("tab", { name: "Đã xử lý" }));
    await screen.findByRole("link", { name: "APR-000040" });
    expect(queries.last().searchParams.getAll("status").sort()).toEqual(
      ["approved", "execution_failed", "executed", "expired", "rejected"].sort(),
    );
    expect(queries.last().searchParams.get("offset")).toBe("0");
    expect(screen.getByText("Xin cấp chuột")).toBeInTheDocument();
    expect(screen.getByText("Cấp phát hạng mục từ danh mục")).toBeInTheDocument();
    expect(screen.getByText("Đã từ chối")).toBeInTheDocument();
    expect(screen.getByText("Đã duyệt, thực hiện lỗi")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Đã xử lý" })).toHaveAttribute("aria-selected", "true");
  });

  it("keeps the tab and page in the address and reads them back", async () => {
    const queries = recordQueries(() => approvalPage(processed, 60));
    backend(queries.handler);
    renderApp("/approvals?tab=done&page=2");
    await screen.findByText("26–50 trong tổng 60");
    expect(queries.last().searchParams.get("offset")).toBe("25");
    expect(queries.last().searchParams.getAll("status")).not.toContain("pending");
  });

  it("falls back to the pending tab for an unknown tab", async () => {
    const queries = recordQueries(() => approvalPage([], 0));
    backend(queries.handler);
    renderApp("/approvals?tab=whatever");
    await screen.findByText("Không có yêu cầu nào đang chờ bạn phê duyệt.");
    expect(queries.last().searchParams.getAll("status")).toEqual(["pending"]);
  });

  it("says each tab is empty in its own words", async () => {
    backend(() => approvalPage([], 0));
    const user = userEvent.setup();
    renderApp("/approvals");
    await screen.findByText("Không có yêu cầu nào đang chờ bạn phê duyệt.");
    await user.click(screen.getByRole("tab", { name: "Đã xử lý" }));
    expect(await screen.findByText("Bạn chưa xử lý yêu cầu nào.")).toBeInTheDocument();
  });

  it("moves between the tabs with the arrow keys", async () => {
    backend(() => approvalPage([], 0));
    const user = userEvent.setup();
    renderApp("/approvals");
    const pending = await screen.findByRole("tab", { name: "Chờ duyệt" });
    pending.focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Đã xử lý" })).toHaveFocus();
    expect(screen.getByRole("tab", { name: "Đã xử lý" })).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{ArrowLeft}");
    expect(screen.getByRole("tab", { name: "Chờ duyệt" })).toHaveAttribute("aria-selected", "true");
  });
});

describe("approval decision: what the server answers and who may decide", () => {
  const detailBackend = (decision: Handler, detail: unknown = approvalDetail) =>
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => detail,
      "POST /api/approvals/APR-000045/decision": decision,
    });

  it("shows a refusal of the reason next to the field and keeps what was typed", async () => {
    detailBackend(() => apiError(422, "invalid_rejection_reason", "Cần ghi lý do khi từ chối yêu cầu."));
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    const note = await screen.findByLabelText(/Ghi chú quyết định/);
    await user.type(note, "x");
    await user.click(screen.getByRole("button", { name: "Từ chối yêu cầu" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Từ chối yêu cầu" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Cần ghi lý do khi từ chối yêu cầu.");
    expect(note).toHaveAttribute("aria-invalid", "true");
    expect(note).toHaveAccessibleDescription(
      "Người yêu cầu sẽ đọc được lý do từ chối. Ghi chú khi phê duyệt không được gửi cho người yêu cầu. Cần ghi lý do khi từ chối yêu cầu.",
    );
    expect(note).toHaveValue("x");
    expect(screen.getAllByRole("alert")).toHaveLength(1);
  });

  it("drops the server's refusal as soon as the reason is edited", async () => {
    detailBackend(() => apiError(422, "invalid_rejection_reason", "Cần ghi lý do khi từ chối yêu cầu."));
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    const note = await screen.findByLabelText(/Ghi chú quyết định/);
    await user.type(note, "x");
    await user.click(screen.getByRole("button", { name: "Từ chối yêu cầu" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Từ chối yêu cầu" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await screen.findByRole("alert");
    await user.type(note, "y");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(note).toHaveValue("xy");
  });

  it("shows any other server error as an ordinary error, not as a problem with the reason", async () => {
    detailBackend(() => apiError(409, "approval_not_pending", "Yêu cầu đã được xử lý."));
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    await user.click(await screen.findByRole("button", { name: "Phê duyệt yêu cầu" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Yêu cầu đã được xử lý.");
    expect(screen.getByLabelText(/Ghi chú quyết định/)).not.toHaveAttribute("aria-invalid", "true");
  });

  it("offers the decision only while the request is pending", async () => {
    detailBackend(() => ({}), { ...approvalDetail, status: "pending" });
    const view = renderApp("/approvals/APR-000045");
    expect(await screen.findByRole("button", { name: "Phê duyệt yêu cầu" })).toBeInTheDocument();
    view.unmount();
    for (const status of ["approved", "executed", "rejected", "expired", "execution_failed"]) {
      detailBackend(() => ({}), { ...approvalDetail, status });
      const other = renderApp("/approvals/APR-000045");
      await screen.findByRole("heading", { level: 1 });
      expect(screen.queryByRole("button", { name: "Phê duyệt yêu cầu" })).toBeNull();
      expect(screen.queryByRole("button", { name: "Từ chối yêu cầu" })).toBeNull();
      expect(screen.queryByLabelText(/Ghi chú quyết định/)).toBeNull();
      other.unmount();
    }
  });
});

describe("IT queue: search, mine and pages", () => {
  const backend = (handler: Handler) => mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": handler });
  const queue = (url: URL) =>
    url.searchParams.has("q") || url.searchParams.has("mine") ? { items: [], total: 0 } : { items: [deskSummary()], total: 60 };

  it("does not search on every key, only when the form is submitted", async () => {
    const queries = recordQueries(() => ({ items: [deskSummary()], total: 1 }));
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk");
    await screen.findByText("Không vào được VPN từ nhà");
    const before = queries.seen.length;
    await user.type(screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" }), "vpn");
    expect(queries.seen).toHaveLength(before);
    await user.keyboard("{Enter}");
    await waitFor(() => expect(queries.last().searchParams.get("q")).toBe("vpn"));
  });

  it("sends q from the search button, and returns to page 1", async () => {
    const queries = recordQueries((url) => queue(url));
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk?page=3");
    await screen.findByText("51–60 trong tổng 60");
    await user.type(screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" }), "VPN 100%");
    await user.click(screen.getByRole("button", { name: "Tìm" }));
    await screen.findByText("Không có ticket khớp bộ lọc.");
    expect(queries.last().searchParams.get("q")).toBe("VPN 100%");
    expect(queries.last().searchParams.get("offset")).toBe("0");
  });

  it("cuts the text at 100 characters in the field and in the request", async () => {
    const queries = recordQueries(() => ({ items: [deskSummary()], total: 1 }));
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp(`/desk?q=${"a".repeat(150)}`);
    await screen.findByText("Không vào được VPN từ nhà");
    expect(queries.last().searchParams.get("q")).toHaveLength(100);
    expect(screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" })).toHaveAttribute("maxlength", "100");
    await user.clear(screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" }));
    await user.paste("b".repeat(150));
    expect((screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" }) as HTMLInputElement).value).toHaveLength(100);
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

  it("leaves q out of the request when the text is only spaces or control characters", async () => {
    const queries = recordQueries(() => ({ items: [deskSummary()], total: 1 }));
    backend(queries.handler);
    renderApp("/desk?q=%00%20%20");
    await screen.findByText("Không vào được VPN từ nhà");
    expect(queries.last().searchParams.has("q")).toBe(false);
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

  it("reads q and mine back from the address", async () => {
    const queries = recordQueries(() => ({ items: [deskSummary()], total: 1 }));
    backend(queries.handler);
    renderApp("/desk?q=vpn&mine=1");
    await screen.findByText("Không vào được VPN từ nhà");
    expect(queries.last().searchParams.get("q")).toBe("vpn");
    expect(queries.last().searchParams.get("mine")).toBe("true");
    expect(screen.getByRole("checkbox", { name: "Của tôi" })).toBeChecked();
    expect(screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" })).toHaveValue("vpn");
  });

  it.each(["0", "true", "yes"])("does not take mine=%s for the switch being on", async (value) => {
    const queries = recordQueries(() => ({ items: [deskSummary()], total: 1 }));
    backend(queries.handler);
    renderApp(`/desk?mine=${value}`);
    await screen.findByText("Không vào được VPN từ nhà");
    expect(queries.last().searchParams.has("mine")).toBe(false);
    expect(screen.getByRole("checkbox", { name: "Của tôi" })).not.toBeChecked();
  });

  it("shows its own empty state for a search with no result, and one button clears the search, mine and the page", async () => {
    const queries = recordQueries((url) => queue(url));
    backend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk?q=zzz&mine=1&status=new&page=2");
    expect(await screen.findByText("Không có ticket khớp bộ lọc.")).toBeInTheDocument();
    expect(screen.queryByText("Hàng đợi trống.")).toBeNull();
    await user.click(screen.getAllByRole("button", { name: "Xóa bộ lọc" })[0]!);
    await screen.findByText("1–25 trong tổng 60");
    const sent = queries.last().searchParams;
    expect([sent.has("q"), sent.has("mine"), sent.has("status"), sent.get("offset")]).toEqual([false, false, false, "0"]);
    expect(screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" })).toHaveValue("");
    expect(screen.getByRole("checkbox", { name: "Của tôi" })).not.toBeChecked();
  });

  it("uses the shared pager and no second one", async () => {
    backend(() => ({ items: [deskSummary()], total: 60 }));
    renderApp("/desk");
    await screen.findByText("1–25 trong tổng 60");
    expect(screen.getAllByRole("navigation", { name: "Phân trang" })).toHaveLength(1);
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

  it.each(lists)("$name: the pager button keeps focus, the old rows stay, and the range waits for the new page", async (list) => {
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
  });

  it.each([
    {
      name: "my tickets",
      path: "/tickets",
      api: "GET /api/tickets",
      user: employee,
      page: (items: unknown[]) => ticketPage(items, 40),
      oldRow: deskSummary({ subject: "Dòng của bộ lọc cũ" }),
      change: (user: ReturnType<typeof userEvent.setup>) => user.selectOptions(screen.getByLabelText("Trạng thái"), "closed"),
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
      change: (user: ReturnType<typeof userEvent.setup>) => user.click(screen.getByRole("checkbox", { name: "Của tôi" })),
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

describe("the search field", () => {
  const queries = recordQueries(() => ({ items: [deskSummary()], total: 1 }));
  const backend = () => mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": queries.handler });

  it("keeps focus and what was typed after Enter", async () => {
    backend();
    const user = userEvent.setup();
    renderApp("/desk");
    await screen.findByText("Không vào được VPN từ nhà");
    const field = screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" });
    await user.type(field, "vpn{Enter}");
    await waitFor(() => expect(queries.last().searchParams.get("q")).toBe("vpn"));
    await screen.findByText("Không vào được VPN từ nhà");
    expect(screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" })).toBe(field);
    expect(document.activeElement).toBe(field);
    expect(field).toHaveValue("vpn");
  });

  it("follows the address when the search is cleared from outside the field", async () => {
    backend();
    const user = userEvent.setup();
    renderApp("/desk?q=vpn");
    const field = await screen.findByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" });
    expect(field).toHaveValue("vpn");
    await user.type(field, " lỗi");
    await user.click(screen.getByRole("button", { name: "Xóa bộ lọc" }));
    expect(field).toHaveValue("");
    expect(screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" })).toBe(field);
  });

  it("keeps text that was typed but not yet submitted while other filters change", async () => {
    backend();
    const user = userEvent.setup();
    renderApp("/desk");
    const field = await screen.findByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" });
    await user.type(field, "chưa gửi");
    await user.selectOptions(screen.getByLabelText("Ưu tiên"), "P1");
    expect(field).toHaveValue("chưa gửi");
  });
});

describe("the note of a decision", () => {
  it.each([
    ["withdrawn_by_requester", "Người yêu cầu đã rút yêu cầu"],
    ["Không đủ thẩm quyền", "Không đủ thẩm quyền"],
    ["WITHDRAWN_BY_REQUESTER", "WITHDRAWN_BY_REQUESTER"],
  ])("shows %j as %j", async (note, shown) => {
    mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => ({ ...approvalDetail, status: "expired", decision_note: note }),
    });
    renderApp("/approvals/APR-000045");
    const main = await screen.findByRole("main");
    await screen.findByText("Ghi chú quyết định:");
    expect(main).toHaveTextContent(`Ghi chú quyết định: ${shown}`);
    if (note === "withdrawn_by_requester") expect(main).not.toHaveTextContent("withdrawn_by_requester");
  });
});

describe("the scroll area of a table", () => {
  it("is the containing block of the hidden text in its rows, so that text cannot stretch the page", async () => {
    mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": () => ({ items: [deskSummary()], total: 1 }) });
    renderApp("/desk");
    const region = await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(region.querySelector(".sr-only")).not.toBeNull();
    expect(region).toHaveClass("relative", "overflow-auto");
  });
});
