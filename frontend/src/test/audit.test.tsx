import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { auditEntry, auditPage } from "./fixtures";
import { employee, mockBackend, renderApp, staff, type Handler } from "./harness";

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

  it("shows markup in the details as text and never as elements", async () => {
    backend(() => auditPage([auditEntry({ details: { note: '<img src=x onerror="alert(1)"><b>bold</b>' } })]));
    const user = userEvent.setup();
    const { container } = renderApp("/desk/audit");
    await user.click(await screen.findByRole("button", { name: "Chi tiết bản ghi 41" }));

    expect(screen.getByText(/<img src=x onerror/)).toBeInTheDocument();
    expect(container.querySelector("main img")).toBeNull();
    expect(container.querySelector("main b")).toBeNull();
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

  it("sends a date range in Vietnam time and counts the whole last day", async () => {
    const { last } = backend(() => auditPage([auditEntry()], 1));
    renderApp("/desk/audit?from=2026-12-01&to=2026-12-31");
    await screen.findByRole("region", { name: LOG_REGION });
    expect(last().searchParams.get("from")).toBe("2026-12-01T00:00:00");
    expect(last().searchParams.get("to")).toBe("2027-01-01T00:00:00");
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
});
