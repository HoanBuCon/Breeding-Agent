import { screen, waitFor } from "@testing-library/react";
import { axe } from "vitest-axe";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import {
  approvalDetail,
  approvalSummary,
  conversationItem,
  deskSummary,
  deskTicket,
  myTicket,
} from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff, type Handler } from "./harness";

const NEVER_ENDING: Handler = () => new Response(new ReadableStream(), { status: 200 });

const conversation = {
  public_id: "c1",
  status: "active",
  identity_level: "unverified",
  started_at: "2026-12-16T08:00:00Z",
  awaiting_otp: false,
};

const MESSAGES = [
  { seq: 1, role: "user", content: "Quy định mật khẩu?" },
  { seq: 2, role: "assistant", content: "Tối thiểu 12 ký tự [KB-023#2]." },
];

interface PageCase {
  name: string;
  path: string;
  backend: Record<string, Handler>;
  ready: RegExp | string;
}

const pages: PageCase[] = [
  {
    name: "login",
    path: "/login",
    backend: { "GET /api/auth/me": () => apiError(401, "not_authenticated", "Cần đăng nhập") },
    ready: /Quên mật khẩu hoặc bị khóa/,
  },
  {
    name: "chat with a conversation",
    path: "/chat/c1",
    backend: {
      "GET /api/auth/me": () => employee,
      "GET /api/conversations": () => [conversationItem],
      "GET /api/conversations/c1": () => conversation,
      "GET /api/conversations/c1/messages": () => MESSAGES,
      "GET /api/conversations/c1/events": NEVER_ENDING,
    },
    ready: /Tối thiểu 12 ký tự/,
  },
  {
    name: "my tickets",
    path: "/tickets",
    backend: { "GET /api/auth/me": () => employee, "GET /api/tickets": () => [deskSummary()] },
    ready: "Không vào được VPN từ nhà",
  },
  {
    name: "my tickets when empty",
    path: "/tickets",
    backend: { "GET /api/auth/me": () => employee, "GET /api/tickets": () => [] },
    ready: "Bạn chưa có yêu cầu nào.",
  },
  {
    name: "ticket detail",
    path: "/tickets/INC-000123",
    backend: { "GET /api/auth/me": () => employee, "GET /api/tickets/INC-000123": () => myTicket() },
    ready: "Không vào được VPN từ nhà",
  },
  {
    name: "approvals",
    path: "/approvals",
    backend: {
      "GET /api/auth/me": () => ({ ...employee, pending_approvals: 1 }),
      "GET /api/approvals": () => ({ items: [approvalSummary] }),
    },
    ready: "APR-000045",
  },
  {
    name: "approval detail",
    path: "/approvals/APR-000045",
    backend: { "GET /api/auth/me": () => employee, "GET /api/approvals/APR-000045": () => approvalDetail },
    ready: "Xin quyền thư mục Kế toán",
  },
  {
    name: "IT queue",
    path: "/desk",
    backend: {
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({ items: [deskSummary(), deskSummary({ number: "INC-000124", sla_breached: true, status: "pending_approval", priority: "P1" })], total: 2 }),
    },
    ready: "INC-000124",
  },
  {
    name: "IT ticket detail",
    path: "/desk/INC-000123",
    backend: { "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket() },
    ready: "Thao tác",
  },
  {
    name: "IT queue refused for an employee",
    path: "/desk",
    backend: { "GET /api/auth/me": () => employee },
    ready: /chỉ dành cho nhân viên IT/,
  },
];

async function seriousViolations(container: HTMLElement) {
  // jsdom has no layout or computed colors, so color-contrast is covered by tokens.test.ts instead.
  const results = await axe(container, { rules: { "color-contrast": { enabled: false } } });
  return results.violations
    .filter((violation) => violation.impact === "serious" || violation.impact === "critical")
    .map((violation) => `${violation.id}: ${violation.nodes.map((node) => node.html).join(" | ")}`);
}

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = () => null;
});

beforeEach(() => window.localStorage.clear());

afterEach(() => document.documentElement.classList.remove("dark"));

describe.each([
  ["light", false],
  ["dark", true],
])("accessibility in %s mode", (mode, dark) => {
  it.each(pages)("$name has no serious or critical violation", async ({ path, backend, ready }) => {
    window.localStorage.setItem("theme-mode", mode);
    mockBackend(backend);
    const { container } = renderApp(path);
    await screen.findByText(ready);
    expect(document.documentElement.classList.contains("dark")).toBe(dark);
    await waitFor(() => expect(screen.queryByRole("status", { name: /Đang tải/ })).toBeNull());
    expect(await seriousViolations(container)).toEqual([]);
  });
});
