import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { approvalDetail } from "./fixtures";
import { apiError, employee, mockBackend, renderApp, type Handler } from "./harness";

const posts = (backend: ReturnType<typeof mockBackend>, suffix: string) =>
  backend.calls.filter((call) => call.method === "POST" && call.path.endsWith(suffix));

describe("login form", () => {
  function loginBackend(extra: Record<string, Handler> = {}) {
    return mockBackend({ "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"), ...extra });
  }

  it("does not call the server with empty fields and focuses the first invalid one", async () => {
    const backend = loginBackend();
    const user = userEvent.setup();
    renderApp("/login");
    await screen.findByLabelText("Tên đăng nhập");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));
    expect(screen.getByLabelText("Tên đăng nhập")).toHaveFocus();
    expect(screen.getByLabelText("Mật khẩu")).toHaveAccessibleDescription("Hãy nhập mật khẩu.");
    expect(posts(backend, "/auth/login")).toHaveLength(0);
  });

  it("shows a refusal of the server at the top of the form, above the fields", async () => {
    loginBackend({
      "POST /api/auth/login": () => apiError(401, "invalid_credentials", "Sai tên đăng nhập hoặc mật khẩu."),
    });
    const user = userEvent.setup();
    renderApp("/login");
    await user.type(await screen.findByLabelText("Tên đăng nhập"), "nv0001");
    await user.type(screen.getByLabelText("Mật khẩu"), "sai");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Sai tên đăng nhập hoặc mật khẩu.");
    const form = alert.closest("form") as HTMLFormElement;
    expect(form.firstElementChild).toBe(alert);
  });
});

describe("change password form", () => {
  function changeBackend(decision?: Handler) {
    return mockBackend({
      "GET /api/auth/me": () => ({ ...employee, must_change_password: true }),
      "GET /api/conversations": () => [],
      "POST /api/auth/change-password": decision ?? (() => ({ ...employee, must_change_password: false })),
    });
  }
  async function fill(user: ReturnType<typeof userEvent.setup>, current: string, next: string, confirm: string) {
    await user.type(await screen.findByLabelText("Mật khẩu hiện tại"), current);
    await user.type(screen.getByLabelText("Mật khẩu mới"), next);
    await user.type(screen.getByLabelText("Nhập lại mật khẩu mới"), confirm);
  }

  it("applies the same length rule as the server before sending", async () => {
    const backend = changeBackend();
    const user = userEvent.setup();
    renderApp("/change-password");
    await fill(user, "matkhaucu1", "ngan", "ngan");
    await user.click(screen.getByRole("button", { name: "Đổi mật khẩu" }));
    expect(screen.getByLabelText("Mật khẩu mới")).toHaveAccessibleDescription("Mật khẩu mới cần từ 12 đến 128 ký tự.");
    expect(screen.getByLabelText("Mật khẩu mới")).toHaveFocus();
    expect(posts(backend, "/auth/change-password")).toHaveLength(0);
  });

  it("refuses a new password equal to the current one, and a confirmation that differs", async () => {
    changeBackend();
    const user = userEvent.setup();
    renderApp("/change-password");
    await fill(user, "matkhaucu123", "matkhaucu123", "khac-hoan-toan");
    await user.click(screen.getByRole("button", { name: "Đổi mật khẩu" }));
    expect(screen.getByLabelText("Mật khẩu mới")).toHaveAccessibleDescription(
      "Mật khẩu mới phải khác mật khẩu hiện tại.",
    );
    expect(screen.getByLabelText("Nhập lại mật khẩu mới")).toHaveAccessibleDescription(/chưa khớp/);
  });

  it("puts the server's weak-password message under the new password field", async () => {
    changeBackend(() => apiError(422, "weak_password", "Mật khẩu mới không được chứa tên đăng nhập."));
    const user = userEvent.setup();
    renderApp("/change-password");
    await fill(user, "matkhaucu123", "nv0001-moi-123", "nv0001-moi-123");
    await user.click(screen.getByRole("button", { name: "Đổi mật khẩu" }));
    await waitFor(() =>
      expect(screen.getByLabelText("Mật khẩu mới")).toHaveAccessibleDescription(
        "Mật khẩu mới không được chứa tên đăng nhập.",
      ),
    );
    expect(screen.getByLabelText("Mật khẩu mới")).toHaveFocus();
  });

  it("confirms a success in a toast that outlives the page change", async () => {
    changeBackend();
    const user = userEvent.setup();
    renderApp("/change-password");
    await fill(user, "matkhaucu123", "matkhaumoi123", "matkhaumoi123");
    await user.click(screen.getByRole("button", { name: "Đổi mật khẩu" }));
    const region = screen.getByRole("region", { name: "Thông báo" });
    expect(await within(region).findByText("Đã đổi mật khẩu.")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: /IT giúp việc gì/ })).toBeInTheDocument();
  });
});

