import { screen, waitFor } from "@testing-library/react";
import { axe } from "vitest-axe";
import { describe, expect, it } from "vitest";
import {
  approvalDetail,
  approvalPage,
  approvalSummary,
  auditEntry,
  auditPage,
  conversation,
  conversationItem,
  deskSummary,
  deskTicket,
  messagePage,
  myTicket,
  ticketPage,
} from "./fixtures";
import { apiError, employee, mockBackend, NEVER_ENDING, renderApp, staff, type Handler } from "./harness";

const admin = { ...staff, role: "it_admin" };

const MESSAGES = [
  { seq: 1, role: "user", content: "Quy định mật khẩu?" },
  { seq: 2, role: "assistant", content: "Tối thiểu 12 ký tự [KB-023#2]." },
];

interface PageCase {
  name: string;
  path: string;
  user: unknown;
  backend: Record<string, Handler>;
  ready: RegExp | string;
}

const pages: PageCase[] = [
  {
    name: "home",
    path: "/",
    user: { ...staff, pending_approvals: 1 },
    backend: {
      "GET /api/tickets": () => ticketPage([myTicket()]),
      "GET /api/desk/tickets": () => ticketPage([deskSummary()]),
    },
    ready: "1 yêu cầu chờ duyệt",
  },
  {
    name: "login",
    path: "/login",
    user: null,
    backend: {},
    ready: /Quên mật khẩu hoặc bị khóa/,
  },
  {
    name: "chat",
    path: "/chat/c1",
    user: employee,
    backend: {
      "GET /api/conversations": () => [conversationItem],
      "GET /api/conversations/c1": () => conversation(),
      "GET /api/conversations/c1/messages": () => messagePage(MESSAGES),
      "GET /api/conversations/c1/events": NEVER_ENDING,
    },
    ready: /Tối thiểu 12 ký tự/,
  },
  {
    name: "my tickets",
    path: "/tickets",
    user: employee,
    backend: { "GET /api/tickets": () => ticketPage([deskSummary()], 60) },
    ready: "Không vào được VPN từ nhà",
  },
  {
    name: "my ticket",
    path: "/tickets/INC-000123",
    user: employee,
    backend: {
      "GET /api/tickets/INC-000123": () => myTicket({ status: "resolved", reopen_until: "2999-01-01T00:00:00Z" }),
    },
    ready: "Mở lại ticket",
  },
  {
    name: "approvals",
    path: "/approvals",
    user: employee,
    backend: { "GET /api/approvals": () => approvalPage([approvalSummary], 1, 1) },
    ready: "APR-000045",
  },
  {
    name: "approval detail",
    path: "/approvals/APR-000045",
    user: employee,
    backend: { "GET /api/approvals/APR-000045": () => approvalDetail },
    ready: "Xin quyền thư mục Kế toán",
  },
  {
    name: "IT queue",
    path: "/desk?mine=1&status=in_progress",
    user: staff,
    backend: { "GET /api/desk/tickets": () => ticketPage([deskSummary({ sla_breached: true })], 60) },
    ready: "Không vào được VPN từ nhà",
  },
  {
    name: "IT ticket",
    path: "/desk/INC-000123",
    user: staff,
    backend: { "GET /api/desk/tickets/INC-000123": () => deskTicket({ status: "triaged" }) },
    ready: "Thao tác",
  },
  {
    name: "audit log",
    path: "/desk/audit",
    user: admin,
    backend: { "GET /api/desk/audit": () => auditPage([auditEntry({ outcome: "denied", rule_ids: ["BR-08"] })]) },
    ready: "Giao ticket",
  },
  {
    name: "locked accounts",
    path: "/desk/locked-accounts",
    user: admin,
    backend: { "GET /api/desk/locked-accounts": () => ({ items: [], total: 0 }) },
    ready: "Không có tài khoản nào đang bị khóa.",
  },
  {
    name: "people",
    path: "/people",
    user: { ...employee, role: "hr", can_manage_people: true },
    backend: { "GET /api/people": () => ({ items: [], total: 0 }) },
    ready: "Không có nhân viên nào bạn thao tác được.",
  },
];

describe("accessibility", () => {
  it.each(pages)("$name has no serious or critical violation", async ({ path, user, backend, ready }) => {
    mockBackend({
      "GET /api/auth/me": () => user ?? apiError(401, "not_authenticated", "Cần đăng nhập"),
      ...backend,
    });
    const { container } = renderApp(path);
    await screen.findAllByText(ready);
    await waitFor(() => expect(screen.queryByRole("status", { name: /Đang tải/ })).toBeNull());
    // jsdom computes no colors; contrast is covered by tokens.test.ts.
    const results = await axe(container, { rules: { "color-contrast": { enabled: false } } });
    const serious = results.violations
      .filter((violation) => violation.impact === "serious" || violation.impact === "critical")
      .map((violation) => `${violation.id}: ${violation.nodes.map((node) => node.html).join(" | ")}`);
    expect(serious).toEqual([]);
  });
});
