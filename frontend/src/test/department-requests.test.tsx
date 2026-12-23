import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { approvalPage, ticketPage } from "./fixtures";
import { matchMediaAt } from "./viewport";
import { employee, mockBackend, renderApp } from "./harness";

beforeEach(() => {
  window.localStorage.clear();
  window.matchMedia = matchMediaAt(1366);
});

const head = { ...employee, department_pending: 1 };
const request = {
  approval_number: "APR-000051",
  requester_code: "NV0011",
  requester_name: "Người trong phòng",
  resource_name: "Thư mục Hợp đồng",
  approver_name: "Chủ tài nguyên",
  status: "pending",
  created_at: "2026-12-16T08:00:00Z",
};

describe("access requests of my department", () => {
  it("lets a department head read who asked for what and who decides, with nothing to press", async () => {
    mockBackend({
      "GET /api/auth/me": () => head,
      "GET /api/approvals": () => approvalPage([]),
      "GET /api/approvals/department": () => ({ items: [request], total: 1 }),
    });
    const user = userEvent.setup();
    renderApp("/approvals");
    await user.click(await screen.findByRole("tab", { name: "Của phòng tôi" }));

    const table = await screen.findByRole("region", { name: "Yêu cầu quyền của nhân viên phòng tôi" });
    for (const text of ["Người trong phòng", "Thư mục Hợp đồng", "Chủ tài nguyên", "APR-000051"])
      expect(table).toHaveTextContent(text);
    expect(within(table).queryByRole("link")).toBeNull();
    expect(within(table).queryByRole("button")).toBeNull();
  });

  it("is a list on a phone", async () => {
    window.matchMedia = matchMediaAt(375);
    mockBackend({
      "GET /api/auth/me": () => head,
      "GET /api/approvals/department": () => ({ items: [request], total: 1 }),
    });
    renderApp("/approvals?tab=department");
    const list = await screen.findByRole("list", { name: "Yêu cầu quyền của nhân viên phòng tôi" });
    expect(within(list).getByRole("listitem")).toHaveTextContent("Chủ tài nguyên duyệt");
  });

  it("has no such tab for someone who heads no department, even by address", async () => {
    const { calls } = mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals": () => approvalPage([]),
    });
    renderApp("/approvals?tab=department");
    expect(await screen.findByText("Không có yêu cầu nào đang chờ bạn phê duyệt.")).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Của phòng tôi" })).toBeNull();
    expect(calls.some((call) => call.path === "/api/approvals/department")).toBe(false);
  });

  it("tells the head on the home page and leads to the tab", async () => {
    mockBackend({ "GET /api/auth/me": () => head, "GET /api/tickets": () => ticketPage([]) });
    renderApp("/");
    expect(await screen.findByRole("link", { name: "1 yêu cầu quyền của phòng chờ người khác duyệt" })).toHaveAttribute(
      "href",
      "/approvals?tab=department",
    );
  });
});
