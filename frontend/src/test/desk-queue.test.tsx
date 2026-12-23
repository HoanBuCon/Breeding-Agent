import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { deskSummary, ticketPage } from "./fixtures";
import { employee, type Handler, mockBackend, recordQueries, renderApp, staff } from "./harness";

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
    expect(
      (screen.getByRole("searchbox", { name: "Tìm theo mã hoặc tiêu đề" }) as HTMLInputElement).value,
    ).toHaveLength(100);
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
    expect([sent.has("q"), sent.has("mine"), sent.has("status"), sent.get("offset")]).toEqual([
      false,
      false,
      false,
      "0",
    ]);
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

const deskBackend = (handler: Handler) =>
  mockBackend({ "GET /api/auth/me": () => staff, "GET /api/desk/tickets": handler });

describe("the columns of the IT queue", () => {
  it("has the columns of the design in order, and names requester and assignee", async () => {
    deskBackend(() =>
      ticketPage(
        [
          deskSummary({
            requester_name: "Nguyễn Thị Thu",
            requester_code: "NV0007",
            assignee_name: null,
            assignee_code: null,
          }),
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

const myBackend = (handler: Handler) =>
  mockBackend({ "GET /api/auth/me": () => employee, "GET /api/tickets": handler });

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
