import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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

  it.each(["/chat", "/khong-co-trang-nay"])(
    "is taken from %s to the change page, asking for no conversation",
    async (path) => {
      const backend = mockBackend(chatHandlers(() => held));
      renderApp(path);
      expect(await screen.findByRole("heading", { level: 1, name: "Đổi mật khẩu" })).toBeInTheDocument();
      expect(backend.calls.some((call) => call.path.startsWith("/api/conversations"))).toBe(false);
    },
  );
});

describe("session", () => {
  it("sends a visitor to the login page", async () => {
    mockBackend({ "GET /api/auth/me": () => apiError(401, "not_authenticated", "Cần đăng nhập") });
    renderApp("/tickets");
    expect(await screen.findByRole("heading", { name: "Đăng nhập" })).toBeInTheDocument();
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

  it("offers quick login by persona when the demo endpoint answers", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/auth/demo-accounts": () => [
        {
          employee_code: "NV0001",
          username: "nv0001",
          full_name: "Trần Quang Bảo",
          role: "employee",
          purpose: "Người bị khóa",
          phone_token: "tok",
        },
      ],
    });
    renderApp("/login");
    expect(await screen.findByText(/Đăng nhập nhanh bằng tài khoản mẫu/)).toBeInTheDocument();
    expect(screen.getByText("Người bị khóa")).toBeInTheDocument();
    expect(screen.getByText("Trần Quang Bảo", { ignore: ".sr-only" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Đặt lại dữ liệu demo" })).toBeNull();
  });

  it("puts the demo data back only after a confirmation", async () => {
    const backend = mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/health": () => ({ status: "ok", demo_mode: true, external_sign_in: false, demo_reset: true }),
      "GET /api/auth/demo-accounts": () => [],
      "POST /api/auth/demo-reset": () => undefined,
    });
    const resets = () => backend.calls.filter((call) => call.path === "/api/auth/demo-reset").length;
    renderApp("/login");

    await userEvent.click(await screen.findByRole("button", { name: "Đặt lại dữ liệu demo" }));
    expect(resets()).toBe(0);
    await userEvent.click(screen.getByRole("button", { name: "Đặt lại dữ liệu" }));

    expect(await screen.findByText("Đã đặt lại dữ liệu demo.")).toBeInTheDocument();
    expect(resets()).toBe(1);
  });
});

describe("sign-in held by another system", () => {
  it("offers only the company sign-in, keeps the way to the chat, and says why it failed", async () => {
    mockBackend({
      "GET /api/auth/me": () => apiError(401, "not_authenticated", "x"),
      "GET /api/health": () => ({ status: "ok", demo_mode: true, external_sign_in: true }),
      "GET /api/auth/demo-accounts": () => [
        {
          employee_code: "NV0001",
          username: "nv0001",
          full_name: "Trần Quang Bảo",
          role: "employee",
          purpose: "Người bị khóa",
          phone_token: "tok",
        },
      ],
    });
    renderApp("/login?login_error=not_linked");

    const signIn = await screen.findByRole("link", { name: "Đăng nhập bằng tài khoản công ty" });
    expect(signIn).toHaveAttribute("href", "/api/auth/oidc/start?return_to=%2F");
    expect(screen.getByRole("alert")).toHaveTextContent(/chưa gắn được/);
    expect(screen.getByRole("link", { name: "Chat với IT" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Mở điện thoại của Trần Quang Bảo" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Mật khẩu")).toBeNull();
    expect(screen.queryByRole("button", { name: /Dùng/ })).toBeNull();
  });
});
