import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { approvalPage } from "./fixtures";
import { matchMediaAt } from "./viewport";
import { employee, mockBackend, recordQueries, renderApp } from "./harness";

beforeEach(() => {
  window.localStorage.clear();
  window.matchMedia = matchMediaAt(1366);
});

const holder = {
  resource_code: "KD-HOPDONG",
  resource_name: "Thư mục Hợp đồng",
  employee_code: "NV0011",
  employee_name: "Người có quyền",
  department_name: "Kế toán",
  granted_via: "approval",
  granted_at: "2026-12-16T08:00:00Z",
  expires_at: "2027-03-16T08:00:00Z",
};

describe("who holds access to my resources", () => {
  it("lets an owner read who holds what, one resource at a time, with nothing to press", async () => {
    const holders = recordQueries(() => ({ items: [holder], total: 1 }));
    mockBackend({
      "GET /api/auth/me": () => ({ ...employee, owns_resources: true }),
      "GET /api/approvals": () => approvalPage([]),
      "GET /api/access/owned": () => [
        { resource_code: "KD-HOPDONG", resource_name: "Thư mục Hợp đồng", holder_count: 1 },
      ],
      "GET /api/access/holders": holders.handler,
    });
    const user = userEvent.setup();
    renderApp("/approvals");
    await user.click(await screen.findByRole("tab", { name: "Người đang có quyền" }));

    const table = await screen.findByRole("region", { name: "Người đang có quyền vào tài nguyên của tôi" });
    for (const text of ["Người có quyền", "NV0011", "Kế toán", "KD-HOPDONG", "16/03/2027"])
      expect(table).toHaveTextContent(text);
    expect(within(table).queryByRole("button")).toBeNull();

    await user.selectOptions(screen.getByLabelText("Tài nguyên"), "KD-HOPDONG");
    expect(holders.last().searchParams.get("resource")).toBe("KD-HOPDONG");
  });

  it("has no such tab for someone who owns nothing, even by address", async () => {
    const { calls } = mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals": () => approvalPage([]),
    });
    renderApp("/approvals?tab=holders");
    expect(await screen.findByText("Không có yêu cầu nào đang chờ bạn phê duyệt.")).toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Người đang có quyền" })).toBeNull();
    expect(calls.some((call) => call.path === "/api/access/holders")).toBe(false);
  });
});
