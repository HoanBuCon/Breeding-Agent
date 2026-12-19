import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { approvalPage, approvalSummary, deskSummary, ticketPage } from "./fixtures";
import { employee, mockBackend, renderApp, staff, type Handler } from "./harness";

beforeEach(() => window.localStorage.clear());

function recordQueries(body: (url: URL) => unknown) {
  const seen: URL[] = [];
  const handler: Handler = ({ url }) => {
    seen.push(url);
    return body(url);
  };
  return { seen, handler, last: () => seen[seen.length - 1]! };
}

const deskBackend = (handler: Handler) => mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": handler });
const myBackend = (handler: Handler) => mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": handler });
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

  it.each(["sort=assignee_name&order=desc", "sort=constructor", "sort=id%3Bdrop", "order=desc"])("ignores %s in the address", async (query) => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 1));
    deskBackend(queries.handler);
    renderApp(`/desk?${query}`);
    await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(queries.last().searchParams.has("sort")).toBe(false);
    expect(queries.last().searchParams.has("order")).toBe(false);
  });

  it("keeps the table and the focus on the header button while the sorted rows are on their way", async () => {
    let release: (() => void) | undefined;
    const sorted = new Promise<void>((resolve) => (release = resolve));
    const queries = recordQueries((url) =>
      url.searchParams.has("sort") ? sorted.then(() => ticketPage([deskSummary({ number: "INC-000999" })], 1)) : ticketPage([deskSummary()], 1),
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
    expect(screen.getAllByRole("columnheader").map((th) => th.textContent)).toEqual(["Mã", "Tiêu đề", "Trạng thái", "Ưu tiên", "Cập nhật"]);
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
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual(["25", "50", "100"]);
    await user.selectOptions(select, "100");
    await screen.findByText("1–100 trong tổng 120");
    expect(queries.last().searchParams.get("limit")).toBe("100");
    expect(queries.last().searchParams.get("offset")).toBe("0");
    expect(screen.getByLabelText("Số dòng mỗi trang")).toHaveFocus();
    await user.selectOptions(screen.getByLabelText("Số dòng mỗi trang"), "25");
    await screen.findByText("1–25 trong tổng 120");
    expect(queries.last().searchParams.get("limit")).toBe("25");
  });

  it.each(["size=7", "size=1000", "size=abc", "size=-25"])("asks for 25 rows when the address says %s", async (query) => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 60));
    deskBackend(queries.handler);
    renderApp(`/desk?${query}`);
    await screen.findByText("1–25 trong tổng 60");
    expect(queries.last().searchParams.get("limit")).toBe("25");
  });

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
    expect(within(chips).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Trạng thái: Đang xử lý",
      "Ưu tiên: P1 (khẩn cấp)",
      "Nhóm: L1",
      "Từ khóa: vpn",
      "Của tôi",
    ]);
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

describe("the columns of the IT queue", () => {
  it("has the columns of the design in order, and names requester and assignee", async () => {
    deskBackend(() =>
      ticketPage(
        [
          deskSummary({ requester_name: "Nguyễn Thị Thu", requester_code: "NV0007", assignee_name: null, assignee_code: null }),
          deskSummary({ number: "INC-000124", requester_name: null, requester_code: null }),
        ],
        2,
      ),
    );
    renderApp("/desk");
    await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(screen.getAllByRole("columnheader").map((th) => th.textContent)).toEqual([
      "Mã",
      "Tiêu đề",
      "Trạng thái",
      "Ưu tiên",
      "Danh mục",
      "Người yêu cầu",
      "Người xử lý",
      "SLA còn lại",
      "Cập nhật",
    ]);
    const [first, second] = screen.getAllByRole("row").slice(1);
    expect(within(first!).getByText("Nguyễn Thị Thu")).toBeInTheDocument();
    expect(within(first!).getByText("Chưa nhận")).toBeInTheDocument();
    expect(within(first!).getByRole("cell", { name: "Mạng / VPN" })).toBeInTheDocument();
    expect(within(second!).getByText("Chưa xác định")).toBeInTheDocument();
  });

  it("shows the time left as text, flags a late ticket, and does not count a resolved one", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-16T20:00:00Z"));
    deskBackend(() =>
      ticketPage(
        [
          deskSummary({ number: "INC-000001", sla_resolve_due: "2026-12-17T08:00:00Z", created_at: "2026-12-16T08:00:00Z" }),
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

describe("the search box of the header", () => {
  it("is on the header of IT staff only, and the queue has no box of its own", async () => {
    deskBackend(() => ticketPage([deskSummary()], 1));
    renderApp("/desk");
    await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(screen.getAllByRole("searchbox")).toHaveLength(1);
    expect(screen.getByRole("banner")).toContainElement(screen.getByRole("searchbox"));
  });

  it("is not there for an employee", async () => {
    myBackend(() => ticketPage([deskSummary()], 1));
    renderApp("/tickets");
    await screen.findByRole("region", { name: "Danh sách ticket của tôi" });
    expect(screen.queryByRole("searchbox")).toBeNull();
  });

  it("opens the queue with the search from another page of the portal", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 1));
    mockBackend({
      "GET /api/auth/me": () => staff,
      "GET /api/tickets": () => ticketPage([deskSummary()], 1),
      "GET /api/desk/tickets": queries.handler,
    });
    const user = userEvent.setup();
    renderApp("/tickets");
    await user.type(await screen.findByRole("searchbox"), "máy in{Enter}");
    await screen.findByRole("region", { name: "Danh sách ticket trong hàng đợi" });
    expect(queries.last().searchParams.get("q")).toBe("máy in");
  });

  it("changes q on the queue and keeps the other filters, or removes it when emptied", async () => {
    const queries = recordQueries(() => ticketPage([deskSummary()], 60));
    deskBackend(queries.handler);
    const user = userEvent.setup();
    renderApp("/desk?priority=P2&page=2");
    await screen.findByText("26–50 trong tổng 60");
    await user.type(screen.getByRole("searchbox"), "vpn{Enter}");
    await waitFor(() => expect(queries.last().searchParams.get("q")).toBe("vpn"));
    expect(queries.last().searchParams.get("priority")).toBe("P2");
    expect(queries.last().searchParams.get("offset")).toBe("0");
    await user.clear(screen.getByRole("searchbox"));
    await user.keyboard("{Enter}");
    await waitFor(() => expect(queries.last().searchParams.has("q")).toBe(false));
  });

  it("shows the search in force, and follows the chip that removes it", async () => {
    deskBackend(() => ticketPage([deskSummary()], 1));
    const user = userEvent.setup();
    renderApp("/desk?q=vpn");
    expect(await screen.findByRole("searchbox")).toHaveValue("vpn");
    await user.click(screen.getByRole("button", { name: "Xóa bộ lọc Từ khóa: vpn" }));
    await waitFor(() => expect(screen.getByRole("searchbox")).toHaveValue(""));
  });
});
