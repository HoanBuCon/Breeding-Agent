import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { DemoPerson, DemoResource } from "@/api/types";
import { grantRule } from "@/features/demo/company";
import { splitTables } from "@/features/demo/DocumentText";
import { apiError, mockBackend, renderApp } from "./harness";

const minh: DemoPerson = {
  employee_code: "NV0016",
  full_name: "Lê Minh",
  title: "Trưởng phòng Kế toán",
  email: "nv0016@example.com",
  department_code: "KT",
  role: "dept_head",
  is_head: true,
  is_privileged: false,
  direct_reports: 1,
  manager_code: null,
  username: "nv0016",
  employment_status: "active",
  account_status: "active",
  lock_reason: null,
  phone_token: "tok-minh",
  purpose: "Chủ sở hữu thư mục Bảng lương",
  grants: [],
  owned_resource_codes: ["KT-LUONG"],
  owned_item_names: [],
  scenarios: [
    { title: "Duyệt quyền", signed_in: true, say: null, steps: ["Mở trang Phê duyệt"], expect: "Quyền được cấp" },
  ],
};
const an: DemoPerson = {
  ...minh,
  employee_code: "NV0002",
  full_name: "Trần An",
  title: "Kế toán viên",
  role: "employee",
  is_head: false,
  direct_reports: 0,
  phone_token: null,
  owned_resource_codes: [],
  scenarios: [],
};
const payroll: DemoResource = {
  code: "KT-LUONG",
  name: "Thư mục Bảng lương",
  description: "",
  type: "file_share",
  sensitivity: "sensitive",
  department_code: "KT",
  owner_code: "NV0016",
};

function openDemo(path: string, demoMode = true) {
  mockBackend({
    "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
    "GET /api/health": () => ({ status: "ok", demo_mode: demoMode, external_sign_in: false }),
    "GET /api/auth/demo-accounts": () => [],
    "GET /api/demo/company": () => ({
      departments: [{ code: "KT", name: "Kế toán" }],
      people: [an, minh],
      resources: [payroll],
    }),
    "GET /api/demo/documents": () => [],
  });
  renderApp(path);
}

describe("demo pages", () => {
  it("opens from the header of the sign-in page, and only in demo mode", async () => {
    openDemo("/login");
    await userEvent.click(await screen.findByRole("button", { name: "Demo" }));
    await userEvent.click(screen.getByRole("menuitem", { name: "Danh sách điện thoại" }));

    expect(await screen.findByRole("link", { name: "Mở điện thoại của Lê Minh" })).toHaveAttribute(
      "href",
      "/phone/tok-minh",
    );
    expect(screen.queryByRole("link", { name: "Mở điện thoại của Trần An" })).toBeNull();
  });

  it("has no menu on a real server", async () => {
    openDemo("/login", false);
    await screen.findByLabelText("Mật khẩu");
    expect(screen.queryByRole("button", { name: "Demo" })).toBeNull();
  });

  it("shows what one person of the tree may do and what to try with them", async () => {
    openDemo("/demo/rights");
    await userEvent.click(await screen.findByRole("link", { name: "Lê Minh" }));

    expect(await screen.findByText(/Duyệt yêu cầu quyền vào: Thư mục Bảng lương/)).toBeInTheDocument();
    expect(screen.getByText("Duyệt quyền")).toBeInTheDocument();
  });

  it("lists the code to give the assistant for each resource", async () => {
    openDemo("/demo/rights?view=resources");
    expect(await screen.findByRole("cell", { name: "KT-LUONG" })).toBeInTheDocument();
  });

  it("states when a resource is given at once", () => {
    expect(grantRule(payroll)).toMatch(/Luôn cần/);
    expect(grantRule({ ...payroll, sensitivity: "normal" })).toMatch(/Cùng phòng cấp ngay/);
    expect(grantRule({ ...payroll, sensitivity: "normal", department_code: null })).toMatch(/Cấp ngay cho mọi/);
  });

  it("splits the tables of a document from its text", () => {
    expect(splitTables("Trước\n| A | B |\n|---|---|\n| 1 | 2 |\nSau")).toEqual([
      { kind: "text", text: "Trước" },
      {
        kind: "table",
        rows: [
          ["A", "B"],
          ["1", "2"],
        ],
      },
      { kind: "text", text: "Sau" },
    ]);
  });
});
