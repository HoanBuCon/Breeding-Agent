import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { splitPurpose } from "@/features/auth/LoginPage";
import { conversation, messagePage } from "./fixtures";
import { apiError, employee, type Handler, mockBackend, NEVER_ENDING, renderApp } from "./harness";

afterEach(() => vi.restoreAllMocks());
beforeEach(() => window.localStorage.clear());

const chatHandlers = (me: Handler, items: readonly unknown[] = []): Record<string, Handler> => ({
  "GET /api/auth/me": me,
  "GET /api/conversations": () => [],
  "GET /api/conversations/c1": () => conversation(),
  "GET /api/conversations/c1/messages": () => messagePage(items),
  "GET /api/conversations/c1/events": NEVER_ENDING,
});

describe("an account held to a password change", () => {
  const held = { ...employee, must_change_password: true };

  it.each(["/chat", "/chat/c1", "/khong-co-trang-nay"])(
    "is taken from %s to the change page, asking for no conversation",
    async (path) => {
      const backend = mockBackend(chatHandlers(() => held));
      renderApp(path);
      expect(await screen.findByRole("heading", { level: 1, name: "Đổi mật khẩu" })).toBeInTheDocument();
      expect(backend.calls.some((call) => call.path.startsWith("/api/conversations"))).toBe(false);
    },
  );

  it("can still sign out from there", async () => {
    const backend = mockBackend({ ...chatHandlers(() => held), "POST /api/auth/logout": () => ({}) });
    const user = userEvent.setup();
    renderApp("/chat");
    await screen.findByRole("heading", { level: 1, name: "Đổi mật khẩu" });
    await user.click(screen.getByRole("button", { name: /Tài khoản/ }));
    await user.click(await screen.findByRole("menuitem", { name: "Đăng xuất" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Đăng nhập" })).toBeInTheDocument();
    expect(backend.calls.some((call) => call.path === "/api/auth/logout")).toBe(true);
  });

  it("is back on the home page after the change", async () => {
    let current = held;
    mockBackend({
      ...chatHandlers(() => current),
      "POST /api/auth/change-password": () => (current = { ...employee, must_change_password: false }),
    });
    const user = userEvent.setup();
    renderApp("/chat");
    await user.type(await screen.findByLabelText("Mật khẩu hiện tại"), "mat-khau-tam-123");
    await user.type(screen.getByLabelText("Mật khẩu mới"), "Mat-khau-moi-4567");
    await user.type(screen.getByLabelText("Nhập lại mật khẩu mới"), "Mat-khau-moi-4567");
    await user.click(screen.getByRole("button", { name: "Đổi mật khẩu" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Bạn đang cần IT giúp việc gì?" })).toBeInTheDocument();
  });

  it("leaves a visitor in the chat", async () => {
    mockBackend({ "GET /api/auth/me": () => apiError(401, "unauthorized", "Chưa đăng nhập") });
    renderApp("/chat");
    expect(await screen.findByRole("button", { name: "Bắt đầu hội thoại" })).toBeInTheDocument();
  });
});

describe("login page frame", () => {
  it("shows no sidebar and no second sign-in button to a visitor", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/auth/demo-accounts": () => apiError(404, "not_found", "x"),
    });
    renderApp("/login");
    await screen.findByRole("heading", { name: "Đăng nhập" });
    expect(screen.queryByRole("navigation", { name: "Chính" })).toBeNull();
    expect(screen.getAllByRole("button", { name: "Đăng nhập" })).toHaveLength(1);
    expect(screen.queryByRole("link", { name: "Đăng nhập" })).toBeNull();
  });

  it("names each demo button starting with its visible text, then the account code", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/auth/demo-accounts": () => [
        { employee_code: "NV0001", username: "nv0001", role: "employee", purpose: "Người bị khóa", phone_token: null },
      ],
    });
    renderApp("/login");
    expect(await screen.findByRole("button", { name: "Dùng tài khoản này NV0001" })).toBeInTheDocument();
  });

  it("splits a demo account description into a headline and a detail", () => {
    expect(splitPurpose("Giám đốc. Ví dụ: xin quyền kho mã.")).toEqual({
      headline: "Giám đốc.",
      detail: "Ví dụ: xin quyền kho mã.",
    });
    expect(splitPurpose("Người bị khóa")).toEqual({ headline: "Người bị khóa", detail: "" });
  });
});

describe("session", () => {
  it("sends a visitor to the login page", async () => {
    mockBackend({ "GET /api/auth/me": () => apiError(401, "not_authenticated", "Cần đăng nhập") });
    renderApp("/tickets");
    expect(await screen.findByRole("heading", { name: "Đăng nhập" })).toBeInTheDocument();
  });

  it("forces the password change before anything else", async () => {
    mockBackend({ "GET /api/auth/me": () => ({ ...employee, must_change_password: true }) });
    renderApp("/tickets");
    expect(await screen.findByRole("heading", { name: "Đổi mật khẩu" })).toBeInTheDocument();
    expect(screen.getByText(/mật khẩu tạm/)).toBeInTheDocument();
  });

  it("moves to the password change page when any call answers password_change_required", async () => {
    let forced = false;
    mockBackend({
      "GET /api/auth/me": () => ({ ...employee, must_change_password: forced }),
      "GET /api/tickets": () => {
        forced = true;
        return apiError(403, "password_change_required", "Hãy đổi mật khẩu");
      },
    });
    renderApp("/tickets");
    expect(await screen.findByRole("heading", { name: "Đổi mật khẩu" })).toBeInTheDocument();
  });

  it("hides quick login when the demo endpoint is not there", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/auth/demo-accounts": () => apiError(404, "not_found", "x"),
    });
    renderApp("/login");
    await screen.findByRole("heading", { name: "Đăng nhập" });
    await waitFor(() => expect(screen.queryByText(/Đăng nhập nhanh bằng tài khoản mẫu/)).toBeNull());
  });

  it("offers quick login by persona when the demo endpoint answers", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/auth/demo-accounts": () => [
        { employee_code: "NV0001", username: "nv0001", role: "employee", purpose: "Người bị khóa", phone_token: "tok" },
      ],
    });
    renderApp("/login");
    expect(await screen.findByText(/Đăng nhập nhanh bằng tài khoản mẫu/)).toBeInTheDocument();
    expect(screen.getByText("Người bị khóa")).toBeInTheDocument();
  });
});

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

describe("sign-in held by another system", () => {
  it("offers only the company sign-in, keeps the way to the chat, and says why it failed", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/health": () => ({ status: "ok", demo_mode: true, external_sign_in: true }),
      "GET /api/auth/demo-accounts": () => [
        { employee_code: "NV0001", username: "nv0001", role: "employee", purpose: "Người bị khóa", phone_token: "tok" },
      ],
    });
    renderApp("/login?login_error=not_linked");

    const signIn = await screen.findByRole("link", { name: "Đăng nhập bằng tài khoản công ty" });
    expect(signIn).toHaveAttribute("href", "/api/auth/oidc/start?return_to=%2F");
    expect(screen.getByRole("alert")).toHaveTextContent(/chưa gắn được/);
    expect(screen.getByRole("link", { name: "Chat với IT" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Điện thoại mô phỏng" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Mật khẩu")).toBeNull();
    expect(screen.queryByRole("button", { name: /Dùng/ })).toBeNull();
  });
});
