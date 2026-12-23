import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { auditEntry, auditPage } from "./fixtures";
import { employee, mockBackend, renderApp, staff, type Handler } from "./harness";
import { matchMediaAt } from "./viewport";

const admin = { ...staff, employee_code: "NV0200", full_name: "Quản trị IT", role: "it_admin" };
const LOG_REGION = "Nhật ký kiểm toán";

beforeEach(() => window.localStorage.clear());

function backend(handler: Handler, me = admin) {
  const seen: URL[] = [];
  const result = mockBackend({
    "GET /api/auth/me": () => me,
    "GET /api/desk/audit": (request) => {
      seen.push(request.url);
      return handler(request);
    },
  });
  return { ...result, seen, last: () => seen[seen.length - 1]! };
}

describe("the audit log page", () => {
  it("shows an entry with readable labels, the outcome, the rules and a link to the ticket", async () => {
    backend(() =>
      auditPage([
        auditEntry({ outcome: "denied", rule_ids: ["BR-08", "SEC-03"], channel: "agent", actor_type: "agent" }),
      ]),
    );
    renderApp("/desk/audit");

    const region = await screen.findByRole("region", { name: LOG_REGION });
    const row = within(region).getAllByRole("row")[1]!;
    expect(within(row).getByText("Giao ticket")).toBeInTheDocument();
    expect(within(row).getByText("Bị từ chối")).toBeInTheDocument();
    expect(within(row).getByText("BR-08, SEC-03")).toBeInTheDocument();
    expect(within(row).getByText("Trợ lý AI cho Nhân viên IT (NV0100)")).toBeInTheDocument();
    expect(within(row).getByRole("link", { name: "INC-000123" })).toHaveAttribute("href", "/desk/INC-000123");
    expect(within(row).getByText("16/12/2026 15:00")).toBeInTheDocument();
  });

  it.each([
    ["/desk/audit", "false"],
    ["/desk/audit?outcome=denied", "false"],
    ["/desk/audit?rule=BR-08", "true"],
  ])("at %s has the rarer filters unfolded: %s, so none in force is out of sight", async (address, unfolded) => {
    backend(() => auditPage([auditEntry()]));
    renderApp(address);
    const toggle = await screen.findByRole("button", { name: /Thêm bộ lọc|Ẩn bớt bộ lọc/ });
    expect(toggle).toHaveAttribute("aria-expanded", unfolded);
  });

  it("moves the channel and the rules into the opened row when the window is too narrow for nine columns", async () => {
    vi.stubGlobal("matchMedia", matchMediaAt(1279));
    backend(() => auditPage([auditEntry({ rule_ids: ["BR-08"] })]));
    renderApp("/desk/audit");
    const region = await screen.findByRole("region", { name: LOG_REGION });
    expect(within(region).getAllByRole("columnheader")).toHaveLength(7);
    expect(within(region).queryByText("BR-08")).toBeNull();

    await userEvent.click(within(region).getByRole("button", { name: /Chi tiết bản ghi/ }));
    const details = within(region).getByText("BR-08").closest("td");
    expect(details).toHaveAttribute("colspan", "7");
    expect(details).toHaveTextContent("Kênh:");
  });

  it("shows an action it does not know by its raw code", async () => {
    backend(() => auditPage([auditEntry({ action: "billing.refund_everything" })]));
    renderApp("/desk/audit");
    expect(await screen.findByText("billing.refund_everything")).toBeInTheDocument();
  });

  it("leaves the ticket link out of a row without a ticket", async () => {
    backend(() =>
      auditPage([
        auditEntry({ ticket_number: null, action: "auth.login", target_type: "employee", target_ref: "NV0001" }),
      ]),
    );
    renderApp("/desk/audit");
    const region = await screen.findByRole("region", { name: LOG_REGION });
    expect(within(region).queryByRole("link")).toBeNull();
    expect(within(region).getByText("Đăng nhập")).toBeInTheDocument();
  });

  it("opens the details of a row as a list of keys and values and closes it again", async () => {
    backend(() =>
      auditPage([auditEntry({ details: { reason: "đã quá hạn", nested: { a: 1 } }, conversation_public_id: "pub-7" })]),
    );
    const user = userEvent.setup();
    renderApp("/desk/audit");
    const toggle = await screen.findByRole("button", { name: "Chi tiết bản ghi 41" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    await user.click(toggle);

    const details = document.getElementById("audit-details-41")!;
    expect(toggle).toHaveAttribute("aria-controls", "audit-details-41");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(details).toHaveTextContent("reason:đã quá hạn");
    expect(details).toHaveTextContent('nested:{"a":1}');
    expect(details).toHaveTextContent("Hội thoại:pub-7");
    expect(details).toHaveTextContent("Chế độ chính sách:Áp dụng");

    await user.click(toggle);
    expect(document.getElementById("audit-details-41")).toBeNull();
  });

  it("shows markup in the details as text and never as elements", async () => {
    backend(() => auditPage([auditEntry({ details: { note: '<img src=x onerror="alert(1)"><b>bold</b>' } })]));
    const user = userEvent.setup();
    const { container } = renderApp("/desk/audit");
    await user.click(await screen.findByRole("button", { name: "Chi tiết bản ghi 41" }));

    expect(screen.getByText(/<img src=x onerror/)).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
  });

  it("asks for newest first and flips the order from the time header", async () => {
    const { last } = backend(() => auditPage([auditEntry()], 1));
    const user = userEvent.setup();
    renderApp("/desk/audit");
    const header = await screen.findByRole("columnheader", { name: /Thời điểm/ });
    expect(last().searchParams.get("order")).toBe("desc");
    expect(header).toHaveAttribute("aria-sort", "descending");

    await user.click(within(header).getByRole("button"));

    await waitFor(() => expect(last().searchParams.get("order")).toBe("asc"));
    expect(screen.getByRole("columnheader", { name: /Thời điểm/ })).toHaveAttribute("aria-sort", "ascending");
  });
});

describe("filters of the audit log", () => {
  it("sends a select filter, shows a chip for it, and drops it with the chip", async () => {
    const { last } = backend(() => auditPage([auditEntry()], 90));
    const user = userEvent.setup();
    renderApp("/desk/audit?page=3");
    await screen.findByText("51–75 trong tổng 90");

    await user.selectOptions(screen.getByLabelText("Kết quả"), "denied");

    await waitFor(() => expect(last().searchParams.get("outcome")).toBe("denied"));
    expect(last().searchParams.get("offset")).toBe("0");
    expect(screen.getByRole("list", { name: "Bộ lọc đang áp dụng" })).toHaveTextContent("Kết quả: Bị từ chối");

    await user.click(screen.getByRole("button", { name: "Xóa bộ lọc Kết quả: Bị từ chối" }));
    await waitFor(() => expect(last().searchParams.has("outcome")).toBe(false));
  });

  it("reads every filter from the address", async () => {
    const { last } = backend(() => auditPage([auditEntry()], 1));
    renderApp(
      "/desk/audit?actor_type=agent&actor=NV0001&channel=agent&action=ticket.&outcome=denied&rule=BR-08&ticket=INC-000123&conversation=pub-7",
    );
    await screen.findByRole("region", { name: LOG_REGION });
    const query = Object.fromEntries(last().searchParams);
    expect(query).toMatchObject({
      actor_type: "agent",
      actor: "NV0001",
      channel: "agent",
      action: "ticket.",
      outcome: "denied",
      rule_id: "BR-08",
      ticket: "INC-000123",
      conversation: "pub-7",
    });
  });

  it("sends a date range in Vietnam time and counts the whole last day", async () => {
    const { last } = backend(() => auditPage([auditEntry()], 1));
    renderApp("/desk/audit?from=2026-12-01&to=2026-12-31");
    await screen.findByRole("region", { name: LOG_REGION });
    expect(last().searchParams.get("from")).toBe("2026-12-01T00:00:00");
    expect(last().searchParams.get("to")).toBe("2027-01-01T00:00:00");
  });

  it.each([
    "from=yesterday",
    "to=2026-13-45",
    "actor=NV 0001",
    "ticket=INC%2F1",
    "action=Ticket%25",
    "outcome=maybe",
    "channel=fax",
    "actor_type=robot",
    "rule=%00",
    "conversation=a%20b",
  ])("leaves out %s from the request", async (query) => {
    const { last } = backend(() => auditPage([auditEntry()], 1));
    renderApp(`/desk/audit?${query}`);
    await screen.findByRole("region", { name: LOG_REGION });
    expect([...last().searchParams.keys()].sort()).toEqual(["limit", "offset", "order"]);
  });

  it("applies a code field on Enter and on leaving the field, not on each key", async () => {
    const { seen, last } = backend(() => auditPage([auditEntry()], 1));
    const user = userEvent.setup();
    renderApp("/desk/audit");
    await screen.findByRole("region", { name: LOG_REGION });
    const before = seen.length;

    await user.type(screen.getByLabelText("Mã ticket"), "INC-000123");
    expect(seen.length).toBe(before);
    await user.keyboard("{Enter}");
    await waitFor(() => expect(last().searchParams.get("ticket")).toBe("INC-000123"));

    await user.type(screen.getByLabelText("Mã nhân viên"), "NV0001");
    await user.tab();
    await waitFor(() => expect(last().searchParams.get("actor")).toBe("NV0001"));
  });

  it("explains a code with characters the server would refuse and does not send it", async () => {
    const { seen } = backend(() => auditPage([auditEntry()], 1));
    const user = userEvent.setup();
    renderApp("/desk/audit");
    await screen.findByRole("region", { name: LOG_REGION });
    const before = seen.length;

    await user.type(screen.getByLabelText("Mã ticket"), "INC 1%{Enter}");

    const field = screen.getByLabelText("Mã ticket");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText(/Chỉ gồm chữ, số/)).toBeInTheDocument();
    expect(seen.length).toBe(before);
  });

  it("puts the filters of the page into the CSV link, without the page and the size", async () => {
    backend(() => auditPage([auditEntry()], 90));
    renderApp("/desk/audit?outcome=denied&from=2026-12-01&ticket=INC-000123&page=2&size=50");
    const link = await screen.findByRole("link", { name: /Tải CSV/ });

    const url = new URL(link.getAttribute("href")!, "http://localhost");
    expect(url.pathname).toBe("/api/desk/audit/export.csv");
    expect(Object.fromEntries(url.searchParams)).toEqual({
      outcome: "denied",
      from: "2026-12-01T00:00:00",
      ticket: "INC-000123",
      order: "desc",
    });
    expect(link).toHaveAttribute("download");
  });
});

describe("states of the audit log", () => {
  it("says the log is empty when nothing was ever recorded", async () => {
    backend(() => auditPage([]));
    renderApp("/desk/audit");
    expect(await screen.findByText("Nhật ký còn trống.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Tải CSV/ })).toBeNull();
  });

  it("offers to clear the filters when none matches", async () => {
    backend(() => auditPage([]));
    renderApp("/desk/audit?outcome=error");
    expect(await screen.findByText("Không có bản ghi khớp bộ lọc.")).toBeInTheDocument();
  });

  it("shows a skeleton while loading", async () => {
    backend(() => new Promise(() => undefined));
    renderApp("/desk/audit");
    expect(await screen.findByRole("status", { name: "Đang tải danh sách" })).toBeInTheDocument();
  });

  it("shows the error and tries again", async () => {
    let fail = true;
    backend(() => (fail ? new Response("{}", { status: 500 }) : auditPage([auditEntry()], 1)));
    const user = userEvent.setup();
    renderApp("/desk/audit");
    await screen.findByRole("alert");
    fail = false;
    await user.click(screen.getByRole("button", { name: "Thử lại" }));
    expect(await screen.findByRole("region", { name: LOG_REGION })).toBeInTheDocument();
  });

  it("turns away an IT agent and an employee without asking the server for the log", async () => {
    for (const person of [staff, employee]) {
      const { seen } = backend(() => auditPage([auditEntry()]), person);
      const { unmount } = renderApp("/desk/audit");
      expect(await screen.findByText(/chỉ dành cho/)).toBeInTheDocument();
      expect(seen).toEqual([]);
      unmount();
    }
  });

  it("lists the audit log in the navigation for the IT admin only", async () => {
    backend(() => auditPage([auditEntry()]), staff);
    const first = renderApp("/desk");
    await screen.findByRole("link", { name: "Hàng đợi" });
    expect(screen.queryByRole("link", { name: "Nhật ký kiểm toán" })).toBeNull();
    first.unmount();

    backend(() => auditPage([auditEntry()]), admin);
    renderApp("/desk/audit");
    const audit = await screen.findByRole("link", { name: "Nhật ký kiểm toán" });
    expect(audit).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Hàng đợi" })).not.toHaveAttribute("aria-current");
  });
});

describe("accessibility of the audit log", () => {
  beforeAll(() => {
    HTMLCanvasElement.prototype.getContext = () => null;
  });

  it.each(["light", "dark"])("has no serious or critical violation with a row open in %s mode", async (mode) => {
    window.localStorage.setItem("theme-mode", mode);
    backend(() =>
      auditPage([auditEntry({ outcome: "denied", rule_ids: ["BR-08"] }), auditEntry({ id: 42, outcome: "error" })], 2),
    );
    const user = userEvent.setup();
    const { container } = renderApp("/desk/audit?outcome=denied");
    await user.click(await screen.findByRole("button", { name: "Chi tiết bản ghi 41" }));

    const results = await axe(container, { rules: { "color-contrast": { enabled: false } } });
    const serious = results.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" | ")}`)).toEqual([]);
  });
});
