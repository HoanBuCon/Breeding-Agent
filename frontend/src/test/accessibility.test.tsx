import { screen, waitFor } from "@testing-library/react";
import { axe } from "vitest-axe";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import {
  approvalDetail,
  approvalPage,
  approvalSummary,
  conversationItem,
  deskSummary,
  deskTicket,
  messagePage,
  myTicket,
  ticketPage,
} from "./fixtures";
import { apiError, employee, mockBackend, renderApp, staff, type Handler } from "./harness";

const NEVER_ENDING: Handler = () => new Response(new ReadableStream(), { status: 200 });

const conversation = {
  public_id: "c1",
  status: "active",
  identity_level: "unverified",
  started_at: "2026-12-16T08:00:00Z",
  awaiting_otp: false,
  last_event_id: 0,
  first_unreported_event_id: null,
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
    name: "home for IT staff with work waiting",
    path: "/",
    backend: {
      "GET /api/auth/me": () => ({ ...staff, pending_approvals: 1 }),
      "GET /api/tickets": () => ticketPage([myTicket({ status: "in_progress" })]),
      "GET /api/approvals": () => approvalPage([approvalSummary], 1, 1),
      "GET /api/desk/tickets": () => ticketPage([deskSummary({ number: "INC-000124" })]),
    },
    ready: "1 yêu cầu chờ duyệt",
  },
  {
    name: "home for a visitor",
    path: "/",
    backend: { "GET /api/auth/me": () => apiError(401, "not_authenticated", "Cần đăng nhập") },
    ready: /để xem ticket của bạn/,
  },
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
      "GET /api/conversations/c1/messages": () => messagePage(MESSAGES),
      "GET /api/conversations/c1/events": NEVER_ENDING,
    },
    ready: /Tối thiểu 12 ký tự/,
  },
  {
    name: "my tickets",
    path: "/tickets",
    backend: { "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([deskSummary()]) },
    ready: "Không vào được VPN từ nhà",
  },
  {
    name: "my tickets when empty",
    path: "/tickets",
    backend: { "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([]) },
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
      "GET /api/approvals": () => approvalPage([approvalSummary], 1, 1),
    },
    ready: "APR-000045",
  },
  {
    name: "approvals, processed tab",
    path: "/approvals?tab=done",
    backend: {
      "GET /api/auth/me": () => employee,
      "GET /api/approvals": () => approvalPage([{ ...approvalSummary, status: "rejected" }], 60),
    },
    ready: "APR-000045",
  },
  {
    name: "approvals when empty",
    path: "/approvals",
    backend: { "GET /api/auth/me": () => employee, "GET /api/approvals": () => approvalPage([], 0) },
    ready: "Không có yêu cầu nào đang chờ bạn phê duyệt.",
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
    name: "IT queue with search, mine and a second page",
    path: "/desk?q=vpn&mine=1&page=2",
    backend: {
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets": () => ({ items: [deskSummary()], total: 60 }),
    },
    ready: "26–50 trong tổng 60",
  },
  {
    name: "IT queue when the search finds nothing",
    path: "/desk?q=zzz",
    backend: { "GET /api/auth/me": () => staff, "GET /api/desk/tickets": () => ({ items: [], total: 0 }) },
    ready: "Không có ticket khớp bộ lọc.",
  },
  {
    name: "IT queue past the last page",
    path: "/desk?page=9",
    backend: { "GET /api/auth/me": () => staff, "GET /api/desk/tickets": () => ({ items: [], total: 30 }) },
    ready: "Trang này không có dữ liệu (tổng 30).",
  },
  {
    name: "my tickets with several pages",
    path: "/tickets",
    backend: { "GET /api/auth/me": () => employee, "GET /api/tickets": () => ticketPage([deskSummary()], 60) },
    ready: "1–25 trong tổng 60",
  },
  {
    name: "IT ticket detail",
    path: "/desk/INC-000123",
    backend: { "GET /api/auth/me": () => staff, "GET /api/desk/tickets/INC-000123": () => deskTicket() },
    ready: "Thao tác",
  },
  {
    name: "IT queue sorted, with chips and the page size",
    path: "/desk?sort=priority&order=desc&status=in_progress&mine=1&size=50",
    backend: { "GET /api/auth/me": () => staff, "GET /api/desk/tickets": () => ticketPage([deskSummary()], 80) },
    ready: "Không vào được VPN từ nhà",
  },
  {
    name: "IT ticket with the sticky summary header, timeline and forms",
    path: "/desk/INC-000123",
    backend: {
      "GET /api/auth/me": () => staff,
      "GET /api/desk/tickets/INC-000123": () =>
        deskTicket({
          status: "triaged",
          events: [
            { event_type: "created", actor_type: "agent", payload: { status: "new", priority: "P2" }, created_at: "2026-12-16T08:00:00Z" },
            { event_type: "comment", actor_type: "staff", payload: { text: "Đã gọi điện" }, created_at: "2026-12-16T09:00:00Z" },
          ],
        }),
    },
    ready: "Tạo ticket, trạng thái Mới, ưu tiên P2 (cao).",
  },
  {
    name: "my ticket that can be reopened",
    path: "/tickets/INC-000123",
    backend: {
      "GET /api/auth/me": () => employee,
      "GET /api/tickets/INC-000123": () => myTicket({ status: "resolved", reopen_until: "2999-01-01T00:00:00Z" }),
    },
    ready: "Mở lại ticket",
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