describe("rejecting an approval", () => {
  function approvalBackend(decision?: Handler) {
    return mockBackend({
      "GET /api/auth/me": () => employee,
      "GET /api/approvals/APR-000045": () => approvalDetail,
      "POST /api/approvals/APR-000045/decision":
        decision ??
        (() => ({
          approval_number: "APR-000045",
          approval_status: "rejected",
          ticket_number: "INC-000123",
          ticket_status: "rejected",
        })),
    });
  }
  const openDialog = async (user: ReturnType<typeof userEvent.setup>, reason: string) => {
    await user.type(await screen.findByLabelText(/Ghi chú quyết định/), reason);
    await user.click(screen.getByRole("button", { name: "Từ chối yêu cầu" }));
    return await screen.findByRole("dialog");
  };

  it("asks first, repeats the reason, and says the requester will read it", async () => {
    const backend = approvalBackend();
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    const dialog = await openDialog(user, "Không đủ thẩm quyền");
    expect(dialog).toHaveTextContent("Không đủ thẩm quyền");
    expect(dialog).toHaveTextContent(/không thể hoàn tác/);
    expect(dialog).toHaveTextContent(/Người yêu cầu sẽ đọc được lý do/);
    expect(posts(backend, "/decision")).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "Từ chối yêu cầu" }));
    await waitFor(() => expect(posts(backend, "/decision")).toHaveLength(1));
    expect(posts(backend, "/decision")[0]?.body).toEqual({ approve: false, note: "Không đủ thẩm quyền" });
    const region = screen.getByRole("region", { name: "Thông báo" });
    expect(await within(region).findByText("Đã ghi quyết định phê duyệt.")).toBeInTheDocument();
  });

  it("sends once however often the confirmation is pressed, and Escape does not close it meanwhile", async () => {
    let release: (value: Response) => void = () => undefined;
    const backend = approvalBackend();
    const original = backend.fetchMock.getMockImplementation()!;
    backend.fetchMock.mockImplementation((input, init) =>
      String(input).endsWith("/decision") && init?.method === "POST"
        ? new Promise<Response>((resolve) => (release = resolve))
        : original(input, init),
    );
    const user = userEvent.setup();
    renderApp("/approvals/APR-000045");
    const dialog = await openDialog(user, "lý do");
    const confirm = within(dialog).getByRole("button", { name: "Từ chối yêu cầu" });
    await user.click(confirm);
    await user.click(confirm);
    await user.keyboard("{Escape}");
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    const sent = backend.fetchMock.mock.calls.filter(
      ([input, init]) => String(input).endsWith("/decision") && init?.method === "POST",
    );
    expect(sent).toHaveLength(1);
    release(
      new Response(
        JSON.stringify({
          approval_number: "APR-000045",
          approval_status: "rejected",
          ticket_number: "INC-000123",
          ticket_status: "rejected",
        }),
        { status: 200 },
      ),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});
