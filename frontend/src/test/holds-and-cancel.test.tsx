import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { myTicket } from "./fixtures";
import { apiError, employee, json, mockBackend, renderApp, staff } from "./harness";

const admin = { ...staff, employee_code: "NV0200", full_name: "Quản trị IT", role: "it_admin" };
const held = {
  employee_code: "NV0030",
  full_name: "Đặng Văn Khóa",
  department_name: "Kế toán",
  title: "Kế toán viên",
  username: "nv0030",
  is_privileged: false,
  has_device: true,
};
const RELEASE = "POST /api/desk/security-holds/NV0030/release";

beforeEach(() => window.localStorage.clear());

const releases = (calls: { method: string; path: string }[]) => calls.filter((call) => call.method === "POST");

describe("logging in after a release", () => {
  it("goes to the password change, not to the chat", async () => {
    let me: typeof employee | null = null;
    mockBackend({
      "GET /api/auth/me": () => me ?? apiError(401, "unauthorized", "Chưa đăng nhập."),
      "GET /api/auth/demo-accounts": () => apiError(404, "not_found", "Không có."),
      "POST /api/auth/login": () => {
        me = { ...employee, must_change_password: true };
        return me;
      },
    });
    const user = userEvent.setup();
    renderApp("/login");
    await user.type(await screen.findByLabelText("Tên đăng nhập"), "nv0030");
    await user.type(screen.getByLabelText("Mật khẩu"), "mat-khau-tam-thoi");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));

    expect(await screen.findByRole("heading", { name: "Đổi mật khẩu" })).toBeInTheDocument();
  });
});

describe("releasing a security hold", () => {
  it("asks for the way the identity was checked before it sends anything", async () => {
    let items = [held];
    const { calls } = mockBackend({
      "GET /api/auth/me": () => admin,
      "GET /api/desk/security-holds": () => ({ items, total: items.length }),
      [RELEASE]: () => {
        items = [];
        return { employee_code: "NV0030", account_status: "active" };
      },
    });
    const user = userEvent.setup();
    renderApp("/desk/security-holds");
    await user.click(await screen.findByRole("button", { name: "Mở khóa tài khoản NV0030" }));
    const dialog = await screen.findByRole("dialog");
    const reset = within(dialog).getByRole("checkbox", { name: "Đặt lại mật khẩu" });
    expect(reset).toBeChecked();
    expect(reset).toHaveAccessibleDescription(/Mật khẩu tạm được gửi/);
    await user.click(reset);
    expect(reset).toHaveAccessibleDescription(/mật khẩu hiện tại/);

    await user.click(within(dialog).getByRole("button", { name: "Mở khóa tài khoản" }));

    const note = within(dialog).getByRole("textbox", { name: "Cách đã xác minh danh tính" });
    expect(note).toHaveAttribute("aria-invalid", "true");
    expect(note).toHaveFocus();
    expect(releases(calls)).toHaveLength(0);

    await user.type(note, "  Gọi số nội bộ đã đăng ký  ");
    await user.click(within(dialog).getByRole("button", { name: "Mở khóa tài khoản" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(releases(calls)[0]).toMatchObject({ body: { verification_note: "Gọi số nội bộ đã đăng ký", reset_password: false } });
    expect(screen.getByRole("region", { name: "Thông báo" })).toHaveTextContent("Đã mở khóa tài khoản NV0030.");
    expect(await screen.findByText("Không có tài khoản nào đang bị giữ.")).toBeInTheDocument();
  });

  it("cannot offer a new password to someone without a registered device", async () => {
    const { calls } = mockBackend({
      "GET /api/auth/me": () => admin,
      "GET /api/desk/security-holds": () => ({ items: [{ ...held, has_device: false }], total: 1 }),
      [RELEASE]: () => ({ employee_code: "NV0030", account_status: "active" }),
    });
    const user = userEvent.setup();
    renderApp("/desk/security-holds");
    await user.click(await screen.findByRole("button", { name: "Mở khóa tài khoản NV0030" }));
    const dialog = await screen.findByRole("dialog");
    const reset = within(dialog).getByRole("checkbox", { name: "Đặt lại mật khẩu" });
    expect(reset).not.toBeChecked();
    expect(reset).toBeDisabled();
    expect(reset).toHaveAccessibleDescription(/Chưa có thiết bị đã đăng ký/);

    await user.type(within(dialog).getByRole("textbox"), "Đã gặp trực tiếp");
    await user.click(within(dialog).getByRole("button", { name: "Mở khóa tài khoản" }));

    await waitFor(() => expect(releases(calls)[0]).toMatchObject({ body: { reset_password: false } }));
  });

  it("keeps the dialog open and says why when the server refuses", async () => {
    mockBackend({
      "GET /api/auth/me": () => admin,
      "GET /api/desk/security-holds": () => ({ items: [held], total: 1 }),
      [RELEASE]: () => apiError(409, "account_not_on_security_hold", "Tài khoản này không còn bị giữ."),
    });
    const user = userEvent.setup();
    renderApp("/desk/security-holds");
    await user.click(await screen.findByRole("button", { name: "Mở khóa tài khoản NV0030" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("textbox"), "Đã gặp trực tiếp");
    await user.click(within(dialog).getByRole("button", { name: "Mở khóa tài khoản" }));

    expect(await within(dialog).findByText("Tài khoản này không còn bị giữ.")).toBeInTheDocument();
  });

  it("is closed to an IT agent", async () => {
    const { calls } = mockBackend({ "GET /api/auth/me": () => staff });
    renderApp("/desk/security-holds");
    expect(await screen.findByText("Khu vực này chỉ dành cho quản trị IT.")).toBeInTheDocument();
    expect(calls.some((call) => call.path === "/api/desk/security-holds")).toBe(false);
    expect(screen.queryByRole("link", { name: "Tài khoản bị giữ" })).toBeNull();
  });
});

describe("cancelling a ticket", () => {
  function backend(canCancel: boolean) {
    let ticket = myTicket({ status: "new", can_cancel: canCancel });
    return mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => json(ticket),
      "POST /api/tickets/INC-000123/cancel": () => {
        ticket = myTicket({ status: "cancelled", can_cancel: false });
        return { ticket_number: "INC-000123", status: "cancelled", priority: "P3", assigned_group: "L1" };
      },
    });
  }

  it("cancels only after the confirmation and refreshes the page", async () => {
    const { calls } = backend(true);
    const user = userEvent.setup();
    renderApp("/tickets/INC-000123");
    await user.click(await screen.findByRole("button", { name: "Hủy ticket" }));
    const dialog = await screen.findByRole("dialog");
    expect(releases(calls)).toHaveLength(0);

    await user.click(within(dialog).getByRole("button", { name: "Hủy ticket INC-000123" }));

    await waitFor(() => expect(screen.queryByRole("button", { name: "Hủy ticket" })).toBeNull());
    expect(releases(calls)).toHaveLength(1);
    expect(screen.getByRole("region", { name: "Thông báo" })).toHaveTextContent("Đã hủy ticket INC-000123.");
    expect(screen.getByText("Đã hủy")).toBeInTheDocument();
  });

  it("offers no cancel button when the server says it cannot be cancelled", async () => {
    backend(false);
    renderApp("/tickets/INC-000123");
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", { name: "Hủy ticket" })).toBeNull();
  });
});
